"""Everything that depends on the customer's language. There is one file per language in data/languages.

What the agent says is fixed text, so it can never promise something wrong. To add a language, add a file.
"""
import json
import re
import unicodedata

from app import config

LANGUAGES = {path.stem: json.loads(path.read_text())
             for path in sorted((config.ROOT / "data" / "languages").glob("*.json"))}


def text(key: str, language: str, **values) -> str:
    """One of the agent's sentences or FAQ answers. Names, appliances and slots are put into the language too."""
    pack = LANGUAGES[language]
    words = {"name": pack["names"], "appliance": pack["appliances"], "slot": pack["slots"]}
    filled = {}
    for kind, value in values.items():
        if kind == "slots":
            filled[kind] = pack["or"].join(pack["slots"][slot] for slot in value)
        else:
            filled[kind] = words[kind].get(value, value)
    return {**pack["say"], **pack["faq"]}[key].format(**filled)


def plain(words: str) -> str:
    """Lower case, no punctuation, and one way to write each letter, so that words can be compared."""
    words = unicodedata.normalize("NFC", words.lower()).replace("\u200c", "").replace("\u200d", "")
    return " ".join(re.split(r"[\s.,;:!?।؟،۔\"-]+", words)).strip()


def devanagari(words: str) -> str:
    """The same words in the letters of Hindi. Unicode lists the letters of most Indian scripts in the same order, 128 places
    apart, so this is a plain shift. The last 16 places are special to each script and stay."""
    words = unicodedata.normalize("NFC", words).replace("\u200c", "").replace("\u200d", "")
    return "".join(chr(0x900 + ord(c) % 0x80) if 0x980 <= ord(c) < 0xD80 and ord(c) % 0x80 < 0x70 else c for c in words)


def menu_choice(reply: str, language: str) -> str | None:
    """confirm, cancel or reschedule, if the reply holds nothing but one choice. "Don't cancel" holds more."""
    menu = LANGUAGES[language]["menu"]
    choices = {choice: [plain(word) for word in menu[choice]] for choice in ("confirm", "cancel", "reschedule")}
    for choice, options in choices.items():
        if plain(reply) in options:
            return choice
    reply = f" {plain(reply)} "
    for filler in menu["filler"]:  # such as "please"
        reply = reply.replace(f" {plain(filler)} ", " ")
    words = set(reply.split())
    chosen = {choice for choice, options in choices.items() if words & set(options)}
    return chosen.pop() if len(chosen) == 1 and words <= {word for options in choices.values() for word in options} else None


def menu_words(language: str) -> dict[str, list[str]]:
    """What a customer may say for each choice of the menu. The recogniser listens for these words. It also needs the
    short words that are no choice, such as "what?", or it would take them for one."""
    return {choice: [plain(word) for word in words if not word.isdigit()]
            for choice, words in LANGUAGES[language]["menu"].items() if choice != "filler"}


def names_danger(reply: str, language: str) -> bool:
    """True if a word of the reply starts with one of the language's danger words, such as "smoke". The recognisers for Indian
    languages sometimes leave out a space, so there a danger of two words may also start inside a word."""
    reply = f" {plain(reply)}"
    dangers = [plain(danger) for danger in LANGUAGES[language]["danger"]]
    return any(f" {danger}" in reply or " " in danger and language != "en" and danger in reply for danger in dangers)
