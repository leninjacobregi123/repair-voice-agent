"""The agent's voice: text to speech with Piper, on this device."""
import io
import json
import re
import threading
import unicodedata
import wave
from functools import lru_cache

from piper_tts import PiperVoice
from piper_tts.config import PiperConfig, SynthesisConfig

from app.languages import LANGUAGES, devanagari
from app.voice.downloads import VOICES, model_file, session, voice_file

SPEAKING = threading.Lock()
LOADED = {}  # file: voice. Only one at a time, because a small device has no room for more


def _voice(language: str) -> PiperVoice:
    path = voice_file(LANGUAGES[language]["models"]["voice"])
    if path not in LOADED:
        LOADED.clear()
        config = json.loads(model_file(VOICES, path + ".json").read_text())
        LOADED[path] = PiperVoice(session(model_file(VOICES, path)), PiperConfig.from_dict(config))
    return LOADED[path]


def _in_hindi_letters(text: str) -> str:
    """Punjabi has no voice of its own, but the Hindi voice can read it in the letters of Hindi."""
    text = re.sub("ੱ(.)", r"\1੍\1", unicodedata.normalize("NFC", text))  # this sign doubles the letter after it
    return devanagari(text.replace("ੰ", "ਂ").replace("ਸ਼", "श"))


@lru_cache(maxsize=20)
def _synthesize(text: str, language: str) -> tuple[bytes, float]:
    text = re.sub(r"\b[A-Z]{2,3}\b", lambda word: " ".join(word[0]), text)  # say "UPI" and "AC" as letters
    models = LANGUAGES[language]["models"]
    if models.get("letters") == "Devanagari":
        text = _in_hindi_letters(text)
    style = SynthesisConfig(speaker_id=models.get("speaker"), sentence_silence=0.25)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        _voice(language).synthesize_wav(text, wav, style)
        seconds = wav.getnframes() / wav.getframerate()
    return buffer.getvalue(), seconds


def synthesize(text: str, language: str) -> tuple[bytes, float]:
    """A WAV file and its length in seconds."""
    with SPEAKING:  # a sentence that is being prepared while the phone rings must not be made twice
        return _synthesize(text, language)
