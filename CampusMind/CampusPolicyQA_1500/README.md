# CampusPolicyQA — 1,500-example synthetic benchmark

## Important: what this dataset is

This is a **synthetic prototype dataset** created to help develop and test the CampusGPT data pipeline and model-evaluation code. It contains 15 fictional Example University (FEU) policy-style documents and 1,500 QA records. Every institutional name, policy value, deadline, fee, threshold and procedure is fictional test data.

**It is not a dataset of your university's real policies. Do not publish its answers as real campus guidance or use it as a production knowledge base.** For production, replace the synthetic documents with official university sources and regenerate/review the QA records against those sources.

## What's included

```text
CampusPolicyQA_1500/
├── data/
│   ├── synthetic_documents.jsonl       # 15 fictional source documents
│   ├── campuspolicyqa_1500.jsonl       # all 1,500 records
│   ├── train.jsonl                     # 1,000 records
│   ├── validation.jsonl                # 300 records
│   └── test.jsonl                      # 200 records
├── scripts/
│   ├── generate_dataset.py             # deterministic generator, seed 42
│   └── validate_dataset.py             # schema, evidence-offset and split checks
├── evaluation/
│   ├── evaluate_retrieval.py           # BM25 retrieval baseline
│   └── evaluate_ollama.py              # model generation evaluation with gold evidence
└── reports/
```

## Dataset statistics

- 1,500 QA records
- 15 synthetic source documents
- Train: 1,000; validation: 300; test: 200
- Answerable: 1,380; unanswerable/ambiguous: 120
- Question types: direct factual, numerical, conditional, procedure, table lookup, multi-hop, follow-up, comparison, unanswerable and ambiguous
- Each answerable record includes source document ID, page, section, chunk ID, exact evidence text and character offsets.
- Splits are grouped by source document to prevent the same source document appearing in multiple splits.

The split is document-grouped and therefore not an exact 70/15/15 ratio. This is intentional to avoid source leakage in this small synthetic corpus.

## Reproduce

Python 3.10+ recommended.

```bash
python scripts/generate_dataset.py
python scripts/validate_dataset.py
```

The generator uses a fixed seed and should recreate the same records.

## Run retrieval evaluation

```bash
pip install rank-bm25
python evaluation/evaluate_retrieval.py --k 5
```

This measures whether BM25 retrieves the labelled synthetic source document. It is a prototype retrieval check, not a production benchmark result.

## Evaluate a local Ollama model

Start Ollama and pull a model, for example:

```bash
ollama pull llama3.2
python evaluation/evaluate_ollama.py --provider ollama --model llama3.2
```

For a quick smoke test:

```bash
python evaluation/evaluate_ollama.py --provider ollama --model llama3.2 --limit 20
```

## Evaluate the Groq model used by CampusGPT

Set `GROQ_API_KEY` in the environment, then:

```bash
# Windows PowerShell
$env:GROQ_API_KEY="your_key"
python evaluation/evaluate_ollama.py --provider groq --model llama-3.3-70b-versatile
```

The evaluator supplies **gold evidence** to the model. It measures answer generation/faithfulness separately from retrieval. It reports token-level F1 for answerable examples and a simple abstention/clarification heuristic for unanswerable or ambiguous examples. Inspect `reports/ollama_predictions.json`; automated scores are not a substitute for human review.

## How to use with CampusGPT

Your existing CampusGPT implementation uses PDF ingestion, 800-character chunks with 100-character overlap, `all-MiniLM-L6-v2` embeddings, BM25, RRF, an MS MARCO cross-encoder reranker, and a Groq/Ollama generation model. Its current `backend/evaluate.py` expects a much smaller legacy `eval/questions.json` shape (`question`, `source`, `page`, `keyword`, `answerable`). This dataset uses a richer evidence-grounded schema.

Recommended integration sequence:

1. Ingest `data/synthetic_documents.jsonl` into a separate test collection, not your production collection.
2. Adapt `evaluation/evaluate_retrieval.py` to call `backend.retrieval.retrieve()` for vector, hybrid and hybrid-rerank comparisons.
3. Adapt `evaluation/evaluate_ollama.py` to call your `backend.rag.stream_answer()` if you want an end-to-end RAG evaluation rather than generation with gold evidence.
4. Keep the test split untouched while adjusting chunking, embeddings, reranking and prompts.
5. Once you have official university documents, create a separate real-policy dataset with human-verified evidence. Do not mix it with this synthetic benchmark.

## Interpretation warning

Because the source corpus is synthetic and intentionally compact, results are useful for smoke-testing data formats, evidence handling, evaluator wiring and basic model behavior. They do not establish that CampusGPT understands real university regulations, complex policy exceptions, document version conflicts or scanned documents.
