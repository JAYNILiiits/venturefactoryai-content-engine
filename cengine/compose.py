"""Script -> shot list -> video-model prompts (Veo-style: one directed shot per clip) and platform copy."""
import json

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


def _sys(brand):
    return (f"You write for {brand['name']}: {brand['about']}\nVoice rules:\n{B.voice_block(brand)}\nReply with JSON only.")


def write_script(llm, angle, brand, aspect, also=None, progress=None, length="standard", style="auto"):
    v = brand["visual"]
    lo, hi, n = LENGTHS.get(length, LENGTHS["standard"])
    user = (f"Make a {lo} to {hi} second {aspect} explainer video script"
            + (f" that also works cropped to {', '.join(also)}: keep the main subject centred" if also else "") + f".\nHook: {angle['hook']}\nPoint: {angle['point']}\n"
            f"Takeaway: {angle['takeaway']}\nEvidence to rely on: {angle['evidence']}\n\n"
            f"Visual world (every shot must live inside it): {v['style']}\nRecurring motif: {v['anchors']}\n\n"
            f"Rules: {n} shots, each one continuous clip of 4, 6 or 8 seconds with ONE action and ONE camera move. "
            "Beats in order: hook, then setup and turn (these may repeat), then payoff, then cta (optional). " + style_line(style) + CRAFT + "  Describe concrete visible things (objects, materials, "
            "motion), not ideas. No people on camera. voiceover is a narrator: at most 2 spoken words per second of the clip. "
            "on_screen_text is at most 6 words and is added in editing. Do not invent statistics.")
    return llm.json(_sys(brand), user, SCRIPT_SCHEMA, max_tokens=3000, progress=progress)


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


def write_copy(llm, platform, angle, script, brand, posts, progress=None, tag_pool=None, note=None, searches=None):
    rules = {
        "linkedin": (f"Write the LinkedIn post, {brand['voice']['linkedin_words'][0]} to {brand['voice']['linkedin_words'][1]} words. "
                     "Short paragraphs. First line is a situation the reader recognises. End on one practical principle or a simple question. "
                     "title: a plain headline under 70 characters, the same promise as the video, no clickbait. "
                     "hashtags: 2 or 3, CamelCase with a leading #, topic first. Do not put hashtags in the post body. No emojis."),
        "instagram": "Write the Instagram caption, under 60 words, first line must work alone. title: cover text under 40 characters, 3 to 6 words. "
                     "hashtags: 3 to 5, CamelCase with a leading #, mixing one broad tag and specific topic tags.",
        "youtube": "Write the YouTube Shorts title (under 70 characters, plain, no clickbait), a description under 100 words that "
                   "ends with the line 'Learn more: <link>', and up to 6 tags."}[platform]
    srch = searches or {}
    ph = (srch.get("youtube") if platform == "youtube" else srch.get("google")) or []
    if ph:
        rules += (" What people are searching for on " + ("YouTube" if platform == "youtube" else "Google") + " right now about this: "
                  + "; ".join(ph[:8]) + ". Use the wording of the closest search naturally in the title and first line"
                  + (" and include 2 or 3 of these phrases as tags" if platform == "youtube" else "") + ". Never stuff keywords.")
    pool = [p for p in (tag_pool or []) if p["rel"]][:8]
    if pool and platform != "youtube":
        rules += " Tags that are trending or relevant right now (use the ones that truly fit the topic, do not force any): " + ", ".join(p["tag"] for p in pool) + "."
    user = (f"{rules}\n\nHook: {angle['hook']}\nPoint: {angle['point']}\nTakeaway: {angle['takeaway']}\n"
            f"Video voiceover: {' '.join(s['voiceover'] for s in script['shots'])}\n"
            f"Examples of our tone (do not copy): {' | '.join(B.sample_hooks(posts))}\n"
            "Do not invent statistics, offers or quotes. Write like a person, not a brand: first line is a specific observation, "
            "no 'In today's fast-paced world', no 'Here's the thing', no rhetorical lists of three, no emojis."
            + (f"\nThe editor asked for this change, apply it: {note}" if note else ""))
    out = llm.json(_sys(brand), user, COPY_SCHEMAS[platform], max_tokens=650, progress=progress)
    if platform in ("linkedin", "instagram"):
        lo, hi = brand["voice"]["hashtags"]["count"] if platform == "linkedin" else (3, 5)
        out["hashtags"] = tags.finalize(out.get("hashtags", []), tag_pool or [], lo, hi)
    return out
