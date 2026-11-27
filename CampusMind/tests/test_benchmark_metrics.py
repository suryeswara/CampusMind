from langchain_core.documents import Document

from backend import retrieval
from scripts.benchmark_retrieval import (
    chunk_synthetic_documents,
    compute_ranking_metrics,
    is_evidence_hit,
)


def test_compute_ranking_metrics():
    flags = [
        [True, False, False],   # rank 1
        [False, True, False],   # rank 2
        [False, False, False],  # miss
    ]
    m = compute_ranking_metrics(flags, ks=(1, 5))
    assert m["recall@1"] == round(1 / 3, 4)
    assert m["recall@5"] == round(2 / 3, 4)
    assert m["mrr"] == round((1.0 + 0.5) / 3, 4)
    assert 0.0 < m["ndcg@10"] <= 1.0


def test_chunk_preserves_char_offsets_and_evidence_overlap():
    text = "Attendance must be at least 75 percent. " * 30
    doc = {"document_id": "DOC_1", "title": "T", "topic": "attendance", "text": text}
    chunks = chunk_synthetic_documents([doc], chunk_size=200, chunk_overlap=40)
    assert len(chunks) > 1
    for c in chunks:
        s, e = c.metadata["start_char"], c.metadata["end_char"]
        assert text[s:e] == c.page_content

    hit = retrieval.Hit(chunks[0], 1.0)
    item = {"evidence": [{"document_id": "DOC_1", "start_char": 10, "end_char": 30}]}
    assert is_evidence_hit(hit, item) is True


def test_bm25_mode_in_retrieve(monkeypatch):
    docs = [
        Document(page_content="Minimum attendance is 75 percent.", metadata={"source": "d1", "page": 1, "chunk_id": "d1:1:0"}),
        Document(page_content="Library books can be borrowed for 14 days.", metadata={"source": "d2", "page": 1, "chunk_id": "d2:1:0"}),
        Document(page_content="Hostel gates close at 10 PM.", metadata={"source": "d3", "page": 1, "chunk_id": "d3:1:0"}),
    ]
    from rank_bm25 import BM25Okapi

    bm25 = BM25Okapi([retrieval.tokenize(d.page_content) for d in docs])
    monkeypatch.setattr(retrieval, "_index", (bm25, docs))

    hits = retrieval.retrieve("library loan days", mode="bm25", top_k=1)
    assert len(hits) == 1
    assert hits[0].doc.metadata["source"] == "d2"


def test_score_fusion_combines_dense_and_bm25():
    d1 = Document(page_content="a", metadata={"chunk_id": "1"})
    d2 = Document(page_content="b", metadata={"chunk_id": "2"})
    d3 = Document(page_content="c", metadata={"chunk_id": "3"})
    vec = [(d1, 0.1), (d2, 0.4)]
    kw = [(d2, 10.0), (d3, 2.0)]
    fused = retrieval.score_fusion(vec, kw, alpha=0.5)
    assert fused[0][0].metadata["chunk_id"] in {"1", "2"}
    assert len(fused) == 3

