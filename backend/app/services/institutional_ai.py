import os
import re
import json
import urllib.request
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from google.cloud.firestore import Client
from app.config.settings import settings
from app.models.models import User
from app.utils.logging import logger

INSTITUTIONAL_CATEGORIES = [
    "Teaching & Learning",
    "Examination",
    "Internal Assessment",
    "Workshop",
    "Seminar",
    "Meeting",
    "Holiday",
    "Faculty Development",
    "Student Activity",
    "Academic Deadline",
    "Events"
]

CATEGORY_KEYWORDS = {
    "Internal Assessment": [
        "internal assessment", "sessional", "mst", "cie", "midterm", "mid-term",
        "unit test", "class test", "internal exam", "continuous assessment"
    ],
    "Examination": [
        "examination", "end sem", "final exam", "university exam", "practical exam",
        "oral exam", "viva", "re-exam", "backlog exam", "external exam", "theory exam",
        "cae-i", "cae-ii", "resit", "answer book", "answer-book", "grades to coe"
    ],
    "Teaching & Learning": [
        "commencement of classes", "instruction", "syllabus", "course commencement",
        "academic session", "curriculum review", "attendance review", "academic audit",
        "teaching", "class start", "lecture commencement", "feedback", "detention",
        "warning letter", "time-table", "time table", "remedial", "survey",
        "value added", "review seminar", "project title", "slow learner", "class representatives"
    ],
    "Faculty Development": [
        "faculty development", "fdp", "pedagogy", "sttp", "teacher training",
        "faculty orientation", "staff development", "capacity building"
    ],
    "Workshop": [
        "workshop", "hands-on", "bootcamp", "technical training", "hackathon training"
    ],
    "Seminar": [
        "seminar", "webinar", "expert talk", "guest lecture", "symposium",
        "keynote", "panel discussion", "colloquium", "invited lecture"
    ],
    "Meeting": [
        "meeting", "pac", "dac", "board of studies", "bos", "iqac", "council",
        "department meeting", "faculty meeting", "review meeting", "committee meeting",
        "parent-teacher"
    ],
    "Holiday": [
        "holiday", "vacation", "diwali", "republic day", "independence day",
        "gandhi jayanti", "christmas", "eid", "recess", "break", "mid term break",
        "winter break", "summer vacation"
    ],
    "Student Activity": [
        "induction", "orientation", "sports", "cultural", "fest", "tech fest",
        "student club", "hackathon", "annual day", "alumni meet", "freshers"
    ],
    "Academic Deadline": [
        "deadline", "submission", "last date", "due date", "cutoff", "fee payment",
        "registration last date", "project submission", "synopsis submission", "mark entry"
    ]
}

def categorize_activity(title: str, description: str = "") -> str:
    """Classifies an activity into one of the official institutional categories."""
    combined = f"{title} {description}".lower()
    
    # Priority check for Internal Assessment first to prevent generic "Examination" clash
    for kw in CATEGORY_KEYWORDS["Internal Assessment"]:
        if kw in combined:
            return "Internal Assessment"
            
    for cat, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if kw in combined:
                return cat
                
    return "Events"

def _detect_academic_year(text: str) -> int:
    """Tries to detect academic year from text (e.g. 2026-2027), otherwise returns current year."""
    match = re.search(r'\b(202\d)\s*[-/–]\s*(202\d|\d{2})\b', text)
    if match:
        return int(match.group(1))
    # Or single 4 digit year
    year_match = re.search(r'\b(202\d)\b', text)
    if year_match:
        return int(year_match.group(1))
    return datetime.utcnow().year

