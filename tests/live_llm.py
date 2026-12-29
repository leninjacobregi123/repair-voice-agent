"""The large brain with its real language model. Run: pytest tests/live_llm.py  (needs Ollama, about a minute)"""
import json

import pytest

from app import config
from app.understanding import rag
from app.understanding.brain import understand

SAMPLES = [json.loads(line)["messages"]
           for line in (config.ROOT / "data" / "finetune_samples.jsonl").read_text().splitlines()]


@pytest.fixture(autouse=True)
def fresh_data(monkeypatch):
    """No database needed here."""
    monkeypatch.setattr(config, "BRAIN", "llm")


@pytest.mark.parametrize("messages", SAMPLES, ids=[m[1]["content"][:30] for m in SAMPLES])
def test_extracts_unseen_replies(messages):
    """None of these replies appear in the prompt examples."""
    want, got = json.loads(messages[2]["content"]), understand(messages[1]["content"])
    assert (got.intent, got.slot, got.danger) == (want["intent"], want["slot"], want["danger"]), got
    assert (got.question_en == "none") == (want["question_en"] == "none"), got


@pytest.mark.parametrize("reply, danger", [
    ("The TV has no picture near Metro Station from 11:00 to 1", False),  # failed when the field was named "urgent"
    ("please come quickly, the fridge is not cooling", False),
    ("जल्दी आ जाओ एसी बिल्कुल नहीं चल रहा", False),
    ("फ्रिज की लाइट नहीं जल रही है", False),
    ("the machine gave my son a shock", True),  # the last four are not in our list of danger words
    ("the wire has melted and is black", True),
    ("near the fire station, the plug has melted", True),
    ("प्लग से आग निकली", True),
])
def test_a_hurry_is_not_a_danger(reply, danger):
    assert understand(reply).danger is danger


def test_details_and_question_in_one_reply():
    got = understand("AC not cooling, near SBI bank, how much will the repair cost?")
    assert "none" not in (got.problem, got.landmark, got.question_en), got


def test_short_answers():
    assert understand("near City Mall").landmark.lower() != "none"
    assert understand("2 to 4").slot == "14-16"


@pytest.mark.parametrize("question, title", [
    ("How much is the visit fee?", "Visit fee"),
    ("How much does an AC gas refill cost?", "Price of AC gas refill"),
    ("Do you accept UPI?", "Payment methods"),
    ("Do you work on Sundays?", "Working days and hours"),
    ("Is there a guarantee on the repair?", "Repair warranty"),
    ("Is there a charge to cancel?", "Cancellation policy"),
])
def test_faq_answers_what_it_knows(question, title):
    assert rag.find_answer(question, "") == title


@pytest.mark.parametrize("question", [
    "How much will the repair cost?",
    "How much does a new compressor cost?",
    "Which technician is coming?",
    "How much does a fridge gas refill cost?",
    "Can I pay in monthly instalments?",
    "What will the total bill be?",
    "Do you sell second hand fridges?",
])
def test_faq_admits_what_it_does_not_know(question):
    assert rag.find_answer(question, "") is None
