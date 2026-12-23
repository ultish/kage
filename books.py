"""EPUB and MOBI books as plain-text chapters. Furigana is dropped so words aren't read twice."""
import io
import posixpath
import re
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

import mobi  # noqa: F401  (configures its logging before kindleunpack loads)
from mobi.kindleunpack import unpackBook

MAX_UNPACKED = 300 * 1024 * 1024
FONT_ONLY = {"http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#RC"}
BLOCKS = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "tr", "section", "article", "blockquote", "hr", "dt", "dd"}
SKIP = {"head", "script", "style", "rt", "rp"}
RUBY = {"rt", "rp"}


class BookError(Exception):
    pass


class Text(HTMLParser):
    """Collects visible text into `out` and remembers where each id/anchor starts."""

    def __init__(self):
        super().__init__()
        self.out, self.size, self.anchors, self.skip = [], 0, {}, None

    def add(self, s):
        self.out.append(s)
        self.size += len(s)

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if v and (k == "id" or (k == "name" and tag == "a")):
                self.anchors.setdefault(v, self.size)
        if tag in SKIP and (self.skip is None or self.skip in RUBY):
            self.skip = tag
        elif tag == "rb" and self.skip in RUBY:
            self.skip = None
        elif tag in BLOCKS and not self.skip:
            self.add("\n")

    def handle_endtag(self, tag):
        if tag == self.skip or (tag == "ruby" and self.skip in RUBY):
            self.skip = None
        elif tag in BLOCKS and tag != "br" and not self.skip:
            self.add("\n")

    def handle_data(self, data):
        if not self.skip:
            # A line break in the source is only a space between Latin words, never inside Japanese.
            data = re.sub(r"(?<=[!-~])[ \t]*[\r\n]+[ \t]*(?=[!-~])", " ", data)
            self.add(re.sub(r"[ \t]*[\r\n]+[ \t]*", "", data))


def tidy(s: str) -> str:
    return "\n".join(l for l in (line.strip() for line in s.split("\n")) if l)


def local(e) -> str:
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""


def find(root, name):
    return [e for e in root.iter() if local(e) == name]


def texts(root, name) -> list[str]:
    return [e.text.strip() for e in find(root, name) if e.text and e.text.strip()]


def first(root, name) -> str:
    return next(iter(texts(root, name)), "")


def plain(html: str) -> str:
    t = Text()
    t.feed(html)
    t.close()
    return tidy("".join(t.out))


def image_type(raw: bytes) -> str | None:
    """Raster formats only: an SVG could carry scripts."""
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def cover(read, root, items, base) -> bytes | None:
    named = {m.get("content") for m in find(root, "meta") if m.get("name") == "cover"}
    marked = [i for i in items if "cover-image" in (i.get("properties") or "").split()]
    for item in marked + [i for i in items if i.get("id") in named]:
        try:
            raw = read(posixpath.normpath(posixpath.join(base, unquote(item.get("href", "")))))
        except (KeyError, OSError):
            continue
        if image_type(raw):
            return raw
    return None


def decode(raw: bytes) -> str:
    declared = re.search(rb"""(?:charset|encoding)=["']?([\w-]+)""", raw[:1024])
    for enc in (declared.group(1).decode() if declared else "utf-8", "utf-8", "cp932"):
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            pass
    return raw.decode("utf-8", "replace")


def toc_entries(read, items, base) -> list[tuple[str, str]]:
    """(target, title) pairs from the EPUB 3 nav, or the older NCX."""
    def resolve(doc, href):
        path, _, frag = href.partition("#")
        full = posixpath.normpath(posixpath.join(posixpath.dirname(doc), unquote(path))) if path else doc
        return f"{full}#{unquote(frag)}"

    def parse(item):
        path = posixpath.normpath(posixpath.join(base, unquote(item.get("href", ""))))
        try:
            return path, ET.fromstring(read(path))
        except (KeyError, OSError, ET.ParseError):
            return path, None

    for item in items:
        if "nav" in (item.get("properties") or "").split():
            path, root = parse(item)
            navs = find(root, "nav") if root is not None else []
            toc = next((n for n in navs if any(k.endswith("type") and v == "toc" for k, v in n.attrib.items())), None)
            found = [(resolve(path, a.get("href")), "".join(a.itertext()).strip())
                     for a in (find(toc, "a") if toc is not None else []) if a.get("href")]
            if found:
                return found
    for item in items:
        if item.get("media-type") == "application/x-dtbncx+xml":
            path, root = parse(item)
            found = []
            for point in find(root, "navPoint") if root is not None else []:
                label, content = next(iter(find(point, "text")), None), next(iter(find(point, "content")), None)
                if content is not None and content.get("src"):
                    found.append((resolve(path, content.get("src")), (label.text or "").strip() if label is not None else ""))
            if found:
                return found
    return []


