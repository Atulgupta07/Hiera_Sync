import re
import unicodedata
from typing import Dict, Any, List, Optional
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from app.utils.logging import logger

def normalize_text(text: str) -> str:
    """Normalizes string for robust title comparison."""
    if not text:
        return ""
    # NFKD decompose
    norm = unicodedata.normalize('NFKD', text).lower()
    # Replace non-alphanumeric with space
    norm = re.sub(r'[^a-z0-9]', ' ', norm)
    # Collapse whitespace
    return re.sub(r'\s+', ' ', norm).strip()

def check_duplicate_event(
    event_candidate: Dict[str, Any],
    existing_events: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Compares candidate event with existing Firestore events using multi-signal matching:
    1. Exact or near-identical normalized title
    2. Overlapping or identical start_date / end_date
    3. Category match
    Returns dict with is_duplicate, duplicate_of_id, and duplicate_reason.
    """
    cand_title = normalize_text(event_candidate.get("title", ""))
    cand_start = event_candidate.get("start_date", "")
    cand_end = event_candidate.get("end_date", "") or cand_start
    cand_cat = normalize_text(event_candidate.get("category", ""))

    if not cand_title or not cand_start:
        return {"is_duplicate": False, "duplicate_of_id": None, "duplicate_reason": None}

    for ex in existing_events:
        ex_id = ex.get("id")
        ex_title = normalize_text(ex.get("title", ""))
        ex_start = ex.get("start_date") or ex.get("date", "")
        ex_end = ex.get("end_date") or ex_start
        ex_cat = normalize_text(ex.get("category", "") or ex.get("type", ""))

        # Signal 1: Title match (exact or sub-phrase)
        title_match = (cand_title == ex_title) or (len(cand_title) > 6 and cand_title in ex_title) or (len(ex_title) > 6 and ex_title in cand_title)

        # Signal 2: Date overlap or equality
        date_match = (cand_start == ex_start) or (cand_start == ex_end) or (cand_end == ex_start)

        # Signal 3: Category similarity
        cat_match = (cand_cat == ex_cat) or ("exam" in cand_cat and "exam" in ex_cat)

        if title_match and date_match:
            reason = f"Matches existing calendar event '{ex.get('title')}' on {ex_start}"
            return {
                "is_duplicate": True,
                "duplicate_of_id": ex_id,
                "duplicate_reason": reason
            }
        elif title_match and cat_match and not date_match:
            # Revised date candidate
            reason = f"Potential date change for '{ex.get('title')}' (was: {ex_start}, now: {cand_start})"
            return {
                "is_duplicate": True,
                "duplicate_of_id": ex_id,
                "duplicate_reason": reason
            }

    return {"is_duplicate": False, "duplicate_of_id": None, "duplicate_reason": None}

def fetch_existing_events(db: Client) -> List[Dict[str, Any]]:
    """Retrieves all official events from Firestore for duplicate analysis."""
    try:
        events_ref = db.collection('events')
        docs = list(events_ref.stream())
        return [d.to_dict() for d in docs]
    except Exception as e:
        logger.error(f"Failed to fetch existing events for duplicate detection: {e}")
        return []
