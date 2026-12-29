"""RAG: answer a question from data/faq.md, or admit that the answer is not there.

The search only picks a section of the FAQ. The agent then reads the fixed answer in the customer's language.
When a language model wrote the answer itself, it once turned Rs 2500 into Rs 250.
"""
import re
from functools import lru_cache

from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langsmith import traceable

from app import config
from app.understanding import llm
from app.understanding.embeddings import LocalEmbeddings

NOT_HERE = "Not in this FAQ"  # the section with typical questions that must go to a human
CLOSE_ENOUGH = 0.7            # how close a question must be to one in the FAQ
# A price is only read out if the question names that job, and the job fits the appliance that they talk about or have
# booked. "A new drum" must not get the price of drum cleaning, and a fridge must not get the price for an AC.
JOB = {"Price of AC gas refill": (r"\bgas\b", r"\bac\b|air condition"),
       "Price of washing machine cleaning": (r"clean", r"wash|\bdrum\b"),
       "Price of water purifier filter change": (r"filter", r"purifier|water")}


@lru_cache
def _stores() -> tuple[InMemoryVectorStore, InMemoryVectorStore]:
    """The typical questions, and the answers. Both know the title of their section."""
    questions, answers = [], []
    for section in (config.ROOT / "data" / "faq.md").read_text().split("\n## ")[1:]:
        title, *lines = section.strip().splitlines()
        for line in lines:
            if line.startswith("- "):
                questions.append(Document(page_content=line[2:], metadata={"title": title}))
            else:
                answers.append(Document(page_content=f"{title}: {line}", metadata={"title": title}))
    embeddings = LocalEmbeddings()
    return InMemoryVectorStore.from_documents(questions, embeddings), InMemoryVectorStore.from_documents(answers, embeddings)


@traceable(run_type="retriever", name="faq_search")
def find_answer(question: str, appliance: str) -> str | None:
    """The title of the FAQ section that answers an English question, or None if there is none."""
    questions, answers = _stores()
    if config.BRAIN == "llm":
        return llm.pick_section(question, answers.similarity_search(question, k=3))
    nearest, similarity = questions.similarity_search_with_score(question, k=1)[0]
    title = nearest.metadata["title"]
    if title == NOT_HERE or similarity < CLOSE_ENOUGH:
        return None
    return title if all(re.search(word, f"{question} {appliance}".lower()) for word in JOB.get(title, ())) else None
