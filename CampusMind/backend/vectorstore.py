"""Cached lightweight ONNX embedding model and ChromaDB vector store factories."""

import gc
from functools import lru_cache

from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from backend import config


class OnnxEmbeddings(Embeddings):
    """LangChain Embeddings wrapper around ChromaDB's built-in ONNX all-MiniLM-L6-v2.

    Embeds in tiny batches so peak memory stays well under Render Free's 512 MB RAM limit.
    """

    def __init__(self, batch_size: int = 4) -> None:
        self._ef = DefaultEmbeddingFunction()
        self._batch_size = batch_size

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        out: list[list[float]] = []
        for i in range(0, len(texts), self._batch_size):
            batch = texts[i : i + self._batch_size]
            out.extend(list(map(float, v)) for v in self._ef(batch))
        if len(texts) > self._batch_size:
            gc.collect()
        return out

    def embed_query(self, text: str) -> list[float]:
        return list(map(float, self._ef([text])[0]))


@lru_cache(maxsize=1)
def get_embeddings() -> Embeddings:
    """Load and cache the lightweight ONNX all-MiniLM-L6-v2 embedding model."""
    return OnnxEmbeddings()


@lru_cache(maxsize=1)
def get_vectorstore():
    """Open and cache the persistent ChromaDB collection configured with cosine distance."""
    return Chroma(
        persist_directory=config.DB_DIR,
        embedding_function=get_embeddings(),
        collection_name=config.COLLECTION,
        collection_metadata={"hnsw:space": "cosine"},
    )
