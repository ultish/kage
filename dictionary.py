"""What a word in a sentence means: the longest phrase it's part of first, then the word itself, then the phrase's other words."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import spelling
import usage
from reading import hiragana
from text import DIGITS, KANJI

DICTS = Path(__file__).parent / "data"
LONGEST = 10  # words in a phrase
WRITTEN = re.compile(f"[{KANJI}ァ-ヺ]")
# Everyday words usually written in kana, and which of their many homophones they are.
USUAL = {"いる": "居る", "ある": "有る", "する": "為る", "なる": "成る", "くる": "来る", "いく": "行く", "いう": "言う", "みる": "見る", "できる": "出来る",
         "やる": "遣る", "くれる": "呉れる", "おく": "置く", "いい": "良い", "もの": "物", "こと": "事", "とき": "時", "ところ": "所", "ない": "無い"}

# Grammar the dictionary has no entry for under this spelling, or buries among nouns that sound the same.
GRAMMAR = {"た": "past tense", "て": "joins this to what follows, like “and”", "ます": "polite verb ending", "ん": "short for の when explaining, or for ない (not)",
           "お": "polite prefix", "ご": "polite prefix", "う": "let’s …; probably …", "よう": "let’s …; seems like …", "てる": "short for ている: is doing", "とく": "short for ておく: do in advance",
           "ちゃう": "short for てしまう: end up doing", "じゃう": "short for でしまう: end up doing", "よ": "adds emphasis; “you know”", "ば": "if", "たら": "if; when", "たり": "doing things like …",
           "ぬ": "not (literary)", "ず": "without doing", "な": "links a word to the noun after it; at the end of a sentence, softens it or forbids", "さ": "casual emphasis; turns an adjective into a noun",
           "ぞ": "strong casual emphasis", "ぜ": "casual emphasis", "へ": "to; towards", "や": "and (among other things)", "し": "and what’s more", "せる": "make or let someone do"}
SAME = {"みんな": "皆", "ほんと": "本当", "ほんとに": "本当に", "だよ": "だ", "ございました": "御座る"}
ENDINGS = {"た", "て", "だ", "で", "ず"}
POTENTIAL = dict(zip("えけせてねべめれげ", "うくすつぬぶむるぐ"))


def open_dict(name: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{DICTS / name}.sqlite?mode=ro", uri=True)


def _find(con, form: str, read: str, phrase: bool, limit: int) -> list[dict]:
    """Entries spelled this way or, for words in kana, said this way."""
    usual = USUAL.get(form, "")
    if form == "来る" and not read.startswith("きた"):
        read = "くる"  # 来た is きた, but the verb isn't きたる
    rows = con.execute("""SELECT e.entry_seq, e.reading, e.is_common, 1 AS spelled FROM headwords h JOIN entries e USING (entry_seq) WHERE h.headword = ?""", (form,)).fetchall()
    if not re.search(f"[{KANJI}]", form):
        rows += con.execute("SELECT entry_seq, reading, is_common, 0 FROM entries WHERE reading = ?", (form,)).fetchall()
    found = {}
    for seq, reading, common, spelled in rows:
        kanji = next((h for h, in con.execute("SELECT headword FROM headwords WHERE entry_seq = ? ORDER BY rowid", (seq,)) if WRITTEN.search(h)), "")
        senses = [{"pos": p, "glosses": g} for p, g in con.execute("SELECT pos, glosses FROM senses WHERE entry_seq = ? ORDER BY sense_order LIMIT 3", (seq,))]
        if phrase and not WRITTEN.search(form) and not common and not any("expression" in s["pos"] for s in senses):
            continue  # kana that happens to sound like a rare word
        rank = (kanji != usual if usual else 0, reading != read, reading[:1] != read[:1], not common, not spelled, seq)
        if senses and (seq not in found or rank < found[seq][0]):
            found[seq] = (rank, {"seq": seq, "reading": reading, "kanji": "" if WRITTEN.search(form) else kanji, "senses": senses})
    return [e for _, e in sorted(found.values(), key=lambda x: x[0])][:limit]


def _forms(words: list[dict]) -> list[str]:
    """As written, and with the last word in its dictionary form: 気になっ -> 気になる."""
    *before, last = words
    start = "".join(w["base"] if re.search(f"[{DIGITS}]", w["s"]) else w["s"].strip() for w in before)
    end = last["base"] if re.search(f"[{DIGITS}]", last["s"]) else last["s"].strip()
    return list(dict.fromkeys((start + end, start + last["base"])))


def lookup(words: list[dict], i: int) -> list[dict]:
    """Matches for word i of a sentence. Each covers words a to b, not including b."""
    if not words[i]["base"]:
        return []
    with closing(open_dict("jmdict")) as con, closing(open_dict("pitch_accent")) as accents, closing(open_dict("spellings")) as spelled, closing(open_dict("word_frequency")) as ranks:
        def match(a, b, limit):
            span = words[a:b]
            forms = _forms(span) if b - a > 1 else list(dict.fromkeys((span[0]["base"], *_forms(span))))
            if b - a == 1:
                base = span[0]["base"]
                if base in GRAMMAR:
                    return {"form": base, "a": a, "b": b, "entries": [{"reading": base, "kanji": "", "pitch": "", "senses": [{"pos": "grammar", "glosses": GRAMMAR[base]}]}]}
                forms += [hiragana(base), SAME.get(base, base), *([base[:-1]] if base[-1] == "と" else [])]  # ぴょんと -> ぴょん
                if base[-1:] == "る" and base[-2:-1] in POTENTIAL:
                    forms.append(base[:-2] + POTENTIAL[base[-2]])  # 飛べる -> 飛ぶ
            for form in forms:
                if b - a > 1 and not WRITTEN.search(form) and len(form) < 4:
                    continue
                entries = _find(con, form, "".join(w["read"] for w in span), b - a > 1, limit)
                for e in entries:
                    hit = accents.execute("SELECT patterns FROM accents WHERE headword IN (?, ?) AND reading = ?", (form, e["kanji"], e["reading"])).fetchone()
                    e["pitch"] = hit[0] if hit else ""
                if b - a == 1:
                    for n, e in enumerate(entries):
                        e["use"] = usage.about(con, e["seq"], "" if n else form)
                if entries and b - a == 1:
                    entries[0]["spelling"] = spelling.about(spelled, ranks, entries[0]["seq"], form)
                if entries:
                    return {"form": form, "a": a, "b": b, "entries": entries}

        first, end = i, i + 1
        while first > 0 and i - first < LONGEST - 1 and words[first - 1]["base"]:
            first -= 1
        while end < len(words) and end - i < LONGEST and words[end]["base"]:
            end += 1
        spans = [(a, b) for a in range(first, i + 1) for b in range(i + 1, end + 1) if 1 < b - a <= LONGEST]
        phrases = []
        for a, b in sorted(spans, key=lambda s: (s[0] - s[1], -s[0])):
            if m := match(a, b, 2):
                phrases.append(m)
                if len(phrases) == 3:
                    break
        # 来た and 急いで are usually just the verb, so the phrase of that name comes second.
        verbs = [m for m in phrases if all(w["base"] in ENDINGS for w in words[m["a"] + 1:m["b"]])]
        found = [*(m for m in phrases if m not in verbs), match(i, i + 1, 4), *verbs]
        if phrases:
            found += [match(k, k + 1, 1) for k in range(phrases[0]["a"], phrases[0]["b"])
                      if k != i and (WRITTEN.search(words[k]["s"]) or len(words[k]["s"]) > 1)]
    return [m for m in found if m]
