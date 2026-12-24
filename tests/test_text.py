import pytest

import text as jp


def test_splits_sentences_and_keeps_closing_quotes():
    assert jp.split_sentences("「行くの？」と聞いた。はい。\n\n次の段落") == [
        (0, "「行くの？」"), (0, "と聞いた。"), (0, "はい。"), (1, "次の段落")]


def test_drops_pieces_with_nothing_to_say():
    assert jp.split_sentences("……。\n＊＊＊\n猫。") == [(2, "猫。")]


def test_rejoins_lines_broken_mid_sentence():
    assert jp.rejoin_lines("吾輩は猫である。名前は\nまだ無い。\n\nどこで生れたか") == "吾輩は猫である。名前はまだ無い。\nどこで生れたか"


def test_short_heading_stays_on_its_own_line():
    assert jp.rejoin_lines("第一章\n吾輩は猫である。名前はまだ無い。").split("\n")[0] == "第一章"


@pytest.mark.parametrize("s", ["今日は ABC の料理を食べました、「はい」。", "３時15分に100円。", "…え？　本当！", "ｶﾞｲﾄﾞを読む。", "😀猫だ。"])
def test_tokens_rebuild_the_sentence(s):
    assert "".join(t["s"] for t in jp.tokens(s)) == s


def test_tokens_give_dictionary_form():
    assert "食べる" in [t["base"] for t in jp.tokens("昨日食べました。")]


@pytest.mark.parametrize("text, readings", [
    ("あれは７日前の出来事だった。", {"７日": "なのか", "前": "まえ", "出来事": "できごと"}),
    ("２週間が経ち、病院に行く。", {"２": "に", "週間": "しゅうかん", "経ち": "たち", "病院": "びょういん"}),
    ("2026年11月8日です。", {"2026": "にせんにじゅうろく", "年": "ねん", "8日": "ようか"}),
    ("午後３時３０分に1,200人が来た。", {"３０": "さんじゅっ", "分": "ぷん", "1,200": "せんにひゃく", "来": "き"}),
    ("その\"10\"と1-2-3の家。", {"10": "じゅう", "家": "いえ"}),
])
def test_sentences_with_numbers_keep_their_furigana(text, readings):
    words = jp.tokens(text)
    assert "".join(w["s"] for w in words) == text
    assert "".join(p for w in words for p, _ in w["ruby"]) == text
    found = {w["s"]: w["read"] for w in words}
    assert {k: found.get(k) for k in readings} == readings
    assert ["７日", "なのか"] in jp.ruby_line("７日前")


def test_spellings_the_model_takes_for_another_verb():
    s = "意味が解るまで待つ。"
    assert next(w for w in jp.tokens(s) if w["s"] == "解る")["read"] == "わかる"
    assert jp.spoken(s, {}) == "意味がわかるまで待つ。"
    assert jp.spoken("紐が解ける。", {}) == "紐が解ける。"
    assert next(w for w in jp.tokens(s, fixes={"解る": "とける"}) if w["s"] == "解る")["read"] == "とける"
