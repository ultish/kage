import io
import wave

import pytest
from fastapi.testclient import TestClient

from test_books import PNG, epub


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    import os
    os.environ["KAGE_DATA"] = str(tmp_path_factory.mktemp("kage"))
    import app
    return TestClient(app.app)


@pytest.fixture
def doc(client):
    r = client.post("/api/docs", json={"text": "辛い料理を食べた。猫がいる。"})
    assert r.status_code == 201
    return client.get(f"/api/docs/{r.json()['id']}").json()


def test_position_and_notes_are_saved(client, doc):
    sid = doc["sentences"][1]["id"]
    client.patch(f"/api/docs/{doc['id']}", json={"pos": 1})
    client.patch(f"/api/sentences/{sid}", json={"note": "cat", "star": True})
    got = client.get(f"/api/docs/{doc['id']}").json()
    assert (got["pos"], got["sentences"][1]["note"], got["sentences"][1]["star"]) == (1, "cat", 1)


def test_recent_is_the_text_read_last(client, doc):
    other = client.post("/api/docs", json={"text": "犬がいる。"}).json()["id"]
    client.patch(f"/api/docs/{other}", json={"pos": 0})
    client.patch(f"/api/docs/{doc['id']}", json={"pos": 1})
    got = client.get("/api/recent").json()
    assert (got["id"], got["pos"], got["total"], got["book"]) == (doc["id"], 1, 2, None)


def test_say_override_changes_audio(client, doc):
    url = f"/api/sentences/{doc['sentences'][0]['id']}/audio"
    before = client.get(url)
    client.patch(f"/api/sentences/{doc['sentences'][0]['id']}", json={"say": "つらい料理を食べた。"})
    after = client.get(url)
    assert before.content != after.content
    with wave.open(io.BytesIO(after.content)) as w:
        length = w.getnframes() / w.getframerate()
    start, end = map(float, after.headers["x-speech"].split(","))
    assert 0 <= start < end <= length and length > 0.8


def test_delete_removes_sentences(client, doc):
    client.delete(f"/api/docs/{doc['id']}")
    assert client.get(f"/api/docs/{doc['id']}").status_code == 404
    assert client.get(f"/api/sentences/{doc['sentences'][0]['id']}/tokens").status_code == 404


def test_text_upload_reads_shift_jis(client):
    r = client.post("/api/extract", files={"file": ("本.txt", "猫です。".encode("cp932"))})
    assert r.json() == {"title": "本", "text": "猫です。"}


def test_bad_uploads_explain_themselves(client):
    assert client.post("/api/extract", files={"file": ("a.pdf", b"%PDF-1.4 junk")}).status_code == 422
    assert client.post("/api/docs", json={"text": "only english"}).status_code == 422


def test_word_lookup_prefers_sentence_reading(client):
    assert client.get("/api/word", params={"base": "辛い", "read": "からい"}).json()[0]["reading"] == "からい"
    assert client.get("/api/word", params={"base": "辛い", "read": "つらい"}).json()[0]["reading"] == "つらい"


def test_book_is_kept_once_with_cover_and_progress(client):
    add = lambda: client.post("/api/extract", files={"file": ("a.epub", epub())}).json()["book_id"]
    book_id = add()
    assert add() == book_id
    assert client.get(f"/api/books/{book_id}/cover").content == PNG
    chapter = client.get(f"/api/books/{book_id}").json()["chapters"][1]
    assert (chapter["title"], chapter["pos"]) == ("第二章", None)
    doc_id = client.post(f"/api/chapters/{chapter['id']}/open").json()["id"]
    client.patch(f"/api/docs/{doc_id}", json={"pos": 2})
    assert client.post(f"/api/chapters/{chapter['id']}/open").json()["id"] == doc_id
    after = client.get(f"/api/books/{book_id}").json()["chapters"][1]
    assert (after["pos"], after["total"]) == (2, 3)
    assert doc_id not in [d["id"] for d in client.get("/api/docs").json()]
    client.delete(f"/api/books/{book_id}")
    assert client.get(f"/api/docs/{doc_id}").status_code == 404


def test_existing_texts_survive_the_upgrade(tmp_path):
    import os, sqlite3, subprocess, sys
    con = sqlite3.connect(tmp_path / "kage.sqlite")
    con.executescript("""CREATE TABLE docs (id INTEGER PRIMARY KEY, title TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0,
      created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP); INSERT INTO docs (title, pos) VALUES ('old', 3);""")
    con.close()
    for _ in range(2):
        out = subprocess.run([sys.executable, "-c", "import app; print(app.list_docs())"], capture_output=True, text=True,
                             env={**os.environ, "KAGE_DATA": str(tmp_path)}, check=True).stdout
        assert "'title': 'old', 'pos': 3" in out


def test_reading_fixes_apply_here_or_everywhere_and_undo(client, doc):
    first = doc["sentences"][0]["id"]
    other = client.get(f"/api/docs/{client.post('/api/docs', json={'text': '料理だ。'}).json()['id']}").json()["sentences"][0]["id"]
    read = lambda sid: next(t["read"] for t in client.get(f"/api/sentences/{sid}/tokens").json() if t["s"] == "料理")
    fix = lambda **kw: client.put(f"/api/sentences/{first}/fix", json={"word": "料理", **kw}).status_code
    assert fix(reading="ニク") == 204 and (read(first), read(other)) == ("にく", "りょうり")
    assert fix(reading="めし", everywhere=True) == 204 and (read(first), read(other)) == ("めし", "めし")
    assert fix(reading="") == 204 and (read(first), read(other)) == ("りょうり", "りょうり")
    assert fix(reading="meal") == 422


def test_tokens_come_in_batches(client, doc):
    got = client.get(f"/api/docs/{doc['id']}/tokens", params={"start": 1, "n": 5}).json()
    assert ["".join(t["s"] for t in s) for s in got] == ["猫がいる。"]


def test_titles_get_furigana(client):
    texts = ["窓ぎわのトットちゃん", "Kage", "本だ。\n猫だ。"]
    got = client.post("/api/ruby", json={"texts": texts}).json()
    assert got[0][0] == ["窓", "まど"] and got[1] == [["Kage", ""]]
    assert ["".join(p[0] for p in line) for line in got] == texts
