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
    angle("What would your team drop first if it could?", ["T1"], "how_to"),
    angle("Why does one small task eat a whole afternoon?", [], "story"),
    angle("AI agents, explained in plain words", [], "explainer")]}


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
GOOD_LI = {"post": "Ever notice how the to do list grows faster than the team?\n\nReporting, data entry and follow ups fill the day, and most of it follows a pattern. "
           "That is where AI can help. It can take care of the repetitive parts so people have more room for decisions and conversations.\n\n"
           "A practical place to start: pick one task your team already finds tiring and map how it really gets done today.",
           "hashtags": ["#BusinessTransformation", "#AI"]}
BAD_LI = dict(GOOD_LI, post=GOOD_LI["post"].replace("That is where", "— unlock the power: that is where"))
COPY = {"copy_instagram": {"caption": "The list keeps growing. AI can help with the repetitive parts.", "hashtags": ["#BusinessTransformation", "#AI", "#Productivity"]},
        "copy_youtube": {"title": "Your task list keeps growing. Here is one way to start", "description": "AI can help with repetitive tasks. Start with one.\nLearn more: <link>", "tags": ["ai", "business"]}}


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
        fix = "Fix ONLY" in user
        Mock.calls.append((title, fix))
        if title == "queries":
            out = {"queries": ["business process automation", "ai agents workflow", "repetitive tasks ai"], "subreddits": [], "hashtags": ["automation"]}
        elif title == "angles":
            out = ANGLES
        elif title == "script":
            out = GOOD_SCRIPT if fix else BAD_SCRIPT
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

    def _cfg(self):
        cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
        cfg["llm"]["url"] = f"http://127.0.0.1:{self.srv.server_port}"
        cfg["research"]["sources"] = ["hackernews", "mastodon", "wikipedia", "google_trends", "youtube"]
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
        import profiles as P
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

    def test_missing_model_without_yes_explains(self):
        Mock.models[:] = ["llama3:8b"]
        cfg = {"llm": {"profile": "auto", "url": f"http://127.0.0.1:{self.srv.server_port}", "temperature": 0.6, "num_ctx": 4096}}
        with self.assertRaises(LL.LLMError) as e:
            vf.prepare_model(cfg, self._args(profile="balanced", yes=False), {"name": "g", "mb": 4096.0, "kind": "nvidia"})
        self.assertIn("ollama pull qwen3:4b", str(e.exception))
        Mock.models[:] = ["qwen2.5:3b"]


if __name__ == "__main__":
    unittest.main(verbosity=2)
