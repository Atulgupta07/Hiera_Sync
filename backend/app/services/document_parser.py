import os
import re
import io
import shutil
import logging
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)


def get_tesseract_cmd() -> Optional[str]:
    from app.config.settings import settings
    # 1. Config / env
    if settings.TESSERACT_CMD and os.path.exists(settings.TESSERACT_CMD):
        return settings.TESSERACT_CMD
    # 2. PATH resolution
    found = shutil.which("tesseract")
    if found:
        return found
    # 3. Common Windows locations
    common_win = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expanduser(r"~\AppData\Local\Tesseract-OCR\tesseract.exe")
    ]
    for p in common_win:
        if os.path.exists(p):
            return p
    return None


def validate_pdf_content(file_path: str, max_bytes: int = 15 * 1024 * 1024, max_pages: int = 25) -> Tuple[int, bool]:
    """
    Validates file signature, password encryption, and page bounds.
    Returns (page_count, is_valid). Raises ValueError with details if invalid.
    """
    if not os.path.exists(file_path):
        raise ValueError("File does not exist on disk.")

    file_size = os.path.getsize(file_path)
    if file_size == 0:
        raise ValueError("Uploaded PDF document is empty (0 bytes).")
    if file_size > max_bytes:
        raise ValueError(f"Uploaded file exceeds size limit of {max_bytes // (1024 * 1024)}MB.")

    with open(file_path, "rb") as f:
        header = f.read(5)
        if header != b"%PDF-":
            raise ValueError("Invalid PDF format: file header signature is not a valid PDF.")

    try:
        import fitz  # PyMuPDF (optional)
    except ImportError:
        fitz = None

    if fitz is not None:
        try:
            doc = fitz.open(file_path)
        except Exception as e:
            raise ValueError(f"Corrupted or invalid PDF file: {str(e)}")

        if doc.is_encrypted:
            doc.close()
            raise ValueError("Password-protected or encrypted PDFs are not supported. Please remove the password and retry.")

        page_count = len(doc)
        doc.close()
    else:
        from pypdf import PdfReader
        try:
            reader = PdfReader(file_path)
        except Exception as e:
            raise ValueError(f"Corrupted or invalid PDF file: {str(e)}")

        if reader.is_encrypted:
            raise ValueError("Password-protected or encrypted PDFs are not supported. Please remove the password and retry.")

        try:
            page_count = len(reader.pages)
        except Exception as e:
            raise ValueError(f"Corrupted or invalid PDF file: {str(e)}")

    if page_count == 0:
        raise ValueError("The uploaded PDF document contains no pages.")
    if page_count > max_pages:
        raise ValueError(f"PDF exceeds maximum page limit of {max_pages} pages (has {page_count} pages).")

    return page_count, True


