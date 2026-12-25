"""Whether a word is one people say, or one mostly met in books. Counts are per million words, see scripts/word_use.py."""
import gzip
import re
from functools import lru_cache
from pathlib import Path

from text import KANJI

COUNTS = Path(__file__).parent / "word_use.tsv.gz"
EVERYDAY, SOMETIMES, SAID, WRITTEN = 30, 10, 3, 3  # how often
BOOKISH = 5  # times more written than said; twice that for a word that's said sometimes
NUMBER = re.compile("[二三四五六七八九十]|一[月日つ人]")  # captions write 9月 where books write 九月, so these can't be compared
ORDER = {"everyday": 0, "less common": 1, "bookish": 2, "rare": 3}


@lru_cache(maxsize=1)
def _counts() -> dict[str, tuple[float, float]]:
    with gzip.open(COUNTS, "rt", encoding="utf-8") as f:
        return {word: (float(said), float(written)) for word, said, written in (line.split("\t") for line in f)}


def katakana(s: str) -> str:
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in s)


def about(con, seq: int, form: str = "") -> dict | None:
    """con is jmdict.sqlite, seq the word's entry, form how it's written here; "usual" is whether people normally write it that way. All its spellings count together: 狐 is mostly キツネ in captions.
    A spelling or reading that belongs to a more common word is left out, unless it's the one written here."""
    reading, common = con.execute("SELECT reading, is_common FROM entries WHERE entry_seq = ?", (seq,)).fetchone()
    spellings = {w for w, in con.execute("SELECT headword FROM headwords WHERE entry_seq = ?", (seq,))}
    if any(map(NUMBER.match, spellings)):
        return None
    if not common:
        spellings -= {w for w, in con.execute("""SELECT h.headword FROM headwords h JOIN entries e USING (entry_seq)
          WHERE e.is_common AND h.headword IN (SELECT headword FROM headwords WHERE entry_seq = ?)""", (seq,))}
    shared = con.execute("SELECT 1 FROM entries WHERE reading = ? AND entry_seq != ? AND (is_common OR NOT ?) LIMIT 1", (reading, seq, common)).fetchone()
    if not shared:
        spellings |= {reading, katakana(reading)}
    if form and not re.search(f"[{KANJI}]", form):
        spellings |= {form}
    counts = [_counts()[w] for w in spellings if w in _counts()]
    if not counts:
        return None
    said, written = (sum(c) for c in zip(*counts))
    if said >= EVERYDAY:
        kind = "everyday"
    elif written >= WRITTEN and written >= BOOKISH * said * (1 if said < SOMETIMES else 2):
        kind = "bookish"
    else:
        kind = "less common" if said >= SAID else "rare"
    own = _counts().get(form, (0, 0))[0] if form in spellings else said
    return {"kind": kind, "usual": own >= said / 10, "said": round(said, 2), "written": round(written, 2)}
