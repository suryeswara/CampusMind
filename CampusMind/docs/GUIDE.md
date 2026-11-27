# Learning guide: Gen AI concepts in CampusMind

## Where each concept lives
| Concept | File | Try this |
|---|---|---|
| Chunking | `backend/ingest.py` | Change `CHUNK_SIZE` to 500 and 1200, re-index, compare evaluation results |
| Embeddings | `backend/vectorstore.py` | Swap the model in `config.EMBED_MODEL`, compare Hit@k |
| Vector database | Chroma via `vectorstore.py` | Print `get_vectorstore().get()` and inspect the stored chunks and metadata |
| Semantic search | `retrieval.vector_search` | Ask with different wording than the PDF; open "How this was made" |
| Keyword search (BM25) | `retrieval.bm25_search` | Ask for an exact rule number; compare Vector vs Hybrid mode |
| Fusion and reranking | `retrieval.rrf`, `retrieval.rerank` | Compare scores before and after reranking in the trace view |
| Prompt engineering | `backend/prompts.py` | Switch `PROMPT_VERSION` between v2 and v3, watch citations and refusals |
| LLM | `backend/rag.py` | Change `LLM_MODEL`; compare quality and speed |
| RAG pipeline | `rag.stream_answer` | Read it top to bottom: rewrite, retrieve, gate, generate, check citations |
| LangChain | `rag.py`, `ingest.py`, `prompts.py` | Find the loader, splitter, prompt template and the `prompt | llm | parser` chain |
| Evaluation | `backend/evaluate.py` | Write 25 questions, run it, record the table in the README |

## Uses
Student help desks, policy and handbook Q&A, syllabus lookup, onboarding documents. The same pipeline works for any PDF collection.

## Conflicts and trade-offs
| Tension | In this project |
|---|---|
| Recall vs precision | Bigger `FINAL_K` finds more but adds noise; the reranker and thresholds trade the two |
| Answering vs refusing | Strict thresholds cause false "not found"; loose ones allow wrong answers |
| Chunk size | Small chunks are precise but lose context; large chunks keep context but dilute search |
| Speed vs quality | Reranking and query rewriting improve results but add latency |
| Free vs reliable | Free LLM tiers rate-limit; retries and the per-IP limit soften this |
| Privacy vs convenience | Question and document text go to a hosted LLM; use Ollama for private documents |
| Convenience vs security | Chats are separated by a browser id, not a login; add real authentication before sharing sensitive data |
| Trust | A model can cite a wrong source; the citation check catches missing or invalid numbers, not wrong ones. Open the source page and verify |
