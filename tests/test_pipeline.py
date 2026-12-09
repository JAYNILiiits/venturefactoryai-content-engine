import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import content_engine as vf  # noqa: E402
from cengine import brand as B, lint, llm as LL, research, score  # noqa: E402
from cengine.textutil import words  # noqa: E402

BRAND, POSTS = B.load()

# ---------------------------------------------------------------- canned model replies
def angle(hook, refs, fmt="contrast", extra=""):
    return {"hook": hook, "point": "Repetitive work piles up quietly" + extra, "takeaway": "Start with one task your team finds tiring.",
            "format": fmt, "trend_refs": refs, "evidence": "none"}

ANGLES = {"angles": [
    angle("Your task list grows faster than your team does", ["T1"]),
    angle("Unlock the power of AI agents today", []),
    angle("A process can look tidy on paper and work very differently", []),
    angle("What would your team drop first if it could?", ["T1"], "how_to")]}


def shot(beat, sa, vo, sec, osd):
    return {"beat": beat, "subject_action": sa, "setting": "an empty pale grey seamless studio", "camera": "Slow dolly in at table height",
            "lighting": "soft diffused window light from the left", "voiceover": vo, "sfx": "soft paper sliding", "on_screen_text": osd, "seconds": sec}

GOOD_SCRIPT = {"title": "The growing list", "shots": [
    shot("hook", "A tall stack of matte white task cards slides slowly across a pale grey table toward the camera", "Your to do list keeps growing. That is normal.", 6, "The list keeps growing"),
    shot("setup", "Cards labelled with small sketch icons fan out in a neat row on the table", "Reporting, data entry and follow ups fill the day. Most of it follows a pattern.", 8, "Most of it repeats"),
    shot("turn", "A thin yellow glowing line lights up and links three cards one after another", "AI can help take care of the repetitive parts, while people keep the decisions.", 8, "AI takes the repetitive parts"),
    shot("payoff", "The stack shrinks to one card resting beside the glowing yellow line", "Start with one task your team already finds tiring.", 6, "Start with one task")]}
BAD_SCRIPT = json.loads(json.dumps(GOOD_SCRIPT))
BAD_SCRIPT["shots"][1]["voiceover"] = " ".join(["word"] * 30)
GOOD_LI = {"title": "Your to do list grows faster than your team", "post": "Ever notice how the to do list grows faster than the team?\n\nReporting, data entry and follow ups fill the day, and most of it follows a pattern. "
           "That is where AI can help. It can take care of the repetitive parts so people have more room for decisions and conversations.\n\n"
           "A practical place to start: pick one task your team already finds tiring and map how it really gets done today.",
           "hashtags": ["#BusinessTransformation", "#AI"]}
BAD_LI = dict(GOOD_LI, post=GOOD_LI["post"].replace("That is where", "— unlock the power: that is where"))
COPY = {"copy_instagram": {"title": "Hand off the repeat work", "caption": "The list keeps growing. AI can help with the repetitive parts.", "hashtags": ["#BusinessTransformation", "#AI", "#Productivity"]},
        "copy_youtube": {"title": "Your task list keeps growing. Here is one way to start", "description": "AI can help with repetitive tasks. Start with one.\nLearn more: <link>", "tags": ["ai", "business"]}}


def story(title, hook, style):
    return {"title": title, "hook": hook, "angle": "A different way in", "point": "Repetitive work piles up quietly", "takeaway": "Start with one task your team finds tiring.",
            "style": style, "arc": ["Monday report", "Copying eats the morning", "An agent does the copying", "People keep the decisions"],
            "why_now": "evergreen", "trend_refs": ["T1"], "evidence": "none", "carousel": "scene, problem, how, steps"}

STORIES = {"storylines": [story("The Monday report", "The weekly report is due at ten and nobody has started", "story"),
                          story("Three mistakes", "Most teams automate the wrong task first", "mistakes"),
                          story("Myth or not", "People think agents replace teams. They take the copying.", "myth")]}
DEMO_CAR = json.loads((ROOT / "demo" / "demo_storyboard.json").read_text("utf-8"))["carousel"]
BAD_CAR = {"title": "x", "slides": DEMO_CAR["slides"][1:]}  # no cover: repair must run


