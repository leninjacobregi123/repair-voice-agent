"""The agent's voice: text to speech with Piper, on this computer. The first use downloads a 60 MB voice."""
import io
import re
import wave
from functools import lru_cache

from piper_tts import PiperVoice
from piper_tts.download_voices import download_voice

from app import config

SPOKEN_SLOT = {
    "en": {"09-11": "9 to 11 in the morning", "11-13": "11 to 1 around noon",
           "14-16": "2 to 4 in the afternoon", "16-18": "4 to 6 in the evening"},
    "hi": {"09-11": "सुबह 9 से 11 बजे", "11-13": "दोपहर 11 से 1 बजे",
           "14-16": "दोपहर 2 से 4 बजे", "16-18": "शाम 4 से 6 बजे"},
}
# A Hindi voice cannot read English letters. A real system would store both spellings with the customer.
IN_HINDI = {
    "Asha Rao": "आशा राव", "Vikram Singh": "विक्रम सिंह", "Neha Gupta": "नेहा गुप्ता", "Ravi Kumar": "रवि कुमार",
    "Sunita Devi": "सुनीता देवी", "John Mathew": "जॉन मैथ्यू", "Fatima Khan": "फ़ातिमा ख़ान",
    "Deepak Joshi": "दीपक जोशी", "Meena Iyer": "मीना अय्यर", "Karan Mehta": "करण मेहता", "Pooja Nair": "पूजा नायर",
    "Imran Ali": "इमरान अली", "Lakshmi Menon": "लक्ष्मी मेनन", "Arjun Das": "अर्जुन दास",
    "washing machine": "वॉशिंग मशीन", "fridge": "फ्रिज", "microwave": "माइक्रोवेव", "air conditioner": "एसी",
    "water purifier": "वॉटर प्यूरीफायर", "television": "टीवी", "UPI": "यूपीआई",
}


def speakable(text: str, language: str) -> str:
    """The text as a person would say it: "09-11" becomes "9 to 11 in the morning"."""
    text = re.sub(r"(\d\d-\d\d)(?: बजे)?", lambda m: SPOKEN_SLOT[language][m[1]], text)
    if language == "hi":
        for english, hindi in IN_HINDI.items():
            text = text.replace(english, hindi)
    return re.sub(r"Rs (\d+)", r"\1 rupees", text)


@lru_cache
def _voice(language: str) -> PiperVoice:
    name, folder = config.VOICES[language], config.ROOT / ".models"
    if not (folder / f"{name}.onnx").exists():
        folder.mkdir(exist_ok=True)
        download_voice(name, folder)
    return PiperVoice.load(folder / f"{name}.onnx")


@lru_cache(maxsize=100)
def synthesize(text: str, language: str) -> tuple[bytes, float]:
    """A WAV file and its length in seconds."""
    text = re.sub(r"\b[A-Z]{2,3}\b", lambda m: " ".join(m[0]), text)  # say "UPI" and "AC" as letters
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        _voice(language).synthesize_wav(text, wav)
        seconds = wav.getnframes() / wav.getframerate()
    return buffer.getvalue(), seconds
