from fastapi.testclient import TestClient

from backend import config, main

client = TestClient(main.app)   # not used as a context manager, so startup (model loading) is skipped


def test_serves_an_indexed_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PDF_DIR", tmp_path)
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4 test")
    r = client.get("/api/files/a.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"


def test_rejects_paths_outside_the_pdf_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PDF_DIR", tmp_path)
    (tmp_path.parent / "secret.pdf").write_bytes(b"%PDF-1.4 secret")
    assert client.get("/api/files/..%2Fsecret.pdf").status_code == 404
    assert client.get("/api/files/missing.pdf").status_code == 404
