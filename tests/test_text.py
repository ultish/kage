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
