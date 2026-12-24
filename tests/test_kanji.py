from test_api import client  # noqa: F401


def read(client, text, pos):
    doc = client.post("/api/docs", json={"text": text}).json()["id"]
    client.patch(f"/api/docs/{doc}", json={"pos": pos})
    return doc


def test_a_map_joins_kanji_by_shared_words(client):
    k = client.get("/api/kanji/解").json()
    assert next(o for o in k["around"] if o["kanji"] == "理")["word"]["word"] == "理解"
    around = {o["kanji"] for o in k["around"]}
    assert len(around) == 8


def test_neighbours_that_make_words_together_are_linked(client):
    k = client.get("/api/kanji/母").json()
    around = {o["kanji"] for o in k["around"]}
    assert k["links"]
    for a, b, word in k["links"]:
        assert {a, b} <= around and a in word and b in word and "母" not in word


def test_only_sentences_read_so_far_count(client):
    doc = read(client, "鯨を見た。鮫も見た。鰯は見なかった。", 1)
    seen = {k["kanji"]: k["seen"] for k in client.get("/api/kanji").json()}
    assert seen["鯨"] == seen["鮫"] == 1 and "鰯" not in seen
    assert [(s["doc_id"], s["idx"]) for s in client.get("/api/kanji/鮫").json()["sentences"]] == [(doc, 1)]
    assert client.get("/api/kanji/鰯").json()["sentences"] == []


def test_going_back_does_not_unread(client):
    doc = read(client, "狸がいる。狐もいる。", 1)
    client.patch(f"/api/docs/{doc}", json={"pos": 0})
    assert client.get("/api/kanji/狐").json()["seen"] == 1


def test_words_from_the_readers_own_reading_come_first(client):
    read(client, "雪が溶解した。", 0)
    k = client.get("/api/kanji/解").json()
    assert k["words"][0]["word"] == "溶解" and k["words"][0]["seen"]
    assert "溶" in [o["kanji"] for o in k["around"]]


def test_lookalikes(client):
    assert {"特", "待"} <= {o["kanji"] for o in client.get("/api/kanji/持").json()["alike"]}


def test_a_kanji_without_shared_words_still_has_a_page(client):
    k = client.get("/api/kanji/俺").json()
    assert k["around"] == k["links"] == [] and k["meanings"]


def test_unknown_kanji(client):
    assert client.get("/api/kanji/a").status_code == 404


def test_older_libraries_start_from_the_saved_place(tmp_path):
    import os, sqlite3, subprocess, sys
    from pathlib import Path
    con = sqlite3.connect(tmp_path / "kage.sqlite")
    con.executescript("CREATE TABLE docs (id INTEGER PRIMARY KEY, title TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL DEFAULT ''); INSERT INTO docs (title, pos) VALUES ('本', 7)")
    con.close()
    for _ in range(2):
        subprocess.run([sys.executable, "-c", "import app"], check=True, cwd=Path(__file__).parent.parent, env={**os.environ, "KAGE_DATA": str(tmp_path)})
    assert sqlite3.connect(tmp_path / "kage.sqlite").execute("SELECT pos, far FROM docs").fetchone() == (7, 7)


def test_a_word_already_read_points_to_its_latest_sentence(client):
    doc = read(client, "毎日歩く。今日は雨だ。毎日食べる。明日も食べる。", 2)
    words = {w["word"]: w["seen"] for w in client.get("/api/kanji/日").json()["words"]}
    assert words["毎日"] == {"doc_id": doc, "idx": 2} and words["今日"] == {"doc_id": doc, "idx": 1}
    assert not words["明日"]  # it's in the text, but not read yet
