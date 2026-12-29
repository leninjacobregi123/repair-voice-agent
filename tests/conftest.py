"""Unit tests use their own databases and fake AI models, so they are fast and always give the same result.

test_understanding.py uses the real small model. live_llm.py needs a language model and is started by hand.
"""
import os

os.environ["POSTGRES_URL"] = "postgresql://repair:repair@127.0.0.1:5440/repair_test"
os.environ["MONGO_DB"] = "repair_test"
os.environ["LANGSMITH_TRACING"] = "false"

import psycopg
import pytest

from app import config
from app.agents import call_graph
from app.schemas import CustomerReply
from app.storage.seed import seed
from app.understanding import rag


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """Create repair_test on first use, so a fresh clone needs no extra step."""
    with psycopg.connect(config.POSTGRES_URL.removesuffix("_test"), autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = 'repair_test'").fetchone():
            conn.execute("CREATE DATABASE repair_test")


@pytest.fixture(autouse=True)
def fresh_data():
    seed()


@pytest.fixture(autouse=True)
def everybody_speaks_english(monkeypatch):
    """No translation model is needed: each customer's reply is used as it is."""
    monkeypatch.setattr(call_graph, "to_english", lambda text, language: text)


@pytest.fixture
def fake_model(monkeypatch):
    """fake_model({"reply text": {...fields}}, faq=title) replaces the AI models with fixed answers."""
    def install(replies: dict, faq: str | None = None):
        base = {"intent": "give_details", "problem": "none", "landmark": "none", "slot": "none",
                "danger": False, "question_en": "none"}
        monkeypatch.setattr(call_graph, "read_reply", lambda text, asked: CustomerReply(**{**base, **replies[text]}))
        monkeypatch.setattr(rag, "find_answer", lambda question, appliance: faq)
    return install
