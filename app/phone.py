"""The phone line. The agents only use these methods, so any kind of call can be plugged in:
scripted replies (tests), typing (console), a live voice call (web.py) or, later, a real phone number."""

HANG_UP = "<hangs up>"  # a scripted reply that ends the call


class Phone:
    connected = False

    def dial(self, visit: dict) -> bool:
        """Ring the customer. True if they answer, or if the call is already running."""
        self.connected = True
        return True

    def say(self, text: str) -> None:
        """Speak, and return when the customer has heard it."""

    def listen(self) -> str | None:
        """The key pressed or the words spoken. "" means a voice without clear words.
        None means silence, or a hang-up if `connected` is now False."""

    def hang_up(self) -> None:
        self.connected = False


class ScriptedPhone(Phone):
    """Plays back fixed replies. None means the customer does not pick up, or stays silent during the call."""

    def __init__(self, replies: list[str | None], echo: bool = False):
        self.replies = list(replies)
        self.echo = echo

    def dial(self, visit: dict) -> bool:
        if not self.connected and self.replies and self.replies[0] is None:
            self.replies.pop(0)
            self._print("(phone rings, nobody answers)")
            return False
        return super().dial(visit)

    def say(self, text: str) -> None:
        self._print(f"AGENT    : {text}")

    def listen(self) -> str | None:
        reply = self.replies.pop(0) if self.replies else None
        self._print(f"CUSTOMER : {reply or '(silence)'}")
        if reply == HANG_UP:
            self.connected = False
            return None
        return reply

    def _print(self, line: str) -> None:
        if self.echo:
            print("  " + line)


class ConsolePhone(Phone):
    """You type the customer's replies. Press Enter on an empty line for silence."""

    def say(self, text: str) -> None:
        print(f"  AGENT    : {text}")

    def listen(self) -> str | None:
        return input("  CUSTOMER : ").strip() or None
