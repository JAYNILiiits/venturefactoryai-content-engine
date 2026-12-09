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


AI_PHRASES = re.compile(r"(^|[.?\n]\s*)(here'?s (why|how|what|the)|let'?s (dive|talk|explore|break)|the result\?|the best part\?|the truth is|"
                        r"imagine (a|if|this)|what if i told you|plot twist|spoiler|think about it|the bottom line|key takeaway)", re.I)
AI_WORDS = re.compile(r"\b(crucial|pivotal|foster(ing)?|streamlin\w*|realm|embark\w*|resonat\w*|intricate|meticulous\w*|holistic|"
                      r"deep dive|bustling|seamlessly|underscore\w*|showcas\w*|nestled|vibrant|ever-growing|thrive|thriving)\b", re.I)
TRIPLE = re.compile(r"\b(\w+), (\w+),? and (\w+)\b")


REFRAME = re.compile(r"\b(it'?s|this is|that'?s|is)\s+not\s+(simply|just|only|about)\b|\bisn'?t\s+(just|simply|only|about)\b", re.I)


def _norm(x):
    return re.sub(r"[^a-z0-9 ]", "", x.lower()).strip()


def human_issues(text, where):
    """Signs that text reads as machine-written. Errors for stock AI openers, repeats and choppy fragments; warnings for softer tells."""
    out, t = [], text or ""
    sents_all = [x.strip() for x in re.split(r"(?<=[.?!])\s+", re.sub(r"\s+", " ", t)) if len(x.split()) > 3]
    seen = set()
    for x in sents_all:
        n = _norm(x)
        if n in seen:
            out.append(("error", where, f"repeats a sentence: '{x[:50]}'"))
            break
        seen.add(n)
    if len(REFRAME.findall(t)) > 1:
        out.append(("error", where, "more than one 'not simply X, it is Y' reframe; keep one at most"))
    lens = sorted(len(x.split()) for x in sents_all)
    if len(lens) >= 6 and lens[len(lens) // 2] < 9:
        out.append(("error", where, "choppy: most sentences are under 9 words; join them into fuller, connected sentences like the example posts"))
    for m in AI_PHRASES.finditer(t):
        out.append(("error", where, f"sounds machine-written: '{m.group(2).strip()}'"))
    for m in set(x.group(0).lower() for x in AI_WORDS.finditer(t)):
        out.append(("warn", where, f"'{m}' is a word people notice in AI text; use a plainer one"))
    if len(TRIPLE.findall(t)) >= 2:
        out.append(("warn", where, "two or more lists of three; vary the rhythm"))
    sents = [len(x.split()) for x in re.split(r"(?<=[.?])\s+", re.sub(r"\s+", " ", t)) if len(x.split()) > 2]
    if len(sents) >= 6:
        mean = sum(sents) / len(sents)
        sd = (sum((n - mean) ** 2 for n in sents) / len(sents)) ** 0.5
        if sd < 3.0:
            out.append(("warn", where, "every sentence is about the same length; mix a short one with a longer one"))
    starts = [x.split()[0].lower() for x in re.split(r"(?<=[.?])\s+", t) if x.split()]
    if starts and max(starts.count(w) for w in set(starts)) >= 4 and len(starts) < 14:
        out.append(("warn", where, "many sentences start with the same word"))
    if len(re.findall(r"\?", t)) >= 3 and len(re.findall(r"\?\s+\w[^.?]*\?", t)) >= 1:
        out.append(("warn", where, "several questions in a row; ask one at most"))
    return out


def number_issues(text, evidence, where):
    out, ev = [], (evidence or "").lower()
    for n in re.findall(r"(?<![\w#])\d[\d,.]*%?", text or ""):
        n = n.rstrip(".,")
        if n and n not in ev:
            out.append(("warn", where, f"number '{n}' not found in the idea, trends or brand facts; verify or remove"))
    return out


def copy_issues(platform, c, brand, evidence, li_words=None):
    out = []
    if platform == "linkedin":
        body, tags = c["post"], c["hashtags"]
        lo, hi = li_words or brand["voice"]["linkedin_words"]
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
    out += human_issues(text, platform)
    out += number_issues(text, evidence, platform)
    return out


def carousel_issues(car, brand, evidence, n=7, style="guide"):
    out = []
    sl = [dict({"kind": "insight", "label": "", "headline": "", "body": "", "points": []}, **{k: v for k, v in x.items() if v is not None})
          for x in car.get("slides", [])]
    if not sl:
        return [("error", "carousel", "no slides")]
    if sl[0]["kind"] != "cover":
        out.append(("error", "carousel.slide1", "the first slide must be kind cover"))
    if sl[-1]["kind"] != "cta":
        out.append(("error", f"carousel.slide{len(sl)}", "the last slide must be kind cta"))
    if not n - 1 <= len(sl) <= n + 1:
        out.append(("error", "carousel", f"{len(sl)} slides; make {n}"))
    lim = {"statement": (24, 16), "showcase": (9, 16), "guide": (11, 45)}.get(style, (11, 45))
    for i, s in enumerate(sl, 1):
        w = f"carousel.slide{i}"
        hl = s["headline"].replace("*", "")
        if words(hl) > lim[0]:
            out.append(("error", w + ".headline", f"{words(hl)} words; at most {lim[0] - 1}"))
        if words(s["body"]) > lim[1]:
            out.append(("error", w + ".body", f"{words(s['body'])} words; at most {lim[1] - 5}"))
        if style == "statement" and s["headline"].count("*") % 2:
            out.append(("error", w + ".headline", "unbalanced * marks; wrap the highlighted words as *like this*"))
        if words(s["label"]) > 4:
            out.append(("error", w + ".label", "label is 1 to 3 words"))
        for p in s.get("points", []):
            if words(p) > 14:
                out.append(("error", w + ".points", f"point '{p[:30]}...' is over 12 words"))
        if style == "guide" and not s["body"].strip() and not s.get("points") and s["kind"] not in ("cover", "insight"):
            out.append(("error", w, "slide has a headline only; add a body line or points"))
        txt = " ".join([hl, s["body"]] + s.get("points", []))
        out += text_issues(txt, brand, w) + number_issues(txt, evidence, w)
    out += human_issues(" ".join((s["headline"].replace("*", "") if style == "statement" else s["body"]) for s in sl), "carousel")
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
