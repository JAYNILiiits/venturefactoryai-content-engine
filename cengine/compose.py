"""Script -> shot list -> video-model prompts (Veo-style: one directed shot per clip) and platform copy."""
import json
import re

from . import brand as B
from . import tags
from .textutil import slug, words

CLIP_SECONDS = (4, 6, 8)
LENGTHS = {"micro": (12, 18, "3"), "short": (24, 36, "4 to 6"), "standard": (46, 60, "7 to 9"), "long": (70, 90, "10 to 12"), "xl": (100, 130, "14 to 16")}
STYLES = {
    "myth": "Myth vs reality: scene 1 states a common belief in the viewer's words, then show why it is wrong with one concrete example, then the better way.",
    "before_after": "Before and after: show the painful 'before' week in specific detail, a clear turning moment, then the calmer 'after'.",
    "mistakes": "3 mistakes: name three specific mistakes people make, one per scene or pair of scenes, then the one fix that covers them.",
    "pov": "POV: 'POV: it's Monday and...' told in second person from inside one real workday moment, then the shift.",
    "hot_take": "Hot take: open with a calm but bold opinion the audience half-agrees with, back it with one example, end with a fair nuance.",
    "how_to": "Quick how-to: promise one result, then 3 short numbered steps anyone can do this week, then what to expect.",
    "story": "Mini story: one small team, one ordinary problem, one change, one result, told like a friend telling it.",
}
CRAFT = ("Craft: open on a specific, recognisable moment from the viewer's own week, not a general claim. Build one idea only, with a clear "
         "before and after. Use one concrete example (a named task, a real place in the workday) and one honest insight the viewer may not have "
         "considered. Every line must earn its place; cut filler. The voiceover sounds like a calm person talking to one colleague: short sentences, "
         "contractions, no slogans, no 'imagine a world', no 'unlock', no 'game changer'. on_screen_text is a sharp 2 to 5 word headline that adds "
         "to the voiceover rather than repeating it. Middle scenes may reuse the beat setup or turn. "
         "Short-video rules that work now: the first spoken line lands the hook inside 2 seconds; every scene changes something "
         "(a new fact, a turn, a contrast) so the viewer never feels the video stall; the last line connects back to the first so it loops.")


HUMAN = ("Write the way the example posts are written: measured, observant, complete sentences that connect with 'because', 'as', "
         "'which', 'while' and 'and'. Name concrete things from real work (a Monday report, a bid file, a meeting where nobody remembers why). "
         "Never a run of short fragments, never the same sentence twice, at most one 'not simply X, it's Y' reframe and never as the opening. "
         "Never use: 'Here's', 'Let's dive', 'The result?', 'The truth is', 'Imagine', 'In today's', 'game-changer', 'unlock', 'crucial', "
         "'pivotal', 'seamless', 'streamline', 'foster', 'realm', 'embark', 'robust', emojis, exclamation marks or dashes as punctuation.")
AUDIENCES = {"leaders": "CEOs, founders and business owners deciding where AI fits",
             "functional": "functional heads (operations, finance, HR, sales) who own a process",
             "employees": "employees who are starting to use AI and new systems at work",
             "industry": "decision makers in a specific industry",
             "investors": "investors, partners and the wider business community",
             "community": "students, educators and communities new to AI",
             "clients": "existing clients and people who already know us"}
PURPOSES = {"insight": "share an observation or point of view (thought leadership), with no hard sell",
            "explain": "explain one idea simply so a non-technical reader understands it",
            "service": "show what we do and who it helps, through a real situation rather than a list of features",
            "case": "walk through one example or case from problem to outcome",
            "announce": "announce something new (a launch, a partnership, an article) and why it matters",
            "event": "invite people to an event, session or webinar",
            "hiring": "attract people to join the team"}


def who_line(opts):
    o = opts or {}
    aud = o.get("audience_text") or AUDIENCES.get(o.get("audience") or "", "")
    pur = o.get("purpose_text") or PURPOSES.get(o.get("purpose") or "", "")
    out = ""
    if aud:
        out += f"Written for: {aud}. "
    if pur:
        out += f"The goal of this piece: {pur}. "
    return out


def examples_block(brand, k=2, chars=900):
    sm = [x for x in (brand.get("samples") or []) if x.strip()][:k]
    if not sm:
        return ""
    return ("Real posts from " + brand["name"] + ". Match their rhythm, sentence length, way of opening and way of closing. "
            "Do not copy their wording or topic:\n" + "\n---\n".join(x[:chars] for x in sm) + "\n")


