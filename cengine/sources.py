"""Read what people give the engine (PDF, Word, PowerPoint, text, web links) and keep it as searchable knowledge.

Two stores, same format:
  brain   state/knowledge/   company material kept across runs (field guides, catalogues, the website)
  attach  state/attach/      files and links added to one idea
Each document has a `use`:
  facts  the writer may draw on its content
  style  only its writing style is learned; its facts, names and numbers are never used
  off    ignored
Everything added to the brain starts as `style` (company documents teach the voice, not the content). Attachments for one idea start as
`facts`, unless they are marked confidential or internal. Either can be switched by the user.
"""
import html
import io
import json
import math
import re
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

from .textutil import tokens

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
MAX_BYTES = 30 * 1024 * 1024
TYPES = (".pdf", ".docx", ".pptx", ".txt", ".md", ".csv", ".html", ".htm", ".json")
PRIVATE = re.compile(r"private\s*(&|and)\s*confidential|\bconfidential\b|internal use only|do not share externally|"
                     r"internal (learning material|field guide)|not for (external )?distribution|prepared for (mr|ms|mrs|dr)\b", re.I)
ILLUS = re.compile(r"\billustrative\b|\bhypothetical\b|\bfictional\b", re.I)


class SourceError(Exception):
    pass


# ------------------------------------------------------------------ text clean-up
def clean(text):
    """Tidy extracted text: join letter-spaced headings (V E N T U R E), drop page furniture, collapse blank lines."""
    t = text.replace("\r", "").replace("\x0c", "\n").replace("­", "")
    t = re.sub(r"\b((?:[A-Z] ){2,}[A-Z])\b", lambda m: m.group(1).replace(" ", ""), t)
    t = re.sub(r"[ \t]+", " ", t)
    lines, seen = [], Counter()
    for ln in t.split("\n"):
        s = ln.strip()
        seen[s] += 1
        lines.append(s)
    # repeated short lines are headers and footers
    out = [s for s in lines if not (s and len(s) < 90 and seen[s] > 4)]
    t = "\n".join(out)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# ------------------------------------------------------------------ readers
def _pdf(data):
    try:
        import pypdf
    except ImportError:
        pypdf = None
    if pypdf:
        r = pypdf.PdfReader(io.BytesIO(data))
        title = ""
        try:
            title = (r.metadata or {}).get("/Title") or ""
        except Exception:  # noqa: BLE001
            pass
        return str(title), "\n\n".join((p.extract_text() or "") for p in r.pages)
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which("pdftotext")
    if not exe:
        raise SourceError("Reading PDFs needs the pypdf package. Open Setup and press Install next to Video tools, or run: pip install pypdf")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.pdf"
        p.write_bytes(data)
        r = subprocess.run([exe, "-layout", str(p), "-"], capture_output=True, timeout=120)
        return "", r.stdout.decode("utf-8", "replace")


def _xml_text(xml, para_tag, text_tag):
    out = []
    for para in re.findall(rf"<{para_tag}[ >].*?</{para_tag}>", xml, re.S):
        s = "".join(re.findall(rf"<{text_tag}(?: [^>]*)?>(.*?)</{text_tag}>", para, re.S))
        out.append(html.unescape(s))
    return "\n".join(out)


def _docx(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    xml = z.read("word/document.xml").decode("utf-8", "replace")
    title = ""
    if "docProps/core.xml" in z.namelist():
        m = re.search(r"<dc:title>(.*?)</dc:title>", z.read("docProps/core.xml").decode("utf-8", "replace"))
        title = html.unescape(m.group(1)) if m else ""
    return title, _xml_text(xml, "w:p", "w:t")


def _pptx(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    names = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))
    parts = [_xml_text(z.read(n).decode("utf-8", "replace"), "a:p", "a:t") for n in names]
    return "", "\n\n".join(f"[Slide {i}]\n{p}" for i, p in enumerate(parts, 1))


