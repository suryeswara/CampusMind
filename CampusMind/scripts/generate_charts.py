"""Generate Phase 7 evaluation charts for CampusPolicyQA_10000."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def plot_dataset_distribution(stats_path: Path, out_dir: Path) -> Path:
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    qtypes = stats["question_types"]
    labels = list(qtypes.keys())
    values = list(qtypes.values())

    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=150)
    colors = ["#0B6B6F" if k not in {"unanswerable", "ambiguous"} else "#D97706" for k in labels]
    bars = ax.barh(labels[::-1], values[::-1], color=colors[::-1])
    ax.set_title("CampusPolicyQA_10000 Question Type Distribution (n=10,000)", fontsize=12, fontweight="bold")
    ax.set_xlabel("Record Count")
    for b in bars:
        w = b.get_width()
        ax.text(w + 25, b.get_y() + b.get_height() / 2, f"{int(w)}", va="center", fontsize=9)
    ax.set_xlim(0, max(values) * 1.15)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout()
    out = out_dir / "dataset_distribution_10k.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def plot_retrieval_comparison(ret_path: Path, out_dir: Path) -> tuple[Path, Path]:
    data = json.loads(ret_path.read_text(encoding="utf-8"))
    res = data["results"]
    modes = list(res.keys())
    x = np.arange(len(modes))
    width = 0.18

    doc_r5 = [res[m]["document_level"]["recall@5"] for m in modes]
    doc_r10 = [res[m]["document_level"]["recall@10"] for m in modes]
    ev_r5 = [res[m]["evidence_level"]["recall@5"] for m in modes]
    ev_ndcg = [res[m]["evidence_level"]["ndcg@10"] for m in modes]

    fig, ax = plt.subplots(figsize=(10, 5), dpi=150)
    b1 = ax.bar(x - 1.5 * width, doc_r5, width, label="Doc Recall@5", color="#0B6B6F")
    b2 = ax.bar(x - 0.5 * width, doc_r10, width, label="Doc Recall@10", color="#4CC2BA")
    b3 = ax.bar(x + 0.5 * width, ev_r5, width, label="Evidence Recall@5", color="#2563EB")
    b4 = ax.bar(x + 1.5 * width, ev_ndcg, width, label="Evidence nDCG@10", color="#F59E0B")

    ax.set_xticks(x)
    ax.set_xticklabels(modes)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Score")
    ax.set_title(
        f"Retrieval Benchmarking on CampusPolicyQA_10000 ({data['dataset']['split']}, n={data['dataset']['answerable_items']})",
        fontsize=12,
        fontweight="bold",
    )
    ax.legend(loc="upper right", ncol=2, fontsize=9)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bars in (b1, b2, b3, b4):
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width() / 2, h + 0.015, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5)
    fig.tight_layout()
    out_metrics = out_dir / "retrieval_10k_comparison.png"
    fig.savefig(out_metrics)
    plt.close(fig)

    # Latency chart (mean & p95, log scale)
    means = [res[m]["latency_ms"]["mean"] for m in modes]
    p95s = [res[m]["latency_ms"]["p95"] for m in modes]
    fig, ax = plt.subplots(figsize=(8.5, 4.5), dpi=150)
    w = 0.35
    bm = ax.bar(x - w / 2, means, w, label="Mean (ms)", color="#0B6B6F")
    bp = ax.bar(x + w / 2, p95s, w, label="p95 (ms)", color="#DC2626")
    ax.set_yscale("log")
    ax.set_xticks(x)
    ax.set_xticklabels(modes)
    ax.set_ylabel("Latency (ms, log scale)")
    ax.set_title("Retrieval Latency by Strategy (CampusPolicyQA_10000)", fontsize=12, fontweight="bold")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    for bars in (bm, bp):
        for b in bars:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width() / 2, h * 1.08, f"{h:.1f}", ha="center", va="bottom", fontsize=8)
    fig.tight_layout()
    out_lat = out_dir / "retrieval_latency_10k.png"
    fig.savefig(out_lat)
    plt.close(fig)

    return out_metrics, out_lat


def plot_llm_comparison(llm_path: Path, out_dir: Path) -> tuple[Path, Path]:
    data = json.loads(llm_path.read_text(encoding="utf-8"))
    exp_a = data["experiment_a_gold_evidence"]
    exp_b = data["experiment_b_end_to_end_rag"]
    models = list(exp_a.keys())

    metrics = [
        ("token_f1", "Token F1"),
        ("answer_correctness", "Correctness"),
        ("faithfulness", "Faithfulness"),
        ("citation_precision", "Cit. Precision"),
        ("correct_abstention_rate", "Abstention"),
    ]
    x = np.arange(len(metrics))
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), dpi=150, sharey=True)
    colors = ["#2563EB", "#0B6B6F", "#F59E0B"]
    w = 0.35

    for ax, (title, exp) in zip(axes, [("Experiment A: Gold Evidence", exp_a), ("Experiment B: End-to-End RAG", exp_b)]):
        for idx, m in enumerate(models):
            vals = [exp[m][k] for k, _ in metrics]
            offset = (idx - (len(models) - 1) / 2) * w
            bars = ax.bar(x + offset, vals, w, label=m, color=colors[idx % len(colors)])
            for b in bars:
                h = b.get_height()
                ax.text(b.get_x() + b.get_width() / 2, h + 0.015, f"{h:.2f}", ha="center", va="bottom", fontsize=8)
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels([lbl for _, lbl in metrics], rotation=18, ha="right", fontsize=9)
        ax.set_ylim(0, 1.12)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.legend(fontsize=9)

    axes[0].set_ylabel("Score")
    fig.suptitle("Phase 5 LLM Comparison on CampusPolicyQA_10000", fontsize=12.5, fontweight="bold")
    fig.tight_layout()
    out_llm = out_dir / "llm_comparison_10k.png"
    fig.savefig(out_llm)
    plt.close(fig)

    # Failure breakdown in Experiment B
    fig, ax = plt.subplots(figsize=(7.5, 4.2), dpi=150)
    correct_on_hit = []
    gen_fail = []
    ret_fail = []
    for m in models:
        c = exp_b[m]["counts"]
        hits = c["retrieval_hits"]
        gf = c["generation_failures_given_hit"]
        rf = c["retrieval_failures"]
        correct_on_hit.append(hits - gf)
        gen_fail.append(gf)
        ret_fail.append(rf)

    mx = np.arange(len(models))
    ax.bar(mx, correct_on_hit, 0.45, label="Correct (Retrieval Hit)", color="#0B6B6F")
    ax.bar(mx, gen_fail, 0.45, bottom=correct_on_hit, label="Generation Failure on Hit", color="#F59E0B")
    bottom2 = [a + b for a, b in zip(correct_on_hit, gen_fail)]
    ax.bar(mx, ret_fail, 0.45, bottom=bottom2, label="Retrieval Failure", color="#DC2626")
    ax.set_xticks(mx)
    ax.set_xticklabels(models)
    ax.set_ylabel("Answerable Questions")
    ax.set_title("End-to-End RAG Failure Breakdown (Retrieval vs. Generation)", fontsize=11.5, fontweight="bold")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    fig.tight_layout()
    out_fail = out_dir / "failure_breakdown_10k.png"
    fig.savefig(out_fail)
    plt.close(fig)

    return out_llm, out_fail


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate evaluation charts for CampusPolicyQA_10000")
    ap.add_argument("--stats", type=Path, default=ROOT / "CampusPolicyQA_10000" / "reports" / "dataset_stats.json")
    ap.add_argument("--retrieval", type=Path, default=ROOT / "eval" / "retrieval_10k_test.json")
    ap.add_argument("--llm", type=Path, default=ROOT / "eval" / "llm_eval_10k_test.json")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "eval" / "charts")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    generated = []
    if args.stats.exists():
        generated.append(plot_dataset_distribution(args.stats, args.out_dir))
    if args.retrieval.exists():
        generated.extend(plot_retrieval_comparison(args.retrieval, args.out_dir))
    if args.llm.exists():
        generated.extend(plot_llm_comparison(args.llm, args.out_dir))

    for p in generated:
        print("Generated:", p)


if __name__ == "__main__":
    main()
