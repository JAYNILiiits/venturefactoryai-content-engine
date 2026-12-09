"""Hashtag pool: tags seen in the user's pasted posts, tags trending on Mastodon right now, and a short evergreen list.
Only tags that relate to the idea are suggested. Nothing here claims to be an Instagram or LinkedIn trend feed (neither is open)."""
import re

from .textutil import tset

ACRO = {"ai", "ml", "api", "llm", "saas", "hr", "cx", "ux", "ui", "it", "b2b", "roi"}
HASH = re.compile(r"#([A-Za-z][A-Za-z0-9_]{2,30})")


def camel(s):
    s = s.lstrip("#")
    if not s:
        return ""
    parts = re.split(r"[\s_\-]+", s)
    if len(parts) == 1 and (s.islower() or s.isupper()):
        parts = [s]
    out = "".join(p.upper() if p.lower() in ACRO else p[:1].upper() + p[1:] for p in parts if p)
    return "#" + re.sub(r"[^A-Za-z0-9]", "", out)


def build_pool(res, idea, brand, angle_text=""):
    """Ranked list of dicts {tag, why, rel}. res = research result (items + tag_items)."""
    want = tset(idea + " " + angle_text)
    score, why = {}, {}

    def add(raw, pts, reason):
        t = camel(raw)
        if len(t) < 3:
            return
        k = t.lower()
        score[k] = score.get(k, 0) + pts
        why.setdefault(k, (t, reason))

    for it in res.get("items", []):
        if it["source"].startswith("manual"):
            for m in HASH.findall(it["title"] + " " + it.get("text", "")):
                add(m, 3 + it.get("heat", 0), "in the posts you pasted")
    for it in res.get("tag_items", []):
        add(it["title"], 1 + min(it["score"], 5000) / 2500, "trending on Mastodon now")
    for t in brand.get("evergreen_tags", []):
        add(t, 0.4, "evergreen topic")
    out = []
    for k, _s in sorted(score.items(), key=lambda x: -x[1]):
        t, reason = why[k]
        rel = bool(tset(re.sub(r"(?<!^)(?=[A-Z])", " ", t.lstrip("#"))) & want) or reason in ("in the posts you pasted", "evergreen topic")
        out.append({"tag": t, "why": reason, "rel": rel})
    return out


def finalize(tags, pool, lo, hi):
    """Clean the model's tags, keep CamelCase, fill up to the minimum from the relevant pool, cap at the maximum."""
    seen, out = set(), []
    for t in tags:
        c = camel(t)
        if len(c) >= 3 and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    for p in pool:
        if len(out) >= lo:
            break
        if p["rel"] and p["tag"].lower() not in seen:
            seen.add(p["tag"].lower())
            out.append(p["tag"])
    return out[:hi]
