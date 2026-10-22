import os
import io
import pytest
import fitz
from PIL import Image, ImageDraw, ImageFont

from app.services.calendar_date_parser import interpret_date_text
from app.services.duplicate_detector import check_duplicate_event
from app.services.document_parser import validate_pdf_content, sanitize_ocr_artifacts, parse_document
from app.services.institutional_ai import extract_calendar_from_text


# 1. Exact Single Date Test
def test_exact_single_date():
    res = interpret_date_text("15th June, 2026", default_year=2026)
    assert res["start_date"] == "2026-06-15"
    assert res["end_date"] == "2026-06-15"
    assert res["date_type"] == "SINGLE_DAY"
    assert res["confidence"] >= 0.90
    assert not res["is_tentative"]


# 2. Date Range Within Same Month
def test_date_range_same_month():
    res = interpret_date_text("10th - 20th August, 2026", default_year=2026)
    assert res["start_date"] == "2026-08-10"
    assert res["end_date"] == "2026-08-20"
    assert res["date_type"] == "DATE_RANGE"
    assert res["date_precision"] == "RANGE"


# 3. Date Range Crossing Months
def test_date_range_crossing_months():
    res = interpret_date_text("25th October - 5th November, 2026", default_year=2026)
    assert res["start_date"] == "2026-10-25"
    assert res["end_date"] == "2026-11-05"
    assert res["date_type"] == "DATE_RANGE"


# 4. Date Range Crossing Years
def test_date_range_crossing_years():
    res = interpret_date_text("28th December, 2026 - 5th January, 2027", default_year=2026)
    assert res["start_date"] == "2026-12-28"
    assert res["end_date"] == "2027-01-05"
    assert res["date_type"] == "DATE_RANGE"


# 5. "On or before" Deadline Handling
def test_on_or_before_deadline():
    res = interpret_date_text("On or before 6th November, 2026", default_year=2026)
    assert res["start_date"] == "2026-11-06"
    assert res["date_type"] == "DEADLINE"
    assert res["date_precision"] == "DEADLINE"
    assert "On or before" in res["original_date_text"]


# 6. Tentative Examination Date Flagging
def test_tentative_date_handling():
    res = interpret_date_text("Probable dates: 15-20 December 2026", default_year=2026)
    assert res["is_tentative"] is True
    assert res["start_date"] == "2026-12-15"
    assert res["end_date"] == "2026-12-20"
    assert res["uncertainty_reason"] is not None


# 7. Missing Year Inferred from Academic Context
def test_missing_year_inference():
    res = interpret_date_text("15th September", default_year=2026)
    assert res["start_date"] == "2026-09-15"
    assert res["uncertainty_reason"] == "Year inferred from academic session"


# 8. Ongoing/Continuous Activity
def test_recurring_session():
    res = interpret_date_text("During regular session", default_year=2026)
    assert res["date_precision"] == "RECURRING"
    assert res["confidence"] >= 0.80


# 9. OCR Artifact Sanitization
def test_ocr_artifact_sanitization():
    raw_ocr = "10\nth August, 2026,\n\n\n\nCommencement of CAE-I"
    sanitized = sanitize_ocr_artifacts(raw_ocr)
    assert "10th" in sanitized
    assert "\n\n\n" not in sanitized


# 10. Digital PDF Text Extraction
def test_digital_pdf_extraction(tmp_path):
    pdf_path = tmp_path / "digital_cal.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 50), "15/09/2026 | Faculty Development Programme | AI & ML Workshop")
    doc.save(str(pdf_path))
    doc.close()

    res = parse_document(str(pdf_path), "digital_cal.pdf")
    assert "Faculty Development Programme" in res["text"]
    assert res["page_count"] == 1


# 11. Multi-Page Digital PDF
def test_multi_page_pdf(tmp_path):
    pdf_path = tmp_path / "multipage_cal.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((50, 50), "--- Page 1: Odd Semester Commencement ---")
    p2 = doc.new_page()
    p2.insert_text((50, 50), "--- Page 2: End Semester Examination ---")
    doc.save(str(pdf_path))
    doc.close()

    res = parse_document(str(pdf_path), "multipage_cal.pdf")
    assert res["page_count"] == 2
    assert "Page 1" in res["text"]
    assert "Page 2" in res["text"]


# 12. Scanned PDF Triggering Fallback
def test_scanned_image_page_pdf(tmp_path):
    pdf_path = tmp_path / "scanned_page.pdf"
    img = Image.new("RGB", (600, 200), color="white")
    d = ImageDraw.Draw(img)
    d.text((20, 50), "15 October 2026 Internal Exam", fill="black")

    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")
    img_bytes.seek(0)

    doc = fitz.open()
    page = doc.new_page(width=600, height=200)
    page.insert_image(page.rect, stream=img_bytes.read())
    doc.save(str(pdf_path))
    doc.close()

    res = parse_document(str(pdf_path), "scanned_page.pdf")
    assert res["page_count"] == 1
    # Check that OCR or character inspection handled the page cleanly
    assert len(res["pages"]) == 1


# 13. PDF Signature and Password Validation
def test_pdf_validation_invalid_file(tmp_path):
    fake_pdf = tmp_path / "fake.pdf"
    fake_pdf.write_bytes(b"NOT A REAL PDF FILE")
    with pytest.raises(ValueError, match="Invalid PDF format"):
        validate_pdf_content(str(fake_pdf))


# 14. Duplicate Detection (Existing Event in Firestore)
def test_duplicate_detection():
    existing = [{
        "id": "evt_101",
        "title": "CAE-I Examination",
        "start_date": "2026-08-14",
        "end_date": "2026-08-20",
        "category": "Examination"
    }]
    candidate = {
        "title": "CAE-I Examination",
        "start_date": "2026-08-14",
        "end_date": "2026-08-20",
        "category": "Examination"
    }
    dup_res = check_duplicate_event(candidate, existing)
    assert dup_res["is_duplicate"] is True
    assert dup_res["duplicate_of_id"] == "evt_101"


# 15. Non-Duplicate Event
def test_non_duplicate_event():
    existing = [{
        "id": "evt_101",
        "title": "CAE-I Examination",
        "start_date": "2026-08-14",
        "end_date": "2026-08-20",
        "category": "Examination"
    }]
    candidate = {
        "title": "Annual Sports Day",
        "start_date": "2026-11-20",
        "end_date": "2026-11-21",
        "category": "Student Activity"
    }
    dup_res = check_duplicate_event(candidate, existing)
    assert dup_res["is_duplicate"] is False


# 16. End-to-End Extraction from Table Text
def test_e2e_table_event_extraction():
    table_sample = """
    14th August - 20th August, 2026 | CAE-I Examination | Continuous assessment
    On or before 6th November, 2026 | Project Synopsis Submission | Submit to guide
    """
    events = extract_calendar_from_text(table_sample, "sample_calendar.pdf")
    assert len(events) >= 2
    titles = [e["title"] for e in events]
    assert "CAE-I Examination" in titles
    assert "Project Synopsis Submission" in titles
    # Check that events preserve confidence and original text
    for e in events:
        assert e["confidence"] >= 0.85
        assert e["original_date_text"] != ""
