import difficulty

EASY = "わたしは学校へ行きます。今日は天気がいいです。友だちといっしょにご飯を食べました。" * 20
HARD = "本契約に基づく債権を譲渡し、又は担保の用に供する場合には、相手方の書面による事前の承諾を得なければならない。" * 40


def test_harder_text_and_lower_levels_mean_more_new_words():
    easy, hard = difficulty.measure([EASY]), difficulty.measure([HARD])
    assert easy["levels"]["N3"]["new"] < .5 < 3 < hard["levels"]["N3"]["new"]
    assert easy["sentence"] < hard["sentence"]
    new = [hard["levels"][n]["new"] for n in ("N5", "N4", "N3", "N2", "N1")]
    assert new == sorted(new, reverse=True)


def test_spelling_in_kana_does_not_make_a_word_rare():
    assert difficulty.rank("むこう") <= difficulty.rank("向こう") * 2
    assert difficulty.rank("すぐに") < 2000


def test_too_little_text():
    assert difficulty.measure(["猫がいる。"]) is None
