"""A small embedding model on the CPU: sentences with a similar meaning get similar numbers."""
from functools import lru_cache

from fastembed import TextEmbedding
from langchain_core.embeddings import Embeddings

from app import config


@lru_cache
def _model() -> TextEmbedding:
    return TextEmbedding(config.EMBED_MODEL, cache_dir=str(config.MODELS), threads=config.THREADS,
                         enable_cpu_mem_arena=False)


class LocalEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in _model().embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]
