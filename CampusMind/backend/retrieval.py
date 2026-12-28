"""Multi-strategy retrieval engine: BM25, dense vector, score fusion, RRF, and CrossEncoder."""

import re
from dataclasses import dataclass
from functools import lru_cache

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from backend import config
from backend.vectorstore import get_vectorstore


@dataclass
class Hit:
    """Scored retrieval result pairing a LangChain Document with its relevance score."""

    doc: Document
    score: float


# ---------- BM25 (keyword) index ----------

def tokenize(text: str) -> list[str]:
    """Lowercase and extract alphanumeric word tokens for BM25 indexing and querying."""
    return re.findall(r"\w+", text.lower())


# (index, docs) is replaced as ONE object, so a request never sees a new
# document list paired with an old index.
_index: tuple = (None, [])


def rebuild_bm25() -> None:
    """Rebuild the keyword index from everything stored in Chroma."""
    global _index
    data = get_vectorstore().get(include=["documents", "metadatas"])
    docs = [
        Document(page_content=t, metadata=m)
        for t, m in zip(data.get("documents") or [], data.get("metadatas") or [])
    ]
    _index = (BM25Okapi([tokenize(d.page_content) for d in docs]) if docs else None, docs)


# ---------- individual searches ----------

def vector_search(query, sources, k):
    """Returns [(Document, cosine_distance)], best (lowest) first."""
    flt = {"source": {"$in": sources}} if sources else None
    return get_vectorstore().similarity_search_with_score(query, k=k, filter=flt)


def bm25_search(query, sources, k):
    """Returns [(Document, bm25_score)], best (highest) first."""
    bm25, docs = _index
    if bm25 is None:
        return []
    scores = bm25.get_scores(tokenize(query))
    order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    out = []
    for i in order:
        if scores[i] <= 0:
            break
        doc = docs[i]
        if sources and doc.metadata["source"] not in sources:
            continue
        out.append((doc, float(scores[i])))
        if len(out) >= k:
            break
    return out


# ---------- fusion and reranking ----------

def score_fusion(vec_results, kw_results, alpha: float = 0.5):
    """Weighted min-max normalized score fusion of dense (cosine distance) and BM25."""
    vec_sims = {
        d.metadata["chunk_id"]: max(0.0, 1.0 - float(dist)) for d, dist in vec_results
    }
    kw_raw = {d.metadata["chunk_id"]: float(s) for d, s in kw_results}
    docs = {d.metadata["chunk_id"]: d for d, _ in vec_results}
    for d, _ in kw_results:
        docs[d.metadata["chunk_id"]] = d

    def _norm(m: dict[str, float]) -> dict[str, float]:
        if not m:
            return {}
        lo, hi = min(m.values()), max(m.values())
        if hi <= lo:
            return {k: 1.0 if v > 0 else 0.0 for k, v in m.items()}
        return {k: (v - lo) / (hi - lo) for k, v in m.items()}

    v_norm = _norm(vec_sims)
    k_norm = _norm(kw_raw)
    combined = {
        cid: alpha * v_norm.get(cid, 0.0) + (1.0 - alpha) * k_norm.get(cid, 0.0)
        for cid in docs
    }
    ordered = sorted(combined, key=combined.get, reverse=True)
    return [(docs[c], combined[c]) for c in ordered]


def rrf(rank_lists, k: int = config.RRF_K):
    """Reciprocal Rank Fusion: merge ranked lists using ranks only (not raw scores)."""
    scores: dict[str, float] = {}
    docs: dict[str, Document] = {}
    for ranked in rank_lists:
        for rank, (doc, _) in enumerate(ranked, start=1):
            cid = doc.metadata["chunk_id"]
            docs[cid] = doc
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
    ordered = sorted(scores, key=scores.get, reverse=True)
    return [(docs[c], scores[c]) for c in ordered]


@lru_cache(maxsize=1)
def get_reranker():
    """Lazily load and cache the CrossEncoder reranking model (optional on slim deployments)."""
    from sentence_transformers import CrossEncoder
    return CrossEncoder(config.RERANK_MODEL)


