"""Speech recognition: how expected words are found in the sound, and when the customer has finished."""
import numpy as np
import pytest

from app.languages import LANGUAGES
from app.voice import downloads, hearing

PIECES = ["▁", "s", "m", "o", "k", "e", "f", "r", "▁s", "▁sm", "ok", "oke", "▁f", "re", "ree", "<blk>"]
NUMBERS = {piece: number for number, piece in enumerate(PIECES)}
BLANK = len(PIECES) - 1


@pytest.fixture(autouse=True)
def fresh_data():
    """No database needed here."""


def sound(*moments: str | dict) -> np.ndarray:
    """What the model returns: for every moment how likely each piece is. 0 is the best one, all others are -9."""
    fits = np.full((len(moments), len(PIECES)), -9.0)
    for moment, likely in enumerate(moments):
        for piece, fit in ({likely: 0} if isinstance(likely, str) else likely).items():
            fits[moment, NUMBERS[piece]] = fit
    return fits


def test_reading_joins_repeated_pieces_but_not_over_a_pause():
    assert hearing._read(sound("▁sm", "▁sm", "<blk>", "oke", "oke"), PIECES) == " smoke"
    assert hearing._read(sound("▁f", "re", "<blk>", "e"), PIECES) == " free"


def test_a_word_is_cut_into_the_pieces_of_the_model():
    assert [PIECES[number] for number in hearing._cut("smoke", NUMBERS)] == ["▁sm", "oke"]
    assert hearing._cut("zebra", NUMBERS) is None  # the model does not know these letters


def find(fits: np.ndarray, *words: str) -> list[tuple]:
    return hearing._find(fits, NUMBERS, list(words))


def test_words_are_found_where_they_were_said():
    fits = sound("▁f", "ree", "<blk>", "▁sm", "<blk>", "oke", "<blk>")
    assert find(fits, "smoke", "free", "zebra") == [("smoke", 0, 3, 5), ("free", 0, 0, 1)]


def test_a_misheard_word_still_fits_the_sound():
    """The model wrote "sfoke", but at that moment "sm" was almost as likely."""
    fits = sound("▁f", {"▁s": 0, "▁sm": -2}, "oke")
    assert hearing._read(fits, PIECES) == " f soke"
    assert find(fits, "smoke") == [("smoke", -2, 1, 2)]
    assert find(sound("▁f", "ree", "ree"), "smoke")[0][1] < hearing.FIT


def test_a_menu_word_must_fit_clearly_better_than_the_others():
    hints = {"confirm": ["smoke"], "cancel": ["free"]}
    clear = sound({"▁s": 0, "▁sm": -1}, "oke")
    unclear = sound({"▁sm": -1, "▁f": 0}, {"oke": 0, "ree": -1})
    other = sound("▁s", "o", "m", "e", "r", "e", "s", "o")
    assert hearing._expected_word(clear, NUMBERS, hints) == "smoke"
    assert hearing._expected_word(unclear, NUMBERS, hints) == ""  # better to ask again than to guess
    assert hearing._expected_word(other, NUMBERS, hints) is None


needs_the_models = pytest.mark.skipif(not downloads.installed("en"), reason="the models are not downloaded")


def listen_to(reply: str) -> tuple[hearing.Ear, list[str]]:
    """The computer customer speaks, and the ear listens piece by piece."""
    from app.evaluation.computer_voice import recording

    voice, second = recording(reply, "en"), 2 * hearing.RATE
    ear = hearing.Ear()
    return ear, [ear.add(voice[start:start + second // 10]) for start in range(0, len(voice), second // 10)]


@needs_the_models
def test_a_spoken_reply():
    """The ear notices the end, and the words arrive."""
    ear, states = listen_to("There is a burning smell from the fridge.")
    assert list(dict.fromkeys(states)) == ["waiting", "speaking", "finished"]
    assert "burning smell" in hearing.transcribe(ear.reply(), "en").lower()


@needs_the_models
@pytest.mark.parametrize("menu, replies", [(True, 2), (False, 1)])
def test_a_pause_to_think_does_not_end_a_free_reply(menu, replies):
    """One second of quiet between "two" and "to four" ends the turn at the menu, but not after an open question."""
    from app.evaluation.computer_voice import recording

    start, end = (np.frombuffer(recording(words, "en"), np.int16) for words in ("Between two,", "and four."))
    sound = np.concatenate([start[:-int(1.7 * hearing.RATE)], end])
    found, ear = 0, hearing.Ear(menu)
    for block in range(0, len(sound), 1600):
        if ear.add(sound[block:block + 1600].tobytes()) == "finished":
            found, ear = found + 1, hearing.Ear(menu)
    assert found == replies


@needs_the_models
@pytest.mark.parametrize("reply, ends_call", [
    ("Actually, I will not be home.", True), ("I will be home tomorrow.", False),
    ("Do not call me again.", True), ("Please call me again.", False),
])
def test_a_phrase_that_ends_the_call_is_not_heard_in_its_opposite(reply, ends_call):
    words = hearing.transcribe(listen_to(reply)[0].reply(), "en").lower()
    assert any(phrase in words for phrase in LANGUAGES["en"]["ends_call"]) == ends_call, words


@needs_the_models
def test_silence_is_not_a_reply():
    quiet = np.random.default_rng(2).normal(0, 60, 5 * hearing.RATE).astype(np.int16)
    assert hearing.Ear().add(quiet.tobytes()) == "waiting"
