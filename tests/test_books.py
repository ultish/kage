import io
import struct
import zipfile

import pytest

import books

XHTML = '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head><body>{}</body></html>'
OPF = """<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>猫の本</dc:title><dc:creator>夏目</dc:creator><dc:description>&lt;p&gt;猫の話&lt;/p&gt;</dc:description></metadata>
<manifest><item id="n" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="c" href="c.png" media-type="image/png" properties="cover-image"/><item id="a" href="t/a%20b.xhtml" media-type="application/xhtml+xml"/></manifest>
<spine><itemref idref="n"/><itemref idref="a"/></spine></package>"""
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077 53de0000000c4944415408d763b0f7dd0b0002a0015b9ccdf66e0000000049454e44ae426082".replace(" ", ""))
NAV = XHTML.replace("<html ", '<html xmlns:epub="http://www.idpf.org/2007/ops" ').format(
    '<nav epub:type="toc"><ol><li><a href="t/a%20b.xhtml#c1">第一章</a></li><li><a href="t/a%20b.xhtml#c2">第二章</a></li></ol></nav>')
PAGE = XHTML.format('<h1 id="c1">第一章</h1><p><ruby>吾輩<rp>（</rp><rt>わがはい</rt><rp>）</rp></ruby>は\n  猫である。</p>'
                    '<h1 id="c2">第二章</h1><p>名前は<br/>まだ無い。</p>')
CONTAINER = '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="O/c.opf"/></rootfiles></container>'


def epub(**extra):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in {"META-INF/container.xml": CONTAINER, "O/c.opf": OPF, "O/nav.xhtml": NAV, "O/t/a b.xhtml": PAGE, "O/c.png": PNG, **extra}.items():
            z.writestr(name, body)
    return buf.getvalue()


def mobi6(html: str, encryption=0) -> bytes:
    """A minimal uncompressed MOBI 6 file."""
    text, title = html.encode(), "猫の本".encode()
    chunks = [text[i:i + 4096] for i in range(0, len(text), 4096)]
    header = bytearray(232)
    header[0:4] = b"MOBI"
    struct.pack_into(">IIIII", header, 4, 232, 2, 65001, 1, 6)
    for off in range(24, 64, 4):
        struct.pack_into(">I", header, off, 0xFFFFFFFF)
    struct.pack_into(">I", header, 64, len(chunks) + 1)
    struct.pack_into(">III", header, 68, 16 + 232, len(title), 0x411)
    struct.pack_into(">I", header, 88, 6)
    struct.pack_into(">I", header, 92, len(chunks) + 1)
    struct.pack_into(">I", header, 228, 0xFFFFFFFF)
    rec0 = struct.pack(">HHIHHHH", 1, 0, len(text), len(chunks), 4096, encryption, 0) + bytes(header) + title + b"\0" * 4
    records = [rec0, *chunks, b"\xe9\x8e\x0d\x0a"]
    pos, table = 78 + 8 * len(records) + 2, b""
    for i, r in enumerate(records):
        table += struct.pack(">II", pos, i)
        pos += len(r)
    return b"book".ljust(32, b"\0") + b"\0" * 28 + b"BOOKMOBI" + b"\0" * 8 + struct.pack(">H", len(records)) + table + b"\0\0" + b"".join(records)


def test_epub_chapters_without_furigana():
    assert books.read_book(epub()) == {"title": "猫の本", "author": "夏目", "publisher": "", "description": "猫の話", "cover": PNG, "chapters": [
        {"title": "第一章", "text": "第一章\n吾輩は猫である。"},
        {"title": "第二章", "text": "第二章\n名前は\nまだ無い。"}]}


def test_cover_must_be_a_real_image():
    assert books.read_book(epub(**{"O/c.png": "<svg onload='x()'/>"}))["cover"] is None


def test_ruby_without_closing_tags():
    t = books.Text()
    t.feed("<ruby>漢<rt>かん<rb>字<rt>じ</ruby>だ。")
    t.close()
    assert "".join(t.out) == "漢字だ。"


def test_mobi_text():
    book = books.read_book(mobi6("<html><head></head><body><p><ruby>猫<rt>ねこ</rt></ruby>である。</p><p>名前はまだ無い。</p></body></html>"))
    assert book["title"] == "猫の本"
    assert "\n".join(c["text"] for c in book["chapters"]) == "猫である。\n名前はまだ無い。"


@pytest.mark.parametrize("data", [
    mobi6("<p>猫</p>", encryption=2),
    epub(**{"META-INF/encryption.xml": '<e xmlns:x="http://www.w3.org/2001/04/xmlenc#"><x:EncryptionMethod Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></e>'}),
])
def test_protected_books_say_so(data):
    with pytest.raises(books.BookError, match="copy-protected"):
        books.read_book(data)


@pytest.mark.parametrize("data", [b"PK\x03\x04junk", b"\0" * 60 + b"BOOKMOBI" + b"\0" * 50])
def test_damaged_books_say_so(data):
    with pytest.raises(books.BookError, match="damaged"):
        books.read_book(data)


def test_other_files_are_not_books():
    assert books.read_book("猫です。".encode()) is None
