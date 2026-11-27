"""Milestone 1: Reproducible retrieval benchmark on CampusPolicyQA_1500.

Evaluates CampusGPT's existing retrieval pipeline (bm25, vector, hybrid, hybrid_rerank)
in an isolated temporary ChromaDB collection without touching production data.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from backend import config, retrieval
from backend.vectorstore import get_embeddings, get_vectorstore

MODES = ["bm25", "vector", "hybrid_score", "hybrid", "hybrid_rerank"]


def load_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def chunk_synthetic_documents(
    docs: list[dict], chunk_size: int, chunk_overlap: int
) -> list[Document]:
    """Split synthetic documents into chunks while preserving character offsets."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        add_start_index=True,
    )
    chunks: list[Document] = []
    for d in docs:
        doc_id = d["document_id"]
        base = Document(
            page_content=d["text"],
            metadata={
                "source": doc_id,
                "document_id": doc_id,
                "title": d.get("title", ""),
                "topic": d.get("topic", ""),
                "page": 1,
            },
        )
        split_docs = splitter.split_documents([base])
        for i, c in enumerate(split_docs):
            start = int(c.metadata.get("start_index", 0))
            c.metadata["start_char"] = start
            c.metadata["end_char"] = start + len(c.page_content)
            c.metadata["chunk_id"] = f"{doc_id}:1:{i}"
            chunks.append(c)
    return chunks


def is_doc_hit(hit: retrieval.Hit, item: dict) -> bool:
    gold_docs = {e["document_id"] for e in item.get("evidence", [])}
    return hit.doc.metadata.get("document_id") in gold_docs


def is_evidence_hit(hit: retrieval.Hit, item: dict) -> bool:
    m = hit.doc.metadata
    doc_id = m.get("document_id")
    c_start = m.get("start_char", 0)
    c_end = m.get("end_char", 0)
    for e in item.get("evidence", []):
        if e["document_id"] != doc_id:
            continue
        if max(c_start, e["start_char"]) < min(c_end, e["end_char"]):
            return True
    return False


def compute_ranking_metrics(
    ranked_flags: list[list[bool]], ks: tuple[int, ...] = (5, 10)
) -> dict[str, float]:
    """Compute Recall@K, MRR, and nDCG@10 over binary relevance lists."""
    n = len(ranked_flags)
    if n == 0:
        return {f"recall@{k}": 0.0 for k in ks} | {"mrr": 0.0, "ndcg@10": 0.0}

    metrics: dict[str, float] = {}
    for k in ks:
        hits = sum(1 for flags in ranked_flags if any(flags[:k]))
        metrics[f"recall@{k}"] = round(hits / n, 4)

    rr_sum = 0.0
    ndcg_sum = 0.0
    for flags in ranked_flags:
        for rank, rel in enumerate(flags, start=1):
            if rel:
                rr_sum += 1.0 / rank
                break
        dcg = sum(
            (1.0 / math.log2(rank + 1)) for rank, rel in enumerate(flags[:10], start=1) if rel
        )
        # Ideal DCG with 1+ relevant items in top 10 (binary relevance)
        n_rel = sum(1 for rel in flags[:10] if rel)
        idcg = sum(1.0 / math.log2(r + 1) for r in range(1, n_rel + 1)) if n_rel else 0.0
        ndcg_sum += (dcg / idcg) if idcg > 0 else 0.0

    metrics["mrr"] = round(rr_sum / n, 4)
    metrics["ndcg@10"] = round(ndcg_sum / n, 4)
    return metrics


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(int(round((p / 100.0) * (len(s) - 1))), len(s) - 1)
    return round(s[idx], 2)


