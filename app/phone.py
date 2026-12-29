"""The phone line. The agents only use these methods, so any kind of call can be plugged in:
scripted replies (tests), typing (console), a live voice call (web/phone.py) or, later, a real phone number."""

HANG_UP = "<hangs up>"  # a scripted reply that ends the call


class Phone:
    connected = False

    def dial(self, visit: dict, first_words: str) -> bool:
        """Ring the customer. True if they answer, or if the call is already running.
        A slow device can prepare the first words while the phone rings."""
        self.connected = True
        return True

    def say(self, text: str, english: str, keys: list[str]) -> None:
        """Speak, and return when the customer has heard it. `keys` are the labels of the keys 1, 2, 3..."""

    def listen(self, hints: dict[str, list[str]] | None = None) -> str | None:
        """The key pressed or the words spoken. "" means a voice without clear words.
        None means silence, or a hang-up if `connected` is now False. `hints` are the words to expect at a menu."""

    def hang_up(self) -> None:
        self.connected = False


class ConsolePhone(Phone):
    """You type the customer's replies. Press Enter on an empty line for silence."""

    def say(self, text: str, english: str, keys: list[str]) -> None:
        self.show("AGENT", text)
        if english != text:
            self.show("", f"({english})")

    def listen(self, hints: dict[str, list[str]] | None = None) -> str | None:
        return input("  CUSTOMER : ").strip() or None

    def show(self, who: str, line: str) -> None:
        print(f"  {who:<9}{':' if who else ' '} {line}")


class ScriptedPhone(ConsolePhone):
    """Plays back fixed replies. None means the customer does not pick up, or stays silent during the call."""

    def __init__(self, replies: list[str | None], echo: bool = False):
        self.replies = list(replies)
        self.echo = echo

    def dial(self, visit: dict, first_words: str) -> bool:
        if not self.connected and self.replies and self.replies[0] is None:
            self.replies.pop(0)
            self.show("", "(phone rings, nobody answers)")
            return False
        return super().dial(visit, first_words)

    def listen(self, hints: dict[str, list[str]] | None = None) -> str | None:
        reply = self.replies.pop(0) if self.replies else None
        self.show("CUSTOMER", reply or "(silence)")
        if reply == HANG_UP:
            self.connected = False
            return None
        return reply

    def show(self, who: str, line: str) -> None:
        if self.echo:
            super().show(who, line)
