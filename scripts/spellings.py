"""Builds data/spellings.sqlite: how each word can be written, what its kanji mean, and how kanji relate.

usage: spellings.py JMdict_e.gz kradfile-u.gz kanji_dict.sqlite word_frequency.sqlite out.sqlite"""
import gzip
import io
import math
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

TAGS = {"rK": "rare", "oK": "old", "iK": "irregular", "sK": "hidden", "io": "irregular"}
KANJI = re.compile("[㐀-䶿一-鿿]")
USED_AS = re.compile(r"usu\. as|as in|as part of|\.\.\.|…|～|〜")  # about a phrase, not about how to spell the word

# Kanji people mix up that a list of parts doesn't catch, or ranks too low.
LOOKALIKES = """人入八 大犬太 土士 未末 千干 日目白自 牛午 石右 木本 体休 貝見 矢失 鳥島 代伐 困因囚 緑縁録 遣遺 水氷永 綱網 名各 己巳 住往注 投役 古吉 万方
持待特侍 間問聞開閉 話語読 借惜 若苦 助動 辛幸 老考孝 予矛 刀力 王玉主 夫天 田由甲申 感惑 宮官 車東 線緑 続読 払仏 数教 輪輸論 観歓勧 険検験 復腹複
徴微 適敵摘 績積 億憶 塔搭 墓暮募幕 壁璧 粉紛 瓜爪 科料 族旅 裏表 師帥 逐遂 陪倍部 堀掘 場湯 昔音 作昨 反友 着看 晩映 季委秀 氏民 宿縮 使便 顔頭""".split()


def entries(path):
    text = gzip.open(path, "rt", encoding="utf-8").read()
    text = re.sub(r"<!ENTITY (\S+) \"[^\"]*\">", r'<!ENTITY \1 "\1">', text)  # keep the short tags
    for _, e in ElementTree.iterparse(io.BytesIO(text.encode())):
        if e.tag == "entry":
            yield e
            e.clear()


def note(info: str, spellings: list[str], glosses: list[str]) -> str:
    """“esp. 聴く” says little without the meaning it belongs to."""
    short = re.fullmatch(r"(esp|usu)\. (.+?)( when in kanji)?", info)
    if short and all(p in spellings for p in re.split(r"[,、/] ?| or | and ", short[2])):
        return f"{short[2]}: {'especially' if short[1] == 'esp' else 'usually'} for “{'; '.join(glosses[:2])}”"
    return re.sub(r"\besp\.", "especially", re.sub(r"\busu\.", "usually", info))


def alike(kradfile, wanted) -> list[tuple[str, int, str]]:
    """Kanji that are easy to mix up: they share most of their parts, and rare parts count for more."""
    parts = {}
    for line in gzip.open(kradfile, "rt", encoding="utf-8"):
        k, _, rest = line.strip().partition(" : ")
        if k in wanted:
            parts[k] = set(rest.split())
    having = Counter(p for ps in parts.values() for p in ps)
    weight = {p: math.log(len(parts) / n) for p, n in having.items()}
    known = {}
    for group in LOOKALIKES:
        for k in group:
            known.setdefault(k, []).extend(o for o in group if o != k and o in wanted and o not in known.get(k, []))
    rows = []
    for k, mine in parts.items():
        close = []
        for other, theirs in parts.items():
            both = mine & theirs
            if both and other != k and other not in known.get(k, []):
                score = sum(weight[p] for p in both) / sum(weight[p] for p in mine | theirs)
                if score >= .5:
                    close.append((-score, wanted[other], other))
        rows += [(k, i, other) for i, other in enumerate((known.get(k, []) + [c[2] for c in sorted(close)])[:5])]
    return rows


def main(jmdict, kradfile, kanji_dict, frequency, out):
    ranks = dict(sqlite3.connect(f"file:{frequency}?mode=ro", uri=True).execute("SELECT lemma, rank FROM words"))
    spellings, notes, words, done = [], [], {}, set()
    for e in entries(jmdict):
        seq = int(e.findtext("ent_seq"))
        forms = [(k.findtext("keb"), next((TAGS[i.text] for i in k.iter("ke_inf") if i.text in TAGS), ""), k.find("ke_pri") is not None) for k in e.iter("k_ele")]
        if not forms:
            continue
        names = [f[0] for f in forms]
        readings = {n: [] for n in names}
        for r in e.iter("r_ele"):
            if r.find("re_nokanji") is None and "sk" not in [i.text for i in r.iter("re_inf")]:
                only = [x.text for x in r.iter("re_restr")]
                for n in names:
                    if not only or n in only:
                        readings[n].append(r.findtext("reb"))
        senses = [([g.text for g in s.iter("gloss")], [m.text for m in s.iter("misc")], [i.text for i in s.iter("s_inf")]) for s in e.iter("sense")]
        kana = "uk" in senses[0][1]
        if len(forms) > 1 or kana:
            spellings += [(seq, i, n, tag, common, kana, " ".join(readings[n])) for i, (n, tag, common) in enumerate(forms)]
        if len(forms) > 1:
            for glosses, _, info in senses:
                notes += [(seq, note(i, names, glosses)) for i in info if any(n in i for n in names) and not USED_AS.search(i)]
        name, tag, common = forms[0]
        if common and not tag and not kana and len(name) > 1 and all(map(KANJI.match, name)) and name in ranks and readings[name] and name not in done:
            done.add(name)
            for k in set(name):
                words.setdefault(k, []).append((len(name) > 2, ranks[name], name, readings[name][0], re.sub(r" \(.*?\)", "", senses[0][0][0])))
    kanji = [(k, "; ".join(m.split("; ")[:4]), on, kun) for k, m, on, kun in sqlite3.connect(f"file:{kanji_dict}?mode=ro", uri=True).execute(
        "SELECT character, meanings, on_readings, kun_readings FROM kanji")]
    Path(out).unlink(missing_ok=True)
    con = sqlite3.connect(out)
    con.executescript("""
      CREATE TABLE spellings (entry_seq INTEGER, ord INTEGER, form TEXT, tag TEXT, common INTEGER, kana INTEGER, readings TEXT);
      CREATE TABLE notes (entry_seq INTEGER, note TEXT);
      CREATE TABLE kanji (character TEXT PRIMARY KEY, meanings TEXT, on_readings TEXT, kun_readings TEXT);
      CREATE TABLE alike (character TEXT, ord INTEGER, other TEXT);
      CREATE TABLE kanji_words (character TEXT, ord INTEGER, word TEXT, reading TEXT, gloss TEXT);""")
    con.executemany("INSERT INTO spellings VALUES (?,?,?,?,?,?,?)", spellings)
    con.executemany("INSERT INTO notes VALUES (?,?)", dict.fromkeys(notes))
    con.executemany("INSERT INTO kanji VALUES (?,?,?,?)", kanji)
    con.executemany("INSERT INTO alike VALUES (?,?,?)", alike(kradfile, {k: min(w[1] for w in ws) for k, ws in words.items()}))
    con.executemany("INSERT INTO kanji_words VALUES (?,?,?,?,?)", [(k, i, *w[2:]) for k, ws in words.items() for i, w in enumerate(sorted(ws))])
    con.executescript("CREATE INDEX i1 ON spellings(entry_seq); CREATE INDEX i2 ON notes(entry_seq); CREATE INDEX i3 ON kanji_words(character); CREATE INDEX i5 ON kanji_words(word); CREATE INDEX i6 ON alike(character); CREATE INDEX i4 ON spellings(form); VACUUM;")
    con.commit()


if __name__ == "__main__":
    main(*sys.argv[1:])