def sanitize_ocr_artifacts(text: str) -> str:
    """
    Cleans OCR and PDF extraction artifacts while preserving legitimate dates and text:
    1. Re-joins superscript ordinals split across lines (e.g., '10\\nth' -> '10th')
    2. Strips stray leading punctuation before numbers/words
    3. Normalizes en-dash, em-dash, and hyphens
    4. Cleans trailing punctuation on year tokens
    5. Normalizes excessive whitespace
    """
    if not text:
        return ""
    # Ordinal re-joining
    text = re.sub(r'(\d+)\s*\n\s*(st|nd|rd|th)\b', r'\1\2', text, flags=re.IGNORECASE)
    # Normalize dash characters
    text = text.replace('\u2013', '-').replace('\u2014', '-').replace('\u2212', '-')
    # Remove isolated leading dots/commas before years
    text = re.sub(r'(?m)^[\.,;]\s*(20\d{2})', r'\1', text)
    # Remove stray trailing commas/dots right after 4-digit years in dates
    text = re.sub(r'\b(20\d{2})[,.]+(\s|$)', r'\1\2', text)
    # Collapse 3+ newlines to 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def sanitize_ocr_activity_text(text: str) -> str:
    """Fix common OCR glyph errors in extracted activity titles without changing legitimate names."""
    if not text:
        return ""
    s = re.sub(r'\s+', ' ', text).strip()
    replacements = [
        (r'\bCommencernent\b', 'Commencement'),
        (r'\bDisolav\b', 'Display'),
        (r'\bWarnins\b', 'Warning'),
        (r'\birresular\b', 'irregular'),
        (r'\bLeuer\b', 'Letter'),
        (r'\brepoft\b', 'report'),
        (r'\bsvllabus\b', 'syllabus'),
        (r'\bcoverase\b', 'coverage'),
        (r'\bsubrnission\b', 'submission'),
        (r'\bSubrnission\b', 'Submission'),
        (r'\bOfficeof\b', 'Office of'),
        (r'\bOffi\s*ceof\b', 'Office of'),
        (r'\bDearr\s*academ\s*ics\b', 'Dean academics'),
        (r'\bacadem\s*ics\b', 'academics'),
        (r'\bAcademrcs\b', 'Academics'),
        (r'\bbv\b', 'by'),
        (r'\blssue\b', 'Issue'),
        (r'\bProiect\b', 'Project'),
        (r'\bFina\s+attendance\b', 'Final attendance'),
        (r'\bceftification,iendorsement\b', 'certification/endorsement'),
        (r'\bfiom\b', 'from'),
        (r'\basainst\b', 'against'),
        (r'\blncentive\b', 'Incentive'),
        (r'\bawar<\b', 'award'),
        (r'\bSur-vey\b', 'Survey'),
        (r'\bCAE-li\b', 'CAE-II'),
        (r'\bCAE-Il\b', 'CAE-II'),
        (r'\bSeminar-Il\b', 'Seminar-II'),
        (r'\bLetter-Il\b', 'Letter-II'),
        (r'\(TAE I-ID\b', '(TAE I-III)'),
        (r'\bsrievance\b', 'grievance'),
        (r'\brernedial\b', 'remedial'),
        (r'\bExaminatron\b', 'Examination'),
        (r'\bW\s+inter\b', 'Winter'),
        (r'\b202\s+6\b', '2026'),
        (r'\b(20\d{2})(?=[A-Za-z])', r'\1 '),
        (r'\bLeaming\b', 'Learning'),
        (r'\bMini-Proj\s*ects\b', 'Mini-Projects'),
        (r'Case StudiesiMini-Projects', 'Case Studies/Mini-Projects'),
        (r'\bTime-\s+table\b', 'Time-table'),
    ]
    for pat, repl in replacements:
        s = re.sub(pat, repl, s)
    # Clean stray trailing periods on non-sentence phrases? Keep as-is, just collapse spaces
    return re.sub(r'\s+', ' ', s).strip()


def _cluster_words_into_lines(words: list, y_tol: float = 6.0) -> List[Dict[str, Any]]:
    """Group PyMuPDF word tuples (x0, y0, x1, y1, word, ...) into reading-order lines."""
    if not words:
        return []
    ws = sorted(words, key=lambda w: ((w[1] + w[3]) / 2.0, w[0]))
    lines: List[Dict[str, Any]] = []
    for w in ws:
        yc = (w[1] + w[3]) / 2.0
        if not lines or abs(yc - lines[-1]["yc"]) > y_tol:
            lines.append({"yc": yc, "y0": w[1], "y1": w[3], "words": [w]})
        else:
            lines[-1]["words"].append(w)
            lines[-1]["y0"] = min(lines[-1]["y0"], w[1])
            lines[-1]["y1"] = max(lines[-1]["y1"], w[3])
            lines[-1]["yc"] = sum((x[1] + x[3]) / 2.0 for x in lines[-1]["words"]) / len(lines[-1]["words"])
    for ln in lines:
        ln["words"].sort(key=lambda w: w[0])
        ln["text"] = " ".join(w[4] for w in ln["words"])
    return lines


