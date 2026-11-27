import fitz
import openpyxl
import pytest
from docx import Document as DocxDocument

from backend.ingestion import (
    chunk_extracted_document,
    detect_file_type,
    extract_document,
)
from backend.ingestion.extractors import extract_pdf


def test_detect_file_type_valid_and_invalid(tmp_path):
    bad_pdf = tmp_path / "fake.pdf"
    bad_pdf.write_bytes(b"NOT_A_PDF")
    with pytest.raises(ValueError, match="%PDF"):
        detect_file_type(bad_pdf)

    bad_ext = tmp_path / "notes.exe"
    bad_ext.write_bytes(b"MZ")
    with pytest.raises(ValueError, match="Unsupported"):
        detect_file_type(bad_ext)


def test_pdf_text_page_and_ocr_fallback(tmp_path):
    # 1. Text PDF with 2 pages
    pdf_path = tmp_path / "policy.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Attendance Policy\nStudents must maintain 75 percent attendance.")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Exam Rules\nForms are due 10 days before exams.")
    doc.save(pdf_path)
    doc.close()

    extracted = extract_document(pdf_path)
    assert extracted.file_type == "pdf"
    assert len(extracted.sections) >= 2
    assert extracted.sections[0].page == 1
    assert extracted.sections[1].page == 2

    chunks = chunk_extracted_document(extracted, chunk_size=400, chunk_overlap=50)
    assert all(c.metadata["source"] == "policy.pdf" for c in chunks)
    assert chunks[0].metadata["chunk_id"].startswith("policy.pdf:1:")

    # 2. Scanned PDF (blank text layer) triggers OCR fallback
    scanned_path = tmp_path / "scanned.pdf"
    sdoc = fitz.open()
    sdoc.new_page()
    sdoc.save(scanned_path)
    sdoc.close()

    ocr_doc = extract_pdf(scanned_path, ocr_fn=lambda _: "Scanned hostel gate closes at 10 PM.")
    assert ocr_doc.sections[0].block_type == "ocr"
    assert "10 PM" in ocr_doc.sections[0].text
    assert ocr_doc.metadata["ocr_pages"] == 1

    with pytest.raises(ValueError, match="No extractable text"):
        extract_pdf(scanned_path, ocr_fn=lambda _: "")


def test_docx_headings_and_tables(tmp_path):
    path = tmp_path / "handbook.docx"
    d = DocxDocument()
    d.add_heading("Fee Refund", level=1)
    d.add_paragraph("Refunds are processed within 14 days.")
    tbl = d.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Period"
    tbl.cell(0, 1).text = "Refund"
    tbl.cell(1, 0).text = "Week 1"
    tbl.cell(1, 1).text = "100%"
    d.save(path)

    extracted = extract_document(path)
    assert extracted.file_type == "docx"
    assert any(s.section_title == "Fee Refund" and s.block_type == "text" for s in extracted.sections)
    assert any(s.block_type == "table" and "| Period | Refund |" in s.text for s in extracted.sections)


def test_csv_and_xlsx_extraction_and_table_splitting(tmp_path):
    csv_path = tmp_path / "fees.csv"
    rows = ["Item,Amount"] + [f"Fee_{i},{100 + i}" for i in range(30)]
    csv_path.write_text("\n".join(rows), encoding="utf-8")

    csv_doc = extract_document(csv_path)
    assert csv_doc.file_type == "csv"
    assert csv_doc.sections[0].block_type == "table"
    chunks = chunk_extracted_document(csv_doc, chunk_size=150, chunk_overlap=20)
    assert len(chunks) > 1
    assert all(c.page_content.startswith("| Item | Amount |") for c in chunks)

    xlsx_path = tmp_path / "calendar.xlsx"
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Fall"
    ws1.append(["Event", "Date"])
    ws1.append(["Orientation", "Aug 15"])
    ws2 = wb.create_sheet("Spring")
    ws2.append(["Event", "Date"])
    ws2.append(["Finals", "May 10"])
    wb.save(xlsx_path)

    xlsx_doc = extract_document(xlsx_path)
    assert xlsx_doc.file_type == "xlsx"
    assert [(s.page, s.section_title) for s in xlsx_doc.sections] == [(1, "Fall"), (2, "Spring")]


def test_html_extraction_strips_scripts_and_keeps_tables(tmp_path):
    html_path = tmp_path / "rules.html"
    html_path.write_text(
        "<html><head><title>Campus Rules</title><script>alert(1)</script></head>"
        "<body><h1>Library</h1><p>Open until 11 PM.</p>"
        "<table><tr><th>Item</th><th>Days</th></tr><tr><td>Book</td><td>14</td></tr></table>"
        "</body></html>",
        encoding="utf-8",
    )

    doc = extract_document(html_path)
    assert doc.file_type == "html"
    assert doc.title == "Campus Rules"
    joined = "\n".join(s.text for s in doc.sections)
    assert "alert(1)" not in joined
    assert "Open until 11 PM." in joined
    assert "| Item | Days |" in joined
