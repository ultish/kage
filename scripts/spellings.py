"""Builds data/spellings.sqlite: how each word can be written, and what its kanji mean.

usage: spellings.py JMdict_e.gz kanji_dict.sqlite word_frequency.sqlite out.sqlite"""
import gzip
import io
import re
import sqlite3
import sys
from pathlib import Path
from xml.etree import ElementTree

TAGS = {"rK": "rare", "oK": "old", "iK": "irregular", "sK": "hidden", "io": "irregular"}
KANJI = re.compile("[㐀-䶿一-鿿]")
USED_AS = re.compile(r"usu\. as|as in|as part of|\.\.\.|…|～|〜")  # about a phrase, not about how to spell the word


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


def main(jmdict, kanji_dict, frequency, out):
    ranks = dict(sqlite3.connect(f"file:{frequency}?mode=ro", uri=True).execute("SELECT lemma, rank FROM words"))
    spellings, notes, words = [], [], {}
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
        if common and not tag and not kana and len(name) > 1 and all(map(KANJI.match, name)) and name in ranks and readings[name]:
            for k in set(name):
                words.setdefault(k, []).append((len(name) > 2, ranks[name], name, readings[name][0], re.sub(r" \(.*?\)", "", senses[0][0][0])))
    meanings = {}
    for k, m in sqlite3.connect(f"file:{kanji_dict}?mode=ro", uri=True).execute("SELECT character, meanings FROM kanji"):
        meanings[k] = "; ".join(m.split("; ")[:4])
    Path(out).unlink(missing_ok=True)
    con = sqlite3.connect(out)
    con.executescript("""
      CREATE TABLE spellings (entry_seq INTEGER, ord INTEGER, form TEXT, tag TEXT, common INTEGER, kana INTEGER, readings TEXT);
      CREATE TABLE notes (entry_seq INTEGER, note TEXT);
      CREATE TABLE kanji (character TEXT PRIMARY KEY, meanings TEXT);
      CREATE TABLE kanji_words (character TEXT, ord INTEGER, word TEXT, reading TEXT, gloss TEXT);""")
    con.executemany("INSERT INTO spellings VALUES (?,?,?,?,?,?,?)", spellings)
    con.executemany("INSERT INTO notes VALUES (?,?)", dict.fromkeys(notes))
    con.executemany("INSERT INTO kanji VALUES (?,?)", meanings.items())
    con.executemany("INSERT INTO kanji_words VALUES (?,?,?,?,?)", [(k, i, *w[2:]) for k, ws in words.items() for i, w in enumerate(sorted(ws)[:5])])
    con.executescript("CREATE INDEX i1 ON spellings(entry_seq); CREATE INDEX i2 ON notes(entry_seq); CREATE INDEX i3 ON kanji_words(character); CREATE INDEX i4 ON spellings(form); VACUUM;")
    con.commit()


if __name__ == "__main__":
    main(*sys.argv[1:])
