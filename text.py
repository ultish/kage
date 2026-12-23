"""Japanese text handling: PDF extraction, line re-joining, sentence splitting and word tokens."""
import re
import unicodedata

import pypdfium2 as pdfium

import reading
from reading import hiragana, spelled

END = "。！？!?"
CLOSE = "」』）)】”"
SENTENCE = re.compile(rf"[^{END}]*[{END}]+[{CLOSE}]*|[^{END}]+$")
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")


def extract_pdf(data: bytes) -> str:
    doc = pdfium.PdfDocument(data)
    try:
        return "\n".join(rejoin_lines(page.get_textpage().get_text_range()) for page in doc)
    finally:
        doc.close()


def rejoin_lines(text: str) -> str:
    """PDF lines break mid-sentence. Join a line to the next unless it ends a sentence or is much shorter than its page."""
    lines = [l.strip() for l in text.replace("\r", "").replace("\ufffe", "").split("\n")]
    longest = max((len(l) for l in lines), default=0)
    out, cur = [], ""
    for line in lines:
        if not line:
            if cur:
                out.append(cur)
            cur = ""
            continue
        spaced = cur and cur[-1].isascii() and line[0].isascii()
        cur += (" " if spaced else "") + line
        if line[-1] in END + CLOSE or len(line) < longest * 0.6:
            out.append(cur)
            cur = ""
    if cur:
        out.append(cur)
    return "\n".join(out)


def split_sentences(text: str) -> list[tuple[int, str]]:
    """(paragraph number, sentence) pairs. Pieces with nothing to pronounce are dropped."""
    out = []
    for p, para in enumerate(l for l in text.splitlines() if l.strip()):
        for m in SENTENCE.finditer(para):
            s = m.group().strip()
            if any(c.isalnum() for c in s):
                out.append((p, s))
    return out


KANJI = "\u3400-\u9fff々〆ヶ"
KANA = re.compile(r"[ぁ-ゖー]+")
SMALL = set("ゃゅょぁぃぅぇぉゎ")


def ruby(surface: str, read: str) -> list[list[str]]:
    """[text, furigana] pieces with furigana only over kanji: 食べ, たべ -> [食, た], [べ, ""]."""
    if not read or not re.search(f"[{KANJI}]", surface):
        return [[surface, ""]]
    parts = re.findall(f"[{KANJI}]+|[^{KANJI}]+", surface)
    kanji = [bool(re.match(f"[{KANJI}]", p)) for p in parts]
    m = re.fullmatch("".join("(.+?)" if k else re.escape(hiragana(p)) for p, k in zip(parts, kanji)), read)
    if not m:
        return [[surface, read]]
    found = iter(m.groups())
    return [[p, next(found) if k else ""] for p, k in zip(parts, kanji)]


def said_readings(words: list[dict], say: str) -> list[str] | None:
    """Readings for each word when the sentence is spoken as `say`, or None if the two can't be lined up."""
    kana = "[ぁ-ゖァ-ヶー]+?"
    pattern = "".join(f"({re.escape(w['s'].strip())}|{kana})" if re.search(f"[{KANJI}]", w["s"]) else f"({re.escape(w['s'].strip())})"
                      for w in words)
    m = re.fullmatch(pattern, re.sub(r"\s", "", say))
    if not m:
        return None
    return [w["read"] if g == w["s"].strip() else hiragana(g) for w, g in zip(words, m.groups())]


def tokens(sentence: str, say: str = "", fixes: dict[str, str] | None = None) -> list[dict]:
    """Words with reading, furigana and mora count. Their surfaces always join back to the sentence exactly."""
    out, i = [], 0
    for f in reading.words(sentence):
        start = i
        while i < len(sentence) and sentence[i].isspace():
            i += 1
        end = i + len(f["string"])
        same = unicodedata.normalize("NFKC", sentence[i:end]) == unicodedata.normalize("NFKC", f["string"])
        if not same:
            return [{"s": sentence, "base": None, "read": "", "mora": 1, "ruby": [[sentence, ""]], "fixed": False}]
        word = f["pos"] != "記号" and bool(JAPANESE.search(f["string"]))
        out.append({"s": sentence[start:end], "base": f["orig"] if word else None,
                    "read": spelled(f) if word else "", "mora": f["mora_size"], "fixed": False})
        i = end
    if i < len(sentence):
        out.append({"s": sentence[i:], "base": None, "read": "", "mora": 0, "fixed": False})
    for t in out:
        fix = (fixes or {}).get(t["s"].strip()) if t["base"] else None
        if fix:
            t.update(read=fix, mora=sum(c not in SMALL for c in fix), fixed=True)
    shown = [t["read"] for t in out]
    if say:
        shown = said_readings(out, say) or [""] * len(out)
    for t, read in zip(out, shown):
        t["ruby"] = ruby(t["s"], read)
    return out


def spoken(sentence: str, fixes: dict[str, str]) -> str:
    """The text for the voice: words the user corrected are written in kana."""
    if not any(k in sentence for k in fixes):
        return sentence
    return "".join(t["s"].replace(t["s"].strip(), t["read"]) if t["fixed"] else t["s"] for t in tokens(sentence, fixes=fixes))


def ruby_line(text: str, fixes: dict[str, str] | None = None) -> list[list[str]]:
    """[text, furigana] pieces for a title, name or description."""
    out: list[list[str]] = []
    for part in re.findall(r"[^。！？\n]+[。！？\n]*|[。！？\n]+", text):
        pieces = [p for t in tokens(part, fixes=fixes) for p in t["ruby"]] if re.search(f"[{KANJI}]", part) else [[part, ""]]
        for piece in pieces:
            if out and not piece[1] and not out[-1][1]:
                out[-1][0] += piece[0]
            else:
                out.append(list(piece))
    return out
