"""Live voice calls in the browser. Start with: python -m app live

The page (app/page) is the customer's phone. It rings, plays the agent's voice, and sends back key presses and
the sound of the microphone. WebPhone turns those messages into the dial(), say() and listen() that the agents use.
All speech recognition, translation and voices run here on the device, not in the browser or in the cloud.
"""
import asyncio
import base64
import json
import logging
import queue
import threading
import time
from contextlib import suppress
from functools import lru_cache
from urllib.parse import urlparse

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langsmith.utils import tracing_is_enabled

from app import config, db, downloads, hearing, llm, rag, scenarios, speech, translation, understanding
from app.languages import LANGUAGES
from app.main_graph import run
from app.memory import give_back
from app.phone import Phone
from app.seed import seed

log = logging.getLogger(__name__)
RING_SECONDS = 25
SILENCE_SECONDS = 9        # this long without a word counts as silence
MAX_TURN_SECONDS = 120     # safety limit in case the page never answers
PAUSE_BETWEEN_CALLS = 2.5  # before the phone rings again
ONE_CALL = threading.Lock()  # two open pages share one database, so their calls take turns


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


class Session:
    """One open page. It starts calls and shows what the agents do while they run."""

    def __init__(self, send):
        self.send = send
        self.phone: WebPhone | None = None
        self.running = False
        self.stop = threading.Event()

    def handle(self, message: dict) -> None:
        kind = message["type"]
        if kind == "start" and not self.running:
            self.running = True
            self.stop.clear()
            threading.Thread(target=self._run, args=(message,), daemon=True).start()
        elif kind == "stop":
            self.stop.set()
        elif kind == "reset" and not self.running:
            self._guard(self._reset)
        elif kind == "greet":
            self._guard(self._greet, message["language"])
        elif phone := self.phone:  # read once: the call's thread clears it when the call ends
            phone.receive(message)

    def hear(self, sound: bytes) -> None:
        if phone := self.phone:
            phone.hear(sound)

    def close(self) -> None:
        """The page is gone: end the call and make no more."""
        self.stop.set()
        if phone := self.phone:
            phone.close()

    def show_board(self) -> None:
        self.send({"type": "board", **db.board(), "human": db.human_cases()})

    def _greet(self, language: str) -> None:
        """Say hello in the language that was picked on the page."""
        audio, _ = speech.synthesize(LANGUAGES[language]["greeting"], language)
        self.send({"type": "greeting", "audio": base64.b64encode(audio).decode()})

    def _reset(self) -> None:
        if ONE_CALL.locked():
            self.send({"type": "error", "text": "Another open page is in a call. Reset the day when that one ends."})
            return
        seed()
        self.show_board()

    def _run(self, message: dict) -> None:
        if ONE_CALL.locked():
            self.send({"type": "error", "text": "Another open page is in a call. This call starts when that one ends."})
        with ONE_CALL:
            self._guard(self._call, message)
        self.running, self.phone = False, None
        give_back()
        self._guard(self.show_board)
        self.send({"type": "done"})

    def _call(self, message: dict) -> None:
        if config.BRAIN == "llm":
            threading.Thread(target=llm.extract, args=("hello",), daemon=True).start()  # wake it while the phone rings
        if message.get("fresh"):
            seed()
        if message.get("language"):
            db.set_language(message["visits"][0], message["language"])
        self.show_board()
        run(message["visits"], self._next_phone, message["waiting"], "live-call",
            on_step=self._show_step, keep_going=self._keep_going)

    def _guard(self, action, *args) -> None:
        """Show a failure on the page instead of losing it in a thread."""
        try:
            action(*args)
        except Exception as error:
            log.exception("%s failed", action.__name__)
            self.send({"type": "error", "text": f"Something failed: {type(error).__name__}: {error}"})

    def _keep_going(self) -> bool:
        """Asked before each customer is chosen. The pause leaves time to read the decision or press Stop."""
        if self.phone:
            self.stop.wait(PAUSE_BETWEEN_CALLS)
        return not self.stop.is_set()

    def _next_phone(self, _customer_id: int) -> WebPhone:
        self.phone = WebPhone(self.send)
        return self.phone

    def _show_step(self, node: str, update: dict) -> None:
        """Runs after every graph node, so the page can show which agent did what."""
        step = {"type": "step", "node": node}
        if node == "understand" and update.get("extractions"):
            step["json"] = update["extractions"][-1]["json"]
        elif node in ("calling_agent", "detail_agent") and update.get("transcript"):
            step["english"] = update["transcript"][-1].get("english", "")  # what the customer said last
        elif node == "answer_question":
            step["answered"] = "open_question" not in update
        elif node == "decision_agent":
            step["decision"] = update["decision"]
        self.send(step)
        if node in ("check_details", "decision_agent", "human_handoff"):
            self.show_board()


