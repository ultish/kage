import gzip
import lzma
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import dictionaries

JMDICT = """<?xml version="1.0"?><!DOCTYPE JMdict [<!ENTITY adj-i "adjective (keiyoushi)"><!ENTITY n "noun (common) (futsuumeishi)">]><JMdict>
<entry><ent_seq>1</ent_seq><k_ele><keb>高い</keb><ke_pri>ichi1</ke_pri></k_ele><r_ele><reb>たかい</reb></r_ele>
<sense><pos>&adj-i;</pos><gloss>high</gloss><gloss>tall</gloss><gloss>a</gloss><gloss>b</gloss></sense><sense><gloss>expensive</gloss></sense></entry>
<entry><ent_seq>2</ent_seq><r_ele><reb>ねこ</reb></r_ele><sense><pos>&n;</pos><gloss>cat</gloss></sense></entry></JMdict>"""


def rows(path, sql):
    return sqlite3.connect(path).execute(sql).fetchall()


def test_meanings_keep_their_part_of_speech(tmp_path):
    (tmp_path / "in.gz").write_bytes(gzip.compress(JMDICT.encode()))
    out = tmp_path / "jmdict.sqlite"
    dictionaries.jmdict(tmp_path / "in.gz", out)
    assert rows(out, "SELECT * FROM entries") == [(1, "たかい", 1), (2, "ねこ", 0)]
    assert rows(out, "SELECT * FROM headwords") == [("高い", 1), ("ねこ", 2)]
    assert rows(out, "SELECT * FROM senses") == [(1, 0, "i-adjective", "high; tall; a"), (1, 1, "i-adjective", "expensive"), (2, 0, "noun", "cat")]


def test_pitch_accents(tmp_path):
    (tmp_path / "in.txt").write_text("２つ\tふたつ\t(副)0,(名)3\nあめ\t\t1\nあめ\t\t0,1\n", encoding="utf-8")
    out = tmp_path / "pitch_accent.sqlite"
    dictionaries.kanjium(tmp_path / "in.txt", out)
    assert rows(out, "SELECT * FROM accents") == [("２つ", "ふたつ", "0,3"), ("あめ", "あめ", "1,0")]


def test_words_are_ranked_and_other_scripts_left_out(tmp_path):
    (tmp_path / "in.xz").write_bytes(lzma.compress("word\tcount\tvideos\nbryan\t99\t1\n猫\t5\t1\nする\t9\t1\n[TOTAL]\t113\t1\n".encode()))
    out = tmp_path / "word_frequency.sqlite"
    dictionaries.tubelex(tmp_path / "in.xz", out)
    assert rows(out, "SELECT * FROM words ORDER BY rank") == [("する", 1), ("猫", 2)]


def test_a_failed_build_keeps_the_old_file(tmp_path):
    (tmp_path / "in.gz").write_bytes(gzip.compress(b"<JMdict></JMdict>"))
    out = tmp_path / "jmdict.sqlite"
    out.write_text("old")
    with pytest.raises(SystemExit):
        dictionaries.jmdict(tmp_path / "in.gz", out)
    assert out.read_text() == "old"
