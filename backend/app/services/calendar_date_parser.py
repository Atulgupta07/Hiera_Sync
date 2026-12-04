"""
Deterministic and evidence-based date extraction and event interpretation for academic calendars.
"""
import re
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple

MONTH_NAMES = {
    "jan": 1, "january": 1, "januarv": 1, "jnnuarv": 1, "januay": 1,
    "feb": 2, "february": 2, "februarv": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6, "jane": 6,
    "jul": 7, "july": 7, "julv": 7,
    "aug": 8, "august": 8, "augnst": 8, "angust": 8,
    "sep": 9, "sept": 9, "september": 9, "septembet": 9,
    "oct": 10, "october": 10, "octobet": 10,
    "nov": 11, "november": 11, "novembet": 11,
    "dec": 12, "december": 12, "decembet": 12,
}


def parse_month(token: str) -> Optional[int]:
    clean = re.sub(r'[^a-zA-Z]', '', token.lower())
    return MONTH_NAMES.get(clean)


def normalize_ocr_date_text(raw: str) -> str:
    """Fix common OCR digit, ordinal, month, and separator typos in date expressions."""
    if not raw:
        return ""
    s = raw.strip()
    s = s.replace('\u2013', '-').replace('\u2014', '-').replace('\u2212', '-')

    # Fix OCR digit-letter confusions inside day/ordinal tokens ONLY when adjacent
    # to a digit, dash, or month name (never alter plain English words like "On" or "to").
    def _fix_day_token(m: re.Match) -> str:
        prefix = m.group(1)
        num_raw = m.group(2)
        suffix = m.group(3) or ""
        trans = str.maketrans({'l': '1', 'I': '1', 'O': '0', 'S': '5', 's': '5', 'g': '9', 'T': '7'})
        digits = num_raw.translate(trans)
        if not digits.isdigit():
            return m.group(0)
        if suffix:
            n = int(digits)
            if 11 <= (n % 100) <= 13:
                ord_sfx = "th"
            else:
                ord_sfx = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
            return f"{prefix}{digits}{ord_sfx}"
        return f"{prefix}{digits}"

    # Match day tokens (containing at least one digit OR known OCR lookalike pair like lT/lg/lO/S)
    # followed by optional ordinal noise and a month name or range separator.
    month_lookahead = (
        r'(?=\s*[-–]\s*[0-9lIOSsgT]|\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Jane|Julv|Jnnuarv))'
    )
    s = re.sub(
        r'(^|[\s\-])((?=[0-9lIOSsgT]*[0-9]|lT|lg|lO|S)[0-9lIOSsgT]{1,2})\s*(?:\'+|["`])?\s*(st|nd|rd|th|tn|tb|to|tr|lt|n|t|d|o)?(?:\'+|["`])?' + month_lookahead,
        _fix_day_token,
        s,
    )

    # Fix common OCR typos in month names + trailing 'r' before year (e.g. Julyr2026, Augustr2026)
    month_fixes = [
        (r'\b[Jj]nnuarv\b', 'January'),
        (r'\b[Jj]anuarv\b', 'January'),
        (r'\b[Ff]ebruarv\b', 'February'),
        (r'\b[Jj]ane\b', 'June'),
        (r'\b[Jj]ulv\b', 'July'),
        (r'\b[Aa]ugnst\b', 'August'),
        (r'\b(January|February|March|April|May|June|July|August|September|October|November|December)r(?=\s*,?\s*20\d{2})', r'\1, '),
    ]
    for pat, repl in month_fixes:
        s = re.sub(pat, repl, s)

    # Normalize punctuation between month and year ("July.2026" -> "July, 2026", "June,2026" -> "June, 2026")
    s = re.sub(
        r'\b(January|February|March|April|May|June|July|August|September|October|November|December)\s*[.,;]+\s*(20\d{2})\b',
        r'\1, \2',
        s,
        flags=re.IGNORECASE,
    )
    # Fix spaces inside year like "202 6"
    s = re.sub(r'\b(20\d)\s+(\d)\b', r'\1\2', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def format_iso(year: int, month: int, day: int) -> str:
    return f"{year:04d}-{month:02d}-{day:02d}"


def interpret_date_text(raw_date_text: str, default_year: int = 2026) -> Dict[str, Any]:
    """
    Interprets academic calendar date phrases deterministically.
    Supports single dates, same-month/cross-month/cross-year ranges,
    deadlines ("On or before", "Up to"), tentative/probable dates,
    ongoing/undated items (returns None dates + needs_review=True),
    and numeric dates. Never returns YYYY-01-01 fallback dates.
    """
    raw_text = (raw_date_text or "").strip()
    text = normalize_ocr_date_text(raw_text)
    is_tentative = bool(re.search(r'\b(probable|tentative|proposed|expected|subject to)\b', text, re.IGNORECASE))
    is_deadline = bool(re.search(r'\b(on or before|up\s*to|upto|by|last date|due date|submission cutoff)\b', text, re.IGNORECASE))
    is_recurring = bool(re.search(r'\b(during regular session|throughout the semester|continuous|every week)\b', text, re.IGNORECASE))

    if is_recurring or not text:
        return {
            "start_date": None,
            "end_date": None,
            "date_type": "ONGOING" if is_recurring else "UNKNOWN",
            "date_precision": "RECURRING" if is_recurring else "APPROXIMATE",
            "is_tentative": is_tentative,
            "needs_review": True,
            "original_date_text": raw_text,
            "normalized_date_text": text,
            "confidence": 0.85 if is_recurring else 0.40,
            "uncertainty_reason": "Ongoing or undated activity across academic session; manual review required" if is_recurring else "Missing date; manual review required",
        }

    # Clean ordinals: 15th -> 15
    cleaned = re.sub(r'(\d+)\s*(st|nd|rd|th)\b', r'\1', text, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s+to\s+', ' - ', cleaned, flags=re.IGNORECASE)

    # 1. Range across different months or years (Day-Month or Month-Day):
    # e.g., "25 October 2026 - 5 November 2026", "24 December 2026 - 5 January 2027"
    m_cross = re.search(
        r'(\d{1,2})\s+([A-Za-z]+)(?:\s*[,.]?\s*(\d{4}))?\s*-\s*(\d{1,2})\s+([A-Za-z]+)(?:\s*[,.]?\s*(\d{4}))?',
        cleaned,
    )
    if m_cross:
        d1 = int(m_cross.group(1))
        m1 = parse_month(m_cross.group(2))
        y1 = int(m_cross.group(3)) if m_cross.group(3) else None
        d2 = int(m_cross.group(4))
        m2 = parse_month(m_cross.group(5))
        y2 = int(m_cross.group(6)) if m_cross.group(6) else None

        if m1 and m2:
            final_y2 = y2 or (y1 + 1 if (y1 and m1 > m2) else y1) or default_year
            final_y1 = y1 or (final_y2 if m1 <= m2 else final_y2 - 1)
            try:
                start_iso = format_iso(final_y1, m1, d1)
                end_iso = format_iso(final_y2, m2, d2)
                return {
                    "start_date": start_iso,
                    "end_date": end_iso,
                    "date_type": "DATE_RANGE",
                    "date_precision": "RANGE",
                    "is_tentative": is_tentative,
                    "needs_review": is_tentative,
                    "original_date_text": raw_text,
                    "normalized_date_text": text,
                    "confidence": 0.95 if not is_tentative else 0.85,
                    "uncertainty_reason": "Tentative date range in source" if is_tentative else None,
                }
            except Exception:
                pass

    # 1b. Month-first cross-month range: "October 25 - November 5, 2026" or "December 24, 2026 - January 5, 2027"
    m_cross_mf = re.search(
        r'\b([A-Za-z]+)\s+(\d{1,2})(?:\s*[,.]?\s*(\d{4}))?\s*-\s*([A-Za-z]+)\s+(\d{1,2})(?:\s*[,.]?\s*(\d{4}))?',
        cleaned,
    )
    if m_cross_mf:
        m1 = parse_month(m_cross_mf.group(1))
        d1 = int(m_cross_mf.group(2))
        y1 = int(m_cross_mf.group(3)) if m_cross_mf.group(3) else None
        m2 = parse_month(m_cross_mf.group(4))
        d2 = int(m_cross_mf.group(5))
        y2 = int(m_cross_mf.group(6)) if m_cross_mf.group(6) else None
        if m1 and m2:
            final_y2 = y2 or (y1 + 1 if (y1 and m1 > m2) else y1) or default_year
            final_y1 = y1 or (final_y2 if m1 <= m2 else final_y2 - 1)
            try:
                return {
                    "start_date": format_iso(final_y1, m1, d1),
                    "end_date": format_iso(final_y2, m2, d2),
                    "date_type": "DATE_RANGE",
                    "date_precision": "RANGE",
                    "is_tentative": is_tentative,
                    "needs_review": is_tentative,
                    "original_date_text": raw_text,
                    "normalized_date_text": text,
                    "confidence": 0.95 if not is_tentative else 0.85,
                    "uncertainty_reason": "Tentative date range in source" if is_tentative else None,
                }
            except Exception:
                pass

    # 2. Range within same month: "10 - 20 August, 2026" or "August 10 - 20, 2026"
    m_same_m = re.search(r'(\d{1,2})\s*-\s*(\d{1,2})\s+([A-Za-z]+)(?:\s*[,.]?\s*(\d{4}))?', cleaned)
    if not m_same_m:
        m_same_mf = re.search(r'\b([A-Za-z]+)\s+(\d{1,2})\s*-\s*(\d{1,2})(?:\s*[,.]?\s*(\d{4}))?', cleaned)
    else:
        m_same_mf = None
    if m_same_m or m_same_mf:
        if m_same_m:
            d1, d2 = int(m_same_m.group(1)), int(m_same_m.group(2))
            m = parse_month(m_same_m.group(3))
            yr_grp = m_same_m.group(4)
        else:
            m = parse_month(m_same_mf.group(1))
            d1, d2 = int(m_same_mf.group(2)), int(m_same_mf.group(3))
            yr_grp = m_same_mf.group(4)
        has_year = bool(yr_grp)
        y = int(yr_grp) if has_year else default_year
        if m:
            try:
                start_iso = format_iso(y, m, d1)
                end_iso = format_iso(y, m, d2)
                return {
                    "start_date": start_iso,
                    "end_date": end_iso,
                    "date_type": "DATE_RANGE",
                    "date_precision": "RANGE",
                    "is_tentative": is_tentative,
                    "needs_review": is_tentative or not has_year,
                    "original_date_text": raw_text,
                    "normalized_date_text": text,
                    "confidence": 0.95 if (has_year and not is_tentative) else 0.85,
                    "uncertainty_reason": (
                        "Year inferred from academic session" if not has_year
                        else ("Tentative date range in source" if is_tentative else None)
                    ),
                }
            except Exception:
                pass

    # 3. Single date: "15 June, 2026" or "June 15, 2026"
    m_single = re.search(r'(\d{1,2})\s+([A-Za-z]+)(?:\s*[,.]?\s*(\d{4}))?', cleaned)
    m_single_mf = None if m_single else re.search(r'\b([A-Za-z]+)\s+(\d{1,2})(?:\s*[,.]?\s*(\d{4}))?', cleaned)
    if m_single or m_single_mf:
        if m_single:
            d = int(m_single.group(1))
            m = parse_month(m_single.group(2))
            yr_grp = m_single.group(3)
        else:
            m = parse_month(m_single_mf.group(1))
            d = int(m_single_mf.group(2))
            yr_grp = m_single_mf.group(3)
        has_year = bool(yr_grp)
        y = int(yr_grp) if has_year else default_year
        if m:
            try:
                iso = format_iso(y, m, d)
                precision = "DEADLINE" if is_deadline else "EXACT"
                confidence = 0.96 if (has_year and not is_tentative) else (0.85 if is_tentative else 0.82)
                reason = (
                    "Year inferred from academic session" if not has_year
                    else ("Tentative date" if is_tentative else None)
                )
                return {
                    "start_date": iso,
                    "end_date": iso,
                    "date_type": "DEADLINE" if is_deadline else "SINGLE_DAY",
                    "date_precision": precision,
                    "is_tentative": is_tentative,
                    "needs_review": is_tentative or not has_year,
                    "original_date_text": raw_text,
                    "normalized_date_text": text,
                    "confidence": confidence,
                    "uncertainty_reason": reason,
                }
            except Exception:
                pass

    # 4. Numeric DD/MM/YYYY or YYYY-MM-DD
    m_num = re.search(r'(\d{4})[-/](\d{1,2})[-/](\d{1,2})', cleaned)
    if m_num:
        y, m, d = int(m_num.group(1)), int(m_num.group(2)), int(m_num.group(3))
        try:
            iso = format_iso(y, m, d)
            return {
                "start_date": iso,
                "end_date": iso,
                "date_type": "DEADLINE" if is_deadline else "SINGLE_DAY",
                "date_precision": "DEADLINE" if is_deadline else "EXACT",
                "is_tentative": is_tentative,
                "needs_review": is_tentative,
                "original_date_text": raw_text,
                "normalized_date_text": text,
                "confidence": 0.97,
                "uncertainty_reason": None,
            }
        except Exception:
            pass

    m_dmy = re.search(r'(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})', cleaned)
    if m_dmy:
        d, m, y_raw = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        y = y_raw if y_raw > 100 else 2000 + y_raw
        try:
            iso = format_iso(y, m, d)
            return {
                "start_date": iso,
                "end_date": iso,
                "date_type": "DEADLINE" if is_deadline else "SINGLE_DAY",
                "date_precision": "DEADLINE" if is_deadline else "EXACT",
                "is_tentative": is_tentative,
                "needs_review": is_tentative,
                "original_date_text": raw_text,
                "normalized_date_text": text,
                "confidence": 0.96,
                "uncertainty_reason": None,
            }
        except Exception:
            pass

    # Fallback when no standard date could be parsed — never fabricate YYYY-01-01
    return {
        "start_date": None,
        "end_date": None,
        "date_type": "UNKNOWN",
        "date_precision": "APPROXIMATE",
        "is_tentative": True,
        "needs_review": True,
        "original_date_text": raw_text,
        "normalized_date_text": text,
        "confidence": 0.40,
        "uncertainty_reason": "Date format unparseable; manual review required",
    }