MONTH_MAP = {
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

def extract_calendar_from_text(text: str, filename: str) -> List[Dict[str, Any]]:
    """
    Extracts date-wise activities from text using Gemini if available,
    or falls back to a rule-based extraction engine.
    """
    api_key = settings.GEMINI_API_KEY.strip() if settings.GEMINI_API_KEY else ""
    is_placeholder = not api_key or "your_key_here" in api_key.lower() or "your_gemini_api_key" in api_key.lower()

    if not is_placeholder:
        try:
            gemini_events = _extract_with_gemini(text, api_key)
            if gemini_events and len(gemini_events) > 0:
                logger.info(f"Gemini extracted {len(gemini_events)} calendar events from {filename}")
                return gemini_events
        except Exception as e:
            logger.error(f"Gemini calendar extraction failed: {e}. Running rule-based extractor.")

    # Fallback rule-based extractor
    fallback_events = _extract_rule_based(text)
    logger.info(f"Rule-based extracted {len(fallback_events)} calendar events from {filename}")
    return fallback_events

def _extract_with_gemini(text: str, api_key: str) -> List[Dict[str, Any]]:
    """Calls Gemini with strict schema instructions to extract academic calendar entries."""
    prompt = f"""
You are an academic calendar extraction assistant. Read the uploaded document across all pages and all sections (such as Teaching Learning, Examination and Remedial Classes, Project, Value Added Course, and Other Activities). Do not merge or overwrite items just because serial numbers repeat across sections.

Extract every event, exam, deadline, review, and scheduled activity into valid JSON for user review before any calendar events are created.

Rules:
1. "title" must be the meaningful event or activity name (for example: "Commencement of Classes", "CAE-I Examination", "Project Title Finalization for VII Semester"). Never put a date, year, month, day, or punctuation fragment (such as ",2026" or ".2026") into "title". If no valid activity title is present, set "title" to "" and "needs_review" to true.
2. Convert dates to "YYYY-MM-DD" in "start_date" and "end_date":
   - Single date: both "start_date" and "end_date" equal that date.
   - Date range (including cross-year ranges): "start_date" is the start day and "end_date" is the inclusive end day.
   - Deadline ("On or before" / "Up to"): set both "start_date" and "end_date" to that deadline date and note the deadline rule in "notes".
   - Ongoing or undated items (such as "During regular session"): set "start_date" and "end_date" to null and "needs_review" to true.
3. Fix obvious typos/OCR errors (such as "6th Julv.2026" -> July 6, 2026, or "19th-20tb" -> "19th-20th") and preserve context like "Probable", semester labels, and date-change notes.
4. Never use "YYYY-01-01" as a fallback date for unparsed or missing dates; set the date to null and "needs_review" to true instead.
5. Mark "potential_duplicate" as true only when two items refer to the same event and date.
6. "category" MUST be one of:
   ["Teaching & Learning", "Examination", "Internal Assessment", "Workshop", "Seminar", "Meeting", "Holiday", "Faculty Development", "Student Activity", "Academic Deadline", "Events"]

Return ONLY valid JSON in this format:
{{
  "document_title": "string",
  "session_or_term": "string",
  "events": [
    {{
      "id": "string",
      "title": "string",
      "category": "string",
      "date_type": "single | range | deadline | ongoing",
      "start_date": "YYYY-MM-DD or null",
      "end_date": "YYYY-MM-DD or null",
      "raw_date_text": "string",
      "notes": "string",
      "needs_review": false,
      "potential_duplicate": false,
      "confidence": 0.0
    }}
  ]
}}

DOCUMENT CONTENT:
\"\"\"{text[:24000]}\"\"\"
"""
    raw_output = None
    last_err = None
    for model_name in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-3.8-flash", "gemini-2.5-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        data = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json"
            }
        }
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(data).encode('utf-8'),
                headers={'Content-Type': 'application/json'}
            )
            response = urllib.request.urlopen(req, timeout=30)
            result = json.loads(response.read().decode('utf-8'))
            raw_output = result['candidates'][0]['content']['parts'][0]['text']
            break
        except Exception as e:
            last_err = e
    if not raw_output:
        raise RuntimeError(f"All Gemini attempts failed: {last_err}")

    # Strip any potential markdown wrappers
    clean_json = raw_output.strip()
    if clean_json.startswith("```"):
        clean_json = re.sub(r"^```(?:json)?", "", clean_json)
        clean_json = re.sub(r"```$", "", clean_json).strip()

    parsed_payload = json.loads(clean_json)
    events = parsed_payload.get("events", []) if isinstance(parsed_payload, dict) else parsed_payload
    if isinstance(events, list):
        validated = []
        for idx, ev in enumerate(events):
            if not isinstance(ev, dict):
                continue
            title = (ev.get("title") or "").strip()
            if not _is_valid_activity_title(title):
                title = ""
            cat = ev.get("category", "")
            if cat not in INSTITUTIONAL_CATEGORIES:
                cat = categorize_activity(title, ev.get("notes", "") or ev.get("description", ""))
            start_dt = ev.get("start_date") or None
            end_dt = ev.get("end_date") or start_dt
            needs_review = bool(ev.get("needs_review")) or not title or not start_dt
            notes = (ev.get("notes") or ev.get("description") or "").strip()
            raw_dt = (ev.get("raw_date_text") or ev.get("date") or "").strip()
            is_tent = bool(re.search(r'\b(probable|tentative)\b', f"{title} {raw_dt} {notes}", re.IGNORECASE))

            validated.append({
                "id": ev.get("id") or f"draft_{idx + 1}",
                "title": title,
                "date": start_dt or raw_dt,
                "start_date": start_dt,
                "end_date": end_dt,
                "category": cat,
                "description": notes,
                "location": (ev.get("location") or "").strip(),
                "confidence": float(ev.get("confidence") or (0.65 if needs_review else 0.95)),
                "needs_review": needs_review,
                "review_status": "FLAGGED" if needs_review else "PENDING",
                "uncertainty_reason": "Needs manual review" if needs_review else None,
                "is_tentative": is_tent,
                "original_date_text": raw_dt,
                "is_duplicate": bool(ev.get("potential_duplicate", False)),
                "extraction_method": "AI_INTERPRETED",
            })
        return validated
    return []


