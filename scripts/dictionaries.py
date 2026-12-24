"""Builds the dictionaries from their public sources, for `setup.sh --from-source`.

usage: dictionaries.py JMdict_e.gz kanjidic2.xml.gz accents.txt tubelex-ja-base-pos.tsv.xz out_dir

The ready-made download differs in one file: its word_frequency.sqlite was counted from more than TUBELEX."""
import gzip
import io
import lzma
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

SENSES = GLOSSES = 3  # as many as a word popup shows
MEANINGS = 6
# JMdict's codes for kinds of word, by the short names textbooks use. The rest (adverb, particle...) are short already.
# Lumi's jmdict-index-builder has the same list.
LABELS = {
    "noun": "n",
    "suru verb": "vs vs-s vs-i vs-c",
    "transitive": "vt",
    "intransitive": "vi",
    "expression": "exp",
    "i-adjective": "adj-i adj-ix",
    "na-adjective": "adj-na",
    "no-adjective": "adj-no",
    "taru-adjective": "adj-t",
    "before nouns": "adj-f adj-pn",
    "adverb with と": "adv-to",
    "ichidan verb": "v1 v1-s vz",
    "godan verb": "v5u v5u-s v5k v5k-s v5g v5s v5t v5n v5b v5m v5r v5r-i v5aru",
    "irregular verb": "vk vn vr",
    "noun suffix": "n-suf",
    "noun prefix": "n-pref",
    "number": "num",
    "verb": "v-unspec",
    "classical adjective": "adj-ku adj-shiku adj-nari",
    "classical verb": "v2a-s v2b-k v2b-s v2d-k v2d-s v2g-k v2g-s v2h-k v2h-s v2k-k v2k-s v2m-k v2m-s v2n-s v2r-k v2r-s v2s-s v2t-k v2t-s v2w-s v2y-k v2y-s v2z-s v4b v4g v4h v4k v4m v4n v4r v4s v4t",
}
SHORT = {code: name for name, codes in LABELS.items() for code in codes.split()}
JAPANESE = re.compile("[\u3040-\u30ff\u4e00-\u9fff]+")


def elements(path, tag):
    text = re.sub(r'<!ENTITY (\S+) "[^"]*">', lambda m: f'<!ENTITY {m[1]} "{SHORT[m[1]]}">' if m[1] in SHORT else m[0], gzip.open(path, "rt", encoding="utf-8").read())
    for _, e in ElementTree.iterparse(io.BytesIO(text.encode())):
        if e.tag == tag:
            yield e
            e.clear()


def save(path: Path, schema: str, rows: dict[str, list[tuple]], indexes: str):
    """Written beside the old file, then swapped in, so a failed build leaves the old one working."""
    part = path.with_suffix(".sqlite.part")
    part.unlink(missing_ok=True)
    con = sqlite3.connect(part)
    con.executescript(schema)
    for table, found in rows.items():
        if not found:
            raise SystemExit(f"Nothing found for {table} in {path.name}. Has the source changed its format?")
        con.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(found[0]))})", found)
    con.commit()
    con.executescript(indexes + "VACUUM;")
    con.close()
    part.replace(path)
    print(f"{path.name}: " + ", ".join(f"{len(found):,} {table}" for table, found in rows.items()))


def jmdict(source, out: Path):
    entries, headwords, senses = [], [], []
    for e in elements(source, "entry"):
        seq = int(e.findtext("ent_seq"))
        kana = [r.text for r in e.iter("reb")]
        found, pos = [], []
        for s in e.iter("sense"):
            pos = [p.text.split("(")[0].strip() for p in s.iter("pos")] or pos  # left out when it's the same as the sense before
            glosses = [g.text for g in s.iter("gloss") if g.text]
            if glosses:
                found.append((", ".join(dict.fromkeys(pos)), "; ".join(glosses[:GLOSSES])))
        if kana and found:
            entries.append((seq, kana[0], int(any(True for tag in ("ke_pri", "re_pri") for _ in e.iter(tag)))))
            headwords += [(h, seq) for h in [k.text for k in e.iter("keb")] or kana]
            senses += [(seq, i, *s) for i, s in enumerate(found[:SENSES])]
    save(out, """
      CREATE TABLE entries (entry_seq INTEGER PRIMARY KEY, reading TEXT NOT NULL, is_common INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE headwords (headword TEXT NOT NULL, entry_seq INTEGER NOT NULL);
      CREATE TABLE senses (entry_seq INTEGER NOT NULL, sense_order INTEGER NOT NULL, pos TEXT NOT NULL, glosses TEXT NOT NULL);""",
         {"entries": entries, "headwords": headwords, "senses": senses}, """
      CREATE INDEX idx_headwords_headword ON headwords(headword);
      CREATE INDEX idx_senses_entry_seq ON senses(entry_seq);""")


def kanjidic(source, out: Path):
    rows = []
    for c in elements(source, "character"):
        meanings = [m.text for m in c.iterfind("reading_meaning/rmgroup/meaning") if m.get("m_lang") in (None, "en")]
        read = lambda kind: "、".join(r.text for r in c.iterfind("reading_meaning/rmgroup/reading") if r.get("r_type") == kind)
        if meanings:
            rows.append((c.findtext("literal"), "; ".join(meanings[:MEANINGS]), read("ja_on"), read("ja_kun")))
    save(out, "CREATE TABLE kanji (character TEXT PRIMARY KEY, meanings TEXT NOT NULL, on_readings TEXT NOT NULL, kun_readings TEXT NOT NULL);", {"kanji": rows}, "")


def kanjium(source, out: Path):
    """Each line: word, reading (blank if the word is all kana), and where the pitch drops, like 0 or (副)0,(名)3."""
    found: dict[tuple[str, str], dict[str, None]] = {}
    for line in Path(source).read_text(encoding="utf-8").splitlines():
        word, reading, drops = line.split("\t")
        drops = [d for d in re.sub(r"\([^)]*\)", "", drops).split(",") if d.isdigit()]
        if drops:
            found.setdefault((word, reading or word), {}).update(dict.fromkeys(drops))
    save(out, "CREATE TABLE accents (headword TEXT NOT NULL, reading TEXT NOT NULL, patterns TEXT NOT NULL);",
         {"accents": [(*key, ",".join(drops)) for key, drops in found.items()]}, """
      CREATE INDEX idx_accents_headword_reading ON accents(headword, reading);
      CREATE INDEX idx_accents_headword ON accents(headword);""")


def tubelex(source, out: Path):
    counts = Counter()
    with lzma.open(source, "rt", encoding="utf-8") as f:
        next(f)  # column names
        for line in f:
            word, count = line.split("\t")[:2]
            if JAPANESE.fullmatch(word):
                counts[word] += int(count)
    save(out, "CREATE TABLE words (lemma TEXT PRIMARY KEY, rank INTEGER NOT NULL);",
         {"words": [(word, i) for i, (word, _) in enumerate(counts.most_common(), 1)]}, "")


def main(words, kanji, accents, frequency, out):
    out = Path(out)
    jmdict(words, out / "jmdict.sqlite")
    kanjidic(kanji, out / "kanji_dict.sqlite")
    kanjium(accents, out / "pitch_accent.sqlite")
    tubelex(frequency, out / "word_frequency.sqlite")


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
