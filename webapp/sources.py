"""Turn what a writer uploads into the plain text the engine reads:
pasted text, .txt/.md, .docx, .html, or a URL (including a shared Google Doc)."""
import io
import re
import urllib.request
import zipfile
from html import unescape
from html.parser import HTMLParser
from xml.etree import ElementTree

MAX_FETCH = 5 * 1024 * 1024
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def from_docx(data: bytes) -> str:
    """Paragraphs from word/document.xml; Heading styles become heading lines."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml")
    root = ElementTree.fromstring(xml)
    out = []
    for p in root.iter(W + "p"):
        text = "".join(t.text or "" for t in p.iter(W + "t")).strip()
        if not text:
            continue
        style = p.find(f"{W}pPr/{W}pStyle")
        name = style.get(W + "val", "") if style is not None else ""
        if re.match(r"(?i)heading|title", name):
            text = text.rstrip(".")
        out.append(text)
    return "\n\n".join(out)


class _Prose(HTMLParser):
    BLOCK = {"p", "h1", "h2", "h3", "h4", "li", "blockquote"}
    SKIP = {"script", "style", "nav", "footer", "header", "aside", "form", "noscript", "figcaption", "button"}

    def __init__(self):
        super().__init__()
        self.out, self.buf, self.skip, self.tag, self.title = [], [], 0, None, ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK and not self.skip:
            self.tag, self.buf = tag, []

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False
        if tag == self.tag and not self.skip:
            t = re.sub(r"\s+", " ", "".join(self.buf)).strip()
            if t:
                self.out.append((tag, t))
            self.tag = None

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self.tag and not self.skip:
            self.buf.append(data)


def from_html(html: str):
    p = _Prose()
    p.feed(html)
    paras, title = [], unescape(p.title.strip())
    for tag, t in p.out:
        if tag == "h1" and not paras:
            title = t
            continue
        if tag.startswith("h"):
            paras.append(t.rstrip("."))
        elif len(t.split()) >= 6 or t.endswith("?"):
            paras.append(t)
    return title, "\n\n".join(paras)


def from_url(url: str):
    if not re.match(r"^https?://", url):
        raise ValueError("Only http and https links can be read.")
    m = re.match(r"https://docs\.google\.com/document/d/([\w-]+)", url)
    if m:  # a Doc shared as "anyone with the link" exports as plain text
        url = f"https://docs.google.com/document/d/{m.group(1)}/export?format=txt"
    req = urllib.request.Request(url, headers={"User-Agent": "storyboard-assist/0.3"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read(MAX_FETCH)
        ctype = r.headers.get("Content-Type", "")
    text = body.decode("utf-8", "replace")
    if "html" in ctype or text.lstrip().lower().startswith(("<!doctype", "<html")):
        return from_html(text)
    return "", text


def read_source(kind: str, payload: dict):
    """Return (title, text). kind: text | file | url."""
    if kind == "url":
        return from_url(payload["url"].strip())
    if kind == "file":
        import base64

        name = payload.get("name", "").lower()
        data = base64.b64decode(payload["data"])
        if name.endswith(".docx"):
            return "", from_docx(data)
        text = data.decode("utf-8", "replace")
        if name.endswith((".html", ".htm")):
            return from_html(text)
        return "", text
    return "", payload.get("text", "")
