"""Builds word_use.tsv.gz: how often each word is said, and how often it's written in books, per million words.

usage: word_use.py aozorabunko_text tubelex-ja-base-pos.tsv.xz subtitles.json out.tsv.gz

Speech is TUBELEX (YouTube captions) and film and TV subtitles, as [{"word", "count"}]. TUBELEX splits words like お母さん and 小学校 into
pieces, so those come from the subtitles alone; words in both get the average. Books are a sample of Aozora Bunko, leaving out works in the spelling used before the war."""
import gzip
import json
import lzma
import random
import re
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
JAPANESE = re.compile(r"[ぁ-ゖァ-ヺー一-鿿㐀-䶿々〆]+")
OLD = re.compile("[ゐゑ國會來學當體對氣變應眞聲戀樂讀]")
WORKS, LONGEST = 5000, 20_000  # characters from the middle of a work, so that long ones don't outweigh the rest
MIN_WORKS = 4  # a word in fewer works than this is mostly names and slips


def body(path: Path) -> str:
    try:
        text = path.read_bytes().decode("cp932")
    except UnicodeDecodeError:
        text = path.read_bytes().decode("utf-8", "ignore")
    text = re.split(r"\n底本：", text.replace("\r\n", "\n"))[0]
    text = re.split(r"\n-{20,}\n", text)[-1]  # after the notes about symbols
    return re.sub(r"《[^》]*》|［＃[^］]*］|｜", "", text)


def count(path: Path) -> Counter | None:
    import pyopenjtalk
    text = body(path)
    if len(text) < 1000 or len(OLD.findall(text)) > len(text) / 2000:
        return None
    start = max(0, (len(text) - LONGEST) // 2)
    found = Counter()
    for s in re.findall(r"[^。！？\n]+", text[start:start + LONGEST]):
        for w in pyopenjtalk.run_frontend(s[:300], use_sudachi_kanji_yomi=False, predict_nani=False):
            if w["pos"] != "記号" and w["pos_group1"] not in ("固有名詞", "数") and JAPANESE.fullmatch(w["orig"]):
                found[w["orig"]] += 1
    return found


def books(folder: str) -> dict[str, float]:
    paths = sorted(Path(folder).glob("cards/*/files/*/*.txt"))
    random.Random(1).shuffle(paths)
    total, works, used = Counter(), Counter(), 0
    with Pool(8) as pool:
        for found in pool.imap_unordered(count, paths[:WORKS], chunksize=8):
            if found:
                total.update(found)
                works.update(found.keys())
                used += 1
    n = sum(total.values())
    print(f"books: {used} works, {n} words")
    return {w: c / n * 1e6 for w, c in total.items() if works[w] >= MIN_WORKS}


def subtitles(path: str) -> dict[str, float]:
    counts = {r["word"]: r["count"] for r in json.loads(Path(path).read_text(encoding="utf-8")) if JAPANESE.fullmatch(r["word"])}
    n = sum(counts.values())
    return {w: c / n * 1e6 for w, c in counts.items()}


def captions(path: str) -> dict[str, float]:
    total = Counter()
    with lzma.open(path, "rt", encoding="utf-8") as f:
        next(f)  # column names
        for line in f:
            word, n, _, channels = line.split("\t")[:4]
            if JAPANESE.fullmatch(word) and int(channels) >= MIN_WORKS:
                total[word] += int(n)
    n = sum(total.values())
    return {w: c / n * 1e6 for w, c in total.items()}


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    written, online, films = books(sys.argv[1]), captions(sys.argv[2]), subtitles(sys.argv[3])
    said = {w: (online[w] + films.get(w, 0)) / 2 if w in online else films[w] for w in {*online, *films}}
    rows = [(w, said.get(w, 0), written.get(w, 0)) for w in sorted({*written, *said})]
    with open(sys.argv[4], "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write("".join(f"{w}\t{s:.2f}\t{b:.2f}\n" for w, s, b in rows if s >= .2 or b >= .2).encode())
