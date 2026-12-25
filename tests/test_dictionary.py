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


def spelled(sentence, word):
    return next(m for m in look(sentence, word) if m["b"] - m["a"] == 1)["entries"][0]["spelling"]


@pytest.mark.parametrize("sentence, word, same, says", [
    ("意味が解った。", "解っ", "分かる", "working something out"), ("犯人が判る。", "判る", "分かる", "Finding out"), ("音楽を聴く。", "聴く", "聞く", "attention"),
    ("彼に逢いたい。", "逢い", "会う", "intimacy"), ("昔を想う。", "想う", "思う", "heart-felt"), ("此の本を読む。", "此の", "この", "older"), ("暑い日。", "暑い", "", "熱い")])
def test_an_unusual_spelling_is_explained(sentence, word, same, says):
    s = spelled(sentence, word)
    # Which of these is commoner depends on the word list: setup.sh's download and --from-source rank them differently.
    assert (s["same"] == same or {s["same"], same} == {"わかる", "分かる"}) and says in " ".join(s["notes"])


def test_kana_endings_written_differently():
    assert spelled("仕事を行なう。", "行なう")["okurigana"]


def test_kanji_come_with_familiar_words():
    k, = spelled("意味が解った。", "解っ")["kanji"]
    assert k["kanji"] == "解" and "理解" in [w[0] for w in k["words"]]


def test_common_spellings_and_kana_are_left_alone():
    assert spelled("猫がいる。", "猫")["same"] == "" and spelled("猫がいる。", "いる") is None


@pytest.mark.parametrize("word, kind", [
    ("食べる", "everyday"), ("手袋", "less common"), ("佇む", "bookish"), ("俯く", "bookish"), ("眼差し", "rare"),
    ("狐", "less common"),  # written キツネ more often than 狐
    ("母親", "everyday"), ("お母さん", "everyday"), ("祖母", "less common"), ("小学校", "less common")])  # some word lists split these up
def test_how_a_word_is_used(word, kind):
    assert look(word, word)[0]["entries"][0]["use"]["kind"] == kind


def test_numbers_are_not_labelled():
    assert look("九月", "九月")[0]["entries"][0]["use"] is None


def test_an_everyday_word_in_an_unusual_spelling():
    use = look("眼", "眼")[0]["entries"][0]["use"]
    assert (use["kind"], use["usual"]) == ("everyday", False)