def read_opf(read, opf_path: str) -> dict:
    """`read` returns the bytes of a file inside the book."""
    root = ET.fromstring(read(opf_path))
    base = posixpath.dirname(opf_path)
    items = find(root, "item")
    by_id = {i.get("id"): i for i in items}
    doc, starts = Text(), {}
    for ref in find(root, "itemref"):
        item = by_id.get(ref.get("idref"))
        if item is None or "html" not in item.get("media-type", "") or "nav" in (item.get("properties") or "").split():
            continue
        path = posixpath.normpath(posixpath.join(base, unquote(item.get("href", ""))))
        try:
            raw = read(path)
        except (KeyError, OSError):
            continue
        page = Text()
        page.feed(decode(raw))
        page.close()
        doc.add("\n")
        starts[f"{path}#"] = doc.size
        starts.update({f"{path}#{a}": doc.size + n for a, n in page.anchors.items()})
        doc.add("".join(page.out))
    whole = "".join(doc.out)

    cuts = {}
    for target, title in toc_entries(read, items, base):
        at = starts.get(target, starts.get(target.partition("#")[0] + "#"))
        if at is not None:
            cuts.setdefault(at, title)
    if not cuts:
        cuts = {n: "" for t, n in starts.items() if t.endswith("#")}
    cuts.setdefault(0, "")
    edges = sorted(cuts) + [len(whole)]
    chapters = []
    for a, b in zip(edges, edges[1:]):
        body = tidy(whole[a:b])
        if body:
            chapters.append({"title": cuts[a] or body.split("\n")[0][:30], "text": body})
    return {"title": first(root, "title"), "author": "、".join(texts(root, "creator")), "publisher": first(root, "publisher"),
            "description": plain(first(root, "description")), "cover": cover(read, root, items, base), "chapters": chapters}


def read_epub(data: bytes) -> dict:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
                raise BookError("That book is too large to open.")
            if "META-INF/encryption.xml" in z.namelist():
                methods = {e.get("Algorithm") for e in find(ET.fromstring(z.read("META-INF/encryption.xml")), "EncryptionMethod")}
                if methods - FONT_ONLY:
                    raise BookError("That book is copy-protected (DRM), so it can't be opened.")
            opf = find(ET.fromstring(z.read("META-INF/container.xml")), "rootfile")[0].get("full-path")
            return read_opf(z.read, opf)
    except (zipfile.BadZipFile, KeyError, IndexError, ET.ParseError, RuntimeError) as e:
        raise BookError("Couldn't open that EPUB. It may be damaged.") from e


def read_mobi(data: bytes) -> dict:
    with tempfile.TemporaryDirectory(prefix="kage-") as tmp:
        src = Path(tmp) / "book.mobi"
        src.write_bytes(data)
        try:
            unpackBook(str(src), tmp, epubver="A")
        except Exception as e:  # the unpacker raises many unrelated types on bad input
            if "encrypt" in str(e).lower() or "drm" in str(e).lower():
                raise BookError("That book is copy-protected (DRM), so it can't be opened.") from e
            raise BookError("Couldn't open that MOBI file. It may be damaged.") from e
        epub = next((Path(tmp) / "mobi8").glob("*.epub"), None)
        if epub:
            return read_epub(epub.read_bytes())
        old = Path(tmp) / "mobi7"
        if (old / "content.opf").exists():
            return read_opf(lambda p: (old / p).read_bytes(), "content.opf")
    raise BookError("That MOBI file has no readable text.")


def read_book(data: bytes) -> dict | None:
    """None when the file isn't an ebook."""
    if data[:4] == b"PK\x03\x04":
        return read_epub(data)
    if data[60:68] == b"BOOKMOBI":
        return read_mobi(data)
    return None
