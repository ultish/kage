import hashlib
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Annotated, Literal

import pypdfium2 as pdfium
from fastapi import FastAPI, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import books
import dictionary
import difficulty
import kanji
import text as jp
import voice

ROOT = Path(__file__).parent
DATA = Path(os.environ.get("KAGE_DATA", ROOT / "data"))
DICTS = ROOT / "data"
MAX_UPLOAD = 50 * 1024 * 1024

app = FastAPI(title="kage")


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DATA / "kage.sqlite")
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


DATA.mkdir(parents=True, exist_ok=True)
with closing(db()) as _con:
    _con.executescript("""
    CREATE TABLE IF NOT EXISTS docs (
      id INTEGER PRIMARY KEY, title TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0,
      created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS sentences (
      id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES docs(id) ON DELETE CASCADE,
      idx INTEGER NOT NULL, para INTEGER NOT NULL, text TEXT NOT NULL,
      say TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', star INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX IF NOT EXISTS idx_sentences_doc ON sentences(doc_id, idx);
    CREATE TABLE IF NOT EXISTS books (
      id INTEGER PRIMARY KEY, sha TEXT NOT NULL UNIQUE, title TEXT NOT NULL, author TEXT NOT NULL,
      publisher TEXT NOT NULL, description TEXT NOT NULL, cover BLOB,
      created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS chapters (
      id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
      idx INTEGER NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_chapters_book ON chapters(book_id, idx);
    CREATE TABLE IF NOT EXISTS fixes (
      word TEXT NOT NULL, reading TEXT NOT NULL,
      sentence_id INTEGER REFERENCES sentences(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE UNIQUE INDEX IF NOT EXISTS idx_fixes ON fixes(word, ifnull(sentence_id, 0));
    """)
    if "chapter_id" not in [c["name"] for c in _con.execute("PRAGMA table_info(docs)")]:
        _con.execute("ALTER TABLE docs ADD COLUMN chapter_id INTEGER REFERENCES chapters(id) ON DELETE CASCADE")
    if "difficulty" not in [c["name"] for c in _con.execute("PRAGMA table_info(books)")]:
        _con.execute("ALTER TABLE books ADD COLUMN difficulty TEXT")
    if "art" not in [c["name"] for c in _con.execute("PRAGMA table_info(books)")]:
        _con.execute("ALTER TABLE books ADD COLUMN art TEXT")  # a drawn cover chosen in place of the book's own
    if "opened" not in [c["name"] for c in _con.execute("PRAGMA table_info(docs)")]:
        _con.execute("ALTER TABLE docs ADD COLUMN opened TEXT")
    if "far" not in [c["name"] for c in _con.execute("PRAGMA table_info(docs)")]:
        _con.execute("ALTER TABLE docs ADD COLUMN far INTEGER NOT NULL DEFAULT 0")  # the furthest sentence reached; pos also moves back
        _con.execute("UPDATE docs SET far = pos")
        _con.commit()
    _con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_docs_chapter ON docs(chapter_id)")


class NewDoc(BaseModel):
    title: str = Field(default="", max_length=200)
    text: str = Field(max_length=2_000_000)


class BookPatch(BaseModel):
    art: str | None = Field(pattern=r"^[a-z]+-[a-z]+-\d{1,6}$")


class DocPatch(BaseModel):
    pos: int = Field(ge=0)


class SentencePatch(BaseModel):
    say: str | None = Field(default=None, max_length=1000)
    note: str | None = Field(default=None, max_length=5000)
    star: bool | None = None


class Fix(BaseModel):
    word: str = Field(min_length=1, max_length=50)
    reading: str = Field(max_length=50)
    everywhere: bool = False


class Word(BaseModel):
    s: str = Field(max_length=2000)
    base: str | None = Field(default=None, max_length=200)
    read: str = Field(default="", max_length=400)


class Lookup(BaseModel):
    words: list[Word] = Field(max_length=2000)
    i: int = Field(ge=0)


