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
            elif not is_scanned and page_tables_rows:
                method_used = "DIGITAL_TABLES"

            cleaned_page_text = sanitize_ocr_artifacts(page_content)

            page_lines = [page_header]
            if page_tables_rows:
                page_lines.append(f"[Table Rows Page {page_num}]")
                for r in page_tables_rows:
                    page_lines.append(" | ".join(r))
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
