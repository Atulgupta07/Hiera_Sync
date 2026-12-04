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


def test_ocr_typo_dates_and_null_fallback():
    r1 = interpret_date_text("6th Julv.2026", default_year=2026)
    assert r1["start_date"] == "2026-07-06"
    assert r1["end_date"] == "2026-07-06"

    r2 = interpret_date_text("19th-20tb June,2026", default_year=2026)
    assert r2["start_date"] == "2026-06-19"
    assert r2["end_date"] == "2026-06-20"

    r3 = interpret_date_text("24'n December 2026- Sth Jnnuarv.2027", default_year=2026)
    assert r3["start_date"] == "2026-12-24"
    assert r3["end_date"] == "2027-01-05"

    r_bad = interpret_date_text("Unparseable Token", default_year=2026)
    assert r_bad["start_date"] is None
    assert r_bad["end_date"] is None
    assert r_bad["needs_review"] is True

    r_ongoing = interpret_date_text("During regular session", default_year=2026)
    assert r_ongoing["start_date"] is None
    assert r_ongoing["end_date"] is None
    assert r_ongoing["needs_review"] is True


def test_no_date_fragment_titles_and_duplicate_requires_same_date():
    raw_lines = """
    15th June,2026
    6th Julv.2026
    15th June,2026 | Commencement of Classes
    """
    events = extract_calendar_from_text(raw_lines, "cal.pdf")
    for ev in events:
        assert ev["title"] not in (",2026", ".2026", "2026")
    assert any(ev["title"] == "Commencement of Classes" and ev["start_date"] == "2026-06-15" for ev in events)

    existing = [{"id": "e1", "title": ",2026", "start_date": "2026-12-19", "category": "Teaching & Learning"}]
    assert check_duplicate_event({"title": ",2026", "start_date": "2026-06-15", "category": "Teaching & Learning"}, existing)["is_duplicate"] is False

    existing2 = [{"id": "e2", "title": "CAE-I Examination", "start_date": "2026-08-10", "end_date": "2026-08-20", "category": "Examination"}]
    assert check_duplicate_event({"title": "CAE-I Examination", "start_date": "2026-11-10", "category": "Examination"}, existing2)["is_duplicate"] is False