POST_LENGTHS = {"short": (45, 95), "standard": (80, 160), "long": (150, 260)}
CAROUSEL_KINDS = ["cover", "scene", "problem", "how", "compare", "steps", "chain", "insight", "cta"]


def style_line(style):
    if style in STYLES:
        return "Format: " + STYLES[style] + " "
    return ("Format: choose the ONE format below that best fits this idea and the trends in the evidence, and follow it closely: "
            + " | ".join(STYLES.values()) + " ")
SHOT_SCHEMA = {"type": "object", "required": ["beat", "subject_action", "setting", "camera", "lighting", "voiceover",
                                              "sfx", "on_screen_text", "seconds"], "properties": {
    "beat": {"type": "string", "enum": ["hook", "setup", "turn", "payoff", "cta"]},
    "subject_action": {"type": "string"}, "setting": {"type": "string"}, "camera": {"type": "string"},
    "lighting": {"type": "string"}, "voiceover": {"type": "string"}, "sfx": {"type": "string"},
    "on_screen_text": {"type": "string"}, "seconds": {"type": "integer", "enum": list(CLIP_SECONDS)}}}
SCRIPT_SCHEMA = {"title": "script", "type": "object", "required": ["title", "shots"], "properties": {
    "title": {"type": "string"}, "shots": {"type": "array", "minItems": 3, "maxItems": 16, "items": SHOT_SCHEMA}}}
COPY_SCHEMAS = {
    "linkedin": {"title": "copy_linkedin", "type": "object", "required": ["title", "post", "hashtags"], "properties": {
        "title": {"type": "string"}, "post": {"type": "string"}, "hashtags": {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "string"}}}},
    "instagram": {"title": "copy_instagram", "type": "object", "required": ["title", "caption", "hashtags"], "properties": {
        "title": {"type": "string"}, "caption": {"type": "string"}, "hashtags": {"type": "array", "minItems": 3, "maxItems": 5, "items": {"type": "string"}}}},
    "youtube": {"title": "copy_youtube", "type": "object", "required": ["title", "description", "tags"], "properties": {
        "title": {"type": "string"}, "description": {"type": "string"}, "tags": {"type": "array", "maxItems": 8, "items": {"type": "string"}}}}}


def _sys(brand, style=""):
    return (f"You write for {brand['name']}: {brand['about']}\nVoice rules:\n{B.voice_block(brand)}\n" + (style + "\n" if style else "") + "Reply with JSON only.")


def _arc(angle):
    a = angle.get("arc") or []
    return ("Storyline beats to follow, in order:\n" + "\n".join(f"{i}. {b}" for i, b in enumerate(a, 1)) + "\n") if a else ""


def write_script(llm, angle, brand, aspect, also=None, progress=None, length="standard", style="auto", knowledge="", house=""):
    v = brand["visual"]
    style = angle.get("style") if style == "auto" and angle.get("style") in STYLES else style
    lo, hi, n = LENGTHS.get(length, LENGTHS["standard"])
    user = (f"Make a {lo} to {hi} second {aspect} explainer video script"
            + (f" that also works cropped to {', '.join(also)}: keep the main subject centred" if also else "") + f".\nHook: {angle['hook']}\nPoint: {angle['point']}\n"
            f"Takeaway: {angle['takeaway']}\nEvidence to rely on: {angle['evidence']}\n{_arc(angle)}"
            + (f"{knowledge}\n" if knowledge else "") + "\n"
            f"Visual world (every shot must live inside it): {v['style']}\nRecurring motif: {v['anchors']}\n\n"
            f"Rules: {n} shots, each one continuous clip of 4, 6 or 8 seconds with ONE action and ONE camera move. "
            "Beats in order: hook, then setup and turn (these may repeat), then payoff, then cta (optional). " + style_line(style) + CRAFT + "  Describe concrete visible things (objects, materials, "
            "motion), not ideas. No people on camera. voiceover is a narrator: at most 2 spoken words per second of the clip. "
            "on_screen_text is at most 6 words and is added in editing. Do not invent statistics. " + HUMAN)
    return llm.json(_sys(brand, house), user, SCRIPT_SCHEMA, max_tokens=3000, progress=progress)