def _is_valid_activity_title(title: str) -> bool:
    """Reject empty strings or fragments that are only dates, years, months, or punctuation."""
    t = (title or "").strip()
    if len(t) < 3:
        return False
    # Must contain at least 3 letters
    letters = re.findall(r'[A-Za-z]', t)
    if len(letters) < 3:
        return False
    # Reject titles made only of date words, numbers, ordinals, and punctuation (e.g., ",2026", "20th August,")
    stripped_dates = re.sub(
        r'\b(?:\d{1,4}(?:st|nd|rd|th)?|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y|v)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|on|or|before|up|to)\b',
        '',
        t,
        flags=re.IGNORECASE,
    )
    remaining_letters = re.findall(r'[A-Za-z]', stripped_dates)
    return len(remaining_letters) >= 3


def _build_event_record(
    event_idx: int,
    activity_title: str,
    raw_date_str: str,
    academic_year: int,
    section_name: str = "",
    desc: str = "",
    source_page: int = 1,
    source_line: str = "",
    extraction_method: str = "DIGITAL_TEXT",
) -> Optional[Dict[str, Any]]:
    """Build a normalized calendar event draft from date text + activity title."""
    from app.services.calendar_date_parser import interpret_date_text

    clean_title = activity_title.strip()
    if not _is_valid_activity_title(clean_title):
        clean_title = ""

    parsed_info = interpret_date_text(raw_date_str, academic_year)
    start_dt = parsed_info.get("start_date")
    end_dt = parsed_info.get("end_date")
    date_type = parsed_info.get("date_type", "SINGLE_DAY")
    is_tentative = bool(
        parsed_info.get("is_tentative")
        or re.search(r'\b(probable|tentative|proposed|expected|subject to)\b', clean_title, re.IGNORECASE)
    )
    needs_review = bool(parsed_info.get("needs_review")) or not clean_title or not start_dt or is_tentative

    # Build contextual notes preserving section, deadline rule, and tentative cues
    note_parts = []
    if section_name and section_name.lower() != "general":
        note_parts.append(f"Section: {section_name}")
    if date_type == "DEADLINE":
        note_parts.append(f"Deadline ({parsed_info.get('normalized_date_text') or raw_date_str})")
    if is_tentative:
        note_parts.append("Probable / tentative date; subject to confirmation")
    if desc and desc not in note_parts:
        note_parts.append(desc)
    notes_text = " | ".join(note_parts) if note_parts else f"Official {categorize_activity(clean_title)} activity."

    category = categorize_activity(clean_title, f"{section_name} {notes_text}")
    if date_type == "DEADLINE" and category in ("Events", "Teaching & Learning") and "submission" in clean_title.lower():
        category = "Academic Deadline"

    ev_type = "EVENT"
    if "exam" in category.lower() or "assessment" in category.lower():
        ev_type = "EXAMINATION"
    elif "holiday" in category.lower():
        ev_type = "HOLIDAY"
    elif date_type == "DEADLINE" or "deadline" in category.lower():
        ev_type = "DEADLINE"

    confidence = float(parsed_info.get("confidence", 0.95))
    if not clean_title:
        confidence = min(confidence, 0.40)

    uncertainty_reason = parsed_info.get("uncertainty_reason")
    if not clean_title:
        uncertainty_reason = "Missing or invalid activity title; manual review required"
    elif is_tentative and not uncertainty_reason:
        uncertainty_reason = "Probable / tentative schedule in source"

    return {
        "id": f"draft_{event_idx}",
        "title": clean_title,
        "date": start_dt or (parsed_info.get("normalized_date_text") or raw_date_str),
        "start_date": start_dt,
        "end_date": end_dt,
        "category": category,
        "description": notes_text,
        "location": "",
        "event_type": ev_type,
        "date_precision": parsed_info.get("date_precision", "EXACT"),
        "confidence": confidence,
        "review_status": "FLAGGED" if needs_review else "PENDING",
        "uncertainty_reason": uncertainty_reason,
        "is_tentative": is_tentative,
        "needs_review": needs_review,
        "source_page": source_page,
        "original_date_text": parsed_info.get("normalized_date_text") or parsed_info.get("original_date_text") or raw_date_str,
        "source_text": source_line or f"{raw_date_str} | {clean_title}",
        "extraction_method": extraction_method,
        "is_duplicate": False,
    }


