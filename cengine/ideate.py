import json

from . import brand as B
from .textutil import jaccard, tset

ANGLE_SCHEMA = {"title": "angles", "type": "object", "required": ["angles"], "properties": {"angles": {
    "type": "array", "minItems": 4, "maxItems": 6, "items": {"type": "object",
     "required": ["hook", "point", "takeaway", "format", "trend_refs", "evidence"], "properties": {
      "hook": {"type": "string"}, "point": {"type": "string"}, "takeaway": {"type": "string"},
      "format": {"type": "string", "enum": ["explainer", "myth_fact", "story", "how_to", "contrast"]},
      "trend_refs": {"type": "array", "items": {"type": "string"}},
      "evidence": {"type": "string"}}}}}}


def schema_for(n):
    s = json.loads(json.dumps(ANGLE_SCHEMA))
    s["properties"]["angles"]["minItems"] = max(3, n - 1)
    s["properties"]["angles"]["maxItems"] = n
    return s


def run(idea, brand, posts, trends, llm, n=4, progress=None, live=None, ride=None):
    sysm = (f"You are the content strategist for {brand['name']}: {brand['about']}\nVoice rules:\n{B.voice_block(brand)}\n"
            "Reply with JSON only.")
    tl = "\n".join(f"{t['id']}: {t['title']} [{t['source']}, heat {t['heat']}] {t.get('text', '')[:90]}" for t in trends[:8]) or "none found"
    lv = "\n".join(f"- {t['title']} [{t['source']}]" for t in (live or [])[:6])
    ridel = (f"The user wants to ride this live trend, so at least 2 angles must connect the idea to it honestly: {ride}\n" if ride else
             (f"Live today (use one only where it genuinely connects to the idea; never force it):\n{lv}\n" if lv else ""))
    user = (f"Raw idea: {idea}\nAudience: {brand['audience']}\n\nTrending context:\n{tl}\n{ridel}\n"
            f"Already covered recently (do not repeat): {'; '.join(B.past_topics(posts))}\n"
            f"Hooks in our voice, for tone only: {' | '.join(B.sample_hooks(posts))}\n\n"
            f"Write {n} distinct angles. Each: hook (6 to 14 words, a concrete situation or a sharp contrast, no hype), "
            "point (one sentence), takeaway (one practical principle, one sentence), format, "
            "trend_refs (ids from the list that this angle genuinely connects to, else empty), "
            "evidence (a fact copied from the idea or a trend item that supports the point, else 'none'). "
            "Do not invent statistics or quotes.")
    return llm.json(sysm, user, schema_for(n), max_tokens=260 * n, progress=progress)["angles"]


# ------------------------------------------------------------------ storylines: three different stories, the person picks one
def story_item(styles):
    return {"type": "object", "required": ["title", "hook", "angle", "point", "takeaway", "style", "arc", "why_now", "trend_refs", "evidence", "carousel"],
            "properties": {
                "title": {"type": "string"}, "hook": {"type": "string"}, "angle": {"type": "string"}, "point": {"type": "string"},
                "takeaway": {"type": "string"}, "style": {"type": "string", "enum": styles},
                "arc": {"type": "array", "minItems": 4, "maxItems": 8, "items": {"type": "string"}},
                "why_now": {"type": "string"}, "trend_refs": {"type": "array", "items": {"type": "string"}},
                "evidence": {"type": "string"}, "carousel": {"type": "string"}}}


def story_schema(n, styles):
    return {"title": "storylines", "type": "object", "required": ["storylines"], "properties": {
        "storylines": {"type": "array", "minItems": n, "maxItems": n, "items": story_item(styles)}}}