def _extract_spatial_table_rows(fitz_page, table_state: Dict[str, Any]) -> List[List[str]]:
    """
    Reconstruct multi-column calendar table rows [section, date_text, activity_text]
    using PyMuPDF word bounding boxes when pdfplumber vector tables are absent.
    """
    from app.services.calendar_date_parser import normalize_ocr_date_text

    words = fitz_page.get_text("words") or []
    if len(words) < 10:
        return []

    page_h = float(fitz_page.rect.height or 842.0)
    all_lines = _cluster_words_into_lines(words, y_tol=6.0)

    # Detect column X-boundaries from any table header on this page
    first_hdr_y = None
    for ln in all_lines:
        low = ln["text"].lower()
        if "scheduled" in low or "date(s)" in low or (re.search(r'\bdate\b', low) and any(k in low for k in ("activity", "particular", "event", "teaching", "exam", "course", "project"))):
            date_words = [w for w in ln["words"] if any(tok in w[4].lower() for tok in ("scheduled", "date"))]
            if date_words:
                dx = date_words[0][0] - 5.0
                # If a serial-number column header ("S. N." / "Sr. No.") precedes Scheduled Date(s),
                # anchor the left edge of the date column right after S.N. so centered headers don't clip data.
                sn_words = [w for w in ln["words"] if w[2] < date_words[0][0] - 2.0]
                if sn_words:
                    dx = min(dx, max(w[2] for w in sn_words) + 4.0)
                if table_state.get("col_date_x") is not None:
                    dx = min(dx, table_state["col_date_x"])
                date_end_x = max(w[2] for w in date_words)
                right_words = [
                    w for w in ln["words"]
                    if w[0] > date_end_x + 25.0
                    and "date" not in w[4].lower()
                    and "scheduled" not in w[4].lower()
                ]
                if right_words:
                    table_state["col_date_x"] = dx
                    hdr_right_x0 = right_words[0][0]
                    # Centered column headers (e.g., "Teaching Learning") may sit well to the right
                    # of the column's left-aligned body text; locate the actual vertical gutter below.
                    below_words = [
                        w for w in words
                        if ln["y1"] + 2.0 <= w[1] <= page_h - 80.0
                        and w[0] >= dx
                    ]
                    act_x = hdr_right_x0 - 5.0
                    if below_words:
                        # Find the widest gap in X-coverage between date column and header center
                        search_lo = int(dx + 80)
                        search_hi = int(hdr_right_x0 + 5)
                        if search_hi > search_lo + 10:
                            occupied = [False] * (search_hi + 2)
                            for bw in below_words:
                                bx0 = max(0, int(bw[0]))
                                bx1 = min(search_hi, int(bw[2]))
                                for px in range(bx0, bx1 + 1):
                                    if px >= search_lo:
                                        occupied[px] = True
                            # Find longest contiguous False run (gutter)
                            best_start, best_len = None, 0
                            cur_start, cur_len = None, 0
                            for px in range(search_lo, search_hi + 1):
                                if not occupied[px]:
                                    if cur_start is None:
                                        cur_start = px
                                    cur_len += 1
                                    if cur_len > best_len:
                                        best_start, best_len = cur_start, cur_len
                                else:
                                    cur_start, cur_len = None, 0
                            if best_start is not None and best_len >= 6:
                                act_x = float(best_start + best_len - 2)
                    table_state["col_act_x"] = act_x
                    if first_hdr_y is None:
                        first_hdr_y = ln["y0"] - 4.0
                    break

    col_date_x = table_state.get("col_date_x")
    col_act_x = table_state.get("col_act_x")
    if col_date_x is None or col_act_x is None:
        return []

    y_min = first_hdr_y if (first_hdr_y is not None and not table_state.get("has_seen_rows")) else 84.0
    y_max = page_h - 30.0
    body_words = [w for w in words if y_min <= w[1] <= y_max]

    c2_lines = _cluster_words_into_lines([w for w in body_words if col_date_x <= w[0] < col_act_x], y_tol=6.0)
    c3_lines = _cluster_words_into_lines([w for w in body_words if w[0] >= col_act_x], y_tol=6.0)

    noise_tokens = (
        "academic calendar", "session 20", "b.tech", "s.b.j.i.t", "s.b.jain", "s. b. jain",
        "institute of technology", "management & research", "autonomous institute",
        "affiliated to", "nagpur", "cademics,", "tsmor", "negpur", "llagpur", "gpur",
        "and activity based", "tae and activity", "based leaming", "skill set training",
        "co-curricular", "extra-curricular", "continuous basis", "dates may change",
        "unforeseen circumstances", "all concerned", "take note", "vision:",
        "emerge as", "competent and creative", "cleveloping competent", "principal,"
    )

    date_blocks: List[Dict[str, Any]] = []
    for ln in c2_lines:
        txt = ln["text"].strip()
        low = txt.lower()
        if any(k in low for k in noise_tokens):
            continue
        if "scheduled" in low or "date(s)" in low:
            date_blocks.append({"y0": ln["y0"], "y1": ln["y1"], "yc": ln["yc"], "text": txt, "is_hdr": True})
            continue
        prev_complete = False
        if date_blocks and not date_blocks[-1]["is_hdr"]:
            pt = normalize_ocr_date_text(date_blocks[-1]["text"])
            if re.search(r'(?:20\d{2}|regular session)\s*$', pt, re.IGNORECASE):
                prev_complete = True
        if date_blocks and not date_blocks[-1]["is_hdr"] and not prev_complete and (ln["y0"] - date_blocks[-1]["y1"] < 14.0):
            date_blocks[-1]["text"] += " " + txt
            date_blocks[-1]["y1"] = ln["y1"]
            date_blocks[-1]["yc"] = (date_blocks[-1]["y0"] + date_blocks[-1]["y1"]) / 2.0
        else:
            date_blocks.append({"y0": ln["y0"], "y1": ln["y1"], "yc": ln["yc"], "text": txt, "is_hdr": False})

    # Clean footer/signature c3 lines
    clean_c3_lines = [
        l for l in c3_lines
        if not any(k in l["text"].lower() for k in noise_tokens)
    ]

    rows: List[List[str]] = []
    for i, db in enumerate(date_blocks):
        if db["is_hdr"]:
            hdr_c3 = [l["text"] for l in clean_c3_lines if abs(l["yc"] - db["yc"]) <= 12.0]
            sec = sanitize_ocr_activity_text(" ".join(hdr_c3))
            if sec:
                table_state["current_section"] = sec
            continue

        prev_mid = (date_blocks[i - 1]["y1"] + db["y0"]) / 2.0 if i > 0 else y_min
        next_mid = (db["y1"] + date_blocks[i + 1]["y0"]) / 2.0 if i + 1 < len(date_blocks) else (db["y1"] + 45.0)
        matched_c3 = [l for l in clean_c3_lines if prev_mid <= l["yc"] <= next_mid and (l["y0"] - db["y1"]) < 45.0]

        # Handle section heading right above the first row when OCR missed "Scheduled Date(s)"
        if i == 0 and len(matched_c3) >= 2 and matched_c3[0]["y1"] < db["y0"] - 2.0:
            candidate_sec = sanitize_ocr_activity_text(matched_c3[0]["text"])
            if 1 <= len(candidate_sec.split()) <= 5:
                table_state["current_section"] = candidate_sec
                matched_c3 = matched_c3[1:]

        date_clean = normalize_ocr_date_text(db["text"])
        act_clean = sanitize_ocr_activity_text(" ".join(l["text"] for l in matched_c3))
        if date_clean and act_clean:
            rows.append([table_state.get("current_section", "General"), date_clean, act_clean])
            table_state["has_seen_rows"] = True

    return rows


