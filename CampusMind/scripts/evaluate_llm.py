"""Phase 5: Reproducible LLM Evaluation (Experiment A: Gold Evidence, Experiment B: End-to-End RAG).

Compares generation models (e.g., qwen3.5:4b vs gemma3:4b via Ollama, or Groq)
under identical questions, prompts, and retrieval conditions.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import config, retrieval
from backend.prompts import ANSWER_PROMPTS
from backend.vectorstore import get_embeddings, get_vectorstore
from scripts.benchmark_retrieval import (
    chunk_synthetic_documents,
    is_evidence_hit,
    load_jsonl,
    percentile,
)

ABSTENTION_PHRASES = (
    "not found in the documents",
    "not found",
    "not available",
    "not provided",
    "cannot be determined",
    "not specified",
    "does not specify",
    "no information",
    "ambiguous",
    "please clarify",
    "not mentioned",
)

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as",
    "and", "or", "that", "this", "it", "its", "if", "must", "may", "can",
}


def strip_thinking_and_citations(text: str) -> str:
    """Remove <think>...</think> blocks and [n] citation markers for answer scoring."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"\[\d+\]", "", cleaned)
    return " ".join(cleaned.split()).strip()


def normalize_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", strip_thinking_and_citations(text).lower())


def exact_match(pred: str, gold: str) -> float:
    return float(" ".join(normalize_tokens(pred)) == " ".join(normalize_tokens(gold)))


def token_f1(pred: str, gold: str) -> float:
    p = normalize_tokens(pred)
    g = normalize_tokens(gold)
    if not p or not g:
        return 0.0
    common = sum((Counter(p) & Counter(g)).values())
    if common == 0:
        return 0.0
    prec = common / len(p)
    rec = common / len(g)
    return 2.0 * prec * rec / (prec + rec)


def answer_correctness(pred: str, gold: str) -> float:
    """1.0 if exact match, normalized gold substring match, or token F1 >= 0.5."""
    p_str = " ".join(normalize_tokens(pred))
    g_str = " ".join(normalize_tokens(gold))
    if not g_str:
        return 0.0
    if p_str == g_str or g_str in p_str:
        return 1.0
    return 1.0 if token_f1(pred, gold) >= 0.5 else 0.0


def is_abstention(text: str) -> bool:
    low = strip_thinking_and_citations(text).lower()
    return any(phrase in low for phrase in ABSTENTION_PHRASES)


def _content_tokens(text: str) -> set[str]:
    return {t for t in normalize_tokens(text) if t not in STOPWORDS and len(t) > 1}


def _sentence_supported(sentence: str, block_text: str) -> bool:
    s_toks = _content_tokens(sentence)
    if not s_toks:
        return True
    b_toks = _content_tokens(block_text)
    if not b_toks:
        return False
    # Numbers in the sentence (excluding [n] citation markers) must appear in the supporting block
    clean_sent = strip_thinking_and_citations(sentence)
    s_nums = set(re.findall(r"\d+(?:\.\d+)?", clean_sent))
    b_nums = set(re.findall(r"\d+(?:\.\d+)?", block_text))
    if s_nums and not s_nums.issubset(b_nums):
        return False
    overlap = len(s_toks & b_toks) / len(s_toks)
    return overlap >= 0.4


def score_grounding_and_citations(
    pred: str,
    context_blocks: list[str],
    gold_block_indices: set[int] | None = None,
) -> dict[str, float]:
    """Compute faithfulness, citation precision/recall, and unsupported claim rate."""
    raw = re.sub(r"<think>.*?</think>", "", pred, flags=re.DOTALL | re.IGNORECASE).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", raw) if s.strip()]
    if not sentences:
        return {
            "faithfulness": 0.0,
            "citation_precision": 0.0,
            "citation_recall": 0.0,
            "unsupported_claim": 1.0,
        }

    all_context = "\n".join(context_blocks)
    supported_sents = 0
    total_cites = 0
    valid_supported_cites = 0
    valid_cite_indices: set[int] = set()

    for sent in sentences:
        cites = [int(x) for x in re.findall(r"\[(\d+)\]", sent)]
        sent_ok = _sentence_supported(sent, all_context)
        if sent_ok:
            supported_sents += 1
        for c in cites:
            total_cites += 1
            if 1 <= c <= len(context_blocks) and _sentence_supported(sent, context_blocks[c - 1]):
                valid_supported_cites += 1
                valid_cite_indices.add(c)

    faithfulness = supported_sents / len(sentences)
    cit_prec = (valid_supported_cites / total_cites) if total_cites > 0 else 0.0
    if gold_block_indices:
        cit_rec = 1.0 if (valid_cite_indices & gold_block_indices) else 0.0
    else:
        cit_rec = 1.0 if valid_cite_indices else 0.0
    unsupported = 1.0 if supported_sents < len(sentences) else 0.0

    return {
        "faithfulness": faithfulness,
        "citation_precision": cit_prec,
        "citation_recall": cit_rec,
        "unsupported_claim": unsupported,
    }


