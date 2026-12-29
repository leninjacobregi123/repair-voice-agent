"""Unit tests use their own databases and never call the LLM."""
import os

os.environ["POSTGRES_URL"] = "postgresql://repair:repair@127.0.0.1:5440/repair_test"
os.environ["MONGO_DB"] = "repair_test"
os.environ["LANGSMITH_TRACING"] = "false"

import psycopg
import pytest

from app import config, llm, rag
from app.models import CustomerReply
from app.seed import seed


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """Create repair_test on first use, so a fresh clone needs no extra step."""
    with psycopg.connect(config.POSTGRES_URL.removesuffix("_test"), autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = 'repair_test'").fetchone():
            conn.execute("CREATE DATABASE repair_test")


@pytest.fixture(autouse=True)
def fresh_data():
    seed()


@pytest.fixture
def fake_llm(monkeypatch):
    """fake_llm({"reply text": {...fields}}) replaces the model with fixed answers."""
    def install(replies: dict, faq: str | None = None):
        base = {"intent": "give_details", "problem": "none", "landmark": "none", "slot": "none",
                "danger": False, "question_en": "none"}
        monkeypatch.setattr(llm, "extract", lambda text: CustomerReply(**{**base, **replies[text]}))
        monkeypatch.setattr(rag, "answer", lambda q, lang: faq)
    return install