class Texts(BaseModel):
    texts: list[Annotated[str, Field(max_length=20_000)]] = Field(max_length=1000)


Setting = Literal["mode", "speed", "voice", "furigana", "level", "quiet-speed", "pitch-panel"]


@app.get("/api/settings")
def get_settings():
    """The reader's settings, shared by every device."""
    with closing(db()) as con:
        return {r["name"]: r["value"] for r in con.execute("SELECT name, value FROM settings")}


@app.patch("/api/settings", status_code=204)
def save_settings(patch: dict[Setting, Annotated[str, Field(max_length=20)]]):
    with closing(db()) as con, con:
        con.executemany("INSERT INTO settings VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET value = excluded.value", patch.items())


@app.post("/api/ruby")
def ruby(body: Texts):
    """Furigana for titles and other text outside the reader."""
    with closing(db()) as con:
        fixes = {r["word"]: r["reading"] for r in con.execute("SELECT word, reading FROM fixes WHERE sentence_id IS NULL")}
    return [jp.ruby_line(t, fixes) for t in body.texts]


@app.post("/api/extract")
def extract(file: UploadFile):
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "That file is over 50 MB.")
    name = Path(file.filename or "").stem
    if data.startswith(b"%PDF"):
        try:
            body = jp.extract_pdf(data)
        except pdfium.PdfiumError:
            raise HTTPException(422, "Couldn't open that PDF. It may be damaged or password-protected.")
        if not jp.JAPANESE.search(body):
            raise HTTPException(422, "No Japanese text found in that PDF. It may be a scan, which isn't supported yet.")
        return {"title": name, "text": body}
    try:
        book = books.read_book(data)
    except books.BookError as e:
        raise HTTPException(422, str(e))
    if book:
        if not any(jp.JAPANESE.search(c["text"]) for c in book["chapters"]):
            raise HTTPException(422, "No Japanese text found in that book. Its pages may be images.")
        return {"book_id": save_book(book, name, hashlib.sha256(data).hexdigest())}
    for enc in ("utf-8-sig", "cp932"):
        try:
            return {"title": name, "text": data.decode(enc)}
        except UnicodeDecodeError:
            pass
    raise HTTPException(422, "That file isn't a PDF, EPUB, MOBI or plain text file.")


def save_book(book: dict, filename: str, sha: str) -> int:
    chapters = [c for c in book["chapters"] if jp.split_sentences(c["text"])]
    with closing(db()) as con, con:
        known = con.execute("SELECT id FROM books WHERE sha = ?", (sha,)).fetchone()
        if known:
            return known["id"]
        book_id = con.execute("INSERT INTO books (sha, title, author, publisher, description, cover) VALUES (?,?,?,?,?,?)",
                              (sha, book["title"] or filename or "Untitled", book["author"], book["publisher"],
                               book["description"], book["cover"])).lastrowid
        con.executemany("INSERT INTO chapters (book_id, idx, title, text) VALUES (?,?,?,?)",
                        [(book_id, i, c["title"], c["text"]) for i, c in enumerate(chapters)])
    return book_id


@app.get("/api/books")
def list_books():
    with closing(db()) as con:
        return [dict(r) for r in con.execute("""
          SELECT b.id, b.title, b.author, b.art, b.cover IS NOT NULL AS has_cover, count(c.id) AS chapters, count(d.id) AS started
          FROM books b LEFT JOIN chapters c ON c.book_id = b.id LEFT JOIN docs d ON d.chapter_id = c.id
          GROUP BY b.id ORDER BY max(d.opened) IS NULL, max(d.opened) DESC, b.id DESC""")]


