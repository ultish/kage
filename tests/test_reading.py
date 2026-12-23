import pytest

import reading
import text as jp


def shown(sentence, **kw):
    return "".join(f"{t}({r})" if r else t for w in jp.tokens(sentence, **kw) for t, r in w["ruby"])


@pytest.mark.parametrize("sentence, expected", [
    ("辛い料理を食べました。", "辛(から)い料理(りょうり)を食(た)べました。"),
    ("辛い過去。", "辛(つら)い過去(かこ)。"),
    ("市場で魚を買う。", "市場(いちば)で魚(さかな)を買(か)う。"),
    ("株式市場。", "株式(かぶしき)市場(しじょう)。"),
    ("三本の映画。", "三(さん)本(ぼん)の映画(えいが)。"),
])
def test_furigana_follows_context(sentence, expected):
    assert shown(sentence) == expected


@pytest.mark.parametrize("surface, read, expected", [
    ("引っ越し", "ひっこし", [["引", "ひ"], ["っ", ""], ["越", "こ"], ["し", ""]]),
    ("カタカナ", "かたかな", [["カタカナ", ""]]),
    ("今日", "きょう", [["今日", "きょう"]]),
])
def test_ruby_sits_on_kanji_only(surface, read, expected):
    assert jp.ruby(surface, read) == expected


def test_voice_and_furigana_use_the_same_reading():
    import voice
    assert "k a [ r a ] i" in voice.ja_front.g2p("辛い料理")


def test_fix_changes_furigana_and_voice_text():
    fixes = {"明日": "あす"}
    assert shown("明日は雨だ。", fixes=fixes).startswith("明日(あす)")
    assert jp.spoken("明日は雨だ。", fixes) == "あすは雨だ。"


def test_say_it_as_shows_its_own_reading():
    assert shown("明日は雨だ。", say="あすは雨だ。").startswith("明日(あす)")
    assert shown("明日は雨だ。", say="ぜんぜん違う文。") == "明日は雨だ。"


def drawn(text):
    import voice
    return " ".join("".join(("↑" if h else "↓") + k for k, h in p["moras"]) + ("、" if p["pause"] else "") for p in voice.pitch(text))


@pytest.mark.parametrize("text, expected", [
    ("昨日、辛い料理を食べました。", "↓き↑の↓う、 ↓か↑ら↓い ↑りょ↓う↓り↓を ↓た↑べ↑ま↓し↓た"),
    ("魚を買う。", "↓さ↑か↑な↑を ↓か↑う"),
    ("学校は三本。", "↓が↑っ↑こ↑う↑は ↑さ↓ん↓ぼ↓ん"),
])
def test_pitch_matches_what_the_voice_is_given(text, expected):
    assert drawn(text) == expected
