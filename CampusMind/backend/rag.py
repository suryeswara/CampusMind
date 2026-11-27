import logging
import re
import time
from functools import lru_cache

from langchain_core.output_parsers import StrOutputParser

from backend import config, retrieval, store
from backend.prompts import get_answer_prompt, get_rewrite_prompt

log = logging.getLogger("campusgpt")


@lru_cache(maxsize=1)
def get_llm():
    if config.LLM_PROVIDER == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=config.LLM_MODEL, temperature=0)
    from langchain_groq import ChatGroq
    return ChatGroq(model=config.LLM_MODEL, temperature=0, groq_api_key=config.GROQ_API_KEY, max_retries=3)


def rewrite_query(question: str, history: list[dict]) -> str:
    """Turn a follow-up like 'what about hostel students?' into a standalone query."""
    if not history:
        return question
    convo = "\n".join(
        f"{m['role']}: {m['content']}" for m in history[-config.HISTORY_TURNS:]
    )
    try:
        chain = get_rewrite_prompt() | get_llm() | StrOutputParser()
        rewritten = chain.invoke({"history": convo, "question": question}).strip()
        return rewritten or question
    except Exception:
        log.exception("Query rewrite failed; using the original question")
        return question


def format_context(hits) -> str:
    blocks = []
    for i, h in enumerate(hits, start=1):
        m = h.doc.metadata
        sec = f" — {m['section_title']}" if m.get("section_title") else ""
        blocks.append(f"[{i}] ({m['source']}, p. {m['page']}{sec})\n{h.doc.page_content}")
    return "\n\n".join(blocks)


def serialize(hit) -> dict:
    m = hit.doc.metadata
    return {
        "source": m["source"],
        "page": m["page"],
        "score": round(hit.score, 3),
        "text": hit.doc.page_content,
        "section_title": m.get("section_title", ""),
        "block_type": m.get("block_type", "text"),
        "file_type": m.get("file_type", "pdf"),
    }


def check_citations(text: str, n_sources: int):
    """Returns "missing" (no [n]), "invalid" ([n] with no matching source) or None."""
    if not n_sources or not text.strip():
        return None
    nums = {int(x) for x in re.findall(r"\[(\d+)\]", text)}
    if not nums:
        return "missing"
    return "invalid" if any(n < 1 or n > n_sources for n in nums) else None


def stream_answer(question, history, sources, mode, log_query=True):
    """Yields (event, data): rewrite, sources, token, error, done."""
    t0 = time.time()
    standalone = rewrite_query(question, history)
    yield "rewrite", standalone
    yield "status", "Searching your documents"

    trace = {}
    t1 = time.time()
    hits = retrieval.retrieve(standalone, sources or None, mode, trace=trace, expand_neighbors=True)
    trace.update(
        rewrite_ms=int((t1 - t0) * 1000),
        retrieve_ms=int((time.time() - t1) * 1000),
        model=config.LLM_MODEL,
        prompt=config.PROMPT_VERSION,
        context=format_context(hits) if hits else "",
    )
    yield "sources", [serialize(h) for h in hits]
    yield "trace", trace

    answer = ""
    if not hits:
        yield "token", config.NOT_FOUND
    else:
        try:
            yield "status", "Writing the answer"
            chain = get_answer_prompt(config.PROMPT_VERSION) | get_llm() | StrOutputParser()
            for piece in chain.stream(
                {"context": format_context(hits), "question": standalone}
            ):
                answer += piece
                yield "token", piece
        except Exception:
            log.exception("LLM call failed")
            yield "error", "The language model request failed. Check the API key and rate limits."

    latency = int((time.time() - t0) * 1000)
    if log_query:
        store.log_query(question, standalone, mode, len(hits), latency)
    yield "done", {"latency_ms": latency, "citation_issue": check_citations(answer, len(hits))}