def revise_script(llm, script, comment, brand, aspect, also=None, progress=None):
    """Apply an editor's plain-language comment to an existing script. Everything the comment does not touch stays as it is."""
    v = brand["visual"]
    user = (f"Here is the current {aspect} explainer video script as JSON:\n{json.dumps(script, ensure_ascii=False)}\n\n"
            f"The editor watched the video and wrote this change request:\n\"{comment}\"\n\n"
            "Apply the request. Keep every part the request does not mention as it is. Keep the same fields. "
            f"Visual world: {v['style']}\nRecurring motif: {v['anchors']}\n"
            "Rules: 3 to 16 shots, each 4, 6 or 8 seconds, ONE action and ONE camera move per shot, beats in order hook, setup/turn (may repeat), payoff, cta (optional). " + CRAFT + " "
            "No people on camera. voiceover at most 2 spoken words per second of the clip. on_screen_text at most 6 words. Do not invent statistics."
            + (f" Must also work cropped to {', '.join(also)}." if also else ""))
    return llm.json(_sys(brand), user, SCRIPT_SCHEMA, max_tokens=3000, progress=progress)


def length_issue(script, length):
    """An error when the script is shorter or longer than the chosen length, so the repair round fixes it."""
    lo, hi, n = LENGTHS.get(length, LENGTHS["standard"])
    t = sum(s["seconds"] for s in script["shots"])
    if t < lo:
        return [("error", "script", f"total {t}s is too short; it must be {lo} to {hi}s. Add scenes ({n} in total) that deepen the example, keep the beats in order")]
    if t > hi + 6:
        return [("error", "script", f"total {t}s is too long; it must be {lo} to {hi}s. Merge or cut scenes")]
    return []


def snap_seconds(script):
    for s in script["shots"]:
        s["seconds"] = min(CLIP_SECONDS, key=lambda c: abs(c - s["seconds"]))
    return script


def render(script, brand, aspect, tag):
    v, jobs, prev = brand["visual"], [], None
    for i, s in enumerate(script["shots"], 1):
        sid = f"{tag}-s{i}"
        audio = []
        if s["voiceover"].strip():
            audio.append(f'A narrator ({v["narrator"]}) says: "{s["voiceover"].strip()}"')
        if s["sfx"].strip():
            audio.append(f"Sound effects: {s['sfx'].strip().rstrip('.')}.")
        audio.append(f"Music: {v['music'].rstrip('.')}.")
        prompt = (f"{s['camera'].strip().rstrip('.')}. {s['subject_action'].strip().rstrip('.')}. "
                  f"Setting: {s['setting'].strip().rstrip('.')}. Lighting: {s['lighting'].strip().rstrip('.')}. "
                  f"Style: {v['style']} Keep consistent: {v['anchors']}. Audio: {' '.join(audio)}")
        jobs.append(dict(shot_id=sid, beat=s["beat"], prompt=prompt, negative_prompt=v["negative"], aspect_ratio=aspect,
                         duration_seconds=s["seconds"], chain={"use_last_frame_of": prev},
                         reference_images=v["reference_images"],
                         post={"on_screen_text": s["on_screen_text"], "voiceover": s["voiceover"]}))
        prev = sid
    return jobs


