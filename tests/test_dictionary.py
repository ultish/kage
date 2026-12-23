import pytest

import dictionary
import text as jp


def look(sentence, word):
    words = jp.tokens(sentence)
    return dictionary.lookup(words, next(i for i, w in enumerate(words) if w["s"] == word))


@pytest.mark.parametrize("sentence, word, forms", [
    ("（ご存知の通り僕は医者が大嫌いなんだ）", "通り", ["ご存知の通り", "通り", "ご存知"]),
    ("彼のことが気になっていた。", "気", ["気になる", "気"]),
    ("腹が立って仕方がない。", "立っ", ["腹が立つ", "立つ", "腹"]),
    ("薬でなんとかごまかした。", "なん", ["なんとか"]),
    ("あれは７日前だった。", "７日", ["七日"]),
])
def test_phrases_come_first_then_their_words(sentence, word, forms):
    found = [m["form"] for m in look(sentence, word)]
    assert found[0] == forms[0]
    assert [f for f in found if f in forms] == forms


@pytest.mark.parametrize("sentence, word, meaning", [
    ("とても寒い。", "とても", "very"), ("猫がいる。", "いる", "to be"), ("食べてしまう。", "しまう", "to finish"), ("仕事をする。", "する", "to do"),
    ("ガラスの窓。", "ガラス", "glass"), ("空を飛べる。", "飛べる", "to fly"), ("寒かった。", "た", "past tense"), ("友だちが来た。", "来", "to come")])
def test_words_written_in_kana(sentence, word, meaning):
    assert meaning in look(sentence, word)[0]["entries"][0]["senses"][0]["glosses"]


def test_marks_have_no_meaning():
    assert look("猫。", "。") == []