def run_benchmark(
    dataset_dir: Path,
    split: str,
    modes: list[str],
    top_k: int,
    limit: int | None,
    output_path: Path | None,
    embed_model: str | None = None,
    rerank_model: str | None = None,
) -> dict:
    t_start = time.perf_counter()
    manifest = json.loads((dataset_dir / "data" / "dataset_manifest.json").read_text(encoding="utf-8"))
    docs = load_jsonl(dataset_dir / "data" / "synthetic_documents.jsonl")
    items = load_jsonl(dataset_dir / "data" / f"{split}.jsonl")
    if limit:
        items = items[:limit]

    answerable = [x for x in items if x["answerability"] == "answerable" and x.get("evidence")]
    unanswerable = [x for x in items if x["answerability"] != "answerable"]

    chunks = chunk_synthetic_documents(docs, config.CHUNK_SIZE, config.CHUNK_OVERLAP)

    orig_db_dir = config.DB_DIR
    orig_collection = config.COLLECTION
    orig_embed = config.EMBED_MODEL
    orig_rerank = config.RERANK_MODEL
    results: dict[str, dict] = {}

    with tempfile.TemporaryDirectory(
        prefix="campusgpt_bench_", ignore_cleanup_errors=True
    ) as tmpdir:
        config.DB_DIR = tmpdir
        config.COLLECTION = f"bench_{split}"
        if embed_model:
            config.EMBED_MODEL = embed_model
        if rerank_model:
            config.RERANK_MODEL = rerank_model
        get_embeddings.cache_clear()
        get_vectorstore.cache_clear()
        retrieval.get_reranker.cache_clear()

        vs = get_vectorstore()
        vs.add_documents(chunks, ids=[c.metadata["chunk_id"] for c in chunks])
        retrieval.rebuild_bm25()
        retrieval.warm_up()

        try:
            for mode in modes:
                doc_flags: list[list[bool]] = []
                ev_flags: list[list[bool]] = []
                latencies_ms: list[float] = []

                for it in answerable:
                    t0 = time.perf_counter()
                    hits = retrieval.retrieve(it["question"], sources=None, mode=mode, top_k=top_k)
                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    doc_flags.append([is_doc_hit(h, it) for h in hits])
                    ev_flags.append([is_evidence_hit(h, it) for h in hits])

                abstained = 0
                for it in unanswerable:
                    t0 = time.perf_counter()
                    hits = retrieval.retrieve(it["question"], sources=None, mode=mode, top_k=top_k)
                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    if not hits:
                        abstained += 1

                results[mode] = {
                    "document_level": compute_ranking_metrics(doc_flags, ks=(5, 10)),
                    "evidence_level": compute_ranking_metrics(ev_flags, ks=(5, 10)),
                    "unanswerable_abstention": {
                        "abstained": abstained,
                        "total": len(unanswerable),
                        "rate": round(abstained / len(unanswerable), 4) if unanswerable else 0.0,
                    },
                    "latency_ms": {
                        "mean": round(sum(latencies_ms) / max(len(latencies_ms), 1), 2),
                        "p50": percentile(latencies_ms, 50),
                        "p95": percentile(latencies_ms, 95),
                    },
                }
        finally:
            get_embeddings.cache_clear()
            get_vectorstore.cache_clear()
            retrieval.get_reranker.cache_clear()
            config.DB_DIR = orig_db_dir
            config.COLLECTION = orig_collection
            config.EMBED_MODEL = orig_embed
            config.RERANK_MODEL = orig_rerank

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "name": manifest["dataset_name"],
            "version": manifest["version"],
            "seed": manifest["seed"],
            "synthetic_only": manifest["synthetic_only"],
            "split": split,
            "total_items": len(items),
            "answerable_items": len(answerable),
            "unanswerable_items": len(unanswerable),
            "source_documents": len(docs),
            "total_chunks": len(chunks),
        },
        "config": {
            "embed_model": config.EMBED_MODEL,
            "rerank_model": config.RERANK_MODEL,
            "chunk_size": config.CHUNK_SIZE,
            "chunk_overlap": config.CHUNK_OVERLAP,
            "fetch_k": config.FETCH_K,
            "top_k": top_k,
            "rrf_k": config.RRF_K,
            "max_distance": config.MAX_DISTANCE,
            "min_rerank_score": config.MIN_RERANK_SCORE,
        },
        "execution_time_sec": round(time.perf_counter() - t_start, 2),
        "results": results,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _print_table(title: str, results: dict) -> None:
    print(f"\n{title}")
    print(f"{'Mode':<15} {'Doc R@5':>8} {'Doc R@10':>9} {'Doc MRR':>8} {'Ev R@5':>8} {'Ev R@10':>9} {'Ev nDCG@10':>11} {'Abstain':>8} {'Mean ms':>8}")
    for mode, r in results.items():
        d = r["document_level"]
        e = r["evidence_level"]
        a = r["unanswerable_abstention"]["rate"]
        lat = r["latency_ms"]["mean"]
        print(
            f"{mode:<15} {d['recall@5']:>8.4f} {d['recall@10']:>9.4f} {d['mrr']:>8.4f} "
            f"{e['recall@5']:>8.4f} {e['recall@10']:>9.4f} {e['ndcg@10']:>11.4f} {a:>8.4f} {lat:>8.2f}"
        )


def _default_dataset_dir() -> Path:
    for cand in (ROOT / "CampusPolicyQA_1500", WORKSPACE / "CampusPolicyQA_1500"):
        if cand.exists():
            return cand
    return ROOT / "CampusPolicyQA_1500"


def main() -> None:
    ap = argparse.ArgumentParser(description="Benchmark CampusGPT retrieval on CampusPolicyQA_1500")
    ap.add_argument(
        "--dataset-dir",
        type=Path,
        default=_default_dataset_dir(),
        help="Path to CampusPolicyQA_1500 directory",
    )
    ap.add_argument("--split", choices=["train", "validation", "test"], default="validation")
    ap.add_argument("--modes", nargs="+", choices=MODES, default=MODES)
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--limit", type=int, default=None, help="Optional max items for smoke testing")
    ap.add_argument("--embed-model", default=None)
    ap.add_argument("--rerank-model", default=None)
    ap.add_argument("--run-r6", action="store_true", help="Also benchmark BAAI/bge-base-en-v1.5 + BAAI/bge-reranker-base")
    ap.add_argument("--output", type=Path, default=None)
    args = ap.parse_args()

    out = args.output or (ROOT / "eval" / f"retrieval_benchmark_{args.split}.json")
    report = run_benchmark(
        args.dataset_dir, args.split, args.modes, args.top_k, args.limit, out,
        embed_model=args.embed_model, rerank_model=args.rerank_model,
    )
    _print_table(
        f"R1-R5 ({report['config']['embed_model']} + {report['config']['rerank_model']}, split={args.split}, n={report['dataset']['answerable_items']})",
        report["results"],
    )

    if args.run_r6:
        r6_out = ROOT / "eval" / f"retrieval_benchmark_{args.split}_r6.json"
        r6_report = run_benchmark(
            args.dataset_dir, args.split, ["vector", "hybrid_score", "hybrid", "hybrid_rerank"],
            args.top_k, args.limit, r6_out,
            embed_model="BAAI/bge-base-en-v1.5",
            rerank_model="BAAI/bge-reranker-base",
        )
        _print_table(
            f"R6 (BAAI/bge-base-en-v1.5 + BAAI/bge-reranker-base, split={args.split}, n={r6_report['dataset']['answerable_items']})",
            r6_report["results"],
        )
        print(f"\nSaved R6 report: {r6_out}")

    print(f"\nSaved report: {out}")


if __name__ == "__main__":
    main()
