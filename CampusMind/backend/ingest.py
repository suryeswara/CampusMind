import re
import threading
from collections import Counter
from pathlib import Path

from backend import config, retrieval
from backend.ingestion import (
    SUPPORTED_EXTENSIONS,
    chunk_extracted_document,
    detect_file_type,
    extract_document,
)
from backend.vectorstore import get_vectorstore


def safe_name(filename: str) -> str:
    """Strip any path and replace unsafe characters."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)


_lock = threading.Lock()


def _add_file(path: Path) -> int:
    """Index one supported document (replacing an older version of the same name)."""
    extracted = extract_document(path)
    chunks = chunk_extracted_document(
        extracted, chunk_size=config.CHUNK_SIZE, chunk_overlap=config.CHUNK_OVERLAP
    )
    if not chunks:
        raise ValueError("No extractable text found.")

    vs = get_vectorstore()
    vs.delete(where={"source": path.name})  # replace old version, if any
    vs.add_documents(chunks, ids=[c.metadata["chunk_id"] for c in chunks])
    retrieval.rebuild_bm25()
    return len(chunks)


def _delete_file(name: str) -> None:
    get_vectorstore().delete(where={"source": name})
    p = config.PDF_DIR / name
    if p.exists():
        p.unlink()
    retrieval.rebuild_bm25()


def add_file(path: Path) -> int:
    with _lock:
        return _add_file(path)


def delete_file(name: str) -> None:
    with _lock:
        _delete_file(name)


def add_pdf(path: Path) -> int:
    """Backward-compatible alias for PDF ingestion."""
    return add_file(path)


def delete_pdf(name: str) -> None:
    """Backward-compatible alias for PDF deletion."""
    delete_file(name)


def list_docs() -> list[dict]:
    metas = get_vectorstore().get(include=["metadatas"]).get("metadatas") or []
    counts = Counter(m["source"] for m in metas)
    return [{"name": n, "chunks": c} for n, c in sorted(counts.items())]


def sync_folder() -> None:
    """Index supported files found in data/pdfs that are not indexed yet (used at startup)."""
    config.PDF_DIR.mkdir(parents=True, exist_ok=True)
    indexed = {d["name"] for d in list_docs()}
    for file_path in sorted(config.PDF_DIR.iterdir()):
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        if file_path.name not in indexed:
            try:
                n = add_file(file_path)
                print(f"Indexed {file_path.name}: {n} chunks")
            except ValueError as e:
                print(f"Skipped {file_path.name}: {e}")


if __name__ == "__main__":
    sync_folder()
