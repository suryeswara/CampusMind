# CampusMind

> A local-first, document-grounded AI assistant for college policies, handbooks, tables, and academic documents.

**CampusMind** is a Retrieval-Augmented Generation (RAG) web application built with **FastAPI**, **ChromaDB**, **BM25**, and **Ollama (`gemma3:4b`)** (with optional Groq API support). It ingests **PDF, DOCX, CSV, XLSX, and HTML** documents, retrieves evidence using **Hybrid Search (BM25 + Dense Vectors + Reciprocal Rank Fusion)** with adjacent-chunk expansion, and streams concise answers with clickable, page-level citations.

---

## Project Overview

- **Multi-Format Document Ingestion (`backend/ingestion/`):** Validates file magic bytes and extracts text, headings, page numbers, and Markdown tables from **PDF** (PyMuPDF + OCR fallback hook), **DOCX**, **CSV**, **XLSX**, and **HTML**.
- **Hybrid Retrieval + Neighbor Expansion (`backend/retrieval.py`):** Combines `all-MiniLM-L6-v2` dense vector search and `BM25Okapi` keyword search via Reciprocal Rank Fusion (`RRF_K=60`, `FINAL_K=8`), then merges adjacent chunks so tables and multi-line rules stay intact.
- **Grounded Generation & Citations (`backend/rag.py`):** Streams responses over Server-Sent Events (SSE) using local **Ollama `gemma3:4b`** (or Groq), enforcing `v3` prompt rules (`[1]`, `[2]` citations, prompt-injection defense, and `"Not found in the documents."` abstention).
- **User Accounts & ChatGPT-Style Profiles (`backend/store.py`, `frontend/`):** Supports user registration/login (`scrypt` password hashing + HTTP-only session cookies), editable profile specifications (`role`, `department`, `year`), and per-user isolated chat history (with guest fallback).
- **Security & Observability:** Persistent SQLite sliding-window rate limiting, optional `X-Admin-Key` protection for document uploads/deletes, CORS, security headers, audit logging, and an **Insights** analytics modal.
- **Reproducible Benchmarking (`scripts/`):** Evaluates retrieval strategies (`R1–R6`) and LLMs (Gold Evidence vs. End-to-End RAG) on `CampusPolicyQA_10000` with automated chart generation.

---

## System Architecture

```mermaid
flowchart LR
    UI["Vanilla JS Frontend<br/>(Upload · Chat · Citations · Profile)"] -->|HTTP / SSE / Cookie| API["FastAPI Backend<br/>(main.py · CORS · Security Headers)"]
    API --> AUTH["Auth & Sessions<br/>(scrypt + HTTP-only Cookie)"]
    API --> ING["Ingestion Pipeline<br/>(PDF · DOCX · CSV · XLSX · HTML)"]
    ING --> CHROMA[("ChromaDB<br/>all-MiniLM-L6-v2")]
    ING --> BM25["BM25Okapi Index<br/>(In-Memory Atomic Swap)"]
    API --> RAG["RAG Orchestrator<br/>(rag.py)"]
    RAG --> RET["Hybrid Retrieval (RRF)<br/>+ Neighbor Expansion"]
    RET --> CHROMA
    RET --> BM25
    RAG --> LLM["Ollama (gemma3:4b)<br/>or Groq API"]
    AUTH --> SQLITE[("SQLite<br/>campusgpt.db")]
    API --> SQLITE
```

---

## Database Architecture

CampusMind uses a dual-store architecture: **ChromaDB** for vector/chunk storage and **SQLite** (`campusgpt.db`) for relational state, auth, rate limiting, and telemetry.

### 1. Vector Store (`ChromaDB` — `chroma_db/`)
- **Collection:** `campusgpt` (`hnsw:space: cosine`)
- **Embedding Model:** `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions, normalized)
- **Chunk Metadata Schema:**
  - `source` / `document_id` (`str`): Sanitized filename
  - `file_type` (`str`): `pdf` | `docx` | `csv` | `xlsx` | `html`
  - `title` (`str`), `page` (`int`, 1-based), `section_title` (`str`), `block_type` (`text` | `table` | `ocr`)
  - `chunk_id` (`str`): `<source>:<page>:<chunk_idx>`
  - `start_char` (`int`), `end_char` (`int`): Exact character offsets for evidence tracking

### 2. Relational Store (`SQLite` — `campusgpt.db`)

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : has
    USERS {
        TEXT id PK
        TEXT email UK
        TEXT name
        TEXT role
        TEXT department
        TEXT year
        TEXT pw_hash
        TEXT salt
        TEXT created
    }
    SESSIONS {
        TEXT token PK
        TEXT user_id FK
        REAL expires
        TEXT created
    }
    CHATS {
        TEXT owner PK
        TEXT id PK
        TEXT title
        TEXT data
        TEXT updated
    }
    QUERY_LOG {
        INTEGER id PK
        TEXT ts
        TEXT question
        TEXT rewritten
        TEXT mode
        INTEGER n_hits
        INTEGER latency_ms
    }
    FEEDBACK {
        INTEGER id PK
        TEXT ts
        TEXT question
        TEXT answer
        INTEGER rating
        TEXT mode
    }
    RATE_LIMITS {
        TEXT ip
        REAL ts
    }
    AUDIT_LOG {
        INTEGER id PK
        TEXT ts
        TEXT action
        TEXT target
        TEXT detail
    }
```

