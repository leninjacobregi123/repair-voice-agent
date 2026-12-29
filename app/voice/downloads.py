"""The small AI models. Every file is downloaded once into .models. After that the app needs no internet."""
import json
import shutil
import urllib.request
from pathlib import Path

import onnxruntime

from app import config
from app.languages import LANGUAGES

DETECTOR = ("onnx-community/silero-vad", "onnx/model.onnx")
VOICES = "rhasspy/piper-voices"
TRANSLATOR = "Gowtham-Docglasses-AI/indictrans2-indic-en-dist-200M-ONNX-int8"
TRANSLATOR_FILES = ("encoder_model.onnx", "encoder_model.onnx.data", "decoder_model.onnx", "decoder_with_past_model.onnx",
                    "decoder_shared.onnx.data", "tokenizer_src.json", "tokenizer_tgt.json")
VERSIONS = json.loads((config.ROOT / "data" / "model_versions.json").read_text())  # so nobody can change a model unnoticed


def voice_file(voice: str) -> str:
    """hi_IN-priyamvada-medium -> hi/hi_IN/priyamvada/medium/hi_IN-priyamvada-medium.onnx"""
    region, name, quality = voice.split("-")
    return f"{region[:2]}/{region}/{name}/{quality}/{voice}.onnx"


def files(language: str) -> list[tuple[str, str]]:
    """Every file that a call in this language needs, as (repository, file name)."""
    models = LANGUAGES[language]["models"]
    voice = voice_file(models["voice"])
    translator = [(TRANSLATOR, name) for name in TRANSLATOR_FILES] if "translation" in models else []
    return [DETECTOR, *[(models["hearing"][0], name) for name in models["hearing"][1:]], *translator,
            (VOICES, voice), (VOICES, voice + ".json")]


def path_of(repo: str, name: str) -> Path:
    return config.MODELS / repo.split("/")[1] / name


def installed(language: str) -> bool:
    return all(path_of(*file).exists() for file in files(language))


def model_file(repo: str, name: str) -> Path:
    """The path of a model file. Downloads it from Hugging Face if it is not on this device yet."""
    path = path_of(repo, name)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        url = f"https://huggingface.co/{repo}/resolve/{VERSIONS[repo]}/{name}"
        with urllib.request.urlopen(url, timeout=60) as source, open(part, "wb") as target:
            shutil.copyfileobj(source, target)
        part.rename(path)  # a download that was cut off never looks complete
    return path


def session(path: Path, from_disk: bool = False) -> onnxruntime.InferenceSession:
    """A model that is ready to run on the CPU. `from_disk` leaves its weights in the file until they are needed, instead of
    making a faster copy in memory."""
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = config.THREADS
    # Several models share one small processor, so a model that waits must sleep instead of keeping its cores busy.
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.enable_cpu_mem_arena = False  # without a private pool of memory: just as fast, and 200 MB smaller
    options.add_session_config_entry("session.disable_prepacking", "1" if from_disk else "0")
    return onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def download(languages: list[str]) -> None:
    """Get everything for these languages, so that the device can work without internet."""
    from app.understanding.embeddings import LocalEmbeddings  # downloads its own small model

    LocalEmbeddings().embed_query("hello")
    for language in languages:
        for repo, name in files(language):
            if not path_of(repo, name).exists():
                print(f"{language}: {name} ...", flush=True)
                model_file(repo, name)
        print(f"{language}: {LANGUAGES[language]['english']} is ready")
