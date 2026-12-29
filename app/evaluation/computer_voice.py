"""A customer with a computer voice, to test every language without a microphone.

Their replies are spoken by a voice and then go through the same steps as on a real call: speech recognition, translation
and the agents. Start with: python -m app languages
"""
import io
import re
import wave

import numpy as np

from app.evaluation import scenarios
from app.phone import ScriptedPhone
from app.voice import hearing, speech


def recording(text: str, language: str) -> bytes:
    """The text as a microphone in a quiet room would record it: 16 bit numbers, 16,000 a second."""
    with wave.open(io.BytesIO(speech.synthesize(text, language)[0])) as file:
        rate, sound = file.getframerate(), np.frombuffer(file.readframes(file.getnframes()), np.int16)
    length = round(len(sound) * hearing.RATE / rate)
    tones = np.fft.rfft(sound)[:length // 2 + 1]  # fewer samples a second: leave out the highest tones
    sound = np.fft.irfft(tones, length) * length / len(sound)
    sound = np.pad(sound, (hearing.RATE // 2, 2 * hearing.RATE))
    noise = np.random.default_rng(1).normal(0, 30, len(sound))  # no room is perfectly silent
    return (sound + noise).clip(-32768, 32767).astype(np.int16).tobytes()


class SpokenPhone(ScriptedPhone):
    """Speaks the replies of one test case. If the agent asks for a detail again, the customer repeats it, as a person would."""

    def __init__(self, number: int, language: str):
        super().__init__(scenarios.replies(number, language), echo=True)
        self.language = language
        self.question = self.last = ""
        self.repeated = 0
        english = scenarios.replies(number)
        details = next((i for i, reply in enumerate(english) if reply and ", near" in reply), None)
        parts = [] if details is None else re.split("[,،] ", self.replies[details])
        self.details = dict(zip(("problem", "landmark"), parts))

    def say(self, text: str, english: str, keys: list[str]) -> None:
        super().say(text, english, keys)
        self.question = english

    def listen(self, hints: dict[str, list[str]] | None = None) -> str | None:
        if not self.replies and self.last:
            self.replies = [next((part for name, part in self.details.items() if name in self.question), self.last)]
            self.repeated += 1
        reply = super().listen(hints)
        if not reply or reply.isdigit():
            return reply
        self.last = reply
        ear, sound, second = hearing.Ear(menu=bool(hints)), recording(reply, self.language), 2 * hearing.RATE
        for start in range(0, len(sound), second // 10):
            if ear.add(sound[start:start + second // 10]) == "finished":
                break
        heard = hearing.transcribe(ear.reply(), self.language, hints) if ear.first else None
        self.show("HEARD", heard or "(nothing)")
        return heard
