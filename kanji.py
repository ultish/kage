"""The kanji map: one kanji, the kanji it shares words with, and where the reader has met it."""
import re
from collections import Counter
from itertools import permutations

import usage
from spelling import MEANS

AROUND = 8
_one = re.compile("[\u3400-\u4dbf\u4e00-\u9fff]")
READ = "FROM sentences s JOIN docs d ON d.id = s.doc_id WHERE d.opened IS NOT NULL AND s.idx <= d.far"


def _tidy(readings: str) -> str:
    """と.く is と・く: the kanji covers と. Readings only used as a prefix or suffix are left out."""
    return "、".join([r.replace(".", "・") for r in readings.split("、") if "-" not in r][:6])


def met(books) -> Counter:
    """How often each kanji came up in what's been read so far."""
    return Counter(k for text, in books.execute(f"SELECT s.text {READ}") for k in _one.findall(text))


def everything(con, books) -> list[dict]:
    seen = met(books)
    means = {k: MEANS.get(k, m) for k, m in con.execute("SELECT character, meanings FROM kanji")}
    return [{"kanji": k, "seen": n, "meanings": means[k]} for k, n in seen.most_common() if k in means]


def _ring(others: list[str], links: list[tuple[str, str, str]]) -> list[str]:
    """The order around the circle that keeps joined kanji closest together."""
    if len(others) < 4 or not links:
        return others
    n = len(others)

    def spread(order):
        at = {k: i for i, k in enumerate(order)}
        return sum(min(d := abs(at[a] - at[b]), n - d) for a, b, _ in links)
    return list(min(((others[0], *rest) for rest in permutations(others[1:])), key=spread))


def _use(words, word: str, reading: str) -> dict | None:
    row = words.execute("""SELECT entry_seq FROM headwords JOIN entries USING (entry_seq) WHERE headword = ?
      ORDER BY reading != ?, NOT is_common, entry_seq LIMIT 1""", (word, reading)).fetchone()
    return row and usage.about(words, row[0])


def about(con, books, jmdict, k: str) -> dict | None:
    """con is spellings.sqlite, books kage.sqlite."""
    row = con.execute("SELECT meanings, on_readings, kun_readings FROM kanji WHERE character = ?", (k,)).fetchone()
    if not row:
        return None
    seen = met(books)
    last = lambda word: books.execute(f"SELECT s.doc_id, s.idx {READ} AND instr(s.text, ?) ORDER BY d.opened DESC, s.idx DESC LIMIT 1", (word,)).fetchone()
    means = lambda c: MEANS.get(c) or (con.execute("SELECT meanings FROM kanji WHERE character = ?", (c,)).fetchone() or [""])[0]
    node = lambda c: {"kanji": c, "seen": seen[c], "meanings": means(c)}
    words = [{"word": w, "reading": r, "gloss": g, "seen": (at := last(w)) and dict(at), "use": _use(jmdict, w, r)}
             for w, r, g in con.execute("SELECT word, reading, gloss FROM kanji_words WHERE character = ? ORDER BY ord", (k,))]
    words.sort(key=lambda w: (not w["seen"], usage.ORDER[w["use"]["kind"]] if w["use"] else 3))  # the reader's own words first, then the ones people say

    joined = {}
    for w in words:
        new = next((c for c in w["word"] if c != k and c not in joined), None)
        if new and len(joined) < AROUND:
            joined[new] = w
    links = {}
    marks = ",".join("?" * len(joined))
    for a, word in con.execute(f"SELECT character, word FROM kanji_words WHERE character IN ({marks}) ORDER BY ord", (*joined,)):
        for b in word:
            if b != a and b in joined and k not in word:
                links.setdefault(frozenset((a, b)), word)
    links = [(*sorted(pair), word) for pair, word in links.items()]

    found = books.execute(f"""
      SELECT s.doc_id, s.idx, s.text, d.title, b.title AS book FROM sentences s JOIN docs d ON d.id = s.doc_id
      LEFT JOIN chapters c ON c.id = d.chapter_id LEFT JOIN books b ON b.id = c.book_id
      WHERE d.opened IS NOT NULL AND s.idx <= d.far AND instr(s.text, ?) ORDER BY d.opened DESC, s.idx DESC""", (k,)).fetchall()
    ahead = None if found else books.execute("""
      SELECT b.title AS book, sum(length(c.text) - length(replace(c.text, ?, ''))) AS times FROM chapters c JOIN books b ON b.id = c.book_id
      GROUP BY b.id HAVING times > 0 ORDER BY times DESC LIMIT 1""", (k,)).fetchone()
    return {
        **node(k), "on": _tidy(row[1]), "kun": _tidy(row[2]), "words": words[:8],
        "around": [{**node(c), "word": joined[c]} for c in _ring(list(joined), links)], "links": links,
        "alike": [node(c) for c, in con.execute("SELECT other FROM alike WHERE character = ? ORDER BY ord", (k,))],
        "sentences": [dict(r) for r in found[:5]], "ahead": ahead and dict(ahead),
    }
