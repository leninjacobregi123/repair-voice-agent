"""The live call without a browser: messages in, messages out. The voice itself is faked."""
import threading

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import db, speech, web
from app.web import WebPhone

VISIT = {"name": "Asha Rao", "appliance": "fridge", "language": "en"}
ALL = {"problem": "not cooling", "landmark": "City Mall"}


@pytest.fixture(autouse=True)
def silent_voice(monkeypatch):
    monkeypatch.setattr(speech, "synthesize", lambda text, language: (b"wav", 0.1))
    monkeypatch.setattr(web, "PAUSE_BETWEEN_CALLS", 0)


class Page:
    """Answers each message from the phone with the next planned reply."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []
        self.phone = WebPhone(self.send)

    def send(self, message):
        self.sent.append(message["type"])
        if message["type"] in ("ring", "say", "listen") and self.replies:
            for reply in self.replies.pop(0):
                self.phone.receive({"turn": message["turn"], **reply})


def test_answer_talk_and_reply():
    page = Page([{"type": "answer"}], [{"type": "spoken"}], [{"type": "heard", "text": "yes"}])
    assert page.phone.dial(VISIT)
    page.phone.say("Hello")
    assert page.phone.listen() == "yes"
    assert page.sent == ["ring", "say", "listen", "wait"]


def test_decline_is_not_connected():
    page = Page([{"type": "decline"}])
    assert not page.phone.dial(VISIT) and page.sent == ["ring", "missed"]


def test_second_try_can_be_answered():
    page = Page([{"type": "decline"}], [{"type": "answer"}])
    assert not page.phone.dial(VISIT) and page.phone.dial(VISIT)
    assert page.sent == ["ring", "missed", "ring"]


def test_ringing_ends_by_itself(monkeypatch):
    monkeypatch.setattr(web, "RING_SECONDS", 0.05)
    assert not Page().phone.dial(VISIT)


def test_key_during_the_menu_stops_the_agent_and_counts_as_the_reply():
    page = Page([{"type": "answer"}], [{"type": "key", "key": "1"}])
    page.phone.dial(VISIT)
    page.phone.say("Press 1 to confirm")
    page.phone.say("this is skipped")
    assert page.phone.listen() == "1" and page.sent == ["ring", "say"]


def test_late_reply_to_an_earlier_question_is_ignored():
    page = Page([{"type": "answer"}],
                [{"type": "heard", "text": "too late", "turn": 1}, {"type": "heard", "text": "on time"}])
    page.phone.dial(VISIT)
    assert page.phone.listen() == "on time"


def test_silence_and_hang_up_are_different():
    page = Page([{"type": "answer"}], [{"type": "silence", "text": ""}], [{"type": "hangup"}])
    page.phone.dial(VISIT)
    assert page.phone.listen() is None and page.phone.connected
    assert page.phone.listen() is None and not page.phone.connected


def test_voice_without_words_is_not_silence():
    page = Page([{"type": "answer"}], [{"type": "heard", "text": ""}])
    page.phone.dial(VISIT)
    assert page.phone.listen() == "" and page.sent == ["ring", "listen"]


def test_hanging_up_while_the_agent_talks_frees_it_at_once():
    page = Page([{"type": "answer"}])
    page.phone.dial(VISIT)
    threading.Timer(0.05, page.phone.receive, [{"type": "hangup"}]).start()
    page.phone.say("A long sentence")
    assert not page.phone.connected


def connect(origin="http://127.0.0.1"):
    return TestClient(web.server).websocket_connect("ws://127.0.0.1/ws", headers={"origin": origin})


def receive(page, *wanted):
    """The next message of a wanted type. A failure in the app fails the test instead of leaving it waiting."""
    while (message := page.receive_json())["type"] not in wanted:
        assert message["type"] != "error", message["text"]
    return message


def test_other_websites_cannot_connect():
    with pytest.raises(WebSocketDisconnect) as refused, connect("http://evil.example"):
        pass
    assert refused.value.code == 1008


def test_other_host_names_are_refused():
    client = TestClient(web.server)
    assert client.get("http://127.0.0.1/").status_code == 200
    assert client.get("http://evil.example/").status_code == 400


def test_whole_call_through_the_page(fake_llm, monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    fake_llm({"ok": ALL, "hello": {}})
    seen, replies = [], iter(["Press 1", "ok"])
    with connect() as page:
        while (message := page.receive_json())["type"] != "ready":
            seen.append(message["type"])
        page.send_json({"type": "start", "visits": [2], "language": "en", "waiting": False, "fresh": True})
        while (message := page.receive_json())["type"] != "done":
            seen.append(message["type"])
            turn = message.get("turn")
            if message["type"] == "ring":
                page.send_json({"type": "answer", "turn": turn})
            elif message["type"] == "say":
                page.send_json({"type": "spoken", "turn": turn})
            elif message["type"] == "listen":
                reply = next(replies)
                page.send_json({"type": "key", "turn": turn, "key": "1"} if reply == "Press 1"
                               else {"type": "heard", "turn": turn, "text": reply})
            elif message.get("decision"):
                decision = message["decision"]
    assert (decision["action"], decision["outcome"]) == ("keep", "confirmed")
    assert "error" not in seen and seen[:2] == ["hello", "board"]
    assert db.get_visit(2)["language"] == "en"  # the page's choice replaced Hindi


def test_start_up_problems_are_shown_on_the_page(monkeypatch):
    def broken():
        raise ConnectionError("Ollama is not running")
    monkeypatch.setattr(web, "warm_up", broken)
    with connect() as page:
        message = receive(page, "ready", "error")
    assert message["type"] == "error" and "Ollama is not running" in message["text"]


def test_the_day_cannot_be_reset_while_another_page_is_in_a_call(monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    with web.ONE_CALL, connect() as page:
        receive(page, "ready")
        page.send_json({"type": "reset"})
        assert "in a call" in receive(page, "error")["text"]


def test_stop_during_the_pause_means_nobody_else_is_called(fake_llm, monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    monkeypatch.setattr(web, "PAUSE_BETWEEN_CALLS", 5)
    fake_llm({"hello": {}})
    rings = 0
    with connect() as page:
        page.send_json({"type": "start", "visits": [1, 2, 3], "language": None, "waiting": True, "fresh": True})
        while (message := receive(page, "ring", "say", "step", "done"))["type"] != "done":
            if message["type"] == "ring":
                rings += 1
                page.send_json({"type": "answer", "turn": message["turn"]})
            elif message["type"] == "say":
                page.send_json({"type": "hangup"})
            elif message.get("decision"):
                page.send_json({"type": "stop"})
    assert rings == 1


def test_closing_the_page_ends_the_call(fake_llm, monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    fake_llm({"hello": {}})
    with connect() as page:
        page.send_json({"type": "start", "visits": [1, 2], "language": None, "waiting": True, "fresh": True})
        page.send_json({"type": "answer", "turn": receive(page, "ring")["turn"]})
        receive(page, "say")
    with web.ONE_CALL:  # free again as soon as the call has ended
        case = db.mongo().decisions.find().sort("_id", -1).limit(1).next()
    assert (case["visit_id"], case["outcome"], case["human"]) == (1, "hung_up", True)


def test_closing_the_page_while_it_rings_does_not_ring_again(fake_llm, monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    fake_llm({"hello": {}})
    with connect() as page:
        page.send_json({"type": "start", "visits": [1, 2], "language": None, "waiting": True, "fresh": True})
        receive(page, "ring")
    assert web.ONE_CALL.acquire(timeout=5)  # a second ring would take 25 seconds
    web.ONE_CALL.release()


@pytest.mark.parametrize("text, language, spoken", [
    ("tomorrow, 09-11.", "en", "tomorrow, 9 to 11 in the morning."),
    ("कल 14-16 बजे", "hi", "कल दोपहर 2 से 4 बजे"),
    ("14-16 or 16-18", "en", "2 to 4 in the afternoon or 4 to 6 in the evening"),
    ("fridge की रिपेयर, Vikram Singh", "hi", "फ्रिज की रिपेयर, विक्रम सिंह"),
    ("costs Rs 2500.", "en", "costs 2500 rupees."),
])
def test_text_is_made_speakable(text, language, spoken):
    assert speech.speakable(text, language) == spoken
