"""Brand themes: who a piece is written for and how it looks.
Built-in themes live in brand/themes/ (the VentureFactory.AI collective). Themes made in the dashboard live in state/themes/.
A theme carries both the writing side (about, audience, voice notes, hashtags, real sample posts) and the visual side (colours,
motif, logo or wordmark, default carousel style)."""
import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILTIN = ROOT / "brand" / "themes"
CUSTOM = ROOT / "state" / "themes"
DEFAULT = "venturefactory"
MOTIFS = ["none", "network", "glowline", "rings", "steps", "arc", "hex", "chat", "lines", "bars", "curve", "zigzag", "dots"]
STYLES = {"statement": "One sentence per slide, big type, a highlighted phrase (like GETAI's carousels)",
          "showcase": "Numbered cards with a large outline number, title and tagline (like the collective carousel)",
          "guide": "Field-guide pages: label, headline, text and points (like the AI Beyond ChatGPT guides)"}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:40] or "brand"


def _read(p):
    try:
        return json.loads(Path(p).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _resolve(t):
    """Fill a theme from its parent (a dark variant borrows the parent's words) and make the logo path absolute."""
    if t.get("parent"):
        base = get(t["parent"], _depth=1) or {}
        merged = copy.deepcopy(base)
        merged.update(t)
        t = merged
    t.setdefault("colors", {})
    c = t["colors"]
    c.setdefault("bg2", c.get("bg", "#FFFFFF"))
    c.setdefault("card", c.get("bg2"))
    c.setdefault("hi", c.get("accent"))
    t.setdefault("motif", "none")
    t.setdefault("carousel_style", "statement")
    t.setdefault("samples", [])
    t.setdefault("hashtags", [])
    t.setdefault("voice", [])
    logo = t.get("logo")
    if logo:
        p = Path(logo)
        if not p.is_absolute():
            p = (CUSTOM / logo) if t.get("custom") else (ROOT / logo)
        t["logo_path"] = str(p) if p.exists() else None
    else:
        t["logo_path"] = None
    return t


def get(tid, _depth=0):
    tid = slug(tid or DEFAULT) if tid else DEFAULT
    for d, custom in ((CUSTOM, True), (BUILTIN, False)):
        t = _read(d / f"{tid}.json")
        if t:
            t["custom"] = custom
            return _resolve(t) if _depth < 2 else t
    return None if _depth else get(DEFAULT)


def all_themes():
    seen, out = set(), []
    for d, custom in ((CUSTOM, True), (BUILTIN, False)):
        for p in sorted(d.glob("*.json")):
            if p.stem in seen:
                continue
            t = _read(p)
            if not t:
                continue
            seen.add(p.stem)
            t["custom"] = custom
            out.append(_resolve(t))
    out.sort(key=lambda t: (t["id"] != DEFAULT, not t["id"].startswith(DEFAULT), t["custom"], t["name"].lower()))
    return out


def _wordmark(w, name):
    w = w if isinstance(w, dict) else {}
    out = {"text": str(w.get("text") or name)[:40], "suffix": str(w.get("suffix") or "")[:12]}
    if w.get("sub"):
        out["sub"] = str(w["sub"])[:30]
    for k in ("box", "serif"):
        if w.get(k):
            out[k] = True
    return out


def clean_theme(body):
    """Validate a theme sent from the dashboard. Raises ValueError with a plain message."""
    name = str(body.get("name", "")).strip()[:60]
    if not name:
        raise ValueError("Give the brand a name.")
    tid = slug(body.get("id") or name)
    if (BUILTIN / f"{tid}.json").exists() and not body.get("id"):
        tid = slug(name + "-custom")
    cols = {}
    for k in ("bg", "bg2", "ink", "body", "mute", "accent", "accent2", "card", "hi"):
        v = str((body.get("colors") or {}).get(k, "")).strip()
        if HEX.match(v):
            cols[k] = v.upper()
    for k in ("bg", "ink", "accent"):
        if k not in cols:
            raise ValueError(f"Pick a {'background' if k == 'bg' else 'text' if k == 'ink' else 'accent'} colour.")
    cols.setdefault("body", cols["ink"])
    cols.setdefault("mute", cols["body"])
    cols.setdefault("accent2", cols["accent"])
    lines = lambda v, n, m: list(dict.fromkeys(str(x).strip()[:m] for x in (v if isinstance(v, list) else str(v or "").split("\n")) if str(x).strip()))[:n]  # noqa: E731
    tags = []
    for x in lines(body.get("hashtags"), 8, 40):
        for w in re.split(r"[\s,]+", x):
            w = "#" + re.sub(r"[^A-Za-z0-9]", "", w)
            if len(w) > 2 and w not in tags:
                tags.append(w)
    samples = [s.strip()[:3000] for s in re.split(r"\n\s*---+\s*\n", str(body.get("samples") or "")) if len(s.strip()) > 40][:6] \
        if isinstance(body.get("samples"), str) else [str(s)[:3000] for s in (body.get("samples") or [])][:6]
    t = {"id": tid, "name": name, "domain": str(body.get("domain", "")).strip()[:80], "tagline": str(body.get("tagline", "")).strip()[:120],
         "about": str(body.get("about", "")).strip()[:1200], "audience": str(body.get("audience", "")).strip()[:300],
         "voice": lines(body.get("voice"), 8, 200), "phrases": lines(body.get("phrases"), 8, 120), "hashtags": tags[:8],
         "colors": cols, "dark": bool(body.get("dark")), "motif": body.get("motif") if body.get("motif") in MOTIFS else "none",
         "carousel_style": body.get("carousel_style") if body.get("carousel_style") in STYLES else "statement", "samples": samples,
         "wordmark": _wordmark(body.get("wordmark"), name)}
    old = get(tid)
    if old and old.get("custom") and old.get("logo"):
        t["logo"] = old["logo"]
    return t


def save(body):
    t = clean_theme(body)
    CUSTOM.mkdir(parents=True, exist_ok=True)
    (CUSTOM / f"{t['id']}.json").write_text(json.dumps(t, indent=1, ensure_ascii=False), "utf-8")
    return get(t["id"])


def delete(tid):
    tid = slug(tid)
    p = CUSTOM / f"{tid}.json"
    if not p.exists():
        raise ValueError("Only brands you made can be deleted.")
    p.unlink()
    for lg in CUSTOM.glob(f"{tid}-logo.*"):
        lg.unlink()


def save_logo(tid, data):
    """Store an uploaded logo (PNG, JPG or WebP; SVG when cairosvg is installed) as a trimmed PNG."""
    import io
    t = get(tid)
    if not t or not t.get("custom"):
        raise ValueError("Save the brand first. Built-in brands keep their own logo; duplicate one to change it.")
    if data[:5] == b"<?xml" or b"<svg" in data[:300]:
        try:
            import cairosvg
            data = cairosvg.svg2png(bytestring=data, output_width=1200)
        except Exception as e:  # noqa: BLE001
            raise ValueError("SVG logos need the cairosvg package. Upload a PNG instead.") from e
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    bbox = im.getchannel("A").getbbox()
    if bbox:
        im = im.crop(bbox)
    if im.width > 1400:
        im = im.resize((1400, int(im.height * 1400 / im.width)), Image.LANCZOS)
    CUSTOM.mkdir(parents=True, exist_ok=True)
    name = f"{t['id']}-logo.png"
    im.save(CUSTOM / name)
    raw = _read(CUSTOM / f"{t['id']}.json")
    raw["logo"] = name
    (CUSTOM / f"{t['id']}.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False), "utf-8")
    return get(t["id"])


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def brand_for(base, theme):
    """The writing brand: the house rules of venturefactory.json with this theme's identity, audience, voice and hashtags."""
    if not theme or theme["id"] == DEFAULT:
        b = copy.deepcopy(base)
        b["samples"] = (theme or {}).get("samples", [])
        b["theme"] = DEFAULT
        return b
    b = copy.deepcopy(base)
    b["name"] = theme["name"]
    b["about"] = theme.get("about") or f"{theme['name']}: {theme.get('tagline', '')}"
    b["audience"] = theme.get("audience") or base["audience"]
    b["products"] = []
    b["voice"]["rules"] = base["voice"]["rules"] + [r for r in theme.get("voice", []) if r not in base["voice"]["rules"]]
    b["evergreen_tags"] = theme.get("hashtags") or base.get("evergreen_tags", [])
    b["samples"] = theme.get("samples", [])
    b["phrases"] = theme.get("phrases", [])
    b["domain"] = theme.get("domain", "")
    b["theme"] = theme["id"]
    return b


def public(t):
    """What the dashboard needs to show a theme."""
    keep = ("id", "name", "domain", "tagline", "about", "audience", "voice", "phrases", "hashtags", "colors", "dark", "motif",
            "carousel_style", "samples", "wordmark", "custom", "parent")
    out = {k: t.get(k) for k in keep if k in t}
    out["has_logo"] = bool(t.get("logo_path"))
    return out