def write_copy(llm, platform, angle, script, brand, posts, progress=None, tag_pool=None, note=None, searches=None, knowledge="", house="",
               li_words=None, carousel=False, opts=None):
    lw = li_words or brand["voice"]["linkedin_words"]
    rules = {
        "linkedin": (f"Write the LinkedIn post, {lw[0]} to {lw[1]} words. "
                     + ("It goes with a carousel (document post) the reader will swipe, so the post sets up the problem and tells them what the slides show, without repeating every slide. " if carousel else "")
                     + "Usually two or three paragraphs of flowing prose. Open with something the writer has noticed lately or a familiar moment at work "
                     "(one question such as 'Ever find yourself...' is fine), then explain why it matters and what tends to get missed, then connect it to "
                     f"how {brand['name']} thinks about it ('This is the thinking behind...' style) only where it fits naturally, and close on a calm insight. "
                     "No bullet points, no one-line-per-sentence layout. "
                     "title: a plain headline under 70 characters, no clickbait. "
                     "hashtags: 3, CamelCase with a leading #, topic first. Do not put hashtags in the post body. No emojis."),
        "instagram": "Write the Instagram caption, under 60 words, first line must work alone. title: cover text under 40 characters, 3 to 6 words. "
                     "hashtags: 3 to 5, CamelCase with a leading #, mixing one broad tag and specific topic tags.",
        "youtube": "Write the YouTube Shorts title (under 70 characters, plain, no clickbait), a description under 100 words that "
                   "ends with the line 'Learn more: <link>', and up to 6 tags."}[platform]
    srch = searches or {}
    ph = (srch.get("youtube") if platform == "youtube" else (srch.get("instagram") or []) + (srch.get("google") or []) if platform == "instagram" else srch.get("google")) or []
    if ph:
        rules += (" What people are searching for on " + ("YouTube" if platform == "youtube" else "Google") + " right now about this: "
                  + "; ".join(ph[:8]) + ". Use the wording of the closest search naturally in the title and first line"
                  + (" and include 2 or 3 of these phrases as tags" if platform == "youtube" else "") + ". Never stuff keywords.")
    pool = [p for p in (tag_pool or []) if p["rel"]][:8]
    if pool and platform != "youtube":
        rules += " Tags that are trending or relevant right now (use the ones that truly fit the topic, do not force any): " + ", ".join(p["tag"] for p in pool) + "."
    user = (f"{rules}\n{who_line(opts)}\n\nHook: {angle['hook']}\nPoint: {angle['point']}\nTakeaway: {angle['takeaway']}\n"
            + (f"Video voiceover: {' '.join(s['voiceover'] for s in script['shots'])}\n" if script else _arc(angle))
            + (f"{knowledge}\n" if knowledge else "")
            + (examples_block(brand) or f"Openers in our voice (do not copy): {' | '.join(B.sample_hooks(posts))}\n")
            + "Do not invent statistics, offers or quotes. " + HUMAN
            + (f"\nThe editor asked for this change, apply it: {note}" if note else ""))
    out = llm.json(_sys(brand, house), user, COPY_SCHEMAS[platform], max_tokens=650 if lw[1] <= 180 else 1000, progress=progress)
    if platform in ("linkedin", "instagram"):
        lo, hi = brand["voice"]["hashtags"]["count"] if platform == "linkedin" else (3, 5)
        out["hashtags"] = tags.finalize(out.get("hashtags", []), tag_pool or [], lo, hi)
    return out


# ------------------------------------------------------------------ carousel: a swipeable document post (LinkedIn PDF, Instagram slides)
def carousel_schema(n):
    return {"title": "carousel", "type": "object", "required": ["title", "slides"], "properties": {
        "title": {"type": "string"},
        "slides": {"type": "array", "minItems": max(4, n - 1), "maxItems": n + 1, "items": {
            "type": "object", "required": ["kind", "label", "headline", "body", "points"], "properties": {
                "kind": {"type": "string", "enum": CAROUSEL_KINDS}, "label": {"type": "string"}, "headline": {"type": "string"},
                "body": {"type": "string"}, "points": {"type": "array", "maxItems": 4, "items": {"type": "string"}}}}}}}


def _carousel_rules(style, n, brand, angle):
    dom = brand.get("domain") or "venturefactory.ai"
    if style == "statement":
        ex = brand.get("carousel_example") or [
            "We tend to think of AI as *a tool we can choose to use.*",
            "Increasingly, it is becoming part of *how we learn, work, find information and solve problems.*",
            "That makes *understanding what AI can do* more important."]
        return (f"Make a {n} slide statement carousel. The slides read together as ONE connected thought, one sentence per slide, the way this "
                "real carousel does:\n" + "\n".join(f"  slide {k}: {x}" for k, x in enumerate(ex[:4], 1)) + "\n"
                "Rules: headline holds the whole sentence for that slide, 8 to 22 words, and marks the 2 to 6 words that carry the meaning "
                "with *asterisks*. body is empty (or one short line under 14 words only when truly needed). points are empty. label is empty. "
                "Slide 1 kind cover opens with something the reader already believes or does. The middle slides (kind insight) move the thought "
                f"forward one step each. The last slide kind cta says how {brand['name']} helps or what to do next, calmly. No questions on every slide, "
                "no slogans, no lists. ")
    if style == "showcase":
        return (f"Make a {n} slide numbered carousel. Slide 1 kind cover: headline is a short title (3 to 7 words) for the series, body one "
                "sentence on what the reader will see. Slides 2 to " + str(n - 1) + " kind insight: each one item (a way, a sign, a step, "
                "an example or a company): headline is its name in 2 to 6 words, body is one plain line under 12 words saying what it is or does, "
                "label is a small detail (a word, a place or a site). The last slide kind cta: headline one connected sentence that ties the items "
                f"together, mark the key words with *asterisks*, body '{dom}'. points are empty everywhere. ")
    return (f"Make a {n} slide carousel built like our field guides: slide 1 kind cover (the hook as headline, body is one line saying what "
            "the reader will get); then slides such as scene (a named role at a real moment), problem, how (what the AI does, in plain words, "
            "plus an everyday comparison), compare (points written as 'Before: ...' and 'After: ...' or 'Myth: ...' and 'Reality: ...'), steps "
            "(2 to 4 points), chain (2 to 4 points that each cause the next), insight (one line worth saving); the last slide kind cta "
            f"(one small first step, and the line 'Start with one hour: {dom}'). label: 1 to 3 words shown small above the headline, like THE "
            "SCENE or WHY THIS WORKS. headline: at most 10 words. body: at most 40 words, may be empty when points carry the slide. points: each "
            "at most 12 words. One idea per slide; each slide must make the reader want the next one. ")


