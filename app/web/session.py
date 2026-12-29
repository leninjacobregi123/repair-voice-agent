"""One open page: it starts calls, and the page shows what each agent does while they run."""
import base64
import logging
import threading

from app import config
from app.agents.day_graph import run
from app.languages import LANGUAGES
from app.memory import give_back
from app.storage import db
from app.storage.seed import seed
from app.understanding import llm
from app.voice import speech
from app.web import phone as web_phone

log = logging.getLogger(__name__)
ONE_CALL = threading.Lock()  # two open pages share one database, so their calls take turns


class Session:
    """One open page. It starts calls and shows what the agents do while they run."""

    def __init__(self, send):
        self.send = send
        self.phone: web_phone.WebPhone | None = None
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
            self.stop.wait(web_phone.PAUSE_BETWEEN_CALLS)
        return not self.stop.is_set()

    def _next_phone(self, _customer_id: int) -> web_phone.WebPhone:
        self.phone = web_phone.WebPhone(self.send)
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
