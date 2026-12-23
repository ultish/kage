"""How hard a book is to read, worked out from its own text: how common its words are and how long its sentences run.

The JLPT publishes no word lists, so each level is taken as knowing the N most common words. A rough guide, not a test score."""
import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

import pyopenjtalk

import text as jp

DATA = Path(__file__).parent / "data"
VERSION = 1
LEVELS = {"N5": 800, "N4": 1500, "N3": 3700, "N2": 6000, "N1": 10000}
SAMPLE = 1500  # sentences, spread evenly through the book
FRONT_MATTER = 400  # characters; shorter sections are usually title pages and contents
KATAKANA = re.compile(r"[ァ-ヶー・]+")
_lock = threading.Lock()


@lru_cache(maxsize=1)
def _ranks() -> dict[str, int]:
    """Word -> how common it is (1 is the most common), under every spelling: むこう counts as 向こう."""
    with sqlite3.connect(f"file:{DATA / 'word_frequency.sqlite'}?mode=ro", uri=True) as con:
        listed = dict(con.execute("SELECT lemma, rank FROM words WHERE rank <= 30000"))
    ranks = dict(listed)
    with sqlite3.connect(f"file:{DATA / 'jmdict.sqlite'}?mode=ro", uri=True) as con:
        spellings: dict[int, list[str]] = {}
        for seq, word in con.execute("SELECT entry_seq, headword FROM headwords"):
            spellings.setdefault(seq, []).append(word)
        for seq, kana, common in con.execute("SELECT entry_seq, reading, is_common FROM entries"):
            words = spellings.get(seq, [])
            best = min((listed[w] for w in words or [kana] if w in listed), default=LEVELS["N2"] if common else None)
            if best:
                for w in [*words, *([kana] if len(kana) > 1 else [])]:
                    ranks[w] = min(best, ranks.get(w, best))
    return ranks


def rank(word: str) -> int | None:
    ranks = _ranks()
    found = [ranks[w] for w in {word, word.removeprefix("お"), re.sub("[のにと]$", "", word)} if w in ranks]
    return min(found, default=None)


def measure(chapters: list[str]) -> dict | None:
    """Per level: the share of words likely known, and new words per sentence. None if there's too little text."""
    body = [c for c in chapters if len(c) >= FRONT_MATTER] or chapters
    sentences = [s for c in body for _, s in jp.split_sentences(c)]
    sample = sentences[:: max(1, len(sentences) // SAMPLE)]
    ranks: list[int] = []
    with _lock:
        for s in sample:
            for w in pyopenjtalk.run_frontend(s, use_sudachi_kanji_yomi=False, predict_nani=False):
                base = w["orig"]
                if w["pos"] in ("記号", "フィラー", "感動詞") or w["pos_group1"] in ("固有名詞", "数") or not jp.JAPANESE.search(base):
                    continue
                r = rank(base)
                if r is None and (len(base) == 1 or KATAKANA.fullmatch(base)):
                    continue  # stray sounds, and names the dictionary doesn't know
                ranks.append(r or 10**6)
    if len(ranks) < 200:
        return None
    text = "".join(sample)
    return {
        "sentence": round(len(text) / len(sample)),
        "kanji": round(100 * len(re.findall(f"[{jp.KANJI}]", text)) / len(text)),
        "levels": {name: {"known": round(100 * sum(r <= n for r in ranks) / len(ranks)),
                          "new": round(sum(r > n for r in ranks) / len(sample), 1)} for name, n in LEVELS.items()},
    }
