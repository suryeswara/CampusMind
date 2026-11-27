# CampusMind

> A document understanding assistant AI

Cited Q&A over college documents: hybrid retrieval, reranking and streaming answers.

**Live demo:** _(add link after deployment)_

## Features
- FastAPI backend with streaming (SSE) and a vanilla JavaScript front end
- Hybrid search (BM25 + vectors, Reciprocal Rank Fusion) and cross-encoder reranking
- Conversational follow-ups through LLM query rewriting
- Numbered citations that open the exact source chunk
- PDF upload, delete and per-document filtering
- Relevance gates that return "Not found" for out-of-scope questions
- Feedback and latency logging in SQLite
- Evaluation with Hit@k and MRR; unit tests; Docker

## Architecture

```
┌────────────────────── Browser (vanilla JS) ──────────────────────┐
│  index.html + style.css + app.js                                 │
│  chat UI · document sidebar · mode select · citations · feedback │
└───────────────┬──────────────────────────────────────────────────┘
                │ fetch (JSON, multipart, SSE stream)
┌───────────────▼──────────────── FastAPI ─────────────────────────┐
│ /api/chat  /api/docs  /api/upload  /api/feedback  static files   │
└───────┬───────────────────────────────────────────────┬──────────┘
        │                                               │
   rag.py                                          ingest.py
   1. rewrite follow-up question (LLM)             PDF → chunks
   2. retrieval.py                                 → embeddings → Chroma
        ├─ vector search (Chroma)                  → rebuild BM25 index
        ├─ BM25 keyword search
        ├─ Reciprocal Rank Fusion
        └─ cross-encoder rerank + thresholds
   3. prompt + context → LLM (streamed)
   4. log query to SQLite
```

## Results

Evaluated on `CampusPolicyQA_10000` (`test` split, `n=264` answerable; full report and charts in [eval/FINAL_REPORT.md](eval/FINAL_REPORT.md)):

| Mode | Doc R@5 | Doc R@10 | Doc MRR | Ev R@5 | Mean (ms) |
|---|---:|---:|---:|---:|---:|
| BM25 | 0.9242 | 0.9318 | 0.8480 | 0.1250 | 20.54 |
| Vector | 0.0758 | 0.1023 | 0.0506 | 0.0758 | 70.51 |
| Hybrid (RRF) | 0.8826 | 0.9242 | 0.4215 | 0.1477 | 79.49 |
| Hybrid + rerank | 0.2917 | 0.4811 | 0.2241 | 0.1288 | 1726.83 |

## Setup

```bash
# 1. Clone and enter the project
git clone <repo-url> && cd campusmind

# 2. Create virtual environment
python -m venv .venv
.venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
 
# 4. Configure environment
copy .env.example .env          # Linux/Mac: cp .env.example .env
# Edit .env with your GROQ_API_KEY (or set LLM_PROVIDER=ollama)

# 5. Add PDFs to data/pdfs/

# 6. Run the server
uvicorn backend.main:app --reload

# 7. Open http://localhost:8000
```

### Running with Docker

```bash
docker build -t campusgpt .
docker run -p 8000:8000 --env-file .env campusgpt
```

### Evaluation

```bash
python -m backend.evaluate                          # retrieval only: fast and free
python -m backend.evaluate --answers hybrid_rerank  # also checks LLM answers
```

### Tests

```bash
pytest -q
```

## Design decisions
- **RRF over raw score addition:** Different search methods have incompatible score scales; ranks are universal.
- **Two relevance gates:** `MAX_DISTANCE` catches completely off-topic queries early; `MIN_RERANK_SCORE` filters irrelevant chunks after reranking.
- **Vanilla JS with `textContent` only:** Eliminates XSS risk from model output; no build step needed.

## Limitations
- Text-based PDFs only (no OCR)
- Keyword-based answer check is approximate
- Ephemeral storage on free hosting tiers

## Future work
- Authentication and per-user document collections
- OCR for scanned PDFs (Tesseract)
- LLM-as-judge faithfulness evaluation
- Replace Chroma with Qdrant or pgvector

## Reliability and security
- Keyword index is swapped atomically; uploads and deletes run one at a time
- Per-IP rate limit (`RATE_LIMIT_PER_MIN`); set `UPLOAD_ENABLED=false` on public demos
- Document text is treated as untrusted in the prompt (prompt-injection rule)
- Models load at startup; Groq calls retry on transient errors
- `requirements.txt` lists direct dependencies; `requirements-lock.txt` is the full freeze; tests need `requirements-dev.txt`

## Inspecting answers
- Click a citation number to open the cited PDF page next to the extracted passage
- "How this was made" shows the search query, results from each retrieval stage, the relevance check, the exact text given to the model and timings

## More features
- Chats are saved on the server, separated per browser (not a login)
- Progress steps while answering, citation check (missing or invalid `[n]` is flagged), Insights dialog, Ctrl+K for a new chat
- GitHub Actions runs the tests on every push; see `docs/GUIDE.md` for a concept-by-concept learning guide