def _ocr_page_image(
    tesseract_cmd: Optional[str],
    fitz_page=None,
    file_path: Optional[str] = None,
    page_idx: int = 0
) -> str:
    """Renders a PDF page to an image (via PyMuPDF or pypdfium2) and runs Tesseract OCR."""
    if not tesseract_cmd:
        logger.warning("Tesseract OCR not configured/available. Skipping OCR fallback.")
        return ""
    try:
        import pytesseract
        from PIL import Image
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

        if fitz_page is not None:
            pix = fitz_page.get_pixmap(dpi=150)
            image = Image.open(io.BytesIO(pix.tobytes("png")))
        elif file_path:
            import pypdfium2 as pdfium
            pdf_doc = pdfium.PdfDocument(file_path)
            try:
                page = pdf_doc[page_idx]
                bitmap = page.render(scale=150 / 72)
                image = bitmap.to_pil()
            finally:
                pdf_doc.close()
        else:
            return ""

        ocr_text = pytesseract.image_to_string(image, config="--psm 6")
        return ocr_text or ""
    except Exception as e:
        logger.warning(f"OCR execution failed on page {page_idx + 1}: {e}")
        return ""


def _parse_pdf_smart(file_path: str) -> Dict[str, Any]:
    """
    Multi-stage PDF extraction:
    1. Validate content and page count limits.
    2. Per-page digital text extraction (PyMuPDF if installed, otherwise pypdf/pdfplumber).
    3. Per-page table extraction using pdfplumber.
    4. If digital text on a page is sparse (< 50 chars), applies Tesseract OCR as a fallback.
    5. Preserves page numbers, source methods, and row layouts.
    """
    from app.config.settings import settings
    page_count, _ = validate_pdf_content(
        file_path,
        max_bytes=settings.MAX_CALENDAR_PDF_BYTES,
        max_pages=settings.MAX_CALENDAR_PDF_PAGES
    )

    tess_cmd = get_tesseract_cmd()
    try:
        import fitz  # PyMuPDF (optional)
    except ImportError:
        fitz = None

    fitz_doc = fitz.open(file_path) if fitz is not None else None
    pypdf_reader = None
    if fitz_doc is None:
        from pypdf import PdfReader
        pypdf_reader = PdfReader(file_path)

    pages_result = []
    combined_text_parts = []
    all_tables: List[List[str]] = []

    # Table & text fallback extraction using pdfplumber if available
    pdfplumber_doc = None
    try:
        import pdfplumber
        pdfplumber_doc = pdfplumber.open(file_path)
    except Exception as e:
        logger.debug(f"pdfplumber not available for table extraction: {e}")

    try:
        table_state: Dict[str, Any] = {"col_date_x": None, "col_act_x": None, "current_section": "General", "has_seen_rows": False}
        for page_idx in range(page_count):
            page_num = page_idx + 1
            page_header = f"--- Page {page_num} ---"

            fitz_page = fitz_doc[page_idx] if fitz_doc is not None else None
            if fitz_page is not None:
                digital_text = (fitz_page.get_text("text") or "").strip()
            else:
                digital_text = (pypdf_reader.pages[page_idx].extract_text() or "").strip()

            method_used = "DIGITAL_TEXT"
            page_content = digital_text
            page_tables_rows: List[List[str]] = []

            if pdfplumber_doc and page_idx < len(pdfplumber_doc.pages):
                try:
                    plum_page = pdfplumber_doc.pages[page_idx]
                    if fitz_doc is None:
                        plum_text = (plum_page.extract_text() or "").strip()
                        if len(plum_text) > len(page_content):
                            page_content = plum_text
                            digital_text = plum_text

                    extracted_tables = plum_page.extract_tables() or []
                    for tbl in extracted_tables:
                        for row in (tbl or []):
                            if row is None:
                                continue
                            cleaned = [
                                str(c).strip().replace("\n", " ") if c is not None else ""
                                for c in row
                            ]
                            if any(cleaned):
                                page_tables_rows.append(cleaned)
                                all_tables.append(cleaned)
                except Exception as e:
                    logger.debug(f"pdfplumber error on page {page_num}: {e}")

            # OCR fallback condition: less than 50 non-whitespace characters
            raw_char_count = len(re.sub(r'\s+', '', digital_text))
            is_scanned = raw_char_count < 50

            if is_scanned and tess_cmd:
                ocr_text = _ocr_page_image(
                    tess_cmd,
                    fitz_page=fitz_page,
                    file_path=file_path,
                    page_idx=page_idx
                ).strip()
                if len(ocr_text) > raw_char_count:
                    method_used = "OCR"
                    page_content = ocr_text
            elif not is_scanned and not page_tables_rows and fitz_page is not None:
                spatial_rows = _extract_spatial_table_rows(fitz_page, table_state)
                if spatial_rows:
                    page_tables_rows.extend(spatial_rows)
                    all_tables.extend(spatial_rows)
                    method_used = "DIGITAL_TABLES"
            elif not is_scanned and page_tables_rows:
                method_used = "DIGITAL_TABLES"

            cleaned_page_text = sanitize_ocr_artifacts(page_content)

            page_lines = [page_header]
            if page_tables_rows:
                page_lines.append(f"[Table Rows Page {page_num}]")
                for r in page_tables_rows:
                    page_lines.append(" | ".join(r))
                page_lines.append(f"[/Table Rows Page {page_num}]")
            if cleaned_page_text:
                page_lines.append(cleaned_page_text)

            formatted_page = "\n".join(page_lines)
            combined_text_parts.append(formatted_page)

            pages_result.append({
                "page_number": page_num,
                "char_count": len(cleaned_page_text),
                "method": method_used,
                "text": cleaned_page_text,
                "tables": page_tables_rows
            })
    finally:
        if pdfplumber_doc:
            try:
                pdfplumber_doc.close()
            except Exception:
                pass
        if fitz_doc is not None:
            try:
                fitz_doc.close()
            except Exception:
                pass

    full_text = "\n\n".join(combined_text_parts)
    return {
        "text": full_text,
        "tables": all_tables,
        "page_count": page_count,
        "pages": pages_result
    }


