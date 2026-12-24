"""Why a word is spelled the way it is: the more common spelling, what sets this one apart, and what its kanji mean elsewhere."""
import re

from text import KANJI

# Nuances JMdict has no note for, or puts badly. Checked against 「異字同訓」の漢字の使い分け例 (文化審議会国語分科会, 2014) where it covers the word.
NOTES = [
    ("解る", "Understanding by working something out: a reason, a problem, how someone feels. Mostly seen in novels."),
    ("判る", "Finding out or identifying something, such as who did it. Mostly seen in novels."),
    ("聴く", "Listening with attention, as to music or a lecture. 聞く is hearing in general, and asking."),
    ("訊く", "Asking a question. Same sound as 聞く, which is the everyday spelling for this too."),
    ("哀しい", "A deeper, more sorrowful sadness. A writer’s choice; 悲しい is always fine."),
    ("観る", "Watching something as a show: a film, a play, a match."),
    ("視る", "Looking hard at something, or inspecting it. Mostly seen in novels."),
    ("診る", "A doctor examining someone. Same sound as 見る."),
    ("看る", "Looking after someone who is ill or old. Same sound as 見る."),
    ("暑い", "Hot weather or a hot room. 熱い is hot to the touch, or passionate."),
    ("熱い", "Hot to the touch, or passionate. 暑い is hot weather."),
    ("早い", "Early, or taking little time. 速い is fast."),
    ("速い", "Fast: high speed. 早い is early."),
    ("暖かい", "Warm weather, rooms and blankets: not cold. 温かい is for food, drinks and kindness."),
    ("温かい", "Warm food and drinks, or a warm heart. 暖かい is for weather and rooms."),
    ("啼く", "A bird or animal crying out. A literary spelling."),
    ("哭く", "Wailing, crying out loud. Stronger than 泣く."),
    ("淋しい", "Lonely. Often chosen for a person’s feelings; 寂しい is the standard spelling."),
    ("身体", "In novels it’s often read からだ, hinting at the whole person. 体 is the everyday spelling."),
    ("恐い", "The same fear as 怖い, which is the everyday spelling."),
    ("固い", "Firm and unshakable: a promise, a friendship, a stubborn head."),
    ("堅い", "Solid all the way through, like wood, or reliable."),
    ("硬い", "Hard like stone, or stiff: a tense face. The opposite of 軟らかい."),
    ("登る", "Climbing by your own effort: a mountain, a tree."),
    ("昇る", "Rising up, like the sun. The opposite of 沈む or 降りる."),
    ("還る", "Going back to where something began. Mostly literary."),
    ("延びる", "Getting postponed or extended: a deadline, a railway line. 伸びる is growing or stretching."),
    ("伸びる", "Growing or stretching: hair, plants, sales. 延びる is being postponed or extended."),
    ("昏い", "Dark or gloomy, like dusk. A literary spelling."),
    ("蒼い", "A pale or deep blue; also a face gone pale. A literary spelling."),
    ("碧い", "A blue-green, like jade or the sea. A literary spelling."),
    ("憶える", "Keeping something in your memory. 覚える is the standard spelling."),
    ("識る", "Knowing something through learning or insight. A literary spelling."),
    ("云う", "An older spelling of 言う, common in books from before the war."),
    ("喰う", "Eating roughly or greedily, or an animal eating."),
    ("棲む", "Animals living somewhere. For people it’s 住む."),
    ("眼", "The eye itself, or a sharp look. 目 is the everyday spelling."),
    ("貌", "A face as a look or appearance. A literary spelling."),
    ("匂い", "Usually a nice smell. 臭い is a bad one."),
    ("臭い", "Usually a bad smell. 匂い is a nice one."),
    ("醒める", "Coming to your senses: from a dream, drink or an illusion."),
    ("計る", "Measuring time, or counting."),
    ("測る", "Measuring length, height, depth or temperature."),
    ("量る", "Weighing something, or measuring how much it holds."),
    ("河", "A large river, such as the Yellow River. 川 is any river."),
    ("街", "Lively streets with shops. 町 is a town."),
    ("華", "Splendour, or the best of something. 花 is a flower."),
    ("脚", "The leg. 足 is the foot, or legs in general."),
    ("訊ねる", "Asking a question. 尋ねる is the standard spelling."),
    ("此の", "An older spelling of この. Common in older books."),
]
NOTE = dict(NOTES)
# KANJIDIC lists every meaning a kanji has had, in no useful order for these.
MEANS = {"聴": "listen closely", "解": "take apart; explain; solve", "判": "judge; tell apart", "想": "imagine; have in mind", "観": "watch; look at closely", "此": "this"}
WHY = {"rare": "a rare spelling today", "old": "an old spelling", "irregular": "an unusual spelling"}
SKIP = re.compile(r"^as |also written|occ\. written|after the|set phrases|gikun")
_kanji = re.compile(f"[{KANJI}]")


def _rank(ranks, word):
    row = ranks.execute("SELECT rank FROM words WHERE lemma = ?", (word,)).fetchone()
    return row[0] if row else 10 ** 9


def about(con, ranks, seq: int, form: str) -> dict | None:
    """con is spellings.sqlite, ranks word_frequency.sqlite, seq the word's entry in JMdict."""
    if not _kanji.search(form):
        return None
    rows = con.execute("SELECT form, tag, kana, readings FROM spellings WHERE entry_seq = ? ORDER BY ord", (seq,)).fetchall()
    mine = next((r for r in rows if r[0] == form), None)
    same, why, others = "", "", []
    if mine:
        said = set(mine[3].split())
        shown = [r for r in rows if r[1] in ("", "rare") and said & set(r[3].split())]
        main = shown[0][0] if shown else form
        reading = mine[3].split()[0] if said else ""
        if mine[2] and reading and _rank(ranks, reading) < _rank(ranks, main):
            main = reading
        if main != form:
            same = main
            why = WHY.get(mine[1]) or ("the more common spelling" if _rank(ranks, main) * 2 < _rank(ranks, form) else "")
        others = [r[0] for r in shown if r[0] not in (form, main) and not r[1]]
        if mine[2] and reading and reading != main:
            others.append(reading)
    notes = [NOTE[form]] if form in NOTE else []
    if not notes:
        found = [n for n, in con.execute("SELECT note FROM notes WHERE entry_seq = ?", (seq,)) if not SKIP.search(n)]
        notes = [n[0].upper() + n[1:] for n in ([n for n in found if form in n] or found)[:2]]
    kanji = []
    for k in dict.fromkeys(_kanji.findall(form)):
        row = con.execute("SELECT meanings FROM kanji WHERE character = ?", (k,)).fetchone()
        if row:
            words = con.execute("SELECT word, reading, gloss FROM kanji_words WHERE character = ? AND word != ? ORDER BY ord LIMIT 3", (k, form)).fetchall()
            kanji.append({"kanji": k, "meanings": MEANS.get(k, row[0]), "words": words})
    if not (same or notes or others or kanji):
        return None
    okurigana = bool(same) and _kanji.findall(same) == _kanji.findall(form)
    return {"same": same, "why": why, "okurigana": okurigana, "others": others, "notes": notes, "kanji": kanji}
