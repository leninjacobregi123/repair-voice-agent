"""The live call without a browser: messages in, messages out. Voice, detector and recogniser are faked."""
import threading

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import db, hearing, speech, web
from app.web import WebPhone

VISIT = {"customer_id": 1, "name": "Asha Rao", "appliance": "fridge", "language": "en"}
ALL = {"problem": "not cooling", "landmark": "City Mall"}
TALK = b"talk" * 800  # a tenth of a second of sound


class FakeEar:
    """Speech is finished after the second piece of sound. Pieces of zeros are silence."""
    pieces = 0
    state = "waiting"

    def __init__(self, menu):
        pass

    def add(self, piece):
        self.pieces += 1
        if any(piece):
            self.state = "finished" if self.pieces > 1 else "speaking"
        return self.state

    def seconds(self):
        return self.pieces * 0.1

    def reply(self):
        return "the sound"


@pytest.fixture(autouse=True)
def no_real_sound(monkeypatch):
    monkeypatch.setattr(speech, "synthesize", lambda text, language: (b"wav", 0.1))
    monkeypatch.setattr(hearing, "load", lambda language: None)
    monkeypatch.setattr(hearing, "Ear", FakeEar)
    monkeypatch.setattr(web, "PAUSE_BETWEEN_CALLS", 0)


@pytest.fixture
def hears(monkeypatch):
    """hears("yes", "no"): what the recogniser understands, one text per reply."""
    def install(*texts):
        texts = iter(texts)
        monkeypatch.setattr(hearing, "transcribe", lambda sound, language, hints=None: next(texts))
    return install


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
                if isinstance(reply, bytes):
                    self.phone.hear(reply)
                else:
                    self.phone.receive({"turn": message["turn"], **reply})

    def dial(self):
        return self.phone.dial(VISIT, "Hello")

    def say(self, text="Hello"):
        self.phone.say(text, text, [])


ANSWER, DECLINE, SPOKEN, HANG_UP = ({"type": t} for t in ("answer", "decline", "spoken", "hangup"))


def test_answer_talk_and_reply(hears):
    hears("yes")
    page = Page([ANSWER], [SPOKEN], [TALK, TALK])
    assert page.dial()
    page.say()
    assert page.phone.listen() == "yes"
    assert page.sent == ["ring", "say", "listen", "heard"]


def test_decline_is_not_connected():
    page = Page([DECLINE])
    assert not page.dial() and page.sent == ["ring", "missed"]


def test_second_try_can_be_answered():
    page = Page([DECLINE], [ANSWER])
    assert not page.dial() and page.dial()
    assert page.sent == ["ring", "missed", "ring"]


def test_ringing_ends_by_itself(monkeypatch):
    monkeypatch.setattr(web, "RING_SECONDS", 0.05)
    assert not Page().dial()


def test_key_during_the_menu_stops_the_agent_and_counts_as_the_reply():
    page = Page([ANSWER], [{"type": "key", "key": "1"}])
    page.dial()
    page.say("Press 1 to confirm")
    page.say("this is skipped")
    assert page.phone.listen() == "1" and page.sent == ["ring", "say"]


def test_a_key_while_listening_counts_as_the_reply():
    page = Page([ANSWER], [TALK, {"type": "key", "key": "2"}])
    page.dial()
    assert page.phone.listen() == "2" and page.sent == ["ring", "listen"]


def test_late_messages_to_an_earlier_question_are_ignored():
    page = Page([ANSWER], [{"type": "key", "key": "9", "turn": 1}, {"type": "key", "key": "1"}])
    page.dial()
    assert page.phone.listen() == "1"


def test_silence_and_hang_up_are_different(monkeypatch):
    monkeypatch.setattr(web, "SILENCE_SECONDS", 0.25)
    page = Page([ANSWER], [bytes(3200)] * 3, [HANG_UP])
    page.dial()
    assert page.phone.listen() is None and page.phone.connected
    assert page.phone.listen() is None and not page.phone.connected
    assert page.sent == ["ring", "listen", "heard", "listen"]


def test_voice_without_words_is_not_silence(hears):
    hears("")
    page = Page([ANSWER], [TALK, TALK])
    page.dial()
    assert page.phone.listen() == ""


def test_hanging_up_while_the_agent_talks_frees_it_at_once():
    page = Page([ANSWER])
    page.dial()
    threading.Timer(0.05, page.phone.receive, [HANG_UP]).start()
    page.say("A long sentence")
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


def test_whole_call_through_the_page(fake_model, hears, monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    fake_model({"ok": ALL})
    hears("ok")
    seen, replies = [], iter(["Press 1", "speak"])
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
                if next(replies) == "Press 1":
                    page.send_json({"type": "key", "turn": turn, "key": "1"})
                else:
                    page.send_bytes(TALK)
                    page.send_bytes(TALK)
            elif message.get("decision"):
                decision = message["decision"]
    assert (decision["action"], decision["outcome"]) == ("keep", "confirmed")
    assert "error" not in seen and seen[:2] == ["hello", "board"]
    assert db.get_visit(2)["language"] == "en"  # the page's choice replaced Hindi


@pytest.mark.parametrize("line, shown", [({"text": "confirm"}, ""), ({"text": "हाँ", "english": "yes"}, "yes")])
def test_only_another_language_gets_a_translation(line, shown):
    sent = []
    web.Session(sent.append)._show_step("calling_agent", {"heard": None, "transcript": [{"who": "customer", **line}]})
    assert sent[0]["english"] == shown


@pytest.mark.parametrize("tracing, words", [(False, "no internet"), (True, "traces go to LangSmith")])
def test_the_page_says_if_something_leaves_the_device(monkeypatch, tracing, words):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    monkeypatch.setattr(web, "tracing_is_enabled", lambda: tracing)
    with connect() as page:
        assert words in receive(page, "ready")["text"]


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


def test_stop_during_the_pause_means_nobody_else_is_called(monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    monkeypatch.setattr(web, "PAUSE_BETWEEN_CALLS", 5)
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


def test_closing_the_page_ends_the_call(monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    with connect() as page:
        page.send_json({"type": "start", "visits": [1, 2], "language": None, "waiting": True, "fresh": True})
        page.send_json({"type": "answer", "turn": receive(page, "ring")["turn"]})
        receive(page, "say")
    with web.ONE_CALL:  # free again as soon as the call has ended
        case = db.mongo().decisions.find().sort("_id", -1).limit(1).next()
    assert (case["visit_id"], case["outcome"], case["human"]) == (1, "hung_up", True)


def test_closing_the_page_while_it_rings_does_not_ring_again(monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    with connect() as page:
        page.send_json({"type": "start", "visits": [1, 2], "language": None, "waiting": True, "fresh": True})
        receive(page, "ring")
    assert web.ONE_CALL.acquire(timeout=5)  # a second ring would take 25 seconds
    web.ONE_CALL.release()


def test_choosing_a_language_says_hello_in_it(monkeypatch):
    monkeypatch.setattr(web, "warm_up", lambda: None)
    said = []
    monkeypatch.setattr(speech, "synthesize", lambda text, language: said.append((text, language)) or (b"wav", 0.1))
    with connect() as page:
        receive(page, "ready")
        page.send_json({"type": "greet", "language": "ta"})
        receive(page, "greeting")
    assert said == [("வணக்கம்", "ta")]