def _parse_docx(file_path: str) -> Tuple[str, List[List[str]]]:
    """Extracts paragraphs and tables from DOCX using python-docx."""
    text_parts: List[str] = []
    tables_data: List[List[str]] = []
    try:
        from docx import Document
        doc = Document(file_path)
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text.strip())

        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                if any(cells):
                    tables_data.append(cells)
                    text_parts.append(" | ".join([c for c in cells if c]))
    except Exception as e:
        logger.warning(f"python-docx error on {file_path}: {e}")
        return _parse_text(file_path), []

    return "\n".join(text_parts), tables_data


def _parse_xlsx(file_path: str) -> Tuple[str, List[List[str]]]:
    """Extracts rows and cells from Excel spreadsheet."""
    text_parts: List[str] = []
    tables_data: List[List[str]] = []
    try:
        import openpyxl
        wb = openpyxl.load_workbook(file_path, data_only=True)
        for sheet_name in wb.sheetnames:
            sheet = wb[sheet_name]
            text_parts.append(f"=== Sheet: {sheet_name} ===")
            for row in sheet.iter_rows(values_only=True):
                row_vals = [str(val).strip().replace(" 00:00:00", "") if val is not None else "" for val in row]
                while row_vals and not row_vals[-1]:
                    row_vals.pop()
                if any(row_vals):
                    tables_data.append(row_vals)
                    text_parts.append(" | ".join(row_vals))
    except Exception as e:
        logger.warning(f"openpyxl error on {file_path}: {e}")
        return _parse_text(file_path), []

    return "\n".join(text_parts), tables_data


