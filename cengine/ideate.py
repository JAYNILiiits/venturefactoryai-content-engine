from . import brand as B
from .textutil import jaccard, tset

ANGLE_SCHEMA = {"title": "angles", "type": "object", "required": ["angles"], "properties": {"angles": {
    "type": "array", "minItems": 4, "maxItems": 6, "items": {"type": "object",
     "required": ["hook", "point", "takeaway", "format", "trend_refs", "evidence"], "properties": {
      "hook": {"type": "string"}, "point": {"type": "string"}, "takeaway": {"type": "string"},
      "format": {"type": "string", "enum": ["explainer", "myth_fact", "story", "how_to", "contrast"]},
      "trend_refs": {"type": "array", "items": {"type": "string"}},
      "evidence": {"type": "string"}}}}}}


def run(idea, brand, posts, trends, llm):
    sysm = (f"You are the content strategist for {brand['name']}: {brand['about']}\nVoice rules:\n{B.voice_block(brand)}\n"
            "Reply with JSON only.")
    tl = "\n".join(f"{t['id']}: {t['title']} [{t['source']}, heat {t['heat']}] {t.get('text', '')[:120]}" for t in trends) or "none found"
    user = (f"Raw idea: {idea}\nAudience: {brand['audience']}\n\nTrending context:\n{tl}\n\n"
            f"Already covered recently (do not repeat): {'; '.join(B.past_topics(posts))}\n"
            f"Hooks in our voice, for tone only: {' | '.join(B.sample_hooks(posts))}\n\n"
            "Write 6 distinct angles. Each: hook (6 to 14 words, a concrete situation or a sharp contrast, no hype), "
            "point (one sentence), takeaway (one practical principle, one sentence), format, "
            "trend_refs (ids from the list that this angle genuinely connects to, else empty), "
            "evidence (a fact copied from the idea or a trend item that supports the point, else 'none'). "
            "Do not invent statistics or quotes.")
    return llm.json(sysm, user, ANGLE_SCHEMA)["angles"]