def _context(brand, posts, trends, live, ride, searches, knowledge, style, opts=None):
    from . import compose as C
    tl = "\n".join(f"{t['id']}: {t['title']} [{t['source']}] {t.get('text', '')[:90]}" for t in trends[:8]) or "none found"
    lv = "; ".join(f"{t['title']} [{t['source']}]" for t in (live or [])[:8])
    s = searches or {}
    srch = "\n".join(f"- {k.title()} searches: " + "; ".join(v[:8]) for k, v in s.items() if v)
    return (f"Audience: {brand['audience']}\n\nTrending items:\n{tl}\n"
            + (f"Live today across Google Trends and social: {lv}\n" if lv else "")
            + (f"What people are typing into search for this topic right now:\n{srch}\n" if srch else "")
            + (f"The user wants to build on this live trend; connect to it honestly in at least two storylines: {ride}\n" if ride else "")
            + (f"\n{knowledge}\n" if knowledge else "")
            + (f"\n{style}\n" if style else "")
            + (f"\n{C.who_line(opts)}\n" if C.who_line(opts) else "")
            + f"\nAlready posted recently (do not repeat): {'; '.join(B.past_topics(posts))}\n"
            + (C.examples_block(brand, 2, 600) or f"Openers in our voice, for tone only: {' | '.join(B.sample_hooks(posts))}\n") + f"\n{C.HUMAN}")


def storylines(idea, brand, posts, trends, llm, n=3, live=None, ride=None, searches=None, knowledge="", style="", avoid=None, progress=None, styles=None,
               opts=None):
    """n storylines that tell the same idea in clearly different ways (different format, different opening scene)."""
    from . import compose as C
    styles = styles or list(C.STYLES)
    sysm = f"You are the senior content strategist for {brand['name']}: {brand['about']}\nVoice rules:\n{B.voice_block(brand)}\nReply with JSON only."
    av = ("\nThese storylines were already offered; make new ones that differ from all of them: " + " | ".join(avoid)) if avoid else ""
    user = (f"Raw idea from the user: {idea}\n\n{_context(brand, posts, trends, live, ride, searches, knowledge, style, opts)}\n\n"
            f"Write {n} storylines for this idea. Each must use a DIFFERENT style from: {', '.join(styles)} "
            "(myth = myth vs reality, before_after, mistakes = 3 mistakes, pov, hot_take, how_to = 3 steps, story = mini story), "
            "and a different opening scene, so the user gets a real choice.\n"
            "title: a working title, 3 to 8 words. hook: the very first line the audience sees or hears, 6 to 16 words, a concrete moment "
            "or a sharp contrast, written like a person, not a headline. angle: one sentence on what makes this take different. "
            "point: one sentence. takeaway: one practical principle. arc: 4 to 8 short beats in order, each one plain sentence saying what "
            "happens or what is said (this is the spine of the video and the carousel). why_now: one sentence naming the trend or search above "
            "that makes this timely, or 'evergreen' if none truly fits. trend_refs: ids from the trending items it genuinely uses, else empty. "
            "evidence: a fact copied word for word from the idea, the trends or the company knowledge that supports it, else 'none'. "
            "carousel: one line describing what a 7 slide carousel of this would show. Do not invent statistics, clients or quotes." + av)
    out = llm.json(sysm, user, story_schema(n, styles), max_tokens=520 * n, progress=progress)["storylines"]
    for s in out:
        s["format"] = s["style"]
    return out


def revise_storyline(llm, brand, story, comment, idea, progress=None):
    from . import compose as C
    sysm = f"You are the senior content strategist for {brand['name']}: {brand['about']}\nVoice rules:\n{B.voice_block(brand)}\nReply with JSON only."
    keep = {k: story[k] for k in story_item(list(C.STYLES))["required"] if k in story}
    user = (f"Idea: {idea}\nHere is a storyline as JSON:\n{json.dumps(keep, ensure_ascii=False)}\n\nThe user wants this change: \"{comment}\"\n"
            f"Apply it and keep everything the request does not mention. Same fields. {C.HUMAN} Do not invent statistics.")
    sch = dict(story_item(list(C.STYLES)), title="storyline")
    out = llm.json(sysm, user, sch, max_tokens=700, progress=progress)
    out["format"] = out["style"]
    return out
