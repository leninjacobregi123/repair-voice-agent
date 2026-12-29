"""Translation into English on this device, so that the agents only have to understand one language.

One small model (IndicTrans2 by AI4Bharat) reads all Indian languages.
"""
import threading
from functools import lru_cache

import numpy as np
from langsmith import traceable
from tokenizers import Tokenizer

from app.languages import LANGUAGES, devanagari, plain
from app.voice.downloads import TRANSLATOR, TRANSLATOR_FILES, model_file, session

START = STOP = 2  # the number of the word piece that starts and ends a translation
LONGEST = 80      # word pieces in one translation
LOADING = threading.Lock()


@lru_cache
def _load() -> tuple:
    """The encoder reads the sentence. The decoder writes the translation, one piece of a word at a time."""
    paths = {name: model_file(TRANSLATOR, name) for name in TRANSLATOR_FILES}  # the .data files hold the weights
    read, write = (Tokenizer.from_file(str(paths[name])) for name in ("tokenizer_src.json", "tokenizer_tgt.json"))
    encoder, later = session(paths["encoder_model.onnx"]), session(paths["decoder_with_past_model.onnx"])
    first = session(paths["decoder_model.onnx"], from_disk=True)  # only writes the first piece of each translation
    return encoder, first, later, read, write


def load() -> tuple:
    with LOADING:  # two calls at the same time must not load it twice
        return _load()


@traceable(name="translate")
def to_english(text: str, language: str) -> str:
    latin = text.isascii()  # English, or something typed in Latin letters, which the translator cannot read
    text = f" {text if latin else plain(text)} "  # plain: no commas, because speech has none either
    for word, clearer in LANGUAGES[language]["clearer"].items():  # words that are often heard or translated wrong
        text = text.replace(word, clearer)
    if latin or language == "en":
        return text.strip()
    encoder, first, later, read, write = load()
    source = LANGUAGES[language]["models"]["translation"]  # such as tam_Taml
    # The model reads most Indian scripts as Devanagari.
    pieces = np.array([read.encode(f"{source} eng_Latn {devanagari(text).strip(' ,')}").ids], np.int64)
    mask = np.ones_like(pieces)
    meaning = encoder.run(None, {"input_ids": pieces, "attention_mask": mask})[0]
    piece, written, past = START, [], {}
    while len(written) < LONGEST:
        decoder, given = (later, past) if past else (first, {"encoder_hidden_states": meaning})
        scores, *kept = decoder.run(None, {"input_ids": np.array([[piece]], np.int64),
                                           "encoder_attention_mask": mask, **given})
        names = [output.name.replace("present", "past_key_values") for output in decoder.get_outputs()[1:]]
        past |= zip(names, kept)  # what the decoder remembers of the pieces so far
        piece = int(scores[0, -1].argmax())
        if piece == STOP:
            break
        written.append(piece)
    english = write.decode(written).strip()
    for mark in ".,?!'":
        english = english.replace(f" {mark}", mark)
    return english
