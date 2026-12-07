"""Deterministic checks. The LLM never grades its own work: code does."""
import re

from .textutil import words

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
ABSOLUTE = re.compile(r"\b(always|never|will replace|100%|guaranteed?|every single)\b", re.I)
TAG = re.compile(r"^#[A-Z][A-Za-z0-9]+$")
WPS = 2.3  # spoken words per second, planning estimate for a calm narrator


def text_issues(text, brand, where):
    out, low = [], (text or "").lower()
    for b in brand["banned"]:
        if b in low:
            out.append(("error", where, f"banned phrase '{b}'"))
    if "—" in text or " – " in text:
        out.append(("error", where, "dash used as punctuation; use a comma or full stop"))
    if re.search(r"\bnot (just|only)\b[^.]{0,60}\bbut\b", low) or re.search(r"it'?s not [^.]{0,40}, it'?s", low):
        out.append(("error", where, "'not X but Y' construction"))
    if not brand["voice"]["emoji"] and EMOJI.search(text):
        out.append(("error", where, "emoji"))
    if "!" in text:
        out.append(("error", where, "exclamation mark"))
    for m in ABSOLUTE.finditer(low):
        out.append(("warn", where, f"absolute claim '{m.group(0)}'; hedge it"))
    return out


def number_issues(text, evidence, where):
    out, ev = [], (evidence or "").lower()
    for n in re.findall(r"(?<![\w#])\d[\d,.]*%?", text or ""):
        n = n.rstrip(".,")
        if n and n not in ev:
            out.append(("warn", where, f"number '{n}' not found in the idea, trends or brand facts; verify or remove"))
    return out


def copy_issues(platform, c, brand, evidence):
    out = []
    if platform == "linkedin":
        body, tags = c["post"], c["hashtags"]
        lo, hi = brand["voice"]["linkedin_words"]
        n = words(body)
        if not lo <= n <= hi:
            out.append(("error", "linkedin.post", f"{n} words; target {lo} to {hi}"))
        lo_t, hi_t = brand["voice"]["hashtags"]["count"]
        if not lo_t <= len(tags) <= hi_t:
            out.append(("error", "linkedin.hashtags", f"{len(tags)} hashtags; use {lo_t} to {hi_t}"))
        for t in tags:
            if not TAG.match(t):
                out.append(("error", "linkedin.hashtags", f"'{t}' should look like #CamelCase"))
        if "#" in body:
            out.append(("error", "linkedin.post", "hashtags belong in the hashtags field, not the body"))
        text = body + "\n" + c.get("title", "")
        if len(c.get("title", "")) > 70:
            out.append(("error", "linkedin.title", f"{len(c['title'])} characters; keep under 70"))
    elif platform == "instagram":
        body, tags = c["caption"], c["hashtags"]
        if words(body) > 80:
            out.append(("error", "instagram.caption", f"{words(body)} words; keep under 80"))
        if not 3 <= len(tags) <= 5:
            out.append(("error", "instagram.hashtags", "use 3 to 5 hashtags"))
        text = body + "\n" + c.get("title", "")
        if len(c.get("title", "")) > 45:
            out.append(("error", "instagram.title", f"{len(c['title'])} characters; keep under 45"))
    else:
        if len(c["title"]) > 70:
            out.append(("error", "youtube.title", f"{len(c['title'])} characters; keep under 70"))
        if words(c["description"]) > 150:
            out.append(("error", "youtube.description", "over 150 words"))
        text = c["title"] + "\n" + c["description"]
    out += text_issues(text, brand, platform)
    out += number_issues(text, evidence, platform)
    return out


def script_issues(script, brand, evidence):
    out, shots = [], script["shots"]
    total = sum(s["seconds"] for s in shots)
    if not 12 <= total <= 140:
        out.append(("error", "script", f"total {total}s; target 12 to 140s"))
    for i, s in enumerate(shots, 1):
        w = f"shot{i}"
        cap = int(s["seconds"] * WPS)
        if words(s["voiceover"]) > cap:
            out.append(("error", w + ".voiceover", f"{words(s['voiceover'])} words in {s['seconds']}s; max {cap}"))
        if words(s["on_screen_text"]) > 6:
            out.append(("error", w + ".on_screen_text", "more than 6 words"))
        for k in ("subject_action", "setting", "camera", "lighting"):
            if words(s[k]) < 3:
                out.append(("error", f"{w}.{k}", "too vague; describe something visible"))
        out += text_issues(s["voiceover"] + " " + s["on_screen_text"], brand, w)
        out += number_issues(s["voiceover"] + " " + s["on_screen_text"], evidence, w)
    return out


def prompt_issues(job, lo=90, hi=190):
    n = words(job["prompt"])
    return [("error", job["shot_id"] + ".prompt", f"{n} words; target {lo} to {hi}")] if not lo <= n <= hi else []


def fmt(issues):
    return "\n".join(f"- [{lv}] {w}: {m}" for lv, w, m in issues)