def _classify_pipe_cells(parts: List[str], academic_year: int) -> Optional[tuple[str, str, str, str]]:
    """
    Given pipe-separated cells from any table (pdfplumber, spatial PDF, DOCX, XLSX),
    skip header rows and return (section_name, date_part, act_title, extra_desc) or None.
    """
    from app.services.calendar_date_parser import interpret_date_text

    cleaned = [p.strip() for p in parts if p is not None and p.strip()]
    if len(cleaned) < 2:
        return None

    # Skip pure table header rows (e.g. "S.N. | Scheduled Date(s) | Activity")
    joined_low = " ".join(cleaned).lower()
    if any(hdr in joined_low for hdr in ("scheduled date", "sr. no.", "s. n.", "s.no")) and any(
        col in joined_low for col in ("activity", "particular", "event", "teaching", "exam", "description", "course", "project", "remarks")
    ):
        return None

    # Strip leading serial numbers like "1", "2.", "12"
    if re.match(r'^\d{1,3}\.?$', cleaned[0]) and len(cleaned) >= 3:
        cleaned = cleaned[1:]

    # Identify the date cell (prefer a cell that actually parses as a date or ongoing cue)
    date_idx = None
    for idx, cell in enumerate(cleaned):
        info = interpret_date_text(cell, academic_year)
        if info.get("start_date") or info.get("date_type") == "ONGOING":
            date_idx = idx
            break
    if date_idx is None:
        return None

    date_part = cleaned[date_idx]
    other_cells = [c for i, c in enumerate(cleaned) if i != date_idx and not re.match(r'^\d{1,3}\.?$', c)]
    if not other_cells:
        return None

    # If spatial extractor emitted [Section, Date, Activity] (3 cells, date_idx == 1), keep parts[0] as section
    section_name = ""
    if len(cleaned) >= 3 and date_idx == 1 and len(cleaned[0].split()) <= 5 and not re.search(r'\d{4}', cleaned[0]):
        section_name = cleaned[0]
        act_cells = cleaned[2:]
    else:
        act_cells = other_cells

    act_title = act_cells[0] if act_cells else ""
    extra_desc = " | ".join(act_cells[1:]) if len(act_cells) > 1 else ""
    return section_name, date_part, act_title, extra_desc


