"""Settings and business limits in one place."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
MODELS = ROOT / ".models"  # all downloaded AI models

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql://repair:repair@127.0.0.1:5440/repair")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://127.0.0.1:27018")
MONGO_DB = os.getenv("MONGO_DB", "repair")
THREADS = int(os.getenv("THREADS", min(4, os.cpu_count() or 1)))  # processor cores for the AI models
# "small" understands replies with a small embedding model on the CPU. "llm" uses a language model in Ollama.
BRAIN = os.getenv("BRAIN", "small")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:4b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
HOST = os.getenv("HOST", "127.0.0.1")  # only this device. In a container 0.0.0.0, and Docker limits who can connect
PORT = int(os.getenv("PORT", "8000"))

SLOTS = ["09-11", "11-13", "14-16", "16-18"]
SLOT_NAMES = {"09-11": "9 to 11 am", "11-13": "11 am to 1 pm", "14-16": "2 to 4 pm", "16-18": "4 to 6 pm"}
SHORT_NAMES = {"09-11": "9–11", "11-13": "11–1", "14-16": "2–4", "16-18": "4–6"}  # labels on the phone's keys
MAX_NO_ANSWER = 2   # tries without an answer before a human takes over
MAX_WRONG_KEY = 3   # invalid menu inputs before a human takes over
MAX_ASKS = 3        # times we ask for the same detail before the case counts as unclear
MAX_REPLIES = 12    # customer replies in one call, so no call can go on forever