def write_carousel(llm, angle, brand, posts, n=7, progress=None, knowledge="", house="", note=None, current=None, style="guide", opts=None):
    hs = "; ".join((brand.get("house_style") or {}).get("series", []))
    head = ""
    if current:
        head = (f"Here is the current carousel as JSON:\n{json.dumps(current, ensure_ascii=False)}\nThe editor asked for this change to the "
                f"WORDS, apply it and keep everything else: \"{note}\"\n")
    user = (head + _carousel_rules(style, n, brand, angle) + who_line(opts) + "\n"
            f"It is a swipeable LinkedIn document post, also posted on Instagram, for this storyline.\n"
            f"Hook: {angle['hook']}\nPoint: {angle['point']}\nTakeaway: {angle['takeaway']}\nEvidence: {angle.get('evidence', 'none')}\n{_arc(angle)}"
            + (f"Planned slides: {angle['carousel']}\n" if angle.get("carousel") and style == "guide" else "")
            + (f"{knowledge}\n" if knowledge else "")
            + "title: the carousel name for the PDF file" + (f" (our series names, use one only if it fits: {hs})" if hs and style == "guide" else "")
            + ". Do not invent statistics, clients or quotes. " + HUMAN)
    return llm.json(_sys(brand, house), user, carousel_schema(n), max_tokens=1800, progress=progress)


DESIGN_SCHEMA = {"title": "design", "type": "object", "required": ["text_change", "logo", "label", "theme", "style", "text", "align", "pos", "dashes"],
                 "properties": {
                     "text_change": {"type": "string"},
                     "logo": {"type": "string", "enum": ["keep", "top-right", "bottom-right", "top-left", "none"]},
                     "label": {"type": "string", "enum": ["keep", "show", "hide"]},
                     "theme": {"type": "string"}, "style": {"type": "string", "enum": ["keep", "statement", "showcase", "guide"]},
                     "text": {"type": "string", "enum": ["keep", "S", "M", "L"]}, "align": {"type": "string", "enum": ["keep", "left", "center"]},
                     "pos": {"type": "string", "enum": ["keep", "top", "middle", "bottom"]}, "dashes": {"type": "string", "enum": ["keep", "show", "hide"]}}}
DESIGN_WORDS = re.compile(r"\b(logo|colou?r|font|background|theme|dark|light|bigger|larger|smaller|size|cent(er|re)|align|layout|design|style|"
                          r"top|bottom|header|label|dash(es)?|number(s|ing)?|counter|photo|image|position|brand(ing)?|look)\b", re.I)


