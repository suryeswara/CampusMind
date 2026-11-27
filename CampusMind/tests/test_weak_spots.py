from fastapi.testclient import TestClient
from langchain_core.documents import Document

from backend import config, ingest, main, retrieval, store

client = TestClient(main.app)


def test_persistent_sqlite_rate_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SQLITE_PATH", str(tmp_path / "rl.db"))
    store.init()
    assert store.check_rate_limit("10.0.0.1", limit=2, window_sec=60) is True
    assert store.check_rate_limit("10.0.0.1", limit=2, window_sec=60) is True
    assert store.check_rate_limit("10.0.0.1", limit=2, window_sec=60) is False
    assert store.check_rate_limit("10.0.0.2", limit=2, window_sec=60) is True


def test_admin_key_protects_upload_and_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PDF_DIR", tmp_path)
    monkeypatch.setattr(config, "UPLOAD_ENABLED", True)
    monkeypatch.setattr(config, "RATE_LIMIT_PER_MIN", 0)
    monkeypatch.setattr(config, "ADMIN_API_KEY", "secret-admin")
    monkeypatch.setattr(ingest, "add_file", lambda p: 1)
    monkeypatch.setattr(ingest, "delete_pdf", lambda n: None)

    r_no = client.post("/api/upload", files={"file": ("a.csv", b"a,b\n1,2\n", "text/csv")})
    assert r_no.status_code == 401

    r_ok = client.post(
        "/api/upload",
        headers={"X-Admin-Key": "secret-admin"},
        files={"file": ("a.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert r_ok.status_code == 200

    d_no = client.delete("/api/docs/a.csv")
    assert d_no.status_code == 401
    d_ok = client.delete("/api/docs/a.csv", headers={"X-Admin-Key": "secret-admin"})
    assert d_ok.status_code == 200


def test_security_headers_present():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "SAMEORIGIN"
    assert r.headers["referrer-policy"] == "same-origin"


def test_expand_with_neighbors_merges_adjacent_chunk(monkeypatch):
    d0 = Document(page_content="First part of policy.", metadata={"source": "p.pdf", "page": 1, "chunk_id": "p.pdf:1:0"})
    d1 = Document(page_content="Second part of policy.", metadata={"source": "p.pdf", "page": 1, "chunk_id": "p.pdf:1:1"})
    monkeypatch.setattr(retrieval, "_index", (None, [d0, d1]))

    expanded = retrieval.expand_with_neighbors([retrieval.Hit(d0, 0.9)], max_chars=500)
    assert len(expanded) == 1
    assert "First part of policy." in expanded[0].doc.page_content
    assert "Second part of policy." in expanded[0].doc.page_content
