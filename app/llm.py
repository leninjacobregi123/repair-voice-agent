"""LangChain model calls: turn one customer reply into a CustomerReply object."""
from functools import lru_cache

from langchain_ollama import ChatOllama

from app import config, rules
from app.models import CustomerReply
from app.prompts import PROMPT, reply_task


@lru_cache
def chat_model() -> ChatOllama:
    # The prompt takes about 1250 tokens. 3072 leaves room for a customer who talks for two minutes.
    return ChatOllama(model=config.LLM_MODEL, temperature=0, num_ctx=3072, num_predict=250,
                      reasoning=False, client_kwargs={"timeout": 60})


@lru_cache
def _extractor():
    model = chat_model().with_structured_output(CustomerReply, method="json_schema")
    return (PROMPT | model).with_retry(stop_after_attempt=2)


def extract(reply: str) -> CustomerReply:
    """LLM extraction, with times and danger words checked by code."""
    data = _extractor().invoke({"task": reply_task(reply)}, {"run_name": "extract_reply"})
    exact = rules.exact_slot(reply)
    if exact:
        data.slot = exact
    elif data.slot in config.SLOTS and not rules.names_hour_in(reply, data.slot):
        data.slot = "vague"  # the LLM named a time the customer did not say
    data.danger = data.danger or rules.is_dangerous(reply)  # code may add a danger, but never removes one
    return data