def _extract_rule_based(text: str) -> List[Dict[str, Any]]:
    """Rule-based pattern extractor for dates and activities in academic calendars."""
    events: List[Dict[str, Any]] = []
    academic_year = _detect_academic_year(text)

    # First handle structured [Table Rows Page N] blocks emitted by document_parser
    table_blocks = list(re.finditer(r'\[Table Rows Page (\d+)\](.*?)\[/Table Rows Page \1\]', text, re.DOTALL))
    event_idx = 1
    seen_exact: set[tuple[str, Optional[str], Optional[str]]] = set()

    if table_blocks:
        for blk in table_blocks:
            page_num = int(blk.group(1))
            for raw_line in blk.group(2).splitlines():
                line = raw_line.strip()
                if not line or "|" not in line:
                    continue
                classified = _classify_pipe_cells(line.split("|"), academic_year)
                if not classified:
                    continue
                section_name, date_part, act_title, extra_desc = classified

                ev = _build_event_record(
                    event_idx=event_idx,
                    activity_title=act_title,
                    raw_date_str=date_part,
                    academic_year=academic_year,
                    section_name=section_name,
                    desc=extra_desc,
                    source_page=page_num,
                    source_line=line,
                    extraction_method="DIGITAL_TABLES",
                )
                if ev:
                    dup_key = (re.sub(r'\s+', ' ', ev["title"].lower()), ev["start_date"], ev["end_date"])
                    if ev["title"] and ev["start_date"] and dup_key in seen_exact:
                        ev["is_duplicate"] = True
                    seen_exact.add(dup_key)
                    events.append(ev)
                    event_idx += 1
        if events:
            return events

    # Fallback line-by-line parser for plain text, DOCX, XLSX, or non-table documents
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    current_page = 1

    date_range_pattern = re.compile(
        r'(?:^|[|\s])(\d{1,2})(?:st|nd|rd|th)?\s*(?:[-–to]+)\s*(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:\s*[,.]?\s*(\d{4}))?',
        re.IGNORECASE,
    )
    single_date_name_pattern = re.compile(
        r'(?:^|[|\s])(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:\s*[,.]?\s*(\d{4}))?',
        re.IGNORECASE,
    )
    iso_or_numeric_pattern = re.compile(
        r'(?:^|[|\s])(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',
        re.IGNORECASE,
    )

    for line in lines:
        page_m = re.match(r'^---\s*Page\s+(\d+)\s*---$', line)
        if page_m:
            current_page = int(page_m.group(1))
            continue
        if len(line) < 5 or line.startswith("---") or line.startswith("==="):
            continue

        section_name = ""
        date_part = ""
        activity_title = ""
        desc = ""

        # Check table pipe separation first (column-order agnostic; handles S.N., DOCX, XLSX, etc.)
        if "|" in line:
            classified = _classify_pipe_cells(line.split("|"), academic_year)
            if classified:
                section_name, date_part, activity_title, desc = classified
            else:
                continue

        # Delimiter split
        if not activity_title:
            for d in (" — ", " – ", " - ", " : ", ": ", "\t"):
                if d in line:
                    left, right = line.split(d, 1)
                    left, right = left.strip(), right.strip()
                    s_dt, _, _ = _parse_date_string(left, academic_year)
                    if s_dt and right:
                        date_part, activity_title = left, right
                        break
                    s_dt2, _, _ = _parse_date_string(right, academic_year)
                    if s_dt2 and left:
                        date_part, activity_title = right, left
                        break

        # Regex start-of-line date match
        if not activity_title:
            m_range = date_range_pattern.search(line)
            if m_range:
                date_part = m_range.group(0).strip(" |")
                activity_title = line[m_range.end():].strip(" -:—–|,.")
            else:
                m_single = single_date_name_pattern.search(line)
                if m_single:
                    date_part = m_single.group(0).strip(" |")
                    activity_title = line[m_single.end():].strip(" -:—–|,.")
                else:
                    m_num = iso_or_numeric_pattern.search(line)
                    if m_num:
                        date_part = m_num.group(1)
                        activity_title = line[m_num.end():].strip(" -:—–|,.")

        if activity_title:
            activity_title = re.sub(
                r'^(date|event|activity|sr\.?\s*no\.?)\s*[:|–-]\s*',
                '',
                activity_title,
                flags=re.IGNORECASE,
            ).strip()

        if date_part and _is_valid_activity_title(activity_title):
            ev = _build_event_record(
                event_idx=event_idx,
                activity_title=activity_title,
                raw_date_str=date_part,
                academic_year=academic_year,
                section_name=section_name,
                desc=desc,
                source_page=current_page,
                source_line=line,
                extraction_method="DIGITAL_TEXT",
            )
            if ev:
                dup_key = (re.sub(r'\s+', ' ', ev["title"].lower()), ev["start_date"], ev["end_date"])
                if ev["start_date"] and dup_key in seen_exact:
                    ev["is_duplicate"] = True
                seen_exact.add(dup_key)
                events.append(ev)
                event_idx += 1

    return events

def _parse_date_string(date_str: str, default_year: int) -> tuple[Optional[str], Optional[str], str]:
    """Helper to parse varied date representations into (start_date, end_date, display_date)."""
    clean = date_str.strip()
    # Check range like "10-14 Oct", "10 to 14 October", or "10 October to 14 October"
    m_range = re.search(r'(\d{1,2})\s*(?:[A-Za-z]+)?\s*(?:[-–to]+)\s*(\d{1,2})\s+([A-Za-z]+)(?:\s+(\d{4}))?', clean, re.IGNORECASE)
    if m_range:
        d1, d2, month_str, yr = m_range.groups()
        m_num = MONTH_MAP.get(month_str.lower()[:3])
        if m_num:
            year = int(yr) if yr else default_year
            s_dt = f"{year:04d}-{m_num:02d}-{int(d1):02d}"
            e_dt = f"{year:04d}-{m_num:02d}-{int(d2):02d}"
            disp = f"{d1}-{d2} {month_str.title()} {year}"
            return s_dt, e_dt, disp
            
    # Single month name date "15 September 2026" or "15th Sept"
    m_single = re.search(r'(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)(?:\s+(\d{4}))?', clean, re.IGNORECASE)
    if m_single:
        d, month_str, yr = m_single.groups()
        m_num = MONTH_MAP.get(month_str.lower()[:3])
        if m_num:
            year = int(yr) if yr else default_year
            s_dt = f"{year:04d}-{m_num:02d}-{int(d):02d}"
            disp = f"{d} {month_str.title()} {year}"
            return s_dt, s_dt, disp

    # Numeric formats
    return _parse_numeric_date(clean, default_year)

