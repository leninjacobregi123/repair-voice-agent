"""Speech recognition on this device. One small model per language, run with ONNX Runtime.

`Ear` collects the sound of one reply and notices when the customer has finished. `transcribe` turns it into text.
"""
import threading
from functools import lru_cache

import numpy as np

from app.languages import LANGUAGES
from app.voice.downloads import DETECTOR, model_file, session

LOADING = threading.Lock()
LOADED = {}                  # language: model. Only one at a time, because a small device has no room for more
RATE = 16000                 # samples a second
BLOCK, CONTEXT = 512, 64     # the speech detector reads blocks of 32 ms, with a little of the block before
PAUSE_SECONDS = 1.2          # this much quiet after speech means that the customer has finished: people stop to think
MENU_PAUSE_SECONDS = 0.8     # the same at the menu, where a reply is only a word or two
LONGEST_REPLY = 30           # seconds
BEFORE, AFTER = 0.15, 0.2    # seconds of sound to keep around the words, because the detector starts a little late
SILENCE = 0.2                # seconds of perfect silence around that: with room noise there, first words got lost
FIT = -5                     # how well a danger word, or a phrase like "not at home", must fit the sound: 0 is as good as
                             # what the model heard itself. "I am at home" reaches only -10 for "not at home".
MENU_FIT = -15               # the same for the words of the menu, which are short and hard to hear
LEAD = 5                     # how much better a menu word must fit than all words that mean something else


@lru_cache
def _detector():
    return session(model_file(*DETECTOR))


class Ear:
    """Listens to one reply. `state` goes from "waiting" to "speaking" to "finished"."""

    def __init__(self, menu: bool = False):
        self.pause = MENU_PAUSE_SECONDS if menu else PAUSE_SECONDS
        self.memory = np.zeros((2, 1, 128), np.float32)
        self.sound = np.zeros(CONTEXT, np.float32)
        self.read = CONTEXT                  # samples the detector has seen
        self.first = self.last = None        # where speech was first and last heard
        self.state = "waiting"

    def add(self, piece: bytes) -> str:
        """Take the next 16 bit samples and return the new state."""
        self.sound = np.append(self.sound, np.frombuffer(piece, np.int16).astype(np.float32) / 32768)
        while self.read + BLOCK <= len(self.sound):
            block = self.sound[None, self.read - CONTEXT:self.read + BLOCK]
            self.read += BLOCK
            speech, self.memory = _detector().run(
                None, {"input": block, "state": self.memory, "sr": np.array(RATE, np.int64)})
            if speech[0, 0] > (0.35 if self.state == "speaking" else 0.5):
                self.first = self.first or self.read
                self.last, self.state = self.read, "speaking"
        if self.state == "speaking":
            quiet, length = self.read - self.last, self.read - self.first
            if quiet > self.pause * RATE or length > LONGEST_REPLY * RATE:
                self.state = "finished"
        return self.state

    def seconds(self) -> float:
        return (len(self.sound) - CONTEXT) / RATE

    def reply(self) -> np.ndarray:
        """The sound from just before the first word to just after the last one."""
        start = self.first - BLOCK - int(BEFORE * RATE)
        return np.pad(self.sound[max(0, start):self.last + int(AFTER * RATE)], int(SILENCE * RATE))


# ---------- From sound to text ----------
@lru_cache
def _tone_filters() -> np.ndarray:
    """80 overlapping filters, narrow for low tones and wide for high ones, like the human ear (the Mel scale)."""
    def hertz(mel):
        return np.where(mel < 15, mel * 200 / 3, 1000 * np.exp((mel - 15) * np.log(6.4) / 27))
    highest = 15 + np.log(RATE / 2 / 1000) * 27 / np.log(6.4)
    edges = hertz(np.linspace(0, highest, 82))
    tones = np.linspace(0, RATE / 2, 257)
    rise = (tones[:, None] - edges[:-2]) / (edges[1:-1] - edges[:-2])
    fall = (edges[2:] - tones[:, None]) / (edges[2:] - edges[1:-1])
    return np.maximum(0, np.minimum(rise, fall)) * 2 / (edges[2:] - edges[:-2])


def _picture(sound: np.ndarray) -> np.ndarray:
    """How loud each of the 80 tones is, 100 times a second. This is what the model looks at."""
    sound = np.append(sound[:1], sound[1:] - 0.97 * sound[:-1])  # make high tones as loud as low ones
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(sound, 256), 512)[::160]
    window = np.pad(np.hanning(400), 56)
    loudness = np.abs(np.fft.rfft(frames * window)) ** 2
    tones = np.log(loudness @ _tone_filters() + 2 ** -24).T
    return (tones - tones.mean(1, keepdims=True)) / (tones.std(1, ddof=1, keepdims=True) + 1e-5)


def _model(language: str) -> tuple:
    """The model, the pieces of words that it can write, and the number of each piece."""
    repo, model, vocabulary = LANGUAGES[language]["models"]["hearing"]
    pieces = [line.rsplit(" ", 1)[0] for line in model_file(repo, vocabulary).read_text().splitlines()]
    numbers = {piece: number for number, piece in reversed(list(enumerate(pieces)))}  # if listed twice, the first counts
    return session(model_file(repo, model)), pieces, numbers


