from __future__ import annotations

import csv
import io
import logging
from pathlib import Path
from typing import Callable

from bs4 import BeautifulSoup

from backend.ingestion.models import ExtractedDocument, ExtractedSection

log = logging.getLogger("campusgpt.ingestion")

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".csv", ".xlsx", ".html", ".htm"}

OcrFn = Callable[[bytes], str]


def detect_file_type(path: Path, data: bytes | None = None) -> str:
    """Detect normalized file type ('pdf'|'docx'|'csv'|'xlsx'|'html') from extension and magic bytes."""
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {ext or '(none)'}")

    if data is None and path.is_file():
        data = path.read_bytes()[:4096]

    if ext == ".pdf":
        if data is not None and not data.startswith(b"%PDF"):
            raise ValueError("File does not have a valid %PDF header.")
        return "pdf"

    if ext in {".docx", ".xlsx"}:
        if data is not None and not data.startswith(b"PK\x03\x04"):
            raise ValueError(f"File does not look like a valid {ext} archive.")
        return ext.lstrip(".")

    if ext in {".html", ".htm"}:
        return "html"

    return "csv"


def _rows_to_markdown(rows: list[list[str]]) -> str:
    """Format a 2D list of cells as a Markdown table."""
    cleaned = [[str(c or "").replace("\n", " ").strip() for c in r] for r in rows]
    cleaned = [r for r in cleaned if any(r)]
    if not cleaned:
        return ""
    width = max(len(r) for r in cleaned)
    norm = [r + [""] * (width - len(r)) for r in cleaned]
    header = "| " + " | ".join(norm[0]) + " |"
    sep = "| " + " | ".join(["---"] * width) + " |"
    body = ["| " + " | ".join(r) + " |" for r in norm[1:]]
    return "\n".join([header, sep, *body])


def _default_ocr_image(png_bytes: bytes) -> str:
    """Run pytesseract if installed and tesseract binary is available; otherwise return empty."""
    try:
        import pytesseract
        from PIL import Image

        img = Image.open(io.BytesIO(png_bytes))
        return pytesseract.image_to_string(img).strip()
    except Exception:
        return ""


def extract_pdf(path: Path, ocr_fn: OcrFn | None = None) -> ExtractedDocument:
    """Extract text, tables, headings, and OCR fallback per page from a PDF using PyMuPDF."""
    import fitz

    ocr = ocr_fn or _default_ocr_image
    sections: list[ExtractedSection] = []
    current_heading = ""
    ocr_pages = 0

    with fitz.open(path) as doc:
        title = (doc.metadata or {}).get("title") or path.stem
        page_count = len(doc)
        for idx, page in enumerate(doc, start=1):
            # Extract tables first if supported by PyMuPDF version
            table_texts: list[str] = []
            try:
                tables = page.find_tables()
                for tbl in tables:
                    md = _rows_to_markdown(tbl.extract())
                    if md:
                        table_texts.append(md)
            except Exception:
                pass

            text = page.get_text("text").strip()
            if text:
                # Detect a leading short heading line when present
                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                if lines and len(lines[0]) <= 80 and not lines[0].endswith("."):
                    current_heading = lines[0]
                sections.append(
                    ExtractedSection(
                        text=text,
                        page=idx,
                        section_title=current_heading,
                        block_type="text",
                    )
                )
            else:
                # OCR fallback for scanned pages
                pix = page.get_pixmap(dpi=200)
                ocr_text = ocr(pix.tobytes("png")).strip()
                if ocr_text:
                    ocr_pages += 1
                    sections.append(
                        ExtractedSection(
                            text=ocr_text,
                            page=idx,
                            section_title=current_heading,
                            block_type="ocr",
                        )
                    )

            for md in table_texts:
                sections.append(
                    ExtractedSection(
                        text=md,
                        page=idx,
                        section_title=current_heading,
                        block_type="table",
                    )
                )

    if not sections:
        raise ValueError("No extractable text found (scanned PDF without OCR?).")

    return ExtractedDocument(
        document_id=path.name,
        source=path.name,
        file_type="pdf",
        title=title,
        sections=sections,
        metadata={"page_count": page_count, "ocr_pages": ocr_pages},
    )