# ---------- Server ----------
server = FastAPI()
server.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
CASES = [{"number": number, "title": title, "visit": visit, "steps": replies, "expected": expected}
         for number, (title, visit, replies, expected) in scenarios.CASES.items()]


@lru_cache
def warm_up() -> None:
    """Load the models once, so the first call is not slow."""
    hearing.Ear().add(bytes(2048))
    understanding.understand("hello")
    rag.find_answer("hello", "")
    if any("translation" in LANGUAGES[language]["models"] for language in _installed()):
        translation.load()
    give_back()


def _installed() -> list[str]:
    return [language for language in LANGUAGES if downloads.installed(language)]


def _languages() -> dict:
    """What the page needs to know about each language."""
    ready = _installed()
    return {code: {key: pack[key] for key in ("name", "english", "greeting", "screen", "cases")} | {"installed": code in ready}
            for code, pack in LANGUAGES.items()}


PAGE = config.ROOT / "app" / "page"
server.mount("/page", StaticFiles(directory=PAGE))


@server.middleware("http")
async def no_old_files(request, call_next):
    """The browser asks each time if a file has changed, so it never mixes an old page with a new app."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@server.get("/")
def page() -> FileResponse:
    return FileResponse(PAGE / "index.html")


@server.websocket("/ws")
async def connect(ws: WebSocket) -> None:
    if urlparse(ws.headers.get("origin", "")).netloc != ws.headers.get("host"):
        await ws.close(code=1008)  # another website must not be able to control this app
        return
    await ws.accept()
    loop, outbox = asyncio.get_running_loop(), asyncio.Queue()

    def send(message: dict) -> None:
        """Called from the agents' threads, which must not wait for the network."""
        with suppress(RuntimeError):  # the server has stopped
            loop.call_soon_threadsafe(outbox.put_nowait, message)

    async def deliver() -> None:
        with suppress(RuntimeError, WebSocketDisconnect):  # the page is gone, which the loop below notices too
            while True:
                await ws.send_json(await outbox.get())

    session = Session(send)
    tasks = [asyncio.create_task(deliver()), asyncio.create_task(asyncio.to_thread(_welcome, session))]
    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes"):
                session.hear(message["bytes"])
            else:
                await asyncio.to_thread(session.handle, json.loads(message["text"]))
    finally:  # always end the call, also when the server is stopping
        session.close()
        for task in tasks:
            task.cancel()


def _welcome(session: Session) -> None:
    try:
        db.create_tables()
        if not db.board()["visits"]:
            seed()  # first use, or the data is from an earlier day
        session.send({"type": "hello", "cases": CASES, "languages": _languages()})
        session.show_board()
        warm_up()
        internet = "traces go to LangSmith" if tracing_is_enabled() else "no internet"
        session.send({"type": "ready", "text": f"Runs on this device, {config.THREADS} cores, {internet}"})
    except Exception as error:
        log.exception("Start-up failed")
        session.send({"type": "error", "text": f"Not ready: {type(error).__name__}: {error}. "
                                               "Check that Docker is running, then reload."})


def serve() -> None:
    print(f"Open http://127.0.0.1:{config.PORT} in Google Chrome. Press Ctrl+C to stop.")
    uvicorn.run(server, host="127.0.0.1", port=config.PORT, log_level="warning")
