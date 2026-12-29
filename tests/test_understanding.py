"""The small brain with its real embedding model. No sentence here is in data/examples.json or data/faq.md."""
import json

import pytest

from app import config
from app.understanding import rag
from app.understanding.brain import split, understand

EXAMPLES = json.loads((config.ROOT / "data" / "examples.json").read_text())


@pytest.fixture(autouse=True)
def fresh_data():
    """No database needed here."""


@pytest.mark.parametrize("reply, parts", [
    ("it leaks and my house is near the park", ["it leaks", "my house is near the park"]),
    ("The fridge is not cooling, opposite the big temple", ["the fridge is not cooling", "opposite the big temple"]),
    ("my house is near the bus stop", ["my house is near the bus stop"]),
    ("water leaks but how much does it cost", ["water leaks", "how much does it cost"]),
    ("I got some issues with the compressor", ["i got some issues with the compressor"]),
])
def test_a_reply_is_cut_into_its_parts(reply, parts):
    assert split(reply.lower()) == parts


@pytest.mark.parametrize("reply, asked, expected", [
    ("My washing machine makes a terrible noise and I live next to the railway station, come between 2 and 4", None,
     {"intent": "give_details", "problem": "my washing machine makes a terrible noise", "slot": "14-16"}),
    ("The water purifier drips the whole night", None, {"intent": "give_details", "landmark": "none", "danger": False}),
    ("behind the government hospital", "landmark", {"landmark": "behind the government hospital", "problem": "none"}),
    ("House No. 12 near the temple", "landmark", {"landmark": "house number 12 and near the temple"}),
    ("Plot No. 1, 2, 3", "landmark", {"landmark": "plot number 1 2 3"}),
    ("Flat number one to three", "landmark", {"landmark": "flat number one two three", "slot": "none"}),
    ("Flat No. 2 to 4", "landmark", {"slot": "none"}),  # an address, not a time
    ("No. 2 to 4 is better", "time", {"slot": "14-16"}),
    ("There is no one at home", None, {"intent": "not_available"}),
    ("Some time in the afternoon, whenever you like", "time", {"slot": "vague"}),
    ("Sorry, nobody will be at home tomorrow", None, {"intent": "not_available"}),
    ("Please never ring this number again", None, {"intent": "do_not_call"}),
    ("How much money will you take for the repair?", None, {"intent": "ask_question", "slot": "none"}),
    ("There is black smoke behind the television", None, {"danger": True}),
    ("the plug is so hot that it has melted", None, {"danger": True}),
    ("AC is leaking", None, {"problem": "ac is leaking", "danger": False}),
    ("the gas cylinder is leaking", None, {"danger": True}),
    ("The gas is gone.", "problem", {"problem": "the gas is gone", "danger": False}),
    ("4 to 6 in the evening", "time", {"slot": "16-18", "danger": False}),
    ("don't cancel it", None, {"intent": "unclear"}),
    # Typical results of the translation
    ("The movie is not coming on TV, come near the metro station from eleven to one o'clock.", None,
     {"problem": "the movie is not coming on tv", "landmark": "near the metro station", "slot": "11-13"}),
    ("TV is not showing pictures come near metro station at eleven to one o'clock", None,
     {"problem": "tv is not showing pictures", "landmark": "near metro station", "slot": "11-13"}),
    ("AC is not cooling down : near SBI Bank", None, {"landmark": "near sbi bank"}),
    ("Come by at eleven to one near the metro station with no picture on TV", None,
     {"problem": "no picture on tv", "landmark": "near the metro station", "slot": "11-13"}),
    ("I'm not sure if I'll ever be able to make it past noon.", "time", {"intent": "give_details", "slot": "vague"}),
    ("Actually, I won't stop growing tomorrow.", "landmark", {"landmark": "none"}),
])
def test_the_small_brain_understands_new_sentences(reply, asked, expected):
    assert not any(reply.lower() in texts for texts in EXAMPLES.values())
    got = understand(reply, asked).model_dump()
    assert {field: got[field] for field in expected} == expected, got


@pytest.mark.parametrize("rest", ["the hour", "to four", "and four o'clock", "two"])
def test_the_rest_of_an_earlier_reply_is_no_answer(rest):
    """A customer who was still naming a time when the agent asked for the problem."""
    data = understand(rest, "problem")
    assert (data.intent, data.problem, data.slot) == ("unclear", "none", "none")


def test_an_unusual_answer_counts_as_what_was_asked():
    assert understand("it goes tuk tuk tuk", "problem").problem == "it goes tuk tuk tuk"
    assert understand("Rose Garden Apartments", "landmark").landmark == "rose garden apartments"


@pytest.mark.parametrize("question, title", [
    ("What do I pay if the technician only looks at it?", "Visit fee"),
    ("Can I pay with my phone?", "Payment methods"),
    ("Will anyone come on a Sunday?", "Working days and hours"),
    ("Do I get a guarantee?", "Repair warranty"),
    ("How much is it to fill the gas of the AC?", "Price of AC gas refill"),
])
def test_faq_answers_what_it_knows(question, title):
    assert rag.find_answer(question, "") == title


@pytest.mark.parametrize("question", [
    "How much will the repair cost?", "How much does a new compressor cost?", "What is the technician's name?",
    "How much is a new drum for my washing machine?", "Can I pay in monthly instalments?", "Do you sell used fridges?",
])
def test_faq_admits_what_it_does_not_know(question):
    assert rag.find_answer(question, "") is None


def test_a_price_must_fit_the_appliance():
    assert rag.find_answer("How much is a gas refill?", "air conditioner") == "Price of AC gas refill"
    assert rag.find_answer("How much is a gas refill?", "fridge") is None
    assert rag.find_answer("How much does the cleaning cost?", "washing machine") == "Price of washing machine cleaning"
    assert rag.find_answer("How much does the cleaning cost?", "air conditioner") is None