def extract_docx(path: Path) -> ExtractedDocument:
    """Extract headings, paragraphs, and tables in document order from a DOCX file."""
    from docx import Document as DocxDocument
    from docx.oxml.table import CT_Tbl
    from docx.oxml.text.paragraph import CT_P
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = DocxDocument(str(path))
    sections: list[ExtractedSection] = []
    current_heading = ""
    para_buf: list[str] = []

    def flush_buf():
        if para_buf:
            sections.append(
                ExtractedSection(
                    text="\n".join(para_buf),
                    page=1,
                    section_title=current_heading,
                    block_type="text",
                )
            )
            para_buf.clear()

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            p = Paragraph(child, doc)
            txt = p.text.strip()
            if not txt:
                continue
            style = (p.style.name if p.style else "") or ""
            if style.lower().startswith("heading"):
                flush_buf()
                current_heading = txt
                para_buf.append(txt)
            else:
                para_buf.append(txt)
        elif isinstance(child, CT_Tbl):
            flush_buf()
            tbl = Table(child, doc)
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            md = _rows_to_markdown(rows)
            if md:
                sections.append(
                    ExtractedSection(
                        text=md,
                        page=1,
                        section_title=current_heading,
                        block_type="table",
                    )
                )

    flush_buf()
    if not sections:
        raise ValueError("No extractable text found in DOCX.")

    return ExtractedDocument(
        document_id=path.name,
        source=path.name,
        file_type="docx",
        title=path.stem,
        sections=sections,
    )


def extract_csv(path: Path) -> ExtractedDocument:
    """Extract CSV rows as a Markdown table."""
    raw = path.read_bytes()
    text = None
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Unable to decode CSV file.")

    rows = list(csv.reader(io.StringIO(text)))
    md = _rows_to_markdown(rows)
    if not md:
        raise ValueError("CSV file is empty.")

    return ExtractedDocument(
        document_id=path.name,
        source=path.name,
        file_type="csv",
        title=path.stem,
        sections=[ExtractedSection(text=md, page=1, section_title=path.stem, block_type="table")],
        metadata={"rows": len(rows)},
    )


def extract_xlsx(path: Path) -> ExtractedDocument:
    """Extract each worksheet of an XLSX workbook as a table section (sheet index = page)."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sections: list[ExtractedSection] = []
    try:
        for idx, sheet_name in enumerate(wb.sheetnames, start=1):
            ws = wb[sheet_name]
            rows = [[str(c) if c is not None else "" for c in row] for row in ws.iter_rows(values_only=True)]
            md = _rows_to_markdown(rows)
            if md:
                sections.append(
                    ExtractedSection(
                        text=md,
                        page=idx,
                        section_title=sheet_name,
                        block_type="table",
                    )
                )
    finally:
        wb.close()

    if not sections:
        raise ValueError("No extractable data found in XLSX.")

    return ExtractedDocument(
        document_id=path.name,
        source=path.name,
        file_type="xlsx",
        title=path.stem,
        sections=sections,
        metadata={"sheets": len(sections)},
    )


def extract_html(path: Path) -> ExtractedDocument:
    """Extract headings, prose, and tables from an HTML document."""
    html = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()

    title = soup.title.get_text(strip=True) if soup.title else path.stem
    sections: list[ExtractedSection] = []
    current_heading = title
    buf: list[str] = []

    def flush():
        if buf:
            sections.append(
                ExtractedSection(
                    text="\n".join(buf),
                    page=1,
                    section_title=current_heading,
                    block_type="text",
                )
            )
            buf.clear()

    root = soup.body or soup
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "table"], recursive=True):
        if el.name in {"h1", "h2", "h3", "h4"}:
            flush()
            current_heading = el.get_text(" ", strip=True)
            if current_heading:
                buf.append(current_heading)
        elif el.name == "table":
            flush()
            rows = [
                [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                for tr in el.find_all("tr")
            ]
            md = _rows_to_markdown(rows)
            if md:
                sections.append(
                    ExtractedSection(
                        text=md,
                        page=1,
                        section_title=current_heading,
                        block_type="table",
                    )
                )
        elif el.find_parent("table") is None:
            txt = el.get_text(" ", strip=True)
            if txt:
                buf.append(txt)

    flush()
    if not sections:
        plain = root.get_text("\n", strip=True)
        if plain:
            sections.append(ExtractedSection(text=plain, page=1, section_title=title, block_type="text"))

    if not sections:
        raise ValueError("No extractable text found in HTML.")

    return ExtractedDocument(
        document_id=path.name,
        source=path.name,
        file_type="html",
        title=title,
        sections=sections,
    )


def extract_document(path: Path, ocr_fn: OcrFn | None = None) -> ExtractedDocument:
    """Detect file type and dispatch to the appropriate extractor."""
    ftype = detect_file_type(path)
    if ftype == "pdf":
        return extract_pdf(path, ocr_fn=ocr_fn)
    if ftype == "docx":
        return extract_docx(path)
    if ftype == "csv":
        return extract_csv(path)
    if ftype == "xlsx":
        return extract_xlsx(path)
    if ftype == "html":
        return extract_html(path)
    raise ValueError(f"Unsupported file type: {ftype}")
