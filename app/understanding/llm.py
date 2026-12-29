"""The large brain (BRAIN=llm): LangChain calls to a language model in Ollama, with structured output."""
from functools import lru_cache

from langchain_core.documents import Document
from langchain_ollama import ChatOllama

from app import config
from app.schemas import CustomerReply, FaqChoice
from app.understanding.prompts import PROMPT, question_task, reply_task


@lru_cache
def _chain(shape: type):
    # The prompt takes about 1250 tokens. 3072 leaves room for a customer who talks for two minutes.
    model = ChatOllama(model=config.LLM_MODEL, temperature=0, num_ctx=3072, num_predict=250,
                       reasoning=False, client_kwargs={"timeout": 60})
    return (PROMPT | model.with_structured_output(shape, method="json_schema")).with_retry(stop_after_attempt=2)


def extract(reply: str) -> CustomerReply:
    return _chain(CustomerReply).invoke({"task": reply_task(reply)}, {"run_name": "extract_reply"})


def pick_section(question: str, sections: list[Document]) -> str | None:
    """The title of the section that answers the question. The model only picks, it does not write the answer."""
    task = question_task([section.page_content for section in sections], question)
    choice = _chain(FaqChoice).invoke({"task": task}, {"run_name": "faq_pick_section"})
    if not choice.answerable or choice.section == "none":
        return None
    return sections[int(choice.section) - 1].metadata["title"]
