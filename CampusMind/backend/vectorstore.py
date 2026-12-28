"""Cached lightweight ONNX embedding model and ChromaDB vector store factories."""

from functools import lru_cache

from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from langchain_chroma import Chroma
from langchain_core.embeddings import Embeddings

from backend import config


class OnnxEmbeddings(Embeddings):
    """LangChain Embeddings wrapper around ChromaDB's built-in ONNX all-MiniLM-L6-v2.

    Avoids loading PyTorch/sentence-transformers so the app fits in 512 MB RAM on Render Free.
    """

    def __init__(self) -> None:
        self._ef = DefaultEmbeddingFunction()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [list(map(float, v)) for v in self._ef(texts)]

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