def split_design(comment, design, theme_ids, llm=None):
    """Split an editor's note into design changes (applied to the renderer settings) and a change to the words.
    Rules first, so it works without a model; the model is asked only when the note mentions design words the rules did not catch."""
    c = comment.strip()
    low = c.lower()
    patch, used = {}, []
    neg = re.search(r"\b(don'?t|do not|no|remove|without|hide|drop|delete|not)\b", low)

    def hit(rx):
        m = re.search(rx, low)
        if m:
            used.append(m.group(0))
        return m
    if hit(r"(top|header)[^.]{0,40}(logo|venture ?factory|brand|name|label)|(logo|venture ?factory|brand|name|label)[^.]{0,40}\b(top|header)\b"):
        if neg or "already" in low or "down" in low or "bottom" in low:
            patch["label"] = False
            if re.search(r"\b(there|already)\b[^.]{0,30}\b(down|bottom)\b|\b(down|bottom)\b", low):
                patch["logo"] = "bottom-right"
            elif design.get("logo") in (None, "auto", "top-right"):
                patch["logo"] = "bottom-right"
        else:
            patch["logo"] = "top-right"
    elif hit(r"(no|remove|without|hide)[^.]{0,15}logo"):
        patch["logo"] = "none"
    elif hit(r"logo[^.]{0,25}(bottom|down)|(bottom|down)[^.]{0,25}logo"):
        patch["logo"] = "bottom-right"
    if hit(r"(no|remove|hide|without)[^.]{0,15}(dash(es)?|progress)"):
        patch["dashes"] = False
    if hit(r"(no|remove|hide|without)[^.]{0,15}(page )?(numbers?|counter)"):
        patch["counter"] = False
    if hit(r"\b(bigger|larger|increase)[^.]{0,15}(text|font|words|type)|(text|font|type)[^.]{0,15}\b(bigger|larger)"):
        patch["text"] = "L"
    elif hit(r"\b(smaller|reduce)[^.]{0,15}(text|font|words|type)|(text|font|type)[^.]{0,15}\bsmaller"):
        patch["text"] = "S"
    if hit(r"\bcent(er|re)(d)?\b"):
        patch["align"] = "center"
    elif hit(r"\b(left[- ]align(ed)?|align[^.]{0,10}left)\b"):
        patch["align"] = "left"
    if hit(r"\b(one (line|sentence) per slide|statement)\b"):
        patch["style"] = "statement"
    elif hit(r"\b(numbered|showcase|big numbers?)\b"):
        patch["style"] = "showcase"
    elif hit(r"\b(field ?guide|guide style)\b"):
        patch["style"] = "guide"
    for tid in sorted(theme_ids, key=len, reverse=True):
        key = tid.replace("-", " ")
        if key in low or key.replace(" ", "") in low.replace(" ", ""):
            if tid == "venturefactory" and "dark" in low:
                patch["theme"] = "venturefactory-dark"
            elif tid != "venturefactory" or "theme" in low or "colou" in low or "brand" in low:
                patch["theme"] = tid
            used.append(key)
            break
    else:
        if hit(r"\bdark (theme|background|mode|version)\b") and (design.get("theme") or "venturefactory") == "venturefactory":
            patch["theme"] = "venturefactory-dark"
        elif hit(r"\blight (theme|background|mode|version)\b") and design.get("theme") == "venturefactory-dark":
            patch["theme"] = "venturefactory"
    # what is left for the words
    sentences = [x.strip() for x in re.split(r"(?<=[.!?,;])\s+|\n+|(?<=[a-z])\s+(?=[A-Z][a-z])|,?\s+(?:and|also|plus|then)\s+", c) if x and x.strip()]
    looks = re.compile(r"\b(logo|label|brand ?name|venture ?factory|top|bottom|down|header|footer|font|bigger|larger|smaller|dash(es)?|counter|"
                       r"page numbers?|align(ed)?|cent(er|re)d?|theme|colou?rs?|background|numbered|showcase|field ?guide)\b")
    wordy = re.compile(r"\b(slide \d+|headlines?|sentences?|rewrite|shorter|longer|calmer|tone|story|example|hook|cover line|points?|fewer words)\b")
    text_parts = [x for x in sentences if not any(u in x.lower() for u in used)
                  and not (patch and looks.search(x.lower()) and not wordy.search(x.lower()))]
    text_change = " ".join(x if re.search(r"[.!?]$", x) else x + "." for x in text_parts).strip() if patch else c
    if llm is not None and not patch and DESIGN_WORDS.search(c):
        try:
            r = llm.json("You turn an editor's note about a slide carousel into settings. Reply with JSON only.",
                         f"Note: \"{c}\"\nCurrent settings: {json.dumps(design)}\nAvailable themes: {', '.join(theme_ids)}\n"
                         "For each setting answer keep unless the note asks to change it. label is the small brand name text at the top. "
                         "text_change: only the part of the note that asks to change the WORDS on the slides, copied or shortened, else empty.",
                         DESIGN_SCHEMA, max_tokens=300)
            for k in ("logo", "style", "text", "align", "pos"):
                if r.get(k) and r[k] != "keep":
                    patch[k] = r[k]
            for k in ("label", "dashes"):
                if r.get(k) in ("show", "hide"):
                    patch[k] = r[k] == "show"
            if r.get("theme") in theme_ids:
                patch["theme"] = r["theme"]
            text_change = r.get("text_change", "").strip()
        except Exception:  # noqa: BLE001
            pass
    return patch, text_change
