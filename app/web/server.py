"""The web server: the page, and one WebSocket for messages and sound. Start with: python -m app live

All speech recognition, translation and voices run here on the device, not in the browser or in the cloud.
"""
import asyncio
import json
import logging
from contextlib import suppress
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langsmith.utils import tracing_is_enabled

from app import config
from app.evaluation import scenarios
from app.languages import LANGUAGES
from app.memory import give_back
from app.storage import db
from app.storage.seed import seed
from app.understanding import brain, rag
from app.voice import downloads, hearing, translation
from app.web.session import Session

log = logging.getLogger(__name__)
server = FastAPI()
server.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
CASES = [{"number": number, "title": title, "visit": visit, "steps": replies, "expected": expected}
         for number, (title, visit, replies, expected) in scenarios.CASES.items()]


@lru_cache
def warm_up() -> None:
    """Load the models once, so the first call is not slow."""
    hearing.Ear().add(bytes(2048))
    brain.understand("hello")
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


PAGE = Path(__file__).parent / "page"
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
                                               "Check that both databases are running, then reload."})


def serve() -> None:
    print(f"Open http://127.0.0.1:{config.PORT} in Google Chrome. Press Ctrl+C to stop.")
    uvicorn.run(server, host=config.HOST, port=config.PORT, log_level="warning")
