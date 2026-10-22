"""
Deterministic and evidence-based date extraction and event interpretation for academic calendars.
"""
import re
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple

MONTH_NAMES = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12
}

def parse_month(token: str) -> Optional[int]:
    clean = re.sub(r'[^a-zA-Z]', '', token.lower())
    return MONTH_NAMES.get(clean)

def format_iso(year: int, month: int, day: int) -> str:
    return f"{year:04d}-{month:02d}-{day:02d}"

def interpret_date_text(raw_date_text: str, default_year: int = 2026) -> Dict[str, Any]:
    """
    Interprets academic calendar date phrases deterministically.
    Supports:
    - Single date: "15th June, 2026"
    - Date range within month: "10th - 20th August, 2026" or "10 to 14 October 2026"
    - Date range across months: "25th October - 5th November, 2026"
    - Date range across years: "28th December, 2026 - 5th January, 2027"
    - Deadline: "On or before 6th November, 2026"
    - Tentative: "Probable dates of Winter 2026 End Semester Exam"
    - Ongoing/Recurring: "During regular session"
    - Numeric dates: "15/09/2026", "2026-09-15"
    """
    text = raw_date_text.strip()
    is_tentative = bool(re.search(r'\b(probable|tentative|proposed|expected|subject to)\b', text, re.IGNORECASE))
    is_deadline = bool(re.search(r'\b(on or before|by|last date|due date|submission cutoff)\b', text, re.IGNORECASE))
    is_recurring = bool(re.search(r'\b(during regular session|throughout the semester|continuous|every week)\b', text, re.IGNORECASE))

    if is_recurring:
        return {
            "start_date": format_iso(default_year, 7, 1),
            "end_date": format_iso(default_year + 1, 6, 30),
            "date_type": "RECURRING",
            "date_precision": "RECURRING",
            "is_tentative": is_tentative,
            "original_date_text": text,
            "confidence": 0.85,
            "uncertainty_reason": "Recurring ongoing activity across academic session"
        }

    # Clean ordinals: 15th -> 15
    cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', text, flags=re.IGNORECASE)
    cleaned = cleaned.replace('\u2013', '-').replace('\u2014', '-').replace(' to ', ' - ')

    # 1. Range across different months or years:
    # e.g., "25 October 2026 - 5 November 2026" or "25 Oct - 5 Nov, 2026"
    m_cross = re.search(
        r'(\d{1,2})\s+([A-Za-z]+)(?:\s*,?\s*(\d{4}))?\s*[-]\s*(\d{1,2})\s+([A-Za-z]+)(?:\s*,?\s*(\d{4}))?',
        cleaned
    )
    if m_cross:
        d1 = int(m_cross.group(1))
        m1 = parse_month(m_cross.group(2))
        y1 = int(m_cross.group(3)) if m_cross.group(3) else None
        d2 = int(m_cross.group(4))
        m2 = parse_month(m_cross.group(5))
        y2 = int(m_cross.group(6)) if m_cross.group(6) else None

        if m1 and m2:
            final_y2 = y2 or default_year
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
                    "original_date_text": text,
                    "confidence": 0.95 if not is_tentative else 0.85,
                    "uncertainty_reason": "Tentative date range in source" if is_tentative else None
                }
            except Exception:
                pass

    # 2. Range within same month: "10 - 20 August, 2026"
    m_same_m = re.search(r'(\d{1,2})\s*[-]\s*(\d{1,2})\s+([A-Za-z]+)(?:\s*,?\s*(\d{4}))?', cleaned)
    if m_same_m:
        d1 = int(m_same_m.group(1))
        d2 = int(m_same_m.group(2))
        m = parse_month(m_same_m.group(3))
        y = int(m_same_m.group(4)) if m_same_m.group(4) else default_year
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
                    "original_date_text": text,
                    "confidence": 0.95 if not is_tentative else 0.85,
                    "uncertainty_reason": "Tentative date range in source" if is_tentative else None
                }
            except Exception:
                pass

    # 3. Single date: "15 June, 2026" or "15 June"
    m_single = re.search(r'(\d{1,2})\s+([A-Za-z]+)(?:\s*,?\s*(\d{4}))?', cleaned)
    if m_single:
        d = int(m_single.group(1))
        m = parse_month(m_single.group(2))
        has_year = bool(m_single.group(3))
        y = int(m_single.group(3)) if has_year else default_year
        if m:
            try:
                iso = format_iso(y, m, d)
                precision = "DEADLINE" if is_deadline else "EXACT"
                confidence = 0.96 if has_year else 0.82
                reason = "Year inferred from academic session" if not has_year else ("Tentative date" if is_tentative else None)
                return {
                    "start_date": iso,
                    "end_date": iso,
                    "date_type": "DEADLINE" if is_deadline else "SINGLE_DAY",
                    "date_precision": precision,
                    "is_tentative": is_tentative,
                    "original_date_text": text,
                    "confidence": confidence,
                    "uncertainty_reason": reason
                }
            except Exception:
                pass

    # 4. Numeric DD/MM/YYYY or YYYY-MM-DD
    m_num = re.search(r'(\d{4})[-/](\d{1,2})[-/](\d{1,2})', cleaned)
    if m_num:
        y, m, d = int(m_num.group(1)), int(m_num.group(2)), int(m_num.group(3))
        iso = format_iso(y, m, d)
        return {
            "start_date": iso,
            "end_date": iso,
            "date_type": "SINGLE_DAY",
            "date_precision": "EXACT",
            "is_tentative": is_tentative,
            "original_date_text": text,
            "confidence": 0.97,
            "uncertainty_reason": None
        }

    m_dmy = re.search(r'(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})', cleaned)
    if m_dmy:
        d, m, y_raw = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        y = y_raw if y_raw > 100 else 2000 + y_raw
        iso = format_iso(y, m, d)
        return {
            "start_date": iso,
            "end_date": iso,
            "date_type": "SINGLE_DAY",
            "date_precision": "EXACT",
            "is_tentative": is_tentative,
            "original_date_text": text,
            "confidence": 0.96,
            "uncertainty_reason": None
        }

    # Fallback when no standard date could be parsed
    return {
        "start_date": format_iso(default_year, 1, 1),
        "end_date": format_iso(default_year, 1, 1),
        "date_type": "UNKNOWN",
        "date_precision": "APPROXIMATE",
        "is_tentative": True,
        "original_date_text": text,
        "confidence": 0.40,
        "uncertainty_reason": "Date format unparseable; manual review required"
    }
