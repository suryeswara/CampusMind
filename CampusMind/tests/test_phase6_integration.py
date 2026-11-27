from fastapi.testclient import TestClient
from langchain_core.documents import Document

from backend import config, ingest, main, rag, retrieval

client = TestClient(main.app)


def test_upload_csv_and_serve_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PDF_DIR", tmp_path)
    monkeypatch.setattr(config, "UPLOAD_ENABLED", True)
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 0)
    monkeypatch.setattr(ingest, "add_file", lambda p: 2)

    r = client.post(
        "/api/upload",
        files={"file": ("fees.csv", b"Item,Amount\nHostel,5000\n", "text/csv")},
    )
    assert r.status_code == 200
    body = r.json()
    assert body == {"name": "fees.csv", "chunks": 2, "file_type": "csv"}

    f_resp = client.get("/api/files/fees.csv")
    assert f_resp.status_code == 200
    assert "text/csv" in f_resp.headers["content-type"]


def test_upload_rejects_spoofed_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PDF_DIR", tmp_path)
    monkeypatch.setattr(config, "UPLOAD_ENABLED", True)
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 0)

    r = client.post(
        "/api/upload",
        files={"file": ("bad.pdf", b"not a pdf", "application/pdf")},
    )
    assert r.status_code == 400


def test_rag_serialize_and_format_context_include_section_and_block_type():
    doc = Document(
        page_content="| Item | Fee |",
        metadata={
            "source": "fees.csv",
            "page": 1,
            "section_title": "Hostel Fees",
            "block_type": "table",
            "file_type": "csv",
        },
    )
    hit = retrieval.Hit(doc, 0.9123)
    s = rag.serialize(hit)
    assert s["section_title"] == "Hostel Fees"
    assert s["block_type"] == "table"
    assert s["file_type"] == "csv"
    ctx = rag.format_context([hit])
    assert "fees.csv, p. 1 — Hostel Fees" in ctx
