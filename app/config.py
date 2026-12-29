"""Settings and business limits in one place."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://repair:repair@127.0.0.1:5440/repair")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://127.0.0.1:27018")
MONGO_DB = os.getenv("MONGO_DB", "repair")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:4b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
VOICES = {"en": os.getenv("VOICE_EN", "en_US-kristin-medium"), "hi": os.getenv("VOICE_HI", "hi_IN-priyamvada-medium")}
PORT = int(os.getenv("PORT", "8000"))

SLOTS = ["09-11", "11-13", "14-16", "16-18"]
SLOT_NAMES = {"09-11": "9 to 11 am", "11-13": "11 am to 1 pm", "14-16": "2 to 4 pm", "16-18": "4 to 6 pm"}
MAX_NO_ANSWER = 2   # tries without an answer before a human takes over
MAX_WRONG_KEY = 3   # invalid menu inputs before a human takes over
MAX_ASKS = 3        # times we ask for the same detail before the case counts as unclear
MAX_REPLIES = 12    # customer replies in one call, so no call can go on forever
