import io
import wave

import pytest
from fastapi.testclient import TestClient

from test_books import OPF, PNG, epub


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
    assert client.get(f"/api/docs/{doc['id']}/pos").json() == 1
    got = client.get(f"/api/docs/{doc['id']}").json()
    assert (got["pos"], got["sentences"][1]["note"], got["sentences"][1]["star"]) == (1, "cat", 1)


def test_recent_is_the_text_read_last(client, doc):
    other = client.post("/api/docs", json={"text": "犬がいる。"}).json()["id"]
    client.patch(f"/api/docs/{other}", json={"pos": 0})
    client.patch(f"/api/docs/{doc['id']}", json={"pos": 1})
    got = client.get("/api/recent").json()
    assert (got["id"], got["pos"], got["total"], got["book"]) == (doc["id"], 1, 2, None)


def test_recent_skips_a_finished_pasted_text(client, doc):
    client.patch(f"/api/docs/{doc['id']}", json={"pos": 0})
    one = client.post("/api/docs", json={"text": "犬がいる。"}).json()["id"]
    client.patch(f"/api/docs/{one}", json={"pos": 0})
    assert client.get("/api/recent").json()["id"] == doc["id"]
    client.delete(f"/api/docs/{doc['id']}")
    assert client.get("/api/recent").json()["id"] == one  # nothing else to carry on with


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


def test_lookup_uses_the_sentence_reading(client):
    ask = lambda read: client.post("/api/lookup", json={"words": [{"s": "辛い", "base": "辛い", "read": read}], "i": 0}).json()
    assert ask("からい")[0]["entries"][0]["reading"] == "からい"
    assert ask("つらい")[0]["entries"][0]["reading"] == "つらい"
    assert client.post("/api/lookup", json={"words": [], "i": 0}).status_code == 422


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
    assert after["opened"] and chapter["opened"] is None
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


def test_book_chapters_link_up_and_stars_are_listed(client):
    book_id = client.post("/api/extract", files={"file": ("a.epub", epub())}).json()["book_id"]
    chapters = client.get(f"/api/books/{book_id}").json()["chapters"]
    opened = [client.get(f"/api/docs/{client.post(f'/api/chapters/{c['id']}/open').json()['id']}").json() for c in chapters]
    assert opened[0]["prev"] is None and opened[-1]["next"] is None
    assert opened[0]["next"]["id"] == chapters[1]["id"] and opened[1]["prev"]["id"] == chapters[0]["id"]
    s = opened[1]["sentences"][0]
    client.patch(f"/api/sentences/{s['id']}", json={"star": True})
    star = next(x for x in client.get("/api/stars").json() if x["id"] == s["id"])
    assert (star["doc_id"], star["idx"], star["book"]) == (opened[1]["id"], 0, "猫の本")
    client.patch(f"/api/sentences/{s['id']}", json={"star": False})
    assert s["id"] not in [x["id"] for x in client.get("/api/stars").json()]
    assert client.get(f"/api/books/{book_id}/difficulty").json() is None
    client.delete(f"/api/books/{book_id}")


def test_shelf_is_ordered_by_last_read(client):
    add = lambda t: client.post("/api/extract", files={"file": ("a.epub", epub(**{"O/c.opf": OPF.replace("猫の本", t)}))}).json()["book_id"]
    first, second, third = add("一"), add("二"), add("三")
    order = lambda: [b["id"] for b in client.get("/api/books").json()]
    assert order() == [third, second, first]
    chapter = client.get(f"/api/books/{first}").json()["chapters"][0]["id"]
    client.patch(f"/api/docs/{client.post(f'/api/chapters/{chapter}/open').json()['id']}", json={"pos": 0})
    assert order() == [first, third, second]
    for b in (first, second, third):
        client.delete(f"/api/books/{b}")


def test_a_drawn_cover_can_replace_the_books_own(client):
    book_id = client.post("/api/extract", files={"file": ("a.epub", epub())}).json()["book_id"]
    art = lambda: [b["art"] for b in client.get("/api/books").json() if b["id"] == book_id]
    assert art() == [None]
    assert client.patch(f"/api/books/{book_id}", json={"art": "fox-sun-4831"}).status_code == 204
    assert art() == ["fox-sun-4831"] and client.get(f"/api/books/{book_id}").json()["art"] == "fox-sun-4831"
    assert client.patch(f"/api/books/{book_id}", json={"art": "<svg>"}).status_code == 422
    assert client.patch("/api/books/999999", json={"art": None}).status_code == 404
    client.patch(f"/api/books/{book_id}", json={"art": None})
    assert art() == [None] and client.get(f"/api/books/{book_id}/cover").content == PNG
    client.delete(f"/api/books/{book_id}")


def test_browsers_check_for_updated_pages(client):
    first = client.get("/style.css")
    assert first.headers["cache-control"] == "no-cache"
    again = client.get("/style.css", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and again.headers["cache-control"] == "no-cache"


def test_settings_are_shared(client):
    assert client.get("/api/settings").json() == {}
    client.patch("/api/settings", json={"speed": "0.9", "voice": "misa"})
    client.patch("/api/settings", json={"speed": "0.75"})
    assert client.get("/api/settings").json() == {"speed": "0.75", "voice": "misa"}
    assert client.patch("/api/settings", json={"colour": "red"}).status_code == 422
