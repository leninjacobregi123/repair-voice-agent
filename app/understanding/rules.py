"""What plain code reads from a reply: danger words, times, menu words and days.

The text is English here: a reply in another language is translated first. Danger words and menu words
of every language are also searched in the original text, so a bad translation cannot hide them.
"""
import re
from datetime import date, timedelta

from app import languages

# ---------- Safety: must work even if everything else fails ----------
DANGER = re.compile(
    r"\bburn(?:ing|t|ed)\b|\bsmok(?:e|ing)|\bsmou?lder|\bspark(?:s|ing|ed)?\b|\bshock(?:s|ed|ing)?\b|\bjolt|\bflames?\b|\bexplo(?:d|s)|\bblast"
    r"|\bshort[- ]circuit|\bcurrent\b.{0,25}\b(?:body|touch)|\b(?:touch|feel|felt)\w*\b.{0,25}\bcurrent\b"  # "no current" is harmless
    # Gas that gets out is a danger. Gas that is low or finished is an everyday problem of an air conditioner.
    r"|\bgas\b.{0,20}\b(?:leak|escap|smell|odou?r|spread|flow|burst|broke|(?:com|go)(?:e|es|ing) (?:out|from)|came (?:out|from))"
    r"|\b(?:leak|escap|smell|odou?r)\w*.{0,16}\bgas\b"
    r"|\b(?:on|caught|catch(?:es|ing)?) fire\b"
    r"|\bfire\b(?! (?:station|brigade|department|service|office|temple|is not cool))"  # the translator may say "fire" for "it"
    r"|\bjalne|\bjal rah|\bjali hui|\bdhu[av]|\bchingari|\bcurrent (?:lag|maar)|\bjhatka lag|\baag lag"  # Hindi in Latin letters
)
# Nobody calls to report that something does not burn. In some languages a lamp that stays off "is not burning", and
# in others "the clothes don't get washed" sounds like "the clothes don't smoke".
HARMLESS = re.compile(r"\b(?:the )?\w+ (?:is|are|was|do|does|did)(?: not|n't) (?:burn|smok)\w*|\bnahin? jal rah")


def is_dangerous(english: str, original: str = "", language: str = "en") -> bool:
    english = english.lower()
    if HARMLESS.search(english):
        english, original = HARMLESS.sub("", english), ""  # the rest of the sentence still counts
    return bool(DANGER.search(english)) or languages.names_danger(original, language)


# ---------- Times ----------
HOUR_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fourth": 4, "sixth": 6, "ninth": 9, "eleventh": 11,
}
AM_PM = r"[ap]\.? ?m\b\.?"
HOUR = rf"\b(?<!\d:)(?<!\d : )(\d{{1,2}}|{'|'.join(HOUR_WORDS)})(?=\b|{AM_PM})"  # also the 11 in "11am", but not the 00 in "9:00"
NUMBER = rf"(?:\d+|{'|'.join(HOUR_WORDS)})\b"
HOUSE_NUMBER = re.compile(rf"\bnumber (?:is )?(?:(?:{NUMBER}|to\b)[ ,]*)+")  # "house number two four" is no time
AFTER_HOUR = rf"(?: ?: ?00)?\s*(?:{AM_PM}|o'? ?clock|hours?)?\s*(?:in the (?:morning|afternoon|evening)|at noon)?\s*"
TIME_RANGE = re.compile(rf"{HOUR}{AFTER_HOUR}(?:-|–|to|till|until|and|se)\s*{HOUR}", re.IGNORECASE)
TIME_PHRASE = re.compile(rf"(?:\b(?:and|please|come|from|between|at|by|in) )*{TIME_RANGE.pattern}(?:\s*(?:: ?00|o'? ?clock|hours?|{AM_PM}))*",
                         re.IGNORECASE)  # with the small words around it
HOURS_TO_SLOT = {(9, 11): "09-11", (11, 1): "11-13", (11, 13): "11-13", (2, 4): "14-16",
                 (14, 16): "14-16", (4, 6): "16-18", (16, 18): "16-18"}


def _hour(word: str) -> int:
    return HOUR_WORDS.get(word.lower()) or int(word)


def exact_slot(english: str) -> str | None:
    """The slot whose start and end are both named, or None if there is not exactly one."""
    pairs = {(_hour(a), _hour(b)) for a, b in TIME_RANGE.findall(english)}
    slots = {HOURS_TO_SLOT[p] for p in pairs if p in HOURS_TO_SLOT}
    return slots.pop() if len(slots) == 1 else None


def names_hour_in(english: str, slot: str) -> bool:
    """True if the customer said an hour inside the slot. Stops the LLM from inventing a time."""
    start, end = map(int, slot.split("-"))
    hours = {_hour(h) for h in re.findall(HOUR, english.lower())}
    return any(start <= h <= end or start <= h + 12 <= end for h in hours)


PART_OF_DAY = {"09-11": r"\bmorning", "11-13": r"\bnoon\b|midday", "14-16": r"afternoon", "16-18": r"evening"}
POSITION = {r"\bfirst\b": 0, r"\bsecond\b": 1, r"\bthird\b": 2, r"\blast\b": -1}
UNSURE = re.compile(r"may ?be|some ?time|any ?time|whenever|not sure|for sure|don'?t know|do not know|never know|"
                    r"no idea|perhaps|depends")
NEGATION = re.compile(r"\bnot?\b|n't\b")
ONE_OCLOCK = re.compile(rf"\b(?:at|by|around|after|before|until|till) one\b|\bone\s*(?:o'? ?clock|{AM_PM})")


def chosen_from_offer(english: str, offered: list[str]) -> str | None:
    """ "The evening one", "the first one" or "five", but only if it fits exactly one slot we just offered."""
    english = HOUSE_NUMBER.sub("", english.lower())
    if not offered or UNSURE.search(english) or NEGATION.search(english):
        return None
    hours = {_hour(hour) for hour in re.findall(HOUR, english)}
    both_ends = {slot for ends, slot in HOURS_TO_SLOT.items() if hours >= set(ends)}
    if both_ends:  # "after two, before four" is as clear as "two to four"
        return both_ends.pop() if len(both_ends) == 1 else None
    hits = {slot for slot in offered if re.search(PART_OF_DAY[slot], english)}
    hits |= {offered[place] for words, place in POSITION.items()
             if re.search(words, english) and -len(offered) <= place < len(offered)}
    if not ONE_OCLOCK.search(english):
        english = english.replace("one", "")  # "the evening one" names no hour
    if len(english.split()) <= 8 and re.search(HOUR, english):  # in a longer reply a number may belong to the address
        hits = {slot for slot in hits or offered if names_hour_in(english, slot)}  # "twelve in the afternoon" is not 2 to 4
    return hits.pop() if len(hits) == 1 else None


# ---------- Days ----------
OTHER_DAY = re.compile(r"day after tomorrow|next week|another day")
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def tomorrow_weekday() -> int:
    """Monday is 0."""
    return (date.today() + timedelta(days=1)).weekday()


def names_other_day(english: str) -> bool:
    """True if the customer names a day that is not tomorrow. We only schedule tomorrow."""
    english = english.lower()
    named = {day for day, name in enumerate(WEEKDAYS) if name in english}
    return bool(OTHER_DAY.search(english) or named - {tomorrow_weekday()})