def _parse_text(file_path: str) -> str:
    """Fallback plain text or Latin-1 decoder."""
    for enc in ["utf-8", "latin-1", "cp1252"]:
        try:
            with open(file_path, "r", encoding=enc, errors="ignore") as f:
                return f.read()
        except Exception:
            continue
    return ""


def parse_document(file_path: str, filename: str) -> Dict[str, Any]:
    """
    Parses an uploaded academic calendar document (PDF, DOCX, XLSX/XLS, TXT)
    and returns extracted text and structural metadata.
    """
    ext = os.path.splitext(filename)[1].lower()
    text_content = ""
    tables_data: List[List[str]] = []
    page_count = 1
    pages_meta = []

    if ext == ".pdf":
        pdf_res = _parse_pdf_smart(file_path)
        text_content = pdf_res["text"]
        tables_data = pdf_res["tables"]
        page_count = pdf_res["page_count"]
        pages_meta = pdf_res["pages"]
    elif ext in [".docx", ".doc"]:
        text_content, tables_data = _parse_docx(file_path)
    elif ext in [".xlsx", ".xls"]:
        text_content, tables_data = _parse_xlsx(file_path)
    elif ext in [".txt", ".csv"]:
        text_content = _parse_text(file_path)
    else:
        raise ValueError(f"Unsupported file format: {ext}. Please upload a PDF, DOCX, or XLSX/XLS file.")

    if not text_content.strip():
        raise ValueError("The uploaded document appears to be empty or contains no readable text.")

    return {
        "filename": filename,
        "extension": ext,
        "text": text_content.strip(),
        "tables": tables_data,
        "page_count": page_count,
        "pages": pages_meta,
        "size_bytes": os.path.getsize(file_path) if os.path.exists(file_path) else 0,
    }
