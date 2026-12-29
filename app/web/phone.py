"""The customer's phone on the page. The agents use it like any other Phone: dial(), say(), listen(), hang_up().

The page rings, plays the agent's voice, and sends back key presses and the sound of the microphone.
"""
import base64
import queue
import threading
import time

from app.phone import Phone
from app.voice import hearing, speech

RING_SECONDS = 25
SILENCE_SECONDS = 9        # this long without a word counts as silence
MAX_TURN_SECONDS = 120     # safety limit in case the page never answers
PAUSE_BETWEEN_CALLS = 2.5  # before the phone rings again


class WebPhone(Phone):
    """One live call. It runs in the graph's thread; messages from the page arrive through `inbox`."""

    def __init__(self, send):
        self.send = send
        self.inbox = queue.Queue()
        self.turn = 0
        self.key = None         # pressed while the agent was still talking
        self.keys = []          # what the keys 1, 2, 3 mean at the moment
        self.page_open = True

    def receive(self, message: dict) -> None:
        """Called by the server for every message from the page."""
        if message["type"] == "hangup":
            self.connected = False
        self.inbox.put(message)

    def close(self) -> None:
        """The page is gone, so do not ring it again."""
        self.page_open = False
        self.receive({"type": "hangup"})

    def hear(self, sound: bytes) -> None:
        """Called by the server for every piece of sound, ten times a second while the customer may speak."""
        self.inbox.put({"type": "sound", "sound": sound, "turn": self.turn})

    def dial(self, visit: dict, first_words: str) -> bool:
        if not self.connected and self.page_open:
            if self.turn:  # nobody answered the first time
                time.sleep(PAUSE_BETWEEN_CALLS)
            self.language = visit["language"]
            for prepare, *args in ((speech.synthesize, first_words, self.language), (hearing.load, self.language)):
                threading.Thread(target=prepare, args=args, daemon=True).start()  # ready before the customer answers
            self._tell("ring", name=visit["name"], appliance=visit["appliance"], language=self.language,
                       customer=visit["customer_id"])
            self.connected = self._wait({"answer", "decline"}, RING_SECONDS)["type"] == "answer"
            if not self.connected:
                self._tell("missed")
        return self.connected

    def say(self, text: str, english: str, keys: list[str]) -> None:
        self.keys = keys
        if self.key:
            return  # the customer has already pressed a key, so stop talking
        audio, seconds = speech.synthesize(text, self.language)
        self._tell("say", text=text, english=english if english != text else "", keys=keys,
                   audio=base64.b64encode(audio).decode())
        self.key = self._wait({"spoken", "key"}, seconds + 15).get("key")

    def listen(self, hints: dict[str, list[str]] | None = None) -> str | None:
        if self.key:
            key, self.key = self.key, None
            return key
        self._tell("listen", language=self.language, seconds=SILENCE_SECONDS, keys=self.keys)
        ear = hearing.Ear(menu=bool(hints))
        while ear.state != "finished":
            message = self._wait({"sound", "key"}, MAX_TURN_SECONDS)
            if message["type"] != "sound":
                return message.get("key")  # None if the customer hung up
            if ear.add(message["sound"]) == "waiting" and ear.seconds() > SILENCE_SECONDS:
                self._tell("heard", text=None)
                return None
        start = time.monotonic()
        words = hearing.transcribe(ear.reply(), self.language, hints)
        self._tell("heard", text=words, seconds=round(time.monotonic() - start, 2))
        return words

    def hang_up(self) -> None:
        if self.connected:
            self.connected = False
            self._tell("hangup")

    def _tell(self, type: str, **data) -> None:
        self.turn += 1
        self.send({"type": type, "turn": self.turn, **data})

    def _wait(self, types: set[str], seconds: float) -> dict:
        """The page's answer to our latest message. Late answers to earlier messages are dropped."""
        deadline = time.monotonic() + seconds
        while (left := deadline - time.monotonic()) > 0:
            try:
                message = self.inbox.get(timeout=left)
            except queue.Empty:
                break
            if message["type"] == "hangup":
                return message
            if message["type"] in types and message.get("turn") == self.turn:
                return message
        return {"type": "timeout"}