class Mock(BaseHTTPRequestHandler):
    calls = []
    models = ["qwen2.5:3b"]
    oom = set()

    def log_message(self, *a):
        pass

    def _send(self, o):
        b = json.dumps(o).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send({"models": [{"name": m} for m in Mock.models]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/pull":
            self.send_response(200)
            self.end_headers()
            for st in ({"status": "pulling manifest"}, {"status": "pulling abc", "total": 100, "completed": 50},
                       {"status": "pulling abc", "total": 100, "completed": 100}, {"status": "success"}):
                self.wfile.write((json.dumps(st) + "\n").encode())
            Mock.models.append(body["model"])
            return
        if body.get("model") in Mock.oom:
            b = b'{"error":"model requires more system memory (9.0 GiB) than is available (4.0 GiB)"}'
            self.send_response(500)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return
        if "format" not in body:  # warm-up ping
            return self._send({"message": {"content": "pong"}})
        title, user = body["format"]["title"], body["messages"][-1]["content"]
        Mock.last_user = user
        fix = "Fix ONLY" in user
        Mock.calls.append((title, fix))
        if title == "queries":
            out = {"queries": ["business process automation", "ai agents workflow", "repetitive tasks ai"], "subreddits": [], "hashtags": ["automation"]}
        elif title == "angles":
            out = ANGLES
        elif title == "script":
            out = GOOD_SCRIPT if fix else BAD_SCRIPT
        elif title == "storylines":
            out = STORIES
        elif title == "storyline":
            out = story("The Monday report, shorter", "Ten o'clock. The report is still a copy job.", "story")
        elif title == "carousel":
            out = DEMO_CAR if fix else BAD_CAR
        elif title == "copy_linkedin":
            out = GOOD_LI if fix else BAD_LI
        else:
            out = COPY[title]
        self._send({"message": {"content": json.dumps(out)}})


def fake_get(url, headers=None, timeout=15):
    if "hn.algolia" in url:
        return json.dumps({"hits": [{"title": "Why teams struggle to automate repetitive business processes with AI", "points": 120, "num_comments": 40, "url": "https://x.example", "objectID": "1"},
                                    {"title": "Unrelated cat video", "points": 5, "num_comments": 0, "objectID": "2"}]})
    if "trends/links" in url:
        return json.dumps([{"title": "AI agents are taking over repetitive office work", "description": "", "url": "https://m.example",
                            "history": [{"day": "1", "accounts": "50", "uses": "80"}, {"day": "2", "accounts": "40", "uses": "60"}]}])
    if "wikimedia" in url:
        return json.dumps({"items": [{"articles": [{"article": "Main_Page", "views": 9}, {"article": "Business_process_automation", "views": 5000}]}]})
    if "trends.google.com" in url:
        return ('<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>thanksgiving recipes</title>'
                '<ht:approx_traffic>200,000+</ht:approx_traffic><ht:news_item><ht:news_item_title>Repetitive tasks at work</ht:news_item_title></ht:news_item></item></channel></rss>')
    raise OSError("blocked in test")


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Mock)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.tmp = tempfile.mkdtemp()
        research.STATE = Path(cls.tmp) / "state"
        research._get = fake_get
        import profiles as _P
        _orig, _real = _P.load_selected, str(ROOT / "state")
        _P.load_selected = lambda d: {} if str(d) == _real else _orig(d)  # tests must not depend on what the dashboard saved on this computer

    def test_validate_and_redact(self):
        self.assertIsNone(LL.validate({"a": [1]}, {"type": "object", "required": ["a"], "properties": {"a": {"type": "array", "minItems": 1}}}))
        self.assertIn("missing", LL.validate({}, {"type": "object", "required": ["a"]}))
        self.assertNotIn("SECRET", research._redact("https://x?key=SECRET&q=1"))

    def test_lint(self):
        bad = lint.text_issues("Unlock AI — it's not just fast, it's smart! \U0001F680", BRAND, "t")
        kinds = " ".join(m for _, _, m in bad)
        for k in ("unlock", "dash", "not X but Y", "emoji", "exclamation"):
            self.assertIn(k, kinds)
        self.assertTrue(lint.number_issues("Saves 40% of time", "nothing here", "t"))
        self.assertFalse(lint.number_issues("Two 30-minute talks", "two 30-minute conversations", "t"))
        self.assertFalse([i for i in lint.copy_issues("linkedin", GOOD_LI, BRAND, "") if i[0] == "error"])

    def test_scoring_prefers_clean_novel_hooks(self):
        trends = [{"id": "T1", "heat": 1.0}]
        ranked = score.score(ANGLES["angles"], trends, POSTS, BRAND, {"trend": .3, "brand": .25, "novelty": .25, "hook": .2})
        hooks = [a["hook"] for a in ranked]
        self.assertEqual(hooks[-1], "Unlock the power of AI agents today")  # banned phrase sinks
        self.assertEqual(set(hooks[:2]), {"Your task list grows faster than your team does", "What would your team drop first if it could?"})
        copy = [a for a in ranked if a["hook"].startswith("A process")][0]
        self.assertLess(copy["scores"]["novelty"], 0.6)  # near-copy of a past post

    def test_dedupe_and_rank(self):
        items = [dict(source="hackernews", title="Same story", text="", url="u1", score=10),
                 dict(source="hackernews", title="Same story", text="", url="u1", score=10),
                 dict(source="mastodon", title="Repetitive work story", text="", url="", score=3)]
        got = research.rank(items, {"repetitive", "work", "story"}, 5)
        self.assertEqual(len(got), 2)
        self.assertEqual([t["id"] for t in got], ["T1", "T2"])

    def test_limiters(self):
        research.STATE = Path(self.tmp) / "s2"
        lim = research.IGLimiter()
        self.assertTrue(all(lim.allow(f"t{i}") for i in range(30)))
        self.assertFalse(lim.allow("one_more"))
        self.assertTrue(lim.allow("t3"))  # already counted
        q = research.Quota(limit=5)
        self.assertTrue(q.spend(5))
        self.assertFalse(q.spend(1))
        research.STATE = Path(self.tmp) / "state"

    def test_edit_by_comment_makes_new_version(self):
        Mock.calls.clear()
        out = Path(self.tmp) / "out_edit"
        Mock.models[:] = ["qwen2.5:3b"]
        base = ["--out", str(out), "--model", "qwen2.5:3b", "--yes", "--config", self._cfg()]
        self.assertEqual(vf.main(["Show how AI can take repetitive work off a team's plate"] + base), 0)
        d = next(out.iterdir())
        rc = vf.main(["--edit", str(d), "--comment", "Make the hook punchier and the posts shorter", "--scope", "both"] + base)
        self.assertIn(rc, (0, 2))
        v2 = out / (d.name + "-v2")
        self.assertTrue((v2 / "package.json").exists())
        pkg = json.loads((v2 / "package.json").read_text("utf-8"))
        self.assertEqual(pkg["edits"][0]["comment"], "Make the hook punchier and the posts shorter")
        self.assertTrue((d / "package.json").exists())  # the earlier version is kept
        self.assertGreaterEqual(sum(1 for c in Mock.calls if c[0] == "script"), 2)  # one to write, one to revise

    def test_length_enforced_and_sizes(self):
        from cengine import compose as C
        s = {"shots": [{"seconds": 6}] * 4}
        self.assertTrue(C.length_issue(s, "standard"))   # 24 s is too short for 45-60 s
        self.assertFalse(C.length_issue(s, "short"))
        self.assertFalse(C.length_issue({"shots": [{"seconds": 6}] * 9}, "standard"))
        import motion
        self.assertEqual(set(motion.SIZES), {"9:16", "16:9", "1:1", "4:5"})

    def test_hashtag_pool_and_finalize(self):
        from cengine import tags as TG
        res = {"items": [{"source": "manual:linkedin", "title": "Agents save hours #AIAgents #smallbusiness", "text": "", "heat": 0.5}],
               "tag_items": [{"title": "#openai", "score": 4000}, {"title": "#football", "score": 9000}]}
        pool = TG.build_pool(res, "AI agents for small teams", BRAND)
        tags = [p["tag"] for p in pool]
        self.assertIn("#AIAgents", tags)
        self.assertEqual(pool[0]["why"], "in the posts you pasted")
        self.assertFalse(next(p for p in pool if p["tag"] == "#Football")["rel"])  # unrelated trend is never forced in
        self.assertEqual(TG.finalize(["ai agents", "#AIAgents"], pool, 2, 3)[0], "#AIAgents")
        self.assertEqual(len(TG.finalize([], pool, 2, 3)), 2)

    def test_manual_inputs(self):
        d = Path(self.tmp) / "inp"
        d.mkdir()
        (d / "linkedin.txt").write_text("Founders are tired of repetitive reporting\n1,204 reactions on this post\n\nshort\n\nAnother pasted post about agents and workflows", "utf-8")
        got = research.src_manual(d)
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["score"], 1204)
        self.assertEqual(got[0]["source"], "manual:linkedin")

    def test_end_to_end(self):
        Mock.calls.clear()
        out = Path(self.tmp) / "out"
        Mock.models[:] = ["qwen2.5:3b"]
        rc = vf.main(["Show how AI can take repetitive work off a team's plate", "--out", str(out), "--model", "qwen2.5:3b", "--yes",
                      "--config", self._cfg()])
        self.assertEqual(rc, 0)
        d = next(out.iterdir())
        pkg = json.loads((d / "package.json").read_text("utf-8"))
        res = json.loads((d / "research.json").read_text("utf-8"))
        st = res["status"]
        self.assertTrue(st["hackernews"].startswith("ok") and st["mastodon"].startswith("ok") and st["wikipedia"].startswith("ok"))
        self.assertTrue(st["youtube"].startswith("skipped"))
        self.assertTrue(any(t["source"] == "hackernews" for t in res["items"]))
        self.assertFalse(any("cat video" in t["title"] for t in res["items"]))
        jobs = [json.loads(l) for l in (d / "video_jobs.jsonl").read_text("utf-8").splitlines()]
        self.assertEqual(len(jobs), 8)  # 16:9 and 9:16, 4 shots each
        self.assertEqual(sum(1 for c in Mock.calls if c[0] == "script" and not c[1]), 1)  # ONE script call serves both aspect ratios
        self.assertNotIn("queries", [c[0] for c in Mock.calls])                           # no model call just to make search terms
        for j in jobs:
            self.assertTrue(90 <= words(j["prompt"]) <= 190, words(j["prompt"]))
            self.assertIn("Audio:", j["prompt"])
            self.assertIn(j["aspect_ratio"], ("16:9", "9:16"))
        chains = [j["chain"]["use_last_frame_of"] for j in jobs if j["shot_id"].endswith("s1")]
        self.assertEqual(chains, [None, None])
        self.assertNotIn("—", pkg["copy"]["linkedin"]["copy"]["post"])
        self.assertIn(("script", True), Mock.calls)         # repair ran for the over-long voiceover
        self.assertIn(("copy_linkedin", True), Mock.calls)  # repair ran for dash + banned word
        self.assertEqual(pkg["copy"]["reel"]["aspect"], "9:16")
        self.assertTrue((d / "package.md").read_text("utf-8").startswith("# "))

    def test_stages_angles_script_copy_and_bench(self):
        out = Path(self.tmp) / "out_staged"
        Mock.models[:] = ["qwen2.5:3b"]
        base = ["--out", str(out), "--model", "qwen2.5:3b", "--yes", "--config", self._cfg()]
        Mock.calls.clear()
        self.assertEqual(vf.main(["An idea about repeated tasks", "--stage", "angles"] + base), 0)
        d = next(out.iterdir())
        self.assertTrue((d / "angles.json").exists() and not (d / "package.json").exists())
        self.assertEqual([c[0] for c in Mock.calls], ["angles"])                      # step 1 is a single model call
        self.assertEqual(vf.main(["--resume", str(d), "--stage", "script", "--angle", "2"] + base), 0)
        pkg = json.loads((d / "package.json").read_text("utf-8"))
        self.assertEqual(pkg["copy"], {})
        self.assertTrue(pkg["videos"]["9:16"]["jobs"])
        self.assertEqual(vf.main(["--resume", str(d), "--stage", "copy", "--platforms", "linkedin"] + base), 0)
        pkg = json.loads((d / "package.json").read_text("utf-8"))
        self.assertEqual(list(pkg["copy"]), ["linkedin"])
        self.assertEqual(vf.main(["--bench"] + base), 0)

    def test_storyline_board_pick_back_and_carousel(self):
        from cengine import sources as SRC
        SRC.STATE = Path(self.tmp) / "srcstate"
        Mock.models[:] = ["qwen2.5:3b"]
        out = Path(self.tmp) / "out_board"
        base = ["--out", str(out), "--model", "qwen2.5:3b", "--yes", "--config", self._cfg()]
        note = SRC.add_note("attach", "Our ops team copies numbers from three systems into the Monday report every week.", "Ops note")
        self.assertEqual(note["use"], "facts")
        brain = SRC.Store("brain").add("Field guide", "Internal use only. A scene first, then the problem.", "file", name="guide.pdf")
        self.assertEqual(brain["use"], "style")                                     # company documents teach style only
        self.assertEqual(SRC.retrieve("Monday report copying", [note["id"]])[0]["doc"], "Ops note")
        self.assertFalse([p for p in SRC.retrieve("scene problem") if p["doc"] == "Field guide"])  # never used for facts
        Mock.calls.clear()
        self.assertEqual(vf.main(["AI agents for repetitive reporting", "--stage", "storylines", "--attach", note["id"]] + base), 0)
        bd = next(out.iterdir())
        sl = json.loads((bd / "storylines.json").read_text("utf-8"))["stories"]
        self.assertEqual(len(sl), 3)
        self.assertEqual(len({x["style"] for x in sl}), 3)
        self.assertEqual([c[0] for c in Mock.calls], ["storylines"])                 # one model call for three storylines
        self.assertIn("Ops note", json.dumps(Mock.last_user))                         # the attached note reached the writer
        first = sl[0]["id"]
        self.assertIn(vf.main(["--board", str(bd), "--pick", str(first), "--outputs", "posts,carousel"] + base), (0, 2))
        run = out / (bd.name.replace("-board", "") + f"-s{first}")
        pkg = json.loads((run / "package.json").read_text("utf-8"))
        self.assertEqual(pkg["videos"], {})
        self.assertEqual(pkg["carousel"]["slides"][0]["kind"], "cover")
        self.assertIn(("carousel", True), Mock.calls)                                 # repaired the missing cover
        self.assertEqual(set(pkg["copy"]), {"linkedin", "reel"})
        # go back and make another storyline: the first stays
        other = sl[1]["id"]
        self.assertIn(vf.main(["--board", str(bd), "--pick", str(other), "--outputs", "posts"] + base), (0, 2))
        made = {x["id"]: x.get("made") for x in json.loads((bd / "storylines.json").read_text("utf-8"))["stories"]}
        self.assertTrue(made[first] and made[other] and made[first] != made[other])
        self.assertEqual(vf.main(["--board", str(bd), "--more"] + base), 0)
        self.assertEqual(len(json.loads((bd / "storylines.json").read_text("utf-8"))["stories"]), 6)
        self.assertEqual(vf.main(["--board", str(bd), "--tweak", str(first), "--comment", "shorter hook"] + base), 0)
        b2 = json.loads((bd / "storylines.json").read_text("utf-8"))
        self.assertEqual(b2["stories"][0]["tweaked"], "shorter hook")
        self.assertEqual(len(b2["history"]), 1)
        rc = vf.main(["--edit", str(run), "--comment", "Make slide 2 calmer", "--scope", "carousel"] + base)
        self.assertIn(rc, (0, 2))
        self.assertTrue((out / (run.name + "-v2") / "package.json").exists())
        Mock.calls.clear()                                                           # a design-only request changes the look, not the words
        self.assertIn(vf.main(["--edit", str(run), "--comment", "No brand name at the top, logo at the bottom", "--scope", "carousel"] + base), (0, 2))
        v = sorted(out.glob(run.name + "-v*"))[-1]
        p2 = json.loads((v / "package.json").read_text("utf-8"))
        self.assertEqual((p2["carousel"]["design"]["label"], p2["carousel"]["design"]["logo"]), (False, "bottom-right"))
        self.assertEqual(p2["carousel"]["slides"], pkg["carousel"]["slides"])
        self.assertNotIn("carousel", [c[0] for c in Mock.calls])
        try:
            import PIL  # noqa: F401
        except ImportError:
            return
        import carousel
        pdf = carousel.render(run)
        self.assertTrue(pdf.exists() and len(list((run / "carousel").glob("slide-*.png"))) == len(pkg["carousel"]["slides"]))

    def test_themes_design_and_brand_writing(self):
        from cengine import compose, themes as TH
        ids = [t["id"] for t in TH.all_themes()]
        for k in ("venturefactory", "venturefactory-dark", "getai", "trainus", "beyondz", "employagents", "x247", "themelios",
                  "limner", "dealershipintelligence", "internalauditors", "fullyautomate"):
            self.assertIn(k, ids)
        self.assertEqual(ids[0], "venturefactory")
        dark = TH.get("venturefactory-dark")
        self.assertTrue(dark["samples"] and dark["colors"]["bg"] != TH.get("venturefactory")["colors"]["bg"])  # borrows words, own look
        self.assertEqual(TH.get("nope")["id"], "venturefactory")
        old = TH.CUSTOM
        TH.CUSTOM = Path(self.tmp) / "themes"
        try:
            with self.assertRaises(ValueError):
                TH.save({"name": "No colours"})
            t = TH.save({"name": "Acme Ops", "colors": {"bg": "#101820", "ink": "#ffffff", "accent": "#FF6A13"}, "voice": "Warm and direct\nWarm and direct",
                         "samples": "First real post about the warehouse team and the Monday report they rebuild by hand.\n---\nshort", "hashtags": "#Ops, AI"})
            self.assertEqual((t["id"], t["custom"], t["colors"]["accent"], t["hashtags"]), ("acme-ops", True, "#FF6A13", ["#Ops", "#AI"]))
            self.assertEqual(t["voice"], ["Warm and direct"])
            self.assertEqual(len(t["samples"]), 1)                                       # too-short samples are dropped
            self.assertEqual(TH.save({"name": "GETAI Foundation", "colors": t["colors"]})["id"], "getai-foundation")  # never overwrites a built-in id
            with self.assertRaises(ValueError):
                TH.delete("getai")                                                       # built-ins stay
            b = TH.brand_for(BRAND, TH.get("getai"))
            self.assertEqual((b["name"], b["theme"], b["products"]), ("GETAI Foundation", "getai", []))
            self.assertEqual(len(b["voice"]["rules"]), len(set(b["voice"]["rules"])))
        finally:
            TH.CUSTOM = old
        ids = [t["id"] for t in TH.all_themes()]
        patch, text = compose.split_design("at top dont add venture factory logo its there in down Stronger cover line.", {}, ids)
        self.assertEqual(patch, {"label": False, "logo": "bottom-right"})
        self.assertEqual(text, "Stronger cover line.")
        patch, text = compose.split_design("Use the GETAI theme and bigger text", {}, ids)
        self.assertEqual((patch.get("theme"), patch.get("text"), text), ("getai", "L", ""))
        self.assertEqual(compose.split_design("Make slide 3 calmer", {}, ids), ({}, "Make slide 3 calmer"))
        self.assertIn("plant heads", compose.who_line({"audience_text": "plant heads in cement", "purpose": "event"}))
        car = {"title": "t", "slides": [{"kind": "cover", "headline": "We think of AI as *a tool we choose.*"},
                                        {"kind": "insight", "headline": "Most of it is *already* in the tools you use."},
                                        {"kind": "cta", "headline": "The question is *how you take part.*"}]}
        self.assertFalse([m for _, _, m in lint.carousel_issues(car, BRAND, "", 3, "statement") if "highlight" in m])
        car["slides"][1]["headline"] = "Most of it is *already in the tools."
        self.assertTrue([m for _, _, m in lint.carousel_issues(car, BRAND, "", 3, "statement") if "*" in m or "highlight" in m])

    def test_carousel_looks_and_photo(self):
        try:
            from PIL import Image
        except ImportError:
            return
        import carousel
        run = Path(self.tmp) / "car_run"
        (run / "carousel" / "assets").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (900, 700), (200, 40, 40)).save(run / "carousel" / "assets" / "s02.jpg")
        slides = [{"kind": "cover", "label": "", "headline": "We think of AI as *a tool we choose.*", "body": "", "points": []},
                  {"kind": "insight", "label": "Field", "headline": "It is *already* in the tools you use.", "body": "One calm line.", "points": [], "image": "s02.jpg"},
                  {"kind": "cta", "label": "", "headline": "The question is *how you take part.*", "body": "", "points": []}]
        for style, theme in (("statement", "getai"), ("showcase", "beyondz"), ("guide", "venturefactory-dark"), ("statement", "trainus")):
            pkg = {"theme": theme, "carousel": {"title": "Test", "slides": slides, "design": {"style": style, "theme": theme, "size": "1:1", "label": True}}}
            (run / "package.json").write_text(json.dumps(pkg), "utf-8")
            pdf = carousel.render(run)
            pngs = sorted((run / "carousel").glob("slide-*.png"))
            self.assertTrue(pdf.exists() and len(pngs) == 3, style)
            im = Image.open(pngs[1]).convert("RGB")
            self.assertEqual(im.size, (1080, 1080))
            reds = sum(1 for x in range(0, 1080, 40) for y in range(0, 1080, 40) if (lambda p: p[0] > p[1] + 15)(im.getpixel((x, y))))
            self.assertGreater(reds, 60, style)                                         # the (red) photo is on the slide
        from cengine import themes as TH
        for t in TH.all_themes():                                                       # every brand draws a cover preview
            png = carousel.preview(t)
            self.assertTrue(png.startswith(b"\x89PNG"), t["id"])

    def test_readers_and_human_lint(self):
        from cengine import sources as SRC
        t, x = SRC.read_html("<html><head><title>T</title><meta name='description' content='About us'></head><body><nav>Menu</nav>"
                             "<h1>Big idea</h1><p>First paragraph here.</p><script>var a</script><footer>c</footer></body></html>")
        self.assertEqual(t, "T")
        self.assertEqual(x, "About us\nBig idea\nFirst paragraph here.")
        self.assertEqual(SRC.clean("V E N T U R E FAC TO RY"), "VENTURE FAC TO RY")
        import io
        import zipfile
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Hello from a Word file with enough words to read properly here.</w:t></w:r></w:p></w:body></w:document>")
        self.assertIn("Hello from a Word file", SRC.read_bytes("a.docx", b.getvalue())[1])
        with self.assertRaises(SRC.SourceError):
            SRC.read_bytes("photo.png", b"x")
        with self.assertRaises(SRC.SourceError):
            SRC.read_link("http://localhost:8000/x")
        self.assertTrue([i for i in lint.human_issues("Here's why this matters. The result? Teams streamline everything.", "t") if i[0] == "error"])
        self.assertFalse(lint.human_issues("A buyer opens the report at seven. It is late again, and the call starts in ten minutes.", "t"))

    def _cfg(self):
        cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
        cfg["llm"]["url"] = f"http://127.0.0.1:{self.srv.server_port}"
        cfg["research"]["sources"] = ["hackernews", "mastodon", "wikipedia", "google_trends", "youtube"]
        cfg["video_length"] = "short"
        p = Path(self.tmp) / "cfg.json"
        p.write_text(json.dumps(cfg), "utf-8")
        return str(p)

    def test_profile_ladder(self):
        import profiles as P
        gpu = lambda mb: {"name": "x", "mb": float(mb), "kind": "nvidia"}  # noqa: E731
        cases = {2048: "cpu", 3072: "lite", 4096: "balanced", 6144: "balanced", 8192: "accurate", 12288: "pro", 24576: "pro"}
        for mb, want in cases.items():
            self.assertEqual(P.auto_profile(gpu(mb)), want, mb)
        mac = lambda gb: {"name": "m", "mb": gb * 1024 * P.MAC_USABLE, "kind": "apple"}  # noqa: E731
        self.assertEqual([P.auto_profile(mac(g)) for g in (8, 16, 32, 64)], ["balanced", "accurate", "pro", "pro"])
        self.assertEqual(P.auto_profile({"name": "c", "mb": 0.0, "kind": "cpu"}), "cpu")
        self.assertEqual(P.fallback_chain("accurate", gpu(4096)), ["accurate", "balanced", "lite", "cpu"])
        self.assertEqual(P.resolve("best", gpu(4096)), "pro")
        self.assertEqual(P.resolve("nonsense", gpu(4096)), "balanced")
        self.assertTrue(all("Apache" in p["licence"] for p in P.PROFILES))  # company-safe ladder

    def _args(self, **kw):
        import argparse
        return argparse.Namespace(**dict(dict(profile=None, model=None, yes=True), **kw))

    def test_prepare_model_falls_back_on_oom_and_records_pulls(self):
        from cengine import llm as LL2
        LL2.STATE = Path(self.tmp) / "st3"
        Mock.models[:] = ["qwen3:4b"]
        Mock.oom = {"qwen3:14b", "qwen3:8b"}
        cfg = {"llm": {"profile": "auto", "url": f"http://127.0.0.1:{self.srv.server_port}", "temperature": 0.6, "num_ctx": 4096}}
        hw = {"name": "16 GB card", "mb": 16384.0, "kind": "nvidia"}  # suggests pro (qwen3:14b)
        llm, prof = vf.prepare_model(cfg, self._args(), hw)
        Mock.oom = set()
        self.assertEqual(prof["id"], "balanced")
        self.assertEqual(llm.model, "qwen3:4b")
        self.assertEqual(set(json.loads((LL2.STATE / "pulled.json").read_text("utf-8"))), {"qwen3:14b", "qwen3:8b"})  # recorded for uninstall

    def test_eco_is_one_step_lighter_and_unloads(self):
        import profiles as P
        self.assertEqual([P.eco_profile(x) for x in ("pro", "balanced", "lite", "cpu")], ["accurate", "lite", "cpu", "cpu"])
        Mock.models[:] = ["qwen3:4b", "qwen3:1.7b"]
        cfg = {"llm": {"profile": "auto", "url": f"http://127.0.0.1:{self.srv.server_port}", "temperature": 0.6, "num_ctx": 4096}}
        llm, prof = vf.prepare_model(cfg, self._args(eco=True), {"name": "g", "mb": 4096.0, "kind": "nvidia"})
        self.assertEqual(prof["id"], "lite")
        self.assertEqual(llm.num_ctx, 3072)
        llm.unload()  # must not raise
        Mock.models[:] = ["qwen2.5:3b"]

    def test_render_presets_and_missing_tool_message(self):
        import render as R
        self.assertEqual(R.auto_preset({"kind": "apple", "mb": 16 * 1024 * 0.6, "name": ""}), "mac16")
        self.assertEqual(R.auto_preset({"kind": "apple", "mb": 64 * 1024 * 0.6, "name": ""}), "mac64")
        self.assertEqual(R.auto_preset({"kind": "nvidia", "mb": 4096, "name": ""}), "gpu8")
        self.assertEqual(R.auto_preset({"kind": "nvidia", "mb": 24576, "name": ""}), "gpu24")
        self.assertEqual(R.auto_preset({"kind": "cpu", "mb": 0, "name": ""}), "gpu8")
        self.assertEqual(R.frames_for(4, 24), 97)
        d = Path(self.tmp) / "run"
        d.mkdir()
        job = dict(shot_id="a-s1", beat="b", prompt="p", negative_prompt="n", aspect_ratio="9:16", duration_seconds=4,
                   chain={"use_last_frame_of": None}, reference_images=[], post={"on_screen_text": "", "voiceover": ""})
        (d / "video_jobs.jsonl").write_text(json.dumps(job))
        with self.assertRaises(SystemExit) as e:  # shipped config has no usable video command on any OS: say so, do not crash
            R.main([str(d)])
        self.assertIn("video_jobs.jsonl", str(e.exception))
        R.main([str(d), "--dry-run"])  # dry run always works

    def test_dashboard_token_select_pull_remove(self):
        import threading
        import urllib.request
        import urllib.error
        import dashboard as D
        from cengine import llm as LL3
        LL3.STATE = Path(self.tmp) / "st4"
        D.STATE = Path(self.tmp) / "st5"
        D.cfg = lambda: {"llm": {"url": f"http://127.0.0.1:{self.srv.server_port}", "temperature": 0.6, "num_ctx": 4096}}
        Mock.models[:] = []
        srv = D.ThreadingHTTPServer(("127.0.0.1", 0), D.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_port}"

        def call(path, body=None, token=True):
            req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                         headers={"X-Token": D.TOKEN} if token else {})
            try:
                return json.loads(urllib.request.urlopen(req, timeout=10).read())
            except urllib.error.HTTPError as e:
                return {"http": e.code}
        self.assertEqual(call("/api/state", token=False), {"http": 403})              # no token, no data
        self.assertEqual(call("/api/pull", {"model": "x"}, token=False), {"http": 403})
        st = call("/api/state")
        self.assertEqual(len(st["profiles"]), 6)
        self.assertFalse(any(p["installed"] for p in st["profiles"]))                # nothing downloaded by itself
        self.assertEqual(call("/api/pull", {"model": "evil:latest"})["http"], 400)    # only the listed models
        r = call("/api/pull", {"model": "qwen3:4b"})
        for _ in range(50):
            j = call("/api/job/" + r["job"])
            if j["status"] != "running":
                break
            time.sleep(0.1)
        self.assertEqual(j["status"], "done")
        self.assertTrue(next(p for p in call("/api/state")["profiles"] if p["model"] == "qwen3:4b")["installed"])
        call("/api/select", {"profile": "balanced", "eco": True})
        self.assertEqual(call("/api/state")["selected"], "balanced")
        self.assertEqual(call("/api/select", {"profile": "bogus"})["http"], 400)
        srv.shutdown()
        Mock.models[:] = ["qwen2.5:3b"]

    def test_dashboard_friendly_errors(self):
        import dashboard as D
        raw = 'pull model manifest: Get "https://registry.ollama.ai/v2/library/qwen3/manifests/4b": dial tcp: lookup registry.ollama.ai: no such host'
        msg = D.friendly(Exception(raw))
        self.assertIn("internet or DNS", msg)
        self.assertNotIn("manifests", msg)
        self.assertEqual(D.friendly(Exception("Not enough free disk: need about 3.5 GB.")), "Not enough free disk: need about 3.5 GB.")
        self.assertEqual(set(D.net()) , {"dns", "https", "detail"})

    def test_motion_video_renders(self):
        import shutil
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg missing")
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow missing")
        import motion
        from cengine import demo
        d = Path(tempfile.mkdtemp()) / "run"
        vf.write_package(d, demo.build_package())
        asp = next(iter(json.loads((d / "package.json").read_text("utf-8"))["videos"]))
        out = motion.render(d, asp, draft=True, voice=False)
        self.assertTrue(out.exists() and out.stat().st_size > 10000)
        self.assertGreater(motion.duration(out), 20)

    def test_make_demo_job_and_media(self):
        import dashboard as D
        jid = D.new_job("make")
        D.do_make(jid, {"demo": True, "draft": True, "platforms": list(D.PLATFORMS)})
        j = D.JOBS[jid]
        self.assertIn(j["status"], ("done", "error"))
        if j["status"] == "done":
            self.assertTrue((D.OUT / j["dir"] / j["videos"][0]["file"]).exists())
            import shutil
            shutil.rmtree(D.OUT / j["dir"], ignore_errors=True)

    def test_demo_storyboard_and_edit_roundtrip(self):
        import dashboard as D
        D.OUT = Path(self.tmp) / "out_demo"
        from cengine import demo as DM
        pkg = DM.build_package()
        self.assertEqual(sorted(pkg["videos"]), ["16:9", "9:16"])
        for v in pkg["videos"].values():
            self.assertEqual(v["issues"], [])                      # the shipped demo is clean against the brand rules
            self.assertTrue(45 <= sum(j["duration_seconds"] for j in v["jobs"]) <= 60)
        D.write_package(D.OUT / "demo-1", pkg)
        shots = json.loads(json.dumps(pkg["videos"]["9:16"]["script"]["shots"]))
        shots[0]["voiceover"] = "This is a game-changer for every team!"   # banned phrase and exclamation mark
        code, out = D.save_storyboard({"name": "demo-1", "aspect": "9:16", "script": {"title": "t", "shots": shots}})
        self.assertEqual(code, 200)
        self.assertTrue(any("game" in i[2].lower() or "exclam" in i[2].lower() or "banned" in i[2].lower() for i in out["issues"]))
        saved = json.loads((D.OUT / "demo-1" / "package.json").read_text("utf-8"))
        self.assertTrue(saved["edited"])
        self.assertIn("game-changer", saved["videos"]["9:16"]["jobs"][0]["prompt"])   # prompts rebuilt from the edit
        self.assertEqual(D.save_storyboard({"name": "demo-1", "aspect": "9:16", "script": {"shots": shots[:2]}})[0], 400)
        self.assertEqual(D.save_storyboard({"name": "../x", "aspect": "9:16", "script": {"shots": shots}})[0], 404)

    def test_missing_model_without_yes_explains(self):
        Mock.models[:] = ["llama3:8b"]
        cfg = {"llm": {"profile": "auto", "url": f"http://127.0.0.1:{self.srv.server_port}", "temperature": 0.6, "num_ctx": 4096}}
        with self.assertRaises(LL.LLMError) as e:
            vf.prepare_model(cfg, self._args(profile="balanced", yes=False), {"name": "g", "mb": 4096.0, "kind": "nvidia"})
        self.assertIn("ollama pull qwen3:4b", str(e.exception))
        Mock.models[:] = ["qwen2.5:3b"]


if __name__ == "__main__":
    unittest.main(verbosity=2)