def _parse_numeric_date(raw_date: str, default_year: int) -> tuple[Optional[str], Optional[str], str]:
    clean = re.sub(r'[^\d/-]', '', raw_date)
    formats = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"]
    for fmt in formats:
        try:
            dt = datetime.strptime(clean, fmt)
            iso = dt.strftime("%Y-%m-%d")
            disp = dt.strftime("%d %B %Y")
            return iso, iso, disp
        except ValueError:
            pass
            
    # Two-digit year: 15/09/26
    for fmt in ["%d-%m-%y", "%d/%m/%y"]:
        try:
            dt = datetime.strptime(clean, fmt)
            iso = dt.strftime("%Y-%m-%d")
            disp = dt.strftime("%d %B %Y")
            return iso, iso, disp
        except ValueError:
            pass
            
    return None, None, raw_date


# =========================================================================
# AI CALENDAR ASSISTANT (STRICT APPROVED DATABASE RETRIEVAL)
# =========================================================================

def get_approved_institutional_events(db: Client) -> List[Dict[str, Any]]:
    """Retrieves all official approved institutional calendar events from Firestore."""
    try:
        events_ref = db.collection('events')
        docs = list(events_ref.stream())
        approved = []
        for doc in docs:
            data = doc.to_dict()
            # Match institutional events
            if data.get("is_institutional") or data.get("source") == "INSTITUTIONAL_CALENDAR" or data.get("approved_by"):
                approved.append(data)
                
        # If no explicit institutional flag found in DB, include all department events
        if not approved:
            approved = [doc.to_dict() for doc in docs]
            
        approved.sort(key=lambda x: (x.get("start_date") or x.get("date") or "", x.get("start_time") or ""))
        return approved
    except Exception as e:
        logger.error(f"Error retrieving approved institutional events: {e}")
        return []

def query_institutional_calendar(db: Client, current_user: User, question: str) -> Dict[str, Any]:
    """
    Answers user queries grounded strictly in the official approved institutional calendar.
    Never invents events or dates. If not found, explicitly states so.
    """
    approved_events = get_approved_institutional_events(db)
    q = question.strip()
    
    api_key = settings.GEMINI_API_KEY.strip() if settings.GEMINI_API_KEY else ""
    is_placeholder = not api_key or "your_key_here" in api_key.lower() or "your_gemini_api_key" in api_key.lower()
    
    if not is_placeholder and approved_events:
        try:
            gemini_answer = _query_calendar_with_gemini(q, approved_events, current_user, api_key)
            if gemini_answer:
                return {
                    "question": q,
                    "answer": gemini_answer,
                    "sources_count": len(approved_events)
                }
        except Exception as e:
            logger.error(f"Gemini calendar query error: {e}. Executing local context search.")
            
    # Local fallback query processor
    local_answer = _query_calendar_local_engine(q, approved_events)
    return {
        "question": q,
        "answer": local_answer,
        "sources_count": len(approved_events)
    }