---

## Final Results & Graphs (`CampusPolicyQA_10000`)

Evaluated on `CampusPolicyQA_10000` (`200` synthetic policy documents, `10,000` QA records; full breakdown in [eval/FINAL_REPORT.md](eval/FINAL_REPORT.md)).

### Dataset Distribution
![Dataset Distribution](eval/charts/dataset_distribution_10k.png)

### Retrieval Benchmarking (`test` split, `n=264` answerable)

| Strategy | Mode | `top_k` | Doc R@5 | Doc R@10 | Doc MRR | Ev R@5 | Ev nDCG@10 | Mean (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| R1 | `bm25` | 10 | **0.9242** | **0.9318** | **0.8480** | 0.1250 | **0.1250** | **20.54** |
| R2 | `vector` | 10 | 0.0758 | 0.1023 | 0.0506 | 0.0758 | 0.0604 | 70.51 |
| R3 | `hybrid_score` | 10 | 0.8750 | 0.9167 | 0.4631 | **0.1477** | 0.1236 | 81.74 |
| R4 | `hybrid` (RRF) | 10 | 0.8826 | 0.9242 | 0.4215 | **0.1477** | 0.1178 | 79.49 |
| R5 | `hybrid_rerank` | 10 | 0.2917 | 0.4811 | 0.2241 | 0.1288 | 0.1176 | 1726.83 |
| **Prod** | **`hybrid` (RRF)** | **8** | **0.8826** | **0.9167** | **0.4188** | **0.1477** | **0.1166** | **37.21** |

![Retrieval Comparison](eval/charts/retrieval_10k_comparison.png)
![Retrieval Latency](eval/charts/retrieval_latency_10k.png)

### LLM Evaluation (`qwen3.5:4b` vs. `gemma3:4b`, `test` split, `limit=25`)

| Experiment | Model | Correctness | Token F1 | Faithfulness | Cit. Prec | Cit. Rec | Unsupported | Abstention | Mean (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Exp A (Gold Evidence)** | `qwen3.5:4b` | 0.1818 | 0.3800 | 0.4508 | **0.7197** | **0.7727** | 0.8636 | **1.0000** | 14,733.0 |
| **Exp A (Gold Evidence)** | **`gemma3:4b`** | **0.6364** | **0.5519** | **0.6667** | 0.6326 | 0.7273 | **0.4091** | **1.0000** | **10,603.0** |
| **Exp B (End-to-End RAG)** | `qwen3.5:4b` | 0.0909 | 0.2906 | 0.7008 | 0.3561 | 0.5000 | 0.5455 | 0.6667 | 31,376.0 |
| **Exp B (End-to-End RAG)** | **`gemma3:4b`** | **0.4545** | **0.4712** | **0.7500** | **0.3864** | 0.5000 | **0.3182** | **1.0000** | **23,353.7** |

![LLM Comparison](eval/charts/llm_comparison_10k.png)
![Failure Breakdown](eval/charts/failure_breakdown_10k.png)

**Selected Production Configuration:** **`hybrid` (BM25 + Dense + RRF)** + **`all-MiniLM-L6-v2`** + **`gemma3:4b` (Ollama)** + **`FINAL_K=8`**.

---

## Setup & Usage

```powershell
# 1. Enter the project directory
cd CampusMind

# 2. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Pull the local Ollama model
ollama pull gemma3:4b

# 5. Configure environment
copy .env.example .env            # Linux/Mac: cp .env.example .env

# 6. Run the server
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 7. Open http://127.0.0.1:8000
```

### Tests & Reproducibility

```powershell
# Run all 32 unit & integration tests
.\.venv\Scripts\python.exe -m pytest -q

# Re-run retrieval & LLM benchmarks on CampusPolicyQA_10000
$env:HF_HUB_OFFLINE="1"; $env:TRANSFORMERS_OFFLINE="1"
.\.venv\Scripts\python.exe scripts/benchmark_retrieval.py --dataset-dir CampusPolicyQA_10000 --split test --limit 300 --output eval/retrieval_10k_test.json
.\.venv\Scripts\python.exe scripts/evaluate_llm.py --dataset-dir CampusPolicyQA_10000 --split test --models qwen3.5:4b gemma3:4b --retrieval-mode hybrid --limit 25 --output eval/llm_eval_10k_test.json
.\.venv\Scripts\python.exe scripts/generate_charts.py
```

### Running with Docker

```bash
docker build -t campusmind .
docker run -p 8000:8000 --env-file .env campusmind
```
