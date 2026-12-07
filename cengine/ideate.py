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


def run(idea, brand, posts, trends, llm, n=4, progress=None):
    sysm = (f"You are the content strategist for {brand['name']}: {brand['about']}\nVoice rules:\n{B.voice_block(brand)}\n"
            "Reply with JSON only.")
    tl = "\n".join(f"{t['id']}: {t['title']} [{t['source']}, heat {t['heat']}] {t.get('text', '')[:90]}" for t in trends[:8]) or "none found"
    user = (f"Raw idea: {idea}\nAudience: {brand['audience']}\n\nTrending context:\n{tl}\n\n"
            f"Already covered recently (do not repeat): {'; '.join(B.past_topics(posts))}\n"
            f"Hooks in our voice, for tone only: {' | '.join(B.sample_hooks(posts))}\n\n"
            f"Write {n} distinct angles. Each: hook (6 to 14 words, a concrete situation or a sharp contrast, no hype), "
            "point (one sentence), takeaway (one practical principle, one sentence), format, "
            "trend_refs (ids from the list that this angle genuinely connects to, else empty), "
            "evidence (a fact copied from the idea or a trend item that supports the point, else 'none'). "
            "Do not invent statistics or quotes.")
    return llm.json(sysm, user, schema_for(n), max_tokens=260 * n, progress=progress)["angles"]