def rerank(query, candidates, top_k):
    """Score (query, candidate) pairs with the CrossEncoder and return top_k Hits."""
    if not candidates:
        return []
    pairs = [(query, doc.page_content) for doc, _ in candidates]
    scores = get_reranker().predict(pairs)
    ranked = sorted(
        zip([d for d, _ in candidates], scores), key=lambda x: x[1], reverse=True
    )
    return [Hit(d, float(s)) for d, s in ranked[:top_k]]


# ---------- main entry point ----------

def _row(doc, score):
    m = doc.metadata
    return {"label": f"{m['source']}, p. {m['page']}", "id": m["chunk_id"], "score": round(float(score), 3)}


def expand_with_neighbors(hits: list[Hit], max_chars: int = 1600) -> list[Hit]:
    """Append immediate next chunk from the same source/page when a hit is short or cut mid-section."""
    _, docs = _index
    if not docs or not hits:
        return hits
    by_id = {d.metadata.get("chunk_id"): d for d in docs}
    expanded: list[Hit] = []
    for h in hits:
        cid = h.doc.metadata.get("chunk_id", "")
        parts = cid.rsplit(":", 1)
        merged_text = h.doc.page_content
        if len(parts) == 2 and parts[1].isdigit() and len(merged_text) < max_chars:
            next_cid = f"{parts[0]}:{int(parts[1]) + 1}"
            nxt = by_id.get(next_cid)
            if nxt and len(merged_text) + len(nxt.page_content) <= max_chars:
                merged_text = f"{merged_text}\n{nxt.page_content}"
        if merged_text != h.doc.page_content:
            expanded.append(Hit(Document(page_content=merged_text, metadata=dict(h.doc.metadata)), h.score))
        else:
            expanded.append(h)
    return expanded


def retrieve(query, sources=None, mode="hybrid", top_k=config.FINAL_K, trace=None, expand_neighbors: bool = False):
    """
    mode: "bm25" | "vector" | "hybrid_score" | "hybrid" | "hybrid_rerank".
    Empty list means "nothing relevant".
    If a dict is passed as `trace`, every stage's candidates are recorded in it.
    """
    t = trace if trace is not None else {}
    if mode == "bm25":
        kw = bm25_search(query, sources, max(top_k, config.FETCH_K))
        t["keyword"] = [_row(d, s) for d, s in kw[:6]]
        hits = [Hit(d, s) for d, s in kw[:top_k]]
        t["kept"] = len(hits)
        return hits

    vec = vector_search(query, sources, config.FETCH_K)
    t["vector"] = [_row(d, s) for d, s in vec[:6]]

    # Gate 1: if even the closest chunk is far away, the topic is not in the documents.
    best = vec[0][1] if vec else None
    ok = best is not None and best <= config.MAX_DISTANCE
    t["gate"] = {"best_distance": None if best is None else round(float(best), 3),
                 "limit": config.MAX_DISTANCE, "passed": ok}
    if not ok:
        return []

    if mode == "vector":
        hits = [Hit(d, s) for d, s in vec[:top_k]]
    elif mode == "hybrid_score":
        kw = bm25_search(query, sources, config.FETCH_K)
        fused = score_fusion(vec, kw)[: config.FETCH_K]
        t["keyword"] = [_row(d, s) for d, s in kw[:6]]
        t["fused"] = [_row(d, s) for d, s in fused[:6]]
        hits = [Hit(d, s) for d, s in fused[:top_k]]
    else:
        kw = bm25_search(query, sources, config.FETCH_K)
        fused = rrf([vec, kw])[: config.FETCH_K]
        t["keyword"] = [_row(d, s) for d, s in kw[:6]]
        t["fused"] = [_row(d, s) for d, s in fused[:6]]
        if mode == "hybrid":
            hits = [Hit(d, s) for d, s in fused[:top_k]]
        else:
            ranked = rerank(query, fused, top_k)
            t["reranked"] = [_row(h.doc, h.score) for h in ranked]
            # Gate 2: drop chunks the reranker considers irrelevant.
            hits = [h for h in ranked if h.score >= config.MIN_RERANK_SCORE]
    t["kept"] = len(hits)
    return expand_with_neighbors(hits) if expand_neighbors else hits


def warm_up() -> None:
    """Load embedding model at startup so the first question is not slow."""
    vector_search("warm up", None, 1)