@app.get("/api/books/{book_id}")
def get_book(book_id: int):
    with closing(db()) as con:
        book = con.execute("""SELECT id, title, author, publisher, description, art, cover IS NOT NULL AS has_cover
          FROM books WHERE id = ?""", (book_id,)).fetchone()
        if not book:
            raise HTTPException(404, "Book not found.")
        chapters = con.execute("""
          SELECT c.id, c.title, length(c.text) AS chars, d.pos, d.opened,
            (SELECT count(*) FROM sentences s WHERE s.doc_id = d.id) AS total
          FROM chapters c LEFT JOIN docs d ON d.chapter_id = c.id WHERE c.book_id = ? ORDER BY c.idx""", (book_id,))
        return {**dict(book), "chapters": [dict(r) for r in chapters]}


@app.patch("/api/books/{book_id}", status_code=204)
def choose_cover(book_id: int, patch: BookPatch):
    """Use a drawn cover (see static/covers.js), or null for the book's own."""
    with closing(db()) as con, con:
        if not con.execute("UPDATE books SET art = ? WHERE id = ?", (patch.art, book_id)).rowcount:
            raise HTTPException(404, "Book not found.")


@app.get("/api/books/{book_id}/difficulty")
def book_difficulty(book_id: int):
    """Worked out once per book, then kept. Null if the book has too little text."""
    with closing(db()) as con:
        row = con.execute("SELECT difficulty FROM books WHERE id = ?", (book_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Book not found.")
        kept = json.loads(row["difficulty"]) if row["difficulty"] else None
        if kept and kept["version"] == difficulty.VERSION:
            return kept["result"]
        texts = [r["text"] for r in con.execute("SELECT text FROM chapters WHERE book_id = ? ORDER BY idx", (book_id,))]
    result = difficulty.measure(texts)
    with closing(db()) as con, con:
        con.execute("UPDATE books SET difficulty = ? WHERE id = ?",
                    (json.dumps({"version": difficulty.VERSION, "result": result}), book_id))
    return result


@app.get("/api/books/{book_id}/cover")
def book_cover(book_id: int):
    with closing(db()) as con:
        row = con.execute("SELECT cover FROM books WHERE id = ?", (book_id,)).fetchone()
    if not row or not row["cover"]:
        raise HTTPException(404, "No cover.")
    return Response(row["cover"], media_type=books.image_type(row["cover"]), headers={"X-Content-Type-Options": "nosniff"})


@app.delete("/api/books/{book_id}", status_code=204)
def delete_book(book_id: int):
    with closing(db()) as con, con:
        con.execute("DELETE FROM books WHERE id = ?", (book_id,))


@app.post("/api/chapters/{chapter_id}/open")
def open_chapter(chapter_id: int):
    with closing(db()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        doc = con.execute("SELECT id FROM docs WHERE chapter_id = ?", (chapter_id,)).fetchone()
        if doc:
            return {"id": doc["id"]}
        chapter = con.execute("SELECT title, text FROM chapters WHERE id = ?", (chapter_id,)).fetchone()
        if not chapter:
            raise HTTPException(404, "Chapter not found.")
        return {"id": insert_doc(con, chapter["title"], jp.split_sentences(chapter["text"]), chapter_id)}


def insert_doc(con, title, parts, chapter_id=None) -> int:
    doc_id = con.execute("INSERT INTO docs (title, chapter_id) VALUES (?,?)", (title, chapter_id)).lastrowid
    con.executemany("INSERT INTO sentences (doc_id, idx, para, text) VALUES (?,?,?,?)",
                    [(doc_id, i, p, s) for i, (p, s) in enumerate(parts)])
    return doc_id


@app.get("/api/docs")
def list_docs():
    with closing(db()) as con:
        return [dict(r) for r in con.execute("""
          SELECT d.id, d.title, d.pos, count(s.id) AS total FROM docs d
          LEFT JOIN sentences s ON s.doc_id = d.id WHERE d.chapter_id IS NULL GROUP BY d.id
          ORDER BY d.opened IS NULL, d.opened DESC, d.id DESC""")]


@app.post("/api/docs", status_code=201)
def create_doc(doc: NewDoc):
    parts = jp.split_sentences(doc.text)
    if not parts or not jp.JAPANESE.search(doc.text):
        raise HTTPException(422, "There's no Japanese text to read.")
    title = doc.title.strip() or parts[0][1][:30]
    with closing(db()) as con, con:
        return {"id": insert_doc(con, title, parts)}


@app.get("/api/stars")
def list_stars():
    """Starred sentences: the text read last first, then in reading order."""
    with closing(db()) as con:
        return [dict(r) for r in con.execute("""
          SELECT s.id, s.doc_id, s.idx, s.text, s.note, d.title, b.title AS book
          FROM sentences s JOIN docs d ON d.id = s.doc_id
          LEFT JOIN chapters c ON c.id = d.chapter_id LEFT JOIN books b ON b.id = c.book_id
          WHERE s.star ORDER BY d.opened IS NULL, d.opened DESC, d.id, s.idx""")]


@app.get("/api/recent")
def recent_doc():
    """The text to carry on with, or null: the one read last, but a finished pasted text only if there's nothing else."""
    with closing(db()) as con:
        row = con.execute("""
          SELECT d.id, d.title, d.pos, b.title AS book, (SELECT count(*) FROM sentences s WHERE s.doc_id = d.id) AS total
          FROM docs d LEFT JOIN chapters c ON c.id = d.chapter_id LEFT JOIN books b ON b.id = c.book_id
          ORDER BY d.opened IS NULL, d.chapter_id IS NULL AND d.pos + 1 >= total, d.opened DESC, d.id DESC LIMIT 1""").fetchone()
    return dict(row) if row else None


@app.get("/api/docs/{doc_id}")
def get_doc(doc_id: int):
    with closing(db()) as con:
        doc = con.execute("""SELECT d.id, d.title, d.pos, c.book_id, c.idx FROM docs d
          LEFT JOIN chapters c ON c.id = d.chapter_id WHERE d.id = ?""", (doc_id,)).fetchone()
        if not doc:
            raise HTTPException(404, "Text not found.")
        rows = con.execute("SELECT id, para, text, say, note, star FROM sentences WHERE doc_id = ? ORDER BY idx", (doc_id,))
        near = lambda order, sign: con.execute(f"""SELECT id, title FROM chapters
          WHERE book_id = ? AND idx {sign} ? ORDER BY idx {order} LIMIT 1""", (doc["book_id"], doc["idx"])).fetchone()
        prev, after = near("DESC", "<"), near("ASC", ">")
        return {**dict(doc), "prev": prev and dict(prev), "next": after and dict(after), "sentences": [dict(r) for r in rows]}


@app.get("/api/docs/{doc_id}/pos")
def get_position(doc_id: int):
    """Just the place, for a page that's already open to check."""
    with closing(db()) as con:
        row = con.execute("SELECT pos FROM docs WHERE id = ?", (doc_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Text not found.")
    return row["pos"]


@app.patch("/api/docs/{doc_id}", status_code=204)
def save_position(doc_id: int, patch: DocPatch):
    with closing(db()) as con, con:
        con.execute("UPDATE docs SET pos = ?1, far = max(far, ?1), opened = strftime('%Y-%m-%d %H:%M:%f') WHERE id = ?2", (patch.pos, doc_id))


@app.delete("/api/docs/{doc_id}", status_code=204)
def delete_doc(doc_id: int):
    with closing(db()) as con, con:
        con.execute("DELETE FROM docs WHERE id = ?", (doc_id,))


def sentence(sid: int) -> sqlite3.Row:
    with closing(db()) as con:
        row = con.execute("SELECT * FROM sentences WHERE id = ?", (sid,)).fetchone()
    if not row:
        raise HTTPException(404, "Sentence not found.")
    return row


@app.patch("/api/sentences/{sid}", status_code=204)
def edit_sentence(sid: int, patch: SentencePatch):
    sentence(sid)
    values = patch.model_dump(exclude_none=True)
    if values:
        with closing(db()) as con, con:
            con.execute(f"UPDATE sentences SET {', '.join(k + ' = ?' for k in values)} WHERE id = ?", (*values.values(), sid))


@app.get("/api/sentences/{sid}/tokens")
def sentence_tokens(sid: int):
    row = sentence(sid)
    return jp.tokens(row["text"], row["say"].strip(), fixes_for(sid))


@app.get("/api/sentences/{sid}/pitch")
def sentence_pitch(sid: int):
    row = sentence(sid)
    return voice.pitch(row["say"].strip() or jp.spoken(row["text"], fixes_for(sid)))


@app.get("/api/docs/{doc_id}/tokens")
def doc_tokens(doc_id: int, start: int = Query(ge=0), n: int = Query(default=20, ge=1, le=50)):
    with closing(db()) as con:
        rows = con.execute("SELECT id, text, say FROM sentences WHERE doc_id = ? ORDER BY idx LIMIT ? OFFSET ?", (doc_id, n, start)).fetchall()
    return [jp.tokens(r["text"], r["say"].strip(), fixes_for(r["id"])) for r in rows]


def fixes_for(sid: int) -> dict[str, str]:
    """The user's corrected readings. One made for this sentence beats one made everywhere."""
    with closing(db()) as con:
        return {r["word"]: r["reading"] for r in con.execute(
            "SELECT word, reading FROM fixes WHERE sentence_id IS NULL OR sentence_id = ? ORDER BY sentence_id IS NOT NULL", (sid,))}


@app.put("/api/sentences/{sid}/fix", status_code=204)
def fix_reading(sid: int, fix: Fix):
    """Correct a word's reading. An empty reading undoes the correction, this sentence's first."""
    sentence(sid)
    read = jp.hiragana(fix.reading.strip())
    if read and not jp.KANA.fullmatch(read):
        raise HTTPException(422, "Write the reading in hiragana or katakana.")
    with closing(db()) as con, con:
        gone = con.execute("DELETE FROM fixes WHERE word = ? AND sentence_id = ?", (fix.word, sid)).rowcount
        if fix.everywhere or not (read or gone):
            con.execute("DELETE FROM fixes WHERE word = ? AND sentence_id IS NULL", (fix.word,))
        if read:
            con.execute("INSERT INTO fixes (word, reading, sentence_id) VALUES (?,?,?)", (fix.word, read, None if fix.everywhere else sid))


@app.get("/api/sentences/{sid}/audio")
def sentence_audio(sid: int, voice_name: str = "misa"):
    if voice_name not in voice.VOICES:
        raise HTTPException(422, "Unknown voice.")
    row = sentence(sid)
    path, (start, end) = voice.speak(row["say"].strip() or jp.spoken(row["text"], fixes_for(sid)), voice_name, DATA / "audio")
    return FileResponse(path, media_type="audio/wav",
                        headers={"X-Speech": f"{start:.3f},{end:.3f}", "Cache-Control": "no-cache"})


@app.post("/api/lookup")
def lookup(body: Lookup):
    """Meanings for one word of a sentence, and for any phrase it's part of."""
    if body.i >= len(body.words):
        raise HTTPException(422, "No such word.")
    return dictionary.lookup([w.model_dump() for w in body.words], body.i)


@app.get("/api/kanji")
def met_kanji():
    """Kanji in what's been read so far, the ones met most first."""
    with closing(db()) as con, closing(dictionary.open_dict("spellings")) as words:
        return kanji.everything(words, con)


@app.get("/api/kanji/{character}")
def one_kanji(character: str):
    with closing(db()) as con, closing(dictionary.open_dict("spellings")) as words, closing(dictionary.open_dict("jmdict")) as jmdict:
        found = kanji.about(words, con, jmdict, character)
    if not found:
        raise HTTPException(404, "Kage doesn’t know that kanji.")
    return found


class Pages(StaticFiles):
    """The page's own files. Browsers ask whether each has changed, so an update shows at once."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", Pages(directory=ROOT / "static", html=True))
