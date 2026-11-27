# CampusMind — Phase 7 Final Evaluation Report

## 1. Dataset Statistics (`CampusPolicyQA_10000` v2.0.0)
- **Source corpus:** 200 synthetic institutional policy documents across 40 units (`avg_document_chars = 3,342`), `synthetic_only = true`, `seed = 42`.
- **Total QA records:** 10,000 (`train`: 7,000 across 140 docs; `validation`: 1,500 across 30 docs; `test`: 1,500 across 30 docs).
- **Answerability:** 8,800 `answerable`, 800 `unanswerable`, 400 `ambiguous`.
- **Diversity:** 9,424 unique questions, 2,285 unique question skeletons (validated with `CampusPolicyQA_10000/scripts/validate_dataset.py` → `VALIDATION PASSED`).

![Dataset Distribution](charts/dataset_distribution_10k.png)

---

## 2. Retrieval Benchmarking (`R1–R5` on `CampusPolicyQA_10000`, `test` split, `n=264` answerable)

| Strategy | Mode | Doc R@5 | Doc R@10 | Doc MRR | Ev R@5 | Ev R@10 | Ev nDCG@10 | Abstain | Mean (ms) | p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| R1 | `bm25` | **0.9242** | **0.9318** | **0.8480** | 0.1250 | 0.1250 | **0.1250** | 0.0000 | **20.54** | 28.43 |
| R2 | `vector` | 0.0758 | 0.1023 | 0.0506 | 0.0758 | 0.0947 | 0.0604 | 0.0000 | 70.51 | 83.48 |
| R3 | `hybrid_score` | 0.8750 | 0.9167 | 0.4631 | **0.1477** | **0.1515** | 0.1236 | 0.0000 | 81.74 | 99.38 |
| R4 | `hybrid` (RRF) | 0.8826 | 0.9242 | 0.4215 | **0.1477** | **0.1515** | 0.1178 | 0.0000 | 79.49 | 93.36 |
| R5 | `hybrid_rerank` | 0.2917 | 0.4811 | 0.2241 | 0.1288 | 0.1402 | 0.1176 | 0.0000 | 1726.83 | 2201.47 |

![Retrieval Comparison](charts/retrieval_10k_comparison.png)
![Retrieval Latency](charts/retrieval_latency_10k.png)

---

## 3. LLM Evaluation (`qwen3.5:4b` vs. `gemma3:4b`, `test` split, `limit=25`: `22` answerable, `3` unanswerable)

### Experiment A — Gold Evidence
| Model | EM | Token F1 | Correctness | Faithfulness | Cit. Prec | Cit. Rec | Unsupported | Abstention | Mean (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `qwen3.5:4b` | 0.0000 | 0.3800 | 0.1818 | 0.4508 | **0.7197** | **0.7727** | 0.8636 | **1.0000** | 14,733.0 |
| `gemma3:4b` | 0.0000 | **0.5519** | **0.6364** | **0.6667** | 0.6326 | 0.7273 | **0.4091** | **1.0000** | **10,603.0** |

### Experiment B — End-to-End RAG (`hybrid`, `top_k=4`)
| Model | EM | Token F1 | Correctness | Faithfulness | Cit. Prec | Cit. Rec | Unsupported | Abstention | Ret Hits / Fails | Mean (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| `qwen3.5:4b` | 0.0000 | 0.2906 | 0.0909 | 0.7008 | 0.3561 | 0.5000 | 0.5455 | 0.6667 | 1 / 21 | 31,376.0 |
| `gemma3:4b` | 0.0000 | **0.4712** | **0.4545** | **0.7500** | **0.3864** | 0.5000 | **0.3182** | **1.0000** | 1 / 21 | **23,353.7** |

![LLM Comparison](charts/llm_comparison_10k.png)
![Failure Breakdown](charts/failure_breakdown_10k.png)

---

## 4. Error Analysis
1. **Dense Retrieval Collapse at 200 Documents (`Doc R@5 = 0.0758`):** With 200 structurally similar policy documents across 40 units, `all-MiniLM-L6-v2` embeddings alone cannot separate unit-specific codes, whereas `BM25` achieves `0.9242` `Doc R@5`. `hybrid` (`0.8826` `Doc R@5`) and `hybrid_score` (`0.8750`) recover document recall and achieve the highest `Evidence Recall@5` (`0.1477`).
2. **Gate 2 Over-Filtering in `hybrid_rerank`:** `MIN_RERANK_SCORE = -4` drops relevant chunks on 200-doc retrieval (`Doc R@5` drops from `0.8826` to `0.2917`) while adding `1.73 s` CPU latency.
3. **Chunk-Level Evidence Bottleneck (`21/22` retrieval misses at `top_k=4`):** Even when the right document is retrieved (`Doc R@5 = 0.8826`), `800`-char chunking spreads evidence across ~5 chunks per document, so `top_k=4` often misses the exact gold character span. Increasing `FINAL_K` or adding metadata/unit filtering directly addresses this.
4. **Generation Gap:** Under identical Gold Evidence, `gemma3:4b` outperforms `qwen3.5:4b` by `+45.5 pp` in correctness (`0.6364` vs `0.1818`), `+21.6 pp` in faithfulness, and `-45.5 pp` in unsupported claims, while running ~28% faster.

---

## 5. Reproducibility Commands
From `campusgpt/`:
```powershell
.\.venv\Scripts\python.exe CampusPolicyQA_10000/scripts/validate_dataset.py
$env:HF_HUB_OFFLINE="1"; $env:TRANSFORMERS_OFFLINE="1"
.\.venv\Scripts\python.exe scripts/benchmark_retrieval.py --dataset-dir CampusPolicyQA_10000 --split test --limit 300 --output eval/retrieval_10k_test.json
.\.venv\Scripts\python.exe scripts/evaluate_llm.py --dataset-dir CampusPolicyQA_10000 --split test --models qwen3.5:4b gemma3:4b --retrieval-mode hybrid --limit 25 --output eval/llm_eval_10k_test.json
.\.venv\Scripts\python.exe scripts/generate_charts.py
```
