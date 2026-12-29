"""What code reads from a reply without the LLM: danger words, times, menu words and days.

These rules allow for typical speech recognition mistakes. In our tests "4 to 6" came back as "426"
and "जलने की बदबू" (burning smell) as "जलने के बदबु".
"""
import re
from datetime import date, timedelta

# ---------- Safety: must work even if the LLM is down ----------
DANGER = re.compile(
    r"burning|burnt smell|smok[ei]|spark|electric(?:al)? shock|got a shock|gas leak|on fire|caught fire"
    r"|jalne|jal rah|jali hui|dhu[av]|chingari|current (?:lag|maar)|jhatka lag"
    r"|जलने|जल रह|जली हुई|धुआं|धुआँ|धुंआ|चिंगारी|(?:करंट|करेंट)(?! नही)|झटका लग|आग लग"
    r"|बर्निंग|स्मोक|स्पार्क|शॉक लग|गैस लीक"
)
# In Hindi a lamp "burns" too: "fridge ki light nahi jal rahi" only means that the light is off.
# Only "not" and "also" may stand in between, because "light ka switch jal raha hai" is a real danger.
LAMP = re.compile(r"(?:light|batti|bulb|लाइट|बत्ती|बल्ब)(?:\s+(?:nahin?|bhi|नहीं|नही|भी))*\s+(?:jal rah|जल रह)")


def is_dangerous(text: str) -> bool:
    return bool(DANGER.search(LAMP.sub("", text.lower())))


# ---------- Times ----------
HOUR_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "chhe": 6, "nau": 9, "das": 10, "gyarah": 11,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "छे": 6, "नौ": 9, "दस": 10,
    "ग्यारह": 11, "बारह": 12,
}
LETTER = r"[\w\u0900-\u097F]"  # \w misses Hindi vowel signs, so "दो" would match inside "दोपहर"
HOUR = rf"(?<!{LETTER})(\d{{1,2}}|{'|'.join(HOUR_WORDS)})(?!{LETTER})"
AFTER_HOUR = r"(?::00)?\s*(?:[ap]\.?m\.?|o'?clock|baje|बजे)?\s*"
TIME_RANGE = re.compile(rf"{HOUR}{AFTER_HOUR}(?:-|to|till|and|se|aur|से|और)\s*{HOUR}")
RUN_TOGETHER = {"224": "2 to 4", "426": "4 to 6", "911": "9 to 11", "1121": "11 to 1"}
HOURS_TO_SLOT = {(9, 11): "09-11", (11, 1): "11-13", (11, 13): "11-13", (2, 4): "14-16",
                 (14, 16): "14-16", (4, 6): "16-18", (16, 18): "16-18"}


def _hour(word: str) -> int:
    return HOUR_WORDS.get(word) or int(word)


def exact_slot(text: str) -> str | None:
    """The slot whose start and end are both named, or None if there is not exactly one."""
    text = re.sub(r"\d+", lambda m: RUN_TOGETHER.get(m[0], m[0]), text.lower())
    pairs = {(_hour(a), _hour(b)) for a, b in TIME_RANGE.findall(text)}
    slots = {HOURS_TO_SLOT[p] for p in pairs if p in HOURS_TO_SLOT}
    return slots.pop() if len(slots) == 1 else None


def names_hour_in(text: str, slot: str) -> bool:
    """True if the customer said an hour inside the slot. Stops the LLM from inventing a time."""
    start, end = map(int, slot.split("-"))
    hours = {_hour(h) for h in re.findall(HOUR, text.lower())}
    return any(start <= h <= end or start <= h + 12 <= end for h in hours)


PART_OF_DAY = {"09-11": r"morning|subah|सुबह", "11-13": r"\bnoon\b|midday|दोपहर",
               "14-16": r"afternoon|dopahar|दोपहर", "16-18": r"evening|sha+m|शा?म"}
POSITION = {r"first|pehl|पहल": 0, r"second|d[ou]+sr|दूसर": 1, r"\blast\b|a+khri|आखिर": -1}
UNSURE = re.compile(r"may ?be|some ?time|any ?time|whenever|not sure|don'?t know|perhaps|sha+yad|kabhi"
                    r"|शायद|कभी|पता नहीं")
NEGATION = re.compile(r"\bnot?\b|n't\b|\bnahi|\bmat\b|नहीं|मत")


def chosen_from_offer(text: str, offered: list[str]) -> str | None:
    """ "The evening one" or "the first one", but only if it fits exactly one slot we just offered."""
    text = text.lower()
    if not offered or UNSURE.search(text) or NEGATION.search(text):
        return None
    hits = {slot for slot in offered if re.search(PART_OF_DAY[slot], text)}
    hits |= {offered[place] for words, place in POSITION.items()
             if re.search(words, text) and -len(offered) <= place < len(offered)}
    return hits.pop() if len(hits) == 1 else None


# ---------- Menu: people say "one" or "yes, confirm" instead of pressing a key ----------
MENU_WORDS = {
    "confirm": {"1", "one", "yes", "yeah", "ok", "okay", "confirm", "ek", "haan", "एक", "वन", "हां", "हाँ", "हा",
                "कन्फर्म", "कंफर्म", "पक्का"},
    "cancel": {"2", "two", "cancel", "दो", "टू", "कैंसिल", "कैंसल", "रद्द", "रदद"},
    "reschedule": {"3", "three", "teen", "reschedule", "change", "तीन", "थ्री", "रीशेड्यूल", "बदलना", "बदल", "बदलो"},
}
FILLER = set("please press number option it the my visit i want to time ji sir madam karo kar "
             "जी नंबर विज़िट विजिट समय टाइम मुझे करना करें करो करा कर है दबाएं".split())


def menu_choice(text: str) -> str | None:
    """The choice, if the reply holds nothing but one choice. Anything longer goes to the LLM."""
    text = text.lower().replace("कर दो", "").replace("कर दीजिए", "")  # here "दो" is "give", not "two"
    words = set(re.findall(LETTER + "+", text)) - FILLER
    hits = {choice for choice, options in MENU_WORDS.items() if words & options}
    known = set().union(*MENU_WORDS.values())
    return hits.pop() if len(hits) == 1 and words <= known else None


# ---------- Days ----------
OTHER_DAY = re.compile(r"day after tomorrow|next week|\bparso\b|agle hafte|परसों|अगले हफ्ते")
WEEKDAYS = [  # Monday first, like date.weekday()
    ("monday", "somvar", "सोमवार"), ("tuesday", "mangalvar", "मंगलवार"), ("wednesday", "budhvar", "बुधवार"),
    ("thursday", "guruvar", "गुरुवार"), ("friday", "shukravar", "शुक्रवार"),
    ("saturday", "shanivar", "शनिवार"), ("sunday", "ravivar", "रविवार"),
]


def tomorrow_weekday() -> int:
    """Monday is 0."""
    return (date.today() + timedelta(days=1)).weekday()


def names_other_day(text: str) -> bool:
    """True if the customer names a day that is not tomorrow. We only schedule tomorrow."""
    text = text.lower()
    named = {day for day, words in enumerate(WEEKDAYS) if any(w in text for w in words)}
    return bool(OTHER_DAY.search(text) or named - {tomorrow_weekday()})