def call_ollama(model: str, system_prompt: str, user_question: str, host: str) -> str:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_question},
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": 0},
    }
    resp = requests.post(f"{host.rstrip('/')}/api/chat", json=payload, timeout=180)
    resp.raise_for_status()
    return (resp.json().get("message") or {}).get("content", "").strip()


def stratified_sample(items: list[dict], limit: int, seed: int = 42) -> list[dict]:
    """Deterministically sample `limit` items preserving answerable/unanswerable ratio."""
    if not limit or limit >= len(items):
        return items
    rng = random.Random(seed)
    ans = [x for x in items if x["answerability"] == "answerable"]
    unans = [x for x in items if x["answerability"] != "answerable"]
    n_unans = max(1, round(limit * len(unans) / len(items))) if unans else 0
    n_ans = max(0, limit - n_unans)
    picked = rng.sample(ans, min(n_ans, len(ans))) + rng.sample(unans, min(n_unans, len(unans)))
    rng.shuffle(picked)
    return picked


def _aggregate(records: list[dict]) -> dict:
    ans = [r for r in records if r["answerability"] == "answerable"]
    unans = [r for r in records if r["answerability"] != "answerable"]
    lats = [r["latency_ms"] for r in records]

    def _mean(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    ret_hits = [r for r in ans if r.get("retrieval_hit") is True]
    ret_misses = [r for r in ans if r.get("retrieval_hit") is False]
    gen_fails_on_hit = [r for r in ret_hits if r["answer_correctness"] < 1.0]

    return {
        "counts": {
            "total": len(records),
            "answerable": len(ans),
            "unanswerable": len(unans),
            "retrieval_hits": len(ret_hits),
            "retrieval_failures": len(ret_misses),
            "generation_failures_given_hit": len(gen_fails_on_hit),
        },
        "exact_match": _mean([r["exact_match"] for r in ans]),
        "token_f1": _mean([r["token_f1"] for r in ans]),
        "answer_correctness": _mean([r["answer_correctness"] for r in ans]),
        "faithfulness": _mean([r["faithfulness"] for r in ans]),
        "citation_precision": _mean([r["citation_precision"] for r in ans]),
        "citation_recall": _mean([r["citation_recall"] for r in ans]),
        "unsupported_claim_rate": _mean([r["unsupported_claim"] for r in ans]),
        "correct_abstention_rate": _mean([float(r["abstained"]) for r in unans]),
        "latency_ms": {
            "mean": round(sum(lats) / max(len(lats), 1), 1),
            "p50": percentile(lats, 50),
            "p95": percentile(lats, 95),
        },
    }


def run_evaluation(
    dataset_dir: Path,
    split: str,
    models: list[str],
    retrieval_mode: str,
    top_k: int,
    limit: int,
    host: str,
    output_path: Path,
) -> dict:
    t0 = time.perf_counter()
    manifest = json.loads((dataset_dir / "data" / "dataset_manifest.json").read_text(encoding="utf-8"))
    docs = load_jsonl(dataset_dir / "data" / "synthetic_documents.jsonl")
    items = stratified_sample(load_jsonl(dataset_dir / "data" / f"{split}.jsonl"), limit)

    prompt_template = ANSWER_PROMPTS[config.PROMPT_VERSION]
    exp_a: dict[str, dict] = {}
    exp_b: dict[str, dict] = {}

    # Precompute retrieval hits once for Experiment B so every model sees identical retrieved context
    chunks = chunk_synthetic_documents(docs, config.CHUNK_SIZE, config.CHUNK_OVERLAP)
    orig_db_dir, orig_col = config.DB_DIR, config.COLLECTION
    retrieved_cache: dict[str, tuple[list, bool]] = {}

    with tempfile.TemporaryDirectory(prefix="campusgpt_llm_eval_", ignore_cleanup_errors=True) as tmpdir:
        config.DB_DIR = tmpdir
        config.COLLECTION = f"llm_eval_{split}"
        get_embeddings.cache_clear()
        get_vectorstore.cache_clear()
        retrieval.get_reranker.cache_clear()

        vs = get_vectorstore()
        vs.add_documents(chunks, ids=[c.metadata["chunk_id"] for c in chunks])
        retrieval.rebuild_bm25()
        retrieval.warm_up()

        try:
            for it in items:
                hits = retrieval.retrieve(it["question"], sources=None, mode=retrieval_mode, top_k=top_k)
                hit_ok = any(is_evidence_hit(h, it) for h in hits) if it["answerability"] == "answerable" else None
                retrieved_cache[it["qa_id"]] = (hits, bool(hit_ok))
        finally:
            get_embeddings.cache_clear()
            get_vectorstore.cache_clear()
            retrieval.get_reranker.cache_clear()
            config.DB_DIR, config.COLLECTION = orig_db_dir, orig_col

    for model in models:
        # Experiment A: Gold Evidence
        rec_a = []
        for it in items:
            ev_list = it.get("evidence") or []
            blocks = [e["evidence_text"] for e in ev_list]
            formatted = "\n\n".join(
                f"[{i}] ({e['document_id']}, p. {e['page_number']})\n{e['evidence_text']}"
                for i, e in enumerate(ev_list, start=1)
            ) or "[No supporting evidence found in the documents.]"

            sys_prompt = prompt_template.format(context=formatted)
            qt = time.perf_counter()
            pred = call_ollama(model, sys_prompt, it["question"], host)
            lat_ms = (time.perf_counter() - qt) * 1000.0

            gold = it["answer"]["text"]
            g_scores = score_grounding_and_citations(
                pred, blocks, set(range(1, len(blocks) + 1)) if blocks else None
            )
            rec_a.append({
                "qa_id": it["qa_id"],
                "answerability": it["answerability"],
                "question_type": it["question_type"],
                "exact_match": exact_match(pred, gold),
                "token_f1": token_f1(pred, gold),
                "answer_correctness": answer_correctness(pred, gold),
                "abstained": is_abstention(pred),
                "latency_ms": lat_ms,
                "prediction": pred,
                **g_scores,
            })
        exp_a[model] = _aggregate(rec_a)
        print(f"[Exp A - Gold] {model}: {exp_a[model]}")

        # Experiment B: End-to-End RAG
        rec_b = []
        for it in items:
            hits, hit_ok = retrieved_cache[it["qa_id"]]
            blocks = [h.doc.page_content for h in hits]
            gold_indices = {
                i for i, h in enumerate(hits, start=1)
                if it["answerability"] == "answerable" and is_evidence_hit(h, it)
            }
            if not hits:
                qt = time.perf_counter()
                pred = config.NOT_FOUND
                lat_ms = (time.perf_counter() - qt) * 1000.0
            else:
                formatted = "\n\n".join(
                    f"[{i}] ({h.doc.metadata['source']}, p. {h.doc.metadata['page']})\n{h.doc.page_content}"
                    for i, h in enumerate(hits, start=1)
                )
                sys_prompt = prompt_template.format(context=formatted)
                qt = time.perf_counter()
                pred = call_ollama(model, sys_prompt, it["question"], host)
                lat_ms = (time.perf_counter() - qt) * 1000.0

            gold = it["answer"]["text"]
            g_scores = score_grounding_and_citations(pred, blocks, gold_indices or None)
            rec_b.append({
                "qa_id": it["qa_id"],
                "answerability": it["answerability"],
                "question_type": it["question_type"],
                "retrieval_hit": hit_ok if it["answerability"] == "answerable" else None,
                "exact_match": exact_match(pred, gold),
                "token_f1": token_f1(pred, gold),
                "answer_correctness": answer_correctness(pred, gold),
                "abstained": is_abstention(pred),
                "latency_ms": lat_ms,
                "prediction": pred,
                **g_scores,
            })
        exp_b[model] = _aggregate(rec_b)
        print(f"[Exp B - RAG ] {model}: {exp_b[model]}")

    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "name": manifest["dataset_name"],
            "version": manifest["version"],
            "seed": manifest["seed"],
            "split": split,
            "evaluated_items": len(items),
        },
        "config": {
            "prompt_version": config.PROMPT_VERSION,
            "retrieval_mode": retrieval_mode,
            "top_k": top_k,
            "embed_model": config.EMBED_MODEL,
            "rerank_model": config.RERANK_MODEL,
            "models": models,
        },
        "execution_time_sec": round(time.perf_counter() - t0, 2),
        "experiment_a_gold_evidence": exp_a,
        "experiment_b_end_to_end_rag": exp_b,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _default_dataset_dir() -> Path:
    for cand in (ROOT / "CampusPolicyQA_1500", WORKSPACE / "CampusPolicyQA_1500"):
        if cand.exists():
            return cand
    return ROOT / "CampusPolicyQA_1500"


def main() -> None:
    ap = argparse.ArgumentParser(description="Phase 5 LLM Evaluation (Gold Evidence & End-to-End RAG)")
    ap.add_argument("--dataset-dir", type=Path, default=_default_dataset_dir())
    ap.add_argument("--split", choices=["train", "validation", "test"], default="test")
    ap.add_argument("--models", nargs="+", default=["qwen3.5:4b", "gemma3:4b"])
    ap.add_argument("--retrieval-mode", default="hybrid", choices=["bm25", "vector", "hybrid_score", "hybrid", "hybrid_rerank"])
    ap.add_argument("--top-k", type=int, default=config.FINAL_K)
    ap.add_argument("--limit", type=int, default=25, help="0 evaluates the entire split")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--output", type=Path, default=None)
    args = ap.parse_args()

    out = args.output or (ROOT / "eval" / f"llm_eval_{args.split}.json")
    run_evaluation(
        args.dataset_dir, args.split, args.models, args.retrieval_mode,
        args.top_k, args.limit, args.host, out,
    )
    print(f"\nSaved Phase 5 report: {out}")


if __name__ == "__main__":
    main()