def _query_calendar_with_gemini(question: str, events: List[Dict[str, Any]], current_user: User, api_key: str) -> str:
    """Invokes Gemini with strictly grounded prompt to prevent hallucination."""
    events_json = json.dumps([
        {
            "title": e.get("title"),
            "date": e.get("date") or e.get("start_date"),
            "start_date": e.get("start_date"),
            "end_date": e.get("end_date"),
            "category": e.get("category") or e.get("type"),
            "description": e.get("description"),
            "location": e.get("location")
        }
        for e in events
    ], indent=2)
    
    system_prompt = (
        "You are the official HiéraSync Institutional Calendar AI Assistant for SBJIT Nagpur (CSE AIML Dept).\n"
        "You answer user questions strictly based on the approved institutional calendar entries provided below.\n\n"
        "STRICT INSTRUCTIONS:\n"
        "1. Retrieve and report information ONLY from the provided APPROVED INSTITUTIONAL CALENDAR DATA.\n"
        "2. DO NOT invent, hallucinate, assume, or extrapolate any events, activities, dates, or deadlines.\n"
        "3. If the user asks about an event, activity, category, or date that does NOT appear in the approved calendar data, "
        "you MUST state clearly: 'The requested information is not available in the institutional calendar.'\n"
        "4. Format your answer nicely in GitHub-flavored Markdown with clear headings, bullet points, dates, and categories.\n\n"
        f"APPROVED INSTITUTIONAL CALENDAR DATA ({len(events)} events):\n"
        f"{events_json}\n\n"
        f"Today's Reference Date: {datetime.utcnow().strftime('%Y-%m-%d')} ({datetime.utcnow().strftime('%A, %d %B %Y')})\n"
    )
    
    data = {
        "contents": [
            {
                "parts": [
                    {"text": system_prompt},
                    {"text": f"User Query: {question}"}
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.0
        }
    }
    payload_bytes = json.dumps(data).encode('utf-8')
    result = None
    last_err = None
    for model_name in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-3.8-flash", "gemini-2.5-flash"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            req = urllib.request.Request(
                url,
                data=payload_bytes,
                headers={'Content-Type': 'application/json'}
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                result = json.loads(response.read().decode('utf-8'))
            break
        except Exception as e:
            last_err = e
    if result is None:
        raise RuntimeError(f"All Gemini calendar query attempts failed: {last_err}")
    return result['candidates'][0]['content']['parts'][0]['text'].strip()

def _query_calendar_local_engine(question: str, events: List[Dict[str, Any]]) -> str:
    """Accurately processes natural calendar questions against approved data without hallucinating."""
    if not events:
        return "### 📅 Official Institutional Academic Calendar\n\nNo official institutional activities are currently approved or published in the calendar."
        
    q = question.lower()
    now = datetime.utcnow()
    today_str = now.strftime("%Y-%m-%d")
    
    # 1. "tomorrow"
    if "tomorrow" in q:
        tomorrow_str = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        matched = [e for e in events if e.get("start_date") == tomorrow_str or tomorrow_str in (e.get("date") or "")]
        if not matched:
            return f"### 📅 Activities for Tomorrow ({(now + timedelta(days=1)).strftime('%d %B %Y')})\n\nThere are no institutional activities scheduled for tomorrow in the approved calendar."
        return _format_event_list("Activities Scheduled for Tomorrow", matched)
        
    # 2. Specific date check e.g. "15 october", "15th october", "2026-10-15"
    date_match = re.search(r'\b(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\b', q)
    if date_match:
        day_val = int(date_match.group(1))
        month_str = date_match.group(2).lower()
        if month_str in MONTH_MAP:
            month_num = MONTH_MAP[month_str]
            matched = []
            for e in events:
                e_date = e.get("start_date") or e.get("date") or ""
                # Check YYYY-MM-DD
                if f"-{month_num:02d}-{day_val:02d}" in e_date:
                    matched.append(e)
                elif f"{day_val} {month_str}" in e_date.lower():
                    matched.append(e)
            if not matched:
                return f"### 📅 Institutional Calendar: {day_val} {month_str.title()}\n\nNo activities or events are scheduled on **{day_val} {month_str.title()}** in the approved institutional calendar."
            return _format_event_list(f"Activities Scheduled on {day_val} {month_str.title()}", matched)

    # 3. Specific month check e.g. "in september", "in october", "september"
    for m_name, m_num in MONTH_MAP.items():
        if f"in {m_name}" in q or f"{m_name} activities" in q or f"{m_name} events" in q:
            matched = [
                e for e in events 
                if f"-{m_num:02d}-" in (e.get("start_date") or "") or m_name in (e.get("date") or "").lower()
            ]
            # Check if filtered by category also e.g. "teaching and learning activities in september"
            cat_filter = _get_category_filter(q)
            if cat_filter:
                matched = [e for e in matched if (e.get("category") or e.get("type") or "").lower() == cat_filter.lower()]
                if not matched:
                    return f"### 📅 {cat_filter} Activities in {m_name.title()}\n\nNo {cat_filter.lower()} activities are scheduled in **{m_name.title()}** in the approved institutional calendar."
                return _format_event_list(f"{cat_filter} Activities in {m_name.title()}", matched)
                
            if not matched:
                return f"### 📅 Institutional Calendar: {m_name.title()}\n\nNo institutional activities are scheduled in **{m_name.title()}** in the approved calendar."
            return _format_event_list(f"Institutional Activities in {m_name.title()}", matched)

    # 4. "this week"
    if "this week" in q:
        start_of_week = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
        end_of_week = (now + timedelta(days=(6 - now.weekday()))).strftime("%Y-%m-%d")
        matched = [
            e for e in events 
            if (e.get("start_date") or "") >= start_of_week and (e.get("start_date") or "") <= end_of_week
        ]
        if not matched:
            return f"### 📅 Activities Scheduled This Week\n\nNo activities are scheduled for this week in the approved institutional calendar."
        return _format_event_list("Institutional Activities Scheduled This Week", matched)

    # 5. "next week"
    if "next week" in q:
        start_next = (now + timedelta(days=(7 - now.weekday()))).strftime("%Y-%m-%d")
        end_next = (now + timedelta(days=(13 - now.weekday()))).strftime("%Y-%m-%d")
        matched = [
            e for e in events 
            if (e.get("start_date") or "") >= start_next and (e.get("start_date") or "") <= end_next
        ]
        if not matched:
            return f"### 📅 Activities Scheduled Next Week\n\nNo activities are scheduled for next week in the approved institutional calendar."
        return _format_event_list("Institutional Activities Scheduled Next Week", matched)

    # 6. "this month"
    if "this month" in q:
        current_month_prefix = now.strftime("%Y-%m")
        matched = [
            e for e in events 
            if (e.get("start_date") or "").startswith(current_month_prefix)
        ]
        if not matched:
            return f"### 📅 Activities Scheduled This Month ({now.strftime('%B %Y')})\n\nNo activities are scheduled for this month in the approved institutional calendar."
        return _format_event_list(f"Activities Scheduled This Month ({now.strftime('%B %Y')})", matched)

    # 7. Category queries
    cat_filter = _get_category_filter(q)
    if cat_filter:
        matched = [
            e for e in events 
            if (e.get("category") or e.get("type") or "").lower() == cat_filter.lower()
        ]
        if not matched:
            return f"### 📅 Institutional Calendar: {cat_filter}\n\nNo **{cat_filter}** activities are listed in the approved institutional calendar."
        return _format_event_list(f"Approved {cat_filter} Activities", matched)

    # 8. Upcoming institutional activities
    if any(k in q for k in ["upcoming", "next", "schedule", "events", "activities"]):
        future_events = [
            e for e in events 
            if (e.get("start_date") or e.get("date") or "") >= today_str
        ]
        target_list = future_events[:8] if future_events else events[:8]
        if not target_list:
            return "### 📅 Upcoming Institutional Activities\n\nThere are currently no upcoming activities in the approved institutional calendar."
        return _format_event_list("Upcoming Institutional Activities", target_list)

    # General fallback
    return (
        f"### 🏛️ HiéraSync Institutional Academic Calendar\n\n"
        f"The official institutional calendar contains **{len(events)}** approved activities across the semester.\n\n"
        f"You can ask specific questions like:\n"
        f"* *What activities are scheduled this week?*\n"
        f"* *Show all teaching and learning activities in September.*\n"
        f"* *What events are scheduled on 15 October?*\n"
        f"* *When is the next internal assessment?*\n"
        f"* *List all faculty development activities this semester.*\n"
        f"* *Show upcoming academic deadlines.*"
    )

def _get_category_filter(query: str) -> Optional[str]:
    """Extracts official category name from query string."""
    q = query.lower()
    if "internal assessment" in q or "sessional" in q or "cie" in q or "midterm" in q:
        return "Internal Assessment"
    if "teaching" in q and "learning" in q:
        return "Teaching & Learning"
    if "faculty development" in q or "fdp" in q:
        return "Faculty Development"
    if "examination" in q or "exam" in q or "end sem" in q:
        return "Examination"
    if "workshop" in q:
        return "Workshop"
    if "seminar" in q or "webinar" in q or "expert talk" in q:
        return "Seminar"
    if "meeting" in q:
        return "Meeting"
    if "holiday" in q or "vacation" in q:
        return "Holiday"
    if "student activit" in q or "club" in q or "sports" in q or "fest" in q:
        return "Student Activity"
    if "deadline" in q or "due date" in q or "submission" in q:
        return "Academic Deadline"
    return None

def _format_event_list(heading: str, events: List[Dict[str, Any]]) -> str:
    msg = f"### 📅 {heading} ({len(events)})\n\n"
    for e in events:
        title = e.get("title", "Untitled Activity")
        date_display = e.get("date") or e.get("start_date") or "TBA"
        cat = e.get("category") or e.get("type") or "Academic"
        desc = e.get("description", "").strip()
        loc = e.get("location", "").strip()
        
        msg += f"* **{title}**\n"
        msg += f"  * **Date**: `{date_display}` | **Category**: `{cat}`\n"
        if loc:
            msg += f"  * **Location**: {loc}\n"
        if desc:
            msg += f"  * **Details**: {desc}\n"
        msg += "\n"
    return msg