class _Readable(HTMLParser):
    """Keeps the readable text of a web page: headings, paragraphs, list items. Skips menus, scripts and footers."""
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "form", "iframe", "button", "select", "template", "aside"}
    BLOCK = {"p", "h1", "h2", "h3", "h4", "h5", "li", "blockquote", "td", "th", "figcaption", "pre", "dd", "dt", "div", "section", "article", "br"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip, self.buf, self.out, self.meta, self.title, self.in_title = 0, [], [], {}, "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            k = (a.get("property") or a.get("name") or "").lower()
            if k in ("og:title", "og:description", "description", "twitter:description", "og:site_name"):
                self.meta[k] = a.get("content") or ""
        if tag in self.BLOCK:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag == "title":
            self.in_title = False
        if tag in self.BLOCK:
            self._flush()

    def handle_data(self, d):
        if self.in_title:
            self.title += d
        elif not self.skip:
            self.buf.append(d)

    def _flush(self):
        s = re.sub(r"\s+", " ", "".join(self.buf)).strip()
        self.buf = []
        if s and (not self.out or self.out[-1] != s):
            self.out.append(s)


def read_html(raw):
    p = _Readable()
    p.feed(raw)
    p._flush()
    lines = [s for s in p.out if len(s) > 2]
    title = p.meta.get("og:title") or p.title.strip()
    desc = p.meta.get("og:description") or p.meta.get("description") or ""
    text = "\n".join(([desc] if desc else []) + lines)
    return title.strip(), text


def read_bytes(name, data):
    """(title, text) for an uploaded file."""
    if len(data) > MAX_BYTES:
        raise SourceError("That file is over 30 MB. Split it or export the pages you need.")
    ext = Path(name).suffix.lower()
    if ext == ".pdf":
        title, text = _pdf(data)
    elif ext == ".docx":
        title, text = _docx(data)
    elif ext == ".pptx":
        title, text = _pptx(data)
    elif ext in (".html", ".htm"):
        title, text = read_html(data.decode("utf-8", "replace"))
    elif ext in (".txt", ".md", ".csv", ".json"):
        title, text = "", data.decode("utf-8", "replace")
    elif ext in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        raise SourceError("Images are not read yet. Paste the text from the image as a note instead.")
    elif ext in (".doc", ".ppt", ".xls", ".xlsx"):
        raise SourceError(f"Save the {ext} file as PDF, .docx, .pptx or .csv first.")
    else:
        raise SourceError(f"{ext or 'This file type'} is not supported. Use PDF, Word (.docx), PowerPoint (.pptx), text or a link.")
    text = clean(text)
    if re.search(r"pptxgenjs|microsoft (word|powerpoint)|^untitled|^presentation\d*$|^document\d*$", title or "", re.I):
        title = ""
    if len(text) < 40:
        raise SourceError("No readable text was found. If it is a scanned PDF, export it with text (OCR) first.")
    stem = re.sub(r"^[0-9a-f]{8}[-_ ]", "", Path(name).stem).replace("_", " ").replace("-", " ")
    return (title or stem).strip(), text


def _fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/pdf,*/*;q=0.8", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_BYTES + 1)
        return r.geturl(), (r.headers.get("Content-Type") or "").lower(), data


def read_link(url):
    """(title, text) for a web page, PDF link or YouTube video. Raises SourceError with a plain reason."""
    url = (url or "").strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    host = urllib.parse.urlparse(url).hostname or ""
    if not host or host in ("localhost", "127.0.0.1") or host.endswith(".local"):
        raise SourceError("Only public web links can be read.")
    try:
        if re.search(r"(^|\.)youtube\.com$|(^|\.)youtu\.be$", host):
            return _youtube(url)
        final, ctype, data = _fetch(url)
    except SourceError:
        raise
    except Exception as e:  # noqa: BLE001
        raise SourceError(f"Could not open the link ({str(e)[:90]}). Check it opens in your browser, or paste the text as a note.")
    if "pdf" in ctype or final.lower().endswith(".pdf"):
        title, text = _pdf(data)
        text = clean(text)
        return title or Path(urllib.parse.urlparse(final).path).stem, text
    title, text = read_html(data.decode("utf-8", "replace"))
    if re.search(r"linkedin\.com|instagram\.com", host) and (len(text) < 300 or re.search(r"sign in|log in|join now", text[:400], re.I)):
        raise SourceError(f"{'LinkedIn' if 'linkedin' in host else 'Instagram'} hides this page from tools that are not signed in. "
                          "Copy the post text and add it as a note.")
    text = clean(text)
    if len(text) < 80:
        raise SourceError("The page had almost no readable text (it may need JavaScript or a sign-in). Paste the text as a note.")
    return title or host, text


def _youtube(url):
    o = json.loads(_fetch("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(url, safe=""))[2])
    title, author = o.get("title", "YouTube video"), o.get("author_name", "")
    desc = ""
    try:
        _, _, data = _fetch(url)
        _, desc = read_html(data.decode("utf-8", "replace"))
        desc = desc.split("\n")[0]
    except Exception:  # noqa: BLE001
        pass
    return title, f"YouTube video: {title}\nChannel: {author}\n{desc}".strip()


# ------------------------------------------------------------------ stores
class Store:
    def __init__(self, scope):
        self.scope = scope
        self.dir = STATE / ("knowledge" if scope == "brain" else "attach")

    @property
    def index(self):
        return self.dir / "index.json"

    def list(self):
        try:
            return json.loads(self.index.read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, docs):
        self.dir.mkdir(parents=True, exist_ok=True)
        self.index.write_text(json.dumps(docs, indent=1, ensure_ascii=False), "utf-8")

    def add(self, title, text, kind="file", name="", url="", use=None):
        text = text.strip()
        private = bool(PRIVATE.search(text[:6000]) or PRIVATE.search(text[-3000:]))
        docs = self.list()
        for d in docs:  # same link or same file again: replace it
            if (url and d.get("url") == url) or (name and d.get("name") == name and kind == "file"):
                self.remove(d["id"])
                docs = self.list()
                break
        did = uuid.uuid4().hex[:10]
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{did}.txt").write_text(text, "utf-8")
        meta = {"id": did, "title": (title or name or url or "Note")[:140], "kind": kind, "name": name, "url": url,
                "words": len(text.split()), "use": use or ("style" if (private or self.scope == "brain") else "facts"), "private": private,
                "illustrative": bool(ILLUS.search(text)), "added": time.strftime("%Y-%m-%d %H:%M"),
                "preview": re.sub(r"\s+", " ", text[:220])}
        self._save(docs + [meta])
        return meta

    def text(self, did):
        p = self.dir / f"{Path(did).name}.txt"
        return p.read_text("utf-8") if p.exists() else ""

    def set_use(self, did, use):
        if use not in ("facts", "style", "off"):
            raise SourceError("use must be facts, style or off")
        docs = self.list()
        for d in docs:
            if d["id"] == did:
                d["use"] = use
        self._save(docs)
        return docs

    def remove(self, did):
        docs = [d for d in self.list() if d["id"] != did]
        try:
            (self.dir / f"{Path(did).name}.txt").unlink()
        except OSError:
            pass
        self._save(docs)
        return docs


def add_file(scope, name, data):
    title, text = read_bytes(name, data)
    return Store(scope).add(title, text, "file", name=Path(name).name)


def add_link(scope, url):
    title, text = read_link(url)
    return Store(scope).add(title, text, "link", url=url.strip())


def add_note(scope, text, title=""):
    t = clean(text or "")
    if len(t) < 20:
        raise SourceError("Write or paste a bit more text for the note.")
    return Store(scope).add(title or re.sub(r"\s+", " ", t[:60]), t, "note")


# ------------------------------------------------------------------ retrieval
def chunks(text, size=900, overlap=150):
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 2 <= size:
            cur = (cur + "\n" + p).strip()
            continue
        if cur:
            out.append(cur)
        while len(p) > size:
            out.append(p[:size])
            p = p[size - overlap:]
        cur = p
    if cur:
        out.append(cur)
    return out


def gather(attach_ids=None, use=("facts",)):
    """Documents to search: every brain doc with a matching use, plus the attachments named for this idea (attachments count as facts
    unless they are marked private)."""
    docs = []
    for d in Store("brain").list():
        if d["use"] in use:
            docs.append(("brain", d))
    if attach_ids:
        st = Store("attach")
        for d in st.list():
            if d["id"] in attach_ids and d["use"] in use:
                docs.append(("attach", d))
    return docs


def retrieve(query, attach_ids=None, k=6, max_chars=4200):
    """Best matching passages (BM25) from the facts documents. Attached files for this idea always contribute their best passage."""
    docs = gather(attach_ids)
    if not docs:
        return []
    rows = []
    for scope, d in docs:
        for i, c in enumerate(chunks(Store(scope).text(d["id"]))):
            rows.append({"doc": d["title"], "id": d["id"], "scope": scope, "illustrative": d.get("illustrative"), "text": c, "tok": tokens(c)})
    if not rows:
        return []
    q = set(tokens(query))
    N = len(rows)
    df = Counter(t for r in rows for t in set(r["tok"]))
    avg = sum(len(r["tok"]) for r in rows) / N or 1
    for r in rows:
        tf = Counter(r["tok"])
        L = len(r["tok"]) or 1
        r["score"] = sum(math.log(1 + (N - df[t] + 0.5) / (df[t] + 0.5)) * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * L / avg)) for t in q if t in tf)
    rows.sort(key=lambda r: -r["score"])
    picked, used = [], 0
    attach_first = {}
    for r in rows:  # make sure each attached file is heard
        if r["scope"] == "attach" and r["id"] not in attach_first:
            attach_first[r["id"]] = r
    for r in list(attach_first.values()) + rows:
        if r in picked or (r["score"] <= 0 and r["scope"] != "attach"):
            continue
        if used + len(r["text"]) > max_chars or len(picked) >= k:
            break
        picked.append(r)
        used += len(r["text"])
    return [{k_: r[k_] for k_ in ("doc", "text", "illustrative", "scope")} for r in picked]


def knowledge_block(passages):
    if not passages:
        return ""
    parts = []
    for p in passages:
        lab = " (teaching example: its numbers are illustrative, never quote them as facts)" if p.get("illustrative") else ""
        parts.append(f"[{p['doc']}{lab}]\n{p['text']}")
    return ("Company knowledge and the files the user added (draw on these for substance and concrete examples; keep facts exactly as written; "
            "never name a client, a person or a company from them unless the text says it is public):\n" + "\n\n".join(parts))


# ------------------------------------------------------------------ style
SENT = re.compile(r"(?<=[.?])\s+(?=[A-Z\"'])")


def style_stats(texts):
    """Measured writing habits of the company's own documents. No model involved."""
    body = "\n".join(texts)
    sents = [s.strip() for s in SENT.split(re.sub(r"\s*\n\s*", " ", body)) if 4 <= len(s.split()) <= 60]
    if len(sents) < 5:
        return {}
    lens = sorted(len(s.split()) for s in sents)
    contr = sum(1 for s in sents if re.search(r"\b\w+'(s|t|re|ll|ve|d)\b", s))
    labels = Counter(m.strip() for m in re.findall(r"(?m)^([A-Z][A-Z &/·-]{5,40})$", body))
    qs = sum(1 for s in sents if s.endswith("?"))
    return {"sentences": len(sents), "median_words": lens[len(lens) // 2], "short_share": round(sum(1 for n in lens if n <= 12) / len(lens), 2),
            "long_share": round(sum(1 for n in lens if n >= 28) / len(lens), 2), "contractions": round(contr / len(sents), 2),
            "questions": round(qs / len(sents), 2), "section_labels": [k for k, v in labels.most_common(12) if v > 1],
            "british": len(re.findall(r"\b\w{3,}is(e|es|ed|ing|ation)\b", body)) > len(re.findall(r"\b\w{3,}iz(e|es|ed|ing|ation)\b", body))}


STYLE_SCHEMA = {"title": "style", "type": "object", "required": ["voice", "structure", "do", "avoid", "sample_lines"], "properties": {
    "voice": {"type": "array", "minItems": 3, "maxItems": 7, "items": {"type": "string"}},
    "structure": {"type": "array", "minItems": 2, "maxItems": 7, "items": {"type": "string"}},
    "do": {"type": "array", "minItems": 2, "maxItems": 7, "items": {"type": "string"}},
    "avoid": {"type": "array", "minItems": 2, "maxItems": 7, "items": {"type": "string"}},
    "sample_lines": {"type": "array", "minItems": 2, "maxItems": 4, "items": {"type": "string"}}}}


def style_path():
    return STATE / "style.json"


def load_style():
    try:
        return json.loads(style_path().read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def excerpt(text, n=2600):
    """Middle-of-document excerpts read better than covers and contents pages."""
    paras = [p for p in re.split(r"\n\s*\n", text) if len(p.split()) > 18]
    out, used = [], 0
    step = max(1, len(paras) // 6)
    for p in paras[step // 2::step]:
        if used > n:
            break
        out.append(p[:700])
        used += len(p[:700])
    return "\n\n".join(out)


def learn_style(llm, brand, posts, progress=None):
    """Read the company documents (both facts and style ones) and write down how this company writes. Saved to state/style.json."""
    docs = gather(use=("facts", "style"))
    texts = [Store(s).text(d["id"]) for s, d in docs]
    stats = style_stats(texts + [p["hook"] for p in posts])
    sample = "\n\n---\n\n".join(excerpt(t, 1800) for t in texts[:5])[:9000]
    hooks = " | ".join(p["hook"] for p in posts[:8])
    user = (f"Below are excerpts of {brand['name']}'s own writing (internal guides, client documents, website, LinkedIn openers). "
            "Describe HOW they write so a writer can sound exactly like them. Do not summarise the content.\n"
            "voice: 3 to 7 short rules about tone and wording. structure: how a piece is built, step by step, as they do it. "
            "do: concrete habits worth copying (e.g. an everyday comparison after a technical term). avoid: what they never do. "
            "sample_lines: 2 to 4 new lines in their voice about a neutral topic (not copied).\n"
            f"Measured habits: {json.dumps(stats)}\nLinkedIn openers: {hooks}\n\nExcerpts:\n{sample}")
    out = llm.json(f"You are an editor who studies a company's house style. Reply with JSON only.", user, STYLE_SCHEMA, max_tokens=900, progress=progress)
    out = {"learned": out, "stats": stats, "docs": [d["title"] for _, d in docs], "at": time.strftime("%Y-%m-%d %H:%M")}
    STATE.mkdir(parents=True, exist_ok=True)
    style_path().write_text(json.dumps(out, indent=1, ensure_ascii=False), "utf-8")
    return out


def style_block(brand):
    """House style for prompts: the built-in notes from the brand file plus what was learned from the company documents."""
    hs = brand.get("house_style") or {}
    st = load_style()
    L = []
    if hs:
        L.append("House style (from VentureFactory.AI's own guides and catalogues):")
        L += ["- " + x for x in hs.get("rules", [])]
    lr = st.get("learned") or {}
    if lr:
        L.append("Learned from the company documents you were given:")
        L += ["- " + x for x in lr.get("voice", [])[:5] + lr.get("do", [])[:4]]
        L += ["- Never: " + x for x in lr.get("avoid", [])[:4]]
    s = st.get("stats") or {}
    if s:
        L.append(f"- Their sentences: median {s['median_words']} words, about {int(s['short_share'] * 100)}% under 12 words. Mix short and longer sentences the same way."
                 + (" British spelling (optimise, organisation)." if s.get("british") else ""))
    return "\n".join(L)