def test_generalizes_across_other_calendar_documents(tmp_path):
    # 1. Digital PDF with drawn grid table (pdfplumber path) & different college/year (2025-2026)
    grid_pdf = tmp_path / "other_college_grid.pdf"
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    rows = [
        ("S. N.", "Date", "Activity", "Venue"),
        ("1", "10/07/2025", "Orientation Programme", "Main Hall"),
        ("2", "August 14 - 20, 2025", "Mid-Term Assessment", "Exam Block"),
        ("3", "December 24, 2025 - January 5, 2026", "Winter Break", "Campus"),
    ]
    y0 = 60
    xs = [40, 90, 260, 440, 550]
    row_h = 30
    for r_i, row in enumerate(rows):
        top = y0 + r_i * row_h
        bot = top + row_h
        for c_i, val in enumerate(row):
            page.draw_rect(fitz.Rect(xs[c_i], top, xs[c_i + 1], bot))
            page.insert_text((xs[c_i] + 5, top + 20), val, fontsize=9)
    doc.save(str(grid_pdf))
    doc.close()

    parsed_grid = parse_document(str(grid_pdf), "other_college_grid.pdf")
    evs_grid = extract_calendar_from_text(parsed_grid["text"], "other_college_grid.pdf")
    titles_grid = {e["title"]: e for e in evs_grid}
    assert "Orientation Programme" in titles_grid
    assert titles_grid["Orientation Programme"]["start_date"] == "2025-07-10"
    assert "Mid-Term Assessment" in titles_grid
    assert titles_grid["Mid-Term Assessment"]["start_date"] == "2025-08-14"
    assert titles_grid["Mid-Term Assessment"]["end_date"] == "2025-08-20"
    assert "Winter Break" in titles_grid
    assert titles_grid["Winter Break"]["start_date"] == "2025-12-24"
    assert titles_grid["Winter Break"]["end_date"] == "2026-01-05"

    # 2. Borderless 2-column spatial PDF (no S.N. column, Month-First dates)
    borderless_pdf = tmp_path / "borderless_2col.pdf"
    doc2 = fitz.open()
    p2 = doc2.new_page(width=595, height=842)
    p2.insert_text((60, 90), "Scheduled Date")
    p2.insert_text((240, 90), "Event Particulars")
    p2.insert_text((60, 125), "June 15, 2025")
    p2.insert_text((240, 125), "Semester Kickoff")
    p2.insert_text((60, 155), "On or before July 30, 2025")
    p2.insert_text((240, 155), "Project Proposal Deadline")
    doc2.save(str(borderless_pdf))
    doc2.close()

    parsed_2col = parse_document(str(borderless_pdf), "borderless_2col.pdf")
    evs_2col = extract_calendar_from_text(parsed_2col["text"], "borderless_2col.pdf")
    titles_2col = {e["title"]: e for e in evs_2col}
    assert titles_2col["Semester Kickoff"]["start_date"] == "2025-06-15"
    assert titles_2col["Project Proposal Deadline"]["start_date"] == "2025-07-30"

    # 3. DOCX calendar file
    import docx
    docx_path = tmp_path / "cal.docx"
    d = docx.Document()
    tbl = d.add_table(rows=3, cols=3)
    data = [
        ("Sr. No.", "Date", "Activity"),
        ("1", "15th September, 2027", "Engineers Day Seminar"),
        ("2", "During regular session", "Weekly Coding Club"),
    ]
    for r_idx, row in enumerate(data):
        for c_idx, val in enumerate(row):
            tbl.cell(r_idx, c_idx).text = val
    d.save(str(docx_path))

    parsed_docx = parse_document(str(docx_path), "cal.docx")
    evs_docx = extract_calendar_from_text(parsed_docx["text"], "cal.docx")
    titles_docx = {e["title"]: e for e in evs_docx}
    assert titles_docx["Engineers Day Seminar"]["start_date"] == "2027-09-15"
    assert titles_docx["Weekly Coding Club"]["start_date"] is None
    assert titles_docx["Weekly Coding Club"]["needs_review"] is True

    # 4. XLSX calendar file
    import openpyxl
    xlsx_path = tmp_path / "cal.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Date", "Activity", "Notes"])
    ws.append(["2027-10-02", "Gandhi Jayanti Holiday", "Institute closed"])
    ws.append(["10-12 November 2027", "Annual Tech Fest", "Main Auditorium"])
    wb.save(str(xlsx_path))

    parsed_xlsx = parse_document(str(xlsx_path), "cal.xlsx")
    evs_xlsx = extract_calendar_from_text(parsed_xlsx["text"], "cal.xlsx")
    titles_xlsx = {e["title"]: e for e in evs_xlsx}
    assert titles_xlsx["Gandhi Jayanti Holiday"]["start_date"] == "2027-10-02"
    assert titles_xlsx["Annual Tech Fest"]["start_date"] == "2027-11-10"
    assert titles_xlsx["Annual Tech Fest"]["end_date"] == "2027-11-12"

    # 5. Pure scanned image PDF (no embedded text layer -> Tesseract OCR fallback)
    scanned_pdf = tmp_path / "pure_scan.pdf"
    img = Image.new("RGB", (900, 300), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=24) if hasattr(ImageFont, "load_default") else None
    try:
        draw.text((30, 40), "15 October 2027 - Faculty Development Workshop", fill="black", font=font)
        draw.text((30, 120), "20 November 2027 - End Semester Practical", fill="black", font=font)
    except TypeError:
        draw.text((30, 40), "15 October 2027 - Faculty Development Workshop", fill="black")
        draw.text((30, 120), "20 November 2027 - End Semester Practical", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    doc3 = fitz.open()
    p3 = doc3.new_page(width=900, height=300)
    p3.insert_image(p3.rect, stream=buf.getvalue())
    doc3.save(str(scanned_pdf))
    doc3.close()

    parsed_scan = parse_document(str(scanned_pdf), "pure_scan.pdf")
    assert parsed_scan["pages"][0]["method"] == "OCR"
    evs_scan = extract_calendar_from_text(parsed_scan["text"], "pure_scan.pdf")
    assert len(evs_scan) >= 1
