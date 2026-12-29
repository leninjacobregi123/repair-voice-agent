"""RAG: answer a question from data/faq.md, or admit that the answer is not there.

The LLM only picks which retrieved section answers the question. The agent then reads that section
word for word. When the LLM wrote the answer itself, it once turned Rs 2500 into Rs 250.
"""
from functools import lru_cache

from fastembed import TextEmbedding
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

from app import config
from app.llm import chat_model
from app.models import FaqChoice
from app.prompts import PROMPT, question_task


class LocalEmbeddings(Embeddings):
    """Small embedding model inside this process, on the CPU. Serving it from Ollama made Ollama swap
    the chat model out of GPU memory, which added about 6 seconds to every question."""

    def __init__(self):
        self.model = TextEmbedding(config.EMBED_MODEL, cache_dir=str(config.ROOT / ".models"))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [v.tolist() for v in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.query_embed(text))).tolist()


@lru_cache
def retriever():
    """One document per FAQ heading: each section is already a single small topic."""
    docs = []
    for section in (config.ROOT / "data" / "faq.md").read_text().split("## ")[1:]:
        title, en, hi = section.strip().splitlines()
        en, hi = en.removeprefix("en: "), hi.removeprefix("hi: ")
        docs.append(Document(page_content=f"{title}: {en}", metadata={"en": en, "hi": hi}))
    store = InMemoryVectorStore(LocalEmbeddings())
    store.add_documents(docs)
    return store.as_retriever(search_kwargs={"k": 3})


def answer(question_en: str, language: str) -> str | None:
    """The FAQ text in the customer's language, or None if the FAQ does not cover the question.

    `question_en` is already in English because the embedding model is weak in Hindi.
    """
    docs = retriever().invoke(question_en)
    chain = PROMPT | chat_model().with_structured_output(FaqChoice, method="json_schema")
    task = question_task([d.page_content for d in docs], question_en)
    choice = chain.invoke({"task": task}, {"run_name": "faq_pick_section"})
    if not choice.answerable or choice.section == "none":
        return None
    return docs[int(choice.section) - 1].metadata[language]
