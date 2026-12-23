"""How Japanese text is read. The voice, furigana and word lookup all go through here, so they agree."""
import threading
import re
import unicodedata
from pathlib import Path

import pyopenjtalk

MODEL = Path(__file__).parent / "vendor" / "tsqyomi"
_lock = threading.Lock()


def _ready() -> None:
    if not pyopenjtalk.tsqyomi.is_model_loaded():
        with _lock:
            pyopenjtalk.tsqyomi.load_model(model_dir=MODEL, onnx_providers=["CPUExecutionProvider"])


def words(text: str) -> list[dict]:
    _ready()
    return pyopenjtalk.run_frontend(text, use_tsqyomi=True)


def extract_fullcontext(text: str) -> list[str]:
    _ready()
    text = re.sub("[〝〟]", "", text)  # these only stress a word; read as pauses, they can make the voice stop there
    return pyopenjtalk.extract_fullcontext(text, use_tsqyomi=True)


def hiragana(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def spelled(word: dict) -> str:
    """The reading as furigana. `read` misses sound changes that `pron` has (三本: ホン, ボン)."""
    read, pron = word["read"], word["pron"].replace("’", "")
    if pron.endswith("ッ") and not read.endswith("ッ"):
        read = read[:-1] + "ッ"  # 一回: イチ, イッ
    if len(read) == len(pron):
        base = lambda c: unicodedata.normalize("NFD", c)[0]
        read = "".join(p if base(p) == base(r) else r for r, p in zip(read, pron))
    return hiragana(read)