def load(language: str) -> tuple:
    with LOADING:  # a model that is being loaded while the phone rings must not be loaded twice
        if language not in LOADED:
            LOADED.clear()
            LOADED[language] = _model(language)
        return LOADED[language]


def transcribe(sound: np.ndarray, language: str, hints: dict[str, list[str]] | None = None) -> str:
    """The words, in the script of the language.

    A small model mishears short words, so we also ask it about the words that matter: how well do they fit the sound?
    `hints` are the words we expect for each choice of a menu. Danger words and the phrases that end a call are always checked.
    """
    model, pieces, numbers = load(language)
    picture = _picture(sound)[None].astype(np.float32)
    scores = model.run(None, {"audio_signal": picture, "length": np.array([picture.shape[2]], np.int64)})[0][0]
    fits = scores - scores.max(1, keepdims=True)  # for every moment and piece of a word: 0 is the best piece
    if hints and (word := _expected_word(fits, numbers, hints)) is not None:
        return word
    heard = _read(fits, pieces)
    for kind in ("danger", "ends_call"):
        found = _find(fits, numbers, LANGUAGES[language][kind])
        words, fit, first, last = max(found, key=lambda word: word[1], default=("", -np.inf, 0, 0))
        if fit > FIT and words not in heard.lower():
            return " ".join(f"{_read(fits[:first], pieces)} {words}{_read(fits[last + 1:], pieces)}".split())
    return heard.strip()


def _read(fits: np.ndarray, pieces: list[str]) -> str:
    """The best piece at every moment. Repeated pieces count once, and "blank" pieces are the pauses between them.
    The text starts with a space if a new word starts there."""
    best, blank = fits.argmax(1), len(pieces) - 1
    kept = [pieces[p] for p, before in zip(best, [blank, *best]) if p not in (blank, before)]
    return "".join(p for p in kept if not p.startswith("<")).replace("▁", " ")


def _expected_word(fits: np.ndarray, numbers: dict[str, int], hints: dict[str, list[str]]) -> str | None:
    """The expected word that was said, "" if it could be either of two choices, or None if it was something else."""
    pauses = np.pad(fits[:, -1].cumsum(), (1, 0))  # the last piece is the pause
    best = []
    for words in hints.values():
        found = [(fit + pauses[first] + pauses[-1] - pauses[last + 1], word)  # nothing else was said before or after it
                 for word, fit, first, last in _find(fits, numbers, words)]
        best.append(max(found, default=(-np.inf, "")))
    (fit, word), (second, _) = sorted(best, reverse=True)[:2]
    if fit < MENU_FIT:
        return None
    return word if fit - second > LEAD else ""


def _cut(word: str, numbers: dict[str, int]) -> list[int] | None:
    """The word as pieces of the model: join the two neighbours that come first in the model's list, again and again.
    None if the model does not know one of the letters."""
    cut = ["▁", *word.replace(" ", "▁")]
    while pairs := [(numbers[a + b], i) for i, (a, b) in enumerate(zip(cut, cut[1:])) if a + b in numbers]:
        _, i = min(pairs)
        cut[i:i + 2] = [cut[i] + cut[i + 1]]
    return [numbers[piece] for piece in cut] if all(piece in numbers for piece in cut) else None


def _find(fits: np.ndarray, numbers: dict[str, int], words: list[str]) -> list[tuple[str, float, int, int]]:
    """Where each word fits the sound best: (word, fit, first moment, last moment). A fit of 0 is as good as what the
    model hears itself.

    Goes through the sound once and remembers, for every piece of every word, the best way to have come that far.
    """
    spellings = [(word, spelling) for word in words for spelling in dict.fromkeys((word, word.capitalize()))]
    cuts = [(word, cut) for word, spelling in spellings if (cut := _cut(spelling, numbers))]
    if not cuts:
        return []
    path = np.full((len(cuts), 2 * max(len(cut) for _, cut in cuts) - 1), fits.shape[1] - 1)
    for row, (_, cut) in zip(path, cuts):
        row[:2 * len(cut) - 1:2] = cut                 # piece, pause, piece, pause, piece
    direct = np.zeros(path.shape, bool)
    direct[:, 2::2] = path[:, 2::2] != path[:, :-2:2]  # two different pieces may follow each other without a pause
    rows, ends = np.arange(len(cuts)), np.array([2 * len(cut) - 2 for _, cut in cuts])

    def before(values: np.ndarray, steps: int, first: float) -> np.ndarray:
        return np.pad(values, ((0, 0), (steps, 0)), constant_values=first)[:, :-steps]

    far, since = np.full(path.shape, -np.inf), np.zeros(path.shape, int)
    best = [(-np.inf, 0, 0)] * len(cuts)
    for moment, fit in enumerate(fits[:, path]):
        ways = np.array([far, before(far, 1, 0),       # stay, or go one step on; a word may start at any moment
                         np.where(direct, before(far, 2, -np.inf), -np.inf)])
        starts = np.array([since, before(since, 1, moment), before(since, 2, 0)])
        way = ways.argmax(0)[None]
        far = np.take_along_axis(ways, way, 0)[0] + fit
        since = np.take_along_axis(starts, way, 0)[0]
        best = [max(b, (float(end), int(start), moment), key=lambda x: x[0])
                for b, end, start in zip(best, far[rows, ends], since[rows, ends])]
    return [(word, *b) for (word, _), b in zip(cuts, best)]
