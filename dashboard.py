"""VentureFactory.AI Content Engine dashboard: a local web page to see this computer, choose and download a model, run an idea,
read the results and remove models. Nothing downloads until you press Download. Stdlib only, listens on 127.0.0.1 only.
  python dashboard.py            opens http://127.0.0.1:8765
  python dashboard.py --port 9000 --no-browser"""
import argparse
import json
import os
import secrets
import socket
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import profiles as P
from cengine import brand as B, compose, lint, tools
from cengine import demo as DEMO
from cengine.llm import LLMError, Ollama

HERE = Path(__file__).resolve().parent
STATE, OUT, INPUTS = HERE / "state", HERE / "out", HERE / "inputs"
JOBS = {}
LOCK = threading.Lock()
TOKEN = secrets.token_urlsafe(16)
PLATFORMS = ("linkedin", "reel", "short")
VERSION = (HERE / "VERSION").read_text().strip() if (HERE / "VERSION").exists() else "dev"


def cfg():
    return json.loads((HERE / "config.json").read_text("utf-8"))


def llm():
    c = cfg()["llm"]
    return Ollama("x", c["url"], c["temperature"], c["num_ctx"], timeout=30)


def selected():
    return P.load_selected(STATE)


def save_selected(d):
    STATE.mkdir(exist_ok=True)
    (STATE / "selected.json").write_text(json.dumps(d), "utf-8")


def state():
    hw = P.detect_hw()
    o = llm()
    up = o.reachable()
    have = o.installed() if up else []
    sel = selected()
    rec = P.auto_profile(hw)
    try:
        bench = json.loads((STATE / "bench.json").read_text("utf-8"))
    except (OSError, ValueError):
        bench = {}
    rows = []
    for p in P.PROFILES:
        f = P.fit(p, hw)
        inst = p["model"] in have
        rows.append(dict(speed=bench.get(p["model"]), id=p["id"], name=p["name"], model=p["model"], gb=p["est_gb"], licence=p["licence"], blurb=p["blurb"],
                         fit=f, suggested=p["id"] == rec, installed=inst))
    return dict(version=VERSION, hw=hw, ollama_installed=bool(shutil.which("ollama")), ollama_running=up, free_gb=round(P.free_gb(str(HERE)), 1),
                profiles=rows, selected=sel.get("profile") or "", eco=bool(sel.get("eco")), suggested=rec,
                jobs={k: {x: v[x] for x in ("kind", "status", "text", "pct", "dir")} for k, v in JOBS.items()}, runs=runs())


SUGGEST_SCHEMA = {"title": "suggestions", "type": "object", "required": ["suggestions"], "properties": {"suggestions": {
    "type": "array", "minItems": 3, "maxItems": 4, "items": {"type": "object", "required": ["label", "change", "target"], "properties": {
        "label": {"type": "string"}, "change": {"type": "string"}, "target": {"type": "string", "enum": ["video", "linkedin", "reel", "short"]}}}}}}


def current_model():
    hw = P.detect_hw()
    sel = selected()
    want = P.resolve(sel.get("profile") or cfg()["llm"].get("profile", "auto"), hw)
    if sel.get("eco"):
        want = P.eco_profile(want)
    m = P.BY_ID[want]["model"]
    try:
        return m if m in llm().installed() else None
    except Exception:  # noqa: BLE001
        return None


def rule_suggestions(pkg):
    """Checks that need no model: pacing, hook length, missing call to action, post length."""
    out = []
    for asp, v in pkg.get("videos", {}).items():
        sh = v["script"]["shots"]
        if sh and len(sh[0]["on_screen_text"].split()) > 4:
            out.append({"label": "Tighter opening title", "change": "Cut the first scene's on-screen title to 3 or 4 strong words.", "target": "video"})
        if sh and sh[-1]["beat"] != "cta":
            out.append({"label": "End with a next step", "change": "Add a short last scene that invites one specific next step, calm and not salesy.", "target": "video"})
        slow = [i + 1 for i, s in enumerate(sh) if len(s["voiceover"].split()) < s["seconds"] * 0.9]
        if slow:
            out.append({"label": "Fill the quiet scenes", "change": f"Scenes {', '.join(map(str, slow))} have very little voiceover. Give each one concrete detail.", "target": "video"})
        break
    base = [{"label": "Sharper first 2 seconds", "change": "Rewrite the first scene so the first spoken line names a specific, familiar moment and the title is 3 or 4 words.", "target": "video"},
            {"label": "Warmer, more human voice", "change": "Make the voiceover sound like one person talking to a colleague: shorter sentences, contractions, no slogans.", "target": "video"},
            {"label": "Stronger LinkedIn opening", "change": "Rewrite the first line of the LinkedIn post as one concrete observation from a real workday.", "target": "linkedin"}]
    for b in base:
        if len(out) >= 4:
            break
        if b["target"] == "video" or b["target"] in (pkg.get("copy") or {}):
            out.append(b)
    li = (pkg.get("copy") or {}).get("linkedin")
    if li and len(li["copy"].get("post", "").split()) > 170:
        out.append({"label": "Shorter LinkedIn post", "change": "Cut the LinkedIn post to under 140 words and keep the strongest example.", "target": "linkedin"})
    return out


def suggest(name):
    d = OUT / Path(name).name
    pkg = json.loads((d / "package.json").read_text("utf-8"))
    if pkg.get("suggestions"):
        return pkg["suggestions"]
    sug = rule_suggestions(pkg)
    m = current_model()
    if m:
        try:
            v = next(iter(pkg["videos"].values()))["script"]
            li = (pkg.get("copy") or {}).get("linkedin", {}).get("copy", {})
            o = Ollama(m, cfg()["llm"]["url"], 0.5, 4096, timeout=120)
            brand, _ = B.load()
            r = o.json(compose._sys(brand), "You are a senior social video editor reviewing a draft before it goes out. Give 3 or 4 specific, "
                       "high-impact improvements, each one short enough to act on. Focus on: hook strength in the first 2 seconds, clarity of the "
                       "single idea, concrete detail, a human tone, and a clear ending. label: 2 to 5 words. change: one sentence instruction "
                       "to the writer. target: which part to change.\n\nVIDEO SCRIPT:\n" + json.dumps(v, ensure_ascii=False)
                       + "\n\nLINKEDIN POST:\n" + json.dumps(li, ensure_ascii=False), SUGGEST_SCHEMA, max_tokens=500)
            sug = r["suggestions"] + [s for s in sug if s["label"] not in {x["label"] for x in r["suggestions"]}][:1]
        except Exception:  # noqa: BLE001
            pass
    pkg["suggestions"] = sug[:4]
    (d / "package.json").write_text(json.dumps(pkg, ensure_ascii=False, indent=2), "utf-8")
    return pkg["suggestions"]


KEYS_FILE = STATE / "keys.json"
KEY_NAMES = ("YOUTUBE_API_KEY", "IG_ACCESS_TOKEN", "IG_USER_ID")


def load_keys():
    try:
        return {k: v for k, v in json.loads(KEYS_FILE.read_text("utf-8")).items() if k in KEY_NAMES and v}
    except (OSError, ValueError):
        return {}


def apply_keys():
    for k, v in load_keys().items():
        os.environ[k] = v


def live_trends(q, geo="IN"):
    """Live list for the Create page: Google and YouTube searches for the idea, Google Trends today,
    YouTube trending (with a key), Instagram top posts for the idea's hashtags (with a token), Bluesky trending."""
    from concurrent.futures import ThreadPoolExecutor
    from cengine import research as R
    apply_keys()
    geo = geo if geo in ("IN", "US", "GB", "AE", "SG", "AU", "CA") else "IN"
    qs = R.expand_fast(q)["queries"] if q.strip() else []
    jobs = {"Google Trends": lambda: R.src_gtrends(geo), "Bluesky": R.src_bluesky_trends}
    if qs:
        jobs["Google search"] = lambda: [dict(title=s, score=100 - i) for i, s in enumerate(R.searches(qs, geo)["google"])]
        jobs["YouTube search"] = lambda: [dict(title=s, score=100 - i) for i, s in enumerate(R.searches(qs, geo)["youtube"])]
    if os.environ.get("YOUTUBE_API_KEY"):
        jobs["YouTube trending"] = lambda: R.src_youtube(os.environ["YOUTUBE_API_KEY"], geo, ["28", "27", "22"], search_q=qs[0] if qs else None)
    if os.environ.get("IG_ACCESS_TOKEN") and os.environ.get("IG_USER_ID") and qs:
        tags = [w for w in R.expand_fast(q).get("hashtags", [])][:2]
        jobs["Instagram"] = lambda: R.src_instagram(os.environ["IG_ACCESS_TOKEN"], os.environ["IG_USER_ID"], tags)
    out, status = [], {}

    def one(kv):
        try:
            return kv[0], kv[1](), "ok"
        except Exception as e:  # noqa: BLE001
            return kv[0], [], str(e)[:80]
    order = ["Google search", "YouTube search", "YouTube trending", "Instagram", "Google Trends", "Bluesky"]
    with ThreadPoolExecutor(6) as ex:
        res = {n: (g, s) for n, g, s in ex.map(one, jobs.items())}
    for name in [o for o in order if o in res]:
        got, st = res[name]
        status[name] = f"{len(got)} items" if st == "ok" else st
        got = sorted(got, key=lambda i: -i.get("score", 0))[:8]
        out += [{"source": name, "title": i["title"], "text": (i.get("text") or "")[:140], "url": i.get("url", ""), "score": i.get("score", 0)} for i in got]
    return {"items": out, "status": status, "geo": geo, "keys": {k: bool(os.environ.get(k)) for k in KEY_NAMES}}


def posts_text(pkg):
    lab = {"linkedin": "LINKEDIN", "reel": "INSTAGRAM", "short": "YOUTUBE SHORTS"}
    out = []
    for k, c in (pkg.get("copy") or {}).items():
        x = c["copy"]
        if k == "short":
            out.append(f"== {lab[k]} ==\nTitle: {x['title']}\n\n{x['description']}\n\nTags: {', '.join(x.get('tags', []))}")
        else:
            out.append(f"== {lab.get(k, k).upper()} ==\n" + (f"Title: {x['title']}\n\n" if x.get("title") else "") + (x.get("post") or x.get("caption", "")) + "\n\n" + " ".join(x.get("hashtags", [])))
    return "\n\n\n".join(out) + "\n"


def make_bundle(name):
    import io
    import zipfile
    d = OUT / Path(name).name
    pkg = json.loads((d / "package.json").read_text("utf-8"))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(d.glob("video-*.mp4")) + sorted(d.glob("video-*.jpg")):
            z.write(f, f.name)
        z.writestr("posts.txt", posts_text(pkg))
        for f in ("package.md", "video_jobs.jsonl"):
            if (d / f).exists():
                z.write(d / f, f)
    return buf.getvalue()


def runs():
    if not OUT.is_dir():
        return []
    ds = sorted((d for d in OUT.iterdir() if (d / "package.json").exists()), key=lambda d: d.name, reverse=True)
    return [d.name for d in ds[:30]]


def new_job(kind):
    jid = uuid.uuid4().hex[:8]
    JOBS[jid] = dict(kind=kind, status="running", text="starting", pct=0, log=[], dir="")
    return jid


def friendly(e):
    t = str(e)
    low = t.lower()
    if any(k in low for k in ("no such host", "lookup", "dial tcp", "timed out", "timeout", "connection refused", "connection reset", "network is unreachable", "getaddrinfo")):
        return ("Cannot reach the Ollama download server (registry.ollama.ai). This is an internet or DNS problem on this computer, not the engine. "
                "Check the connection, turn off any VPN or proxy, or set DNS to 1.1.1.1 / 8.8.8.8, then press Try again. Use 'Check connection' to test.")
    if "not enough free disk" in low:
        return t
    return t[:240]


def net():
    res = {"dns": False, "https": False, "detail": ""}

    def work():
        try:
            socket.getaddrinfo("registry.ollama.ai", 443)
            res["dns"] = True
        except OSError as e:
            res["detail"] = str(e)
            return
        try:
            urllib.request.urlopen(urllib.request.Request("https://registry.ollama.ai/v2/"), timeout=8)
            res["https"] = True
        except urllib.error.HTTPError:
            res["https"] = True  # any HTTP answer means the server is reachable
        except Exception as e:  # noqa: BLE001
            res["detail"] = str(e)[:200]
    th = threading.Thread(target=work, daemon=True)
    th.start()
    th.join(12)
    return res


def do_pull(jid, model):
    j = JOBS[jid]
    try:
        need = next(p["est_gb"] for p in P.PROFILES if p["model"] == model) * 1.2 + 0.5
        if P.free_gb(str(HERE)) < need:
            raise LLMError(f"Not enough free disk: need about {need:.1f} GB.")
        o = Ollama(model, cfg()["llm"]["url"], timeout=3600)
        j["text"] = "starting Ollama"
        o.ensure_server()

        def cb(t):
            j["text"] = t
            if t.endswith("%"):
                try:
                    j["pct"] = int(t.rsplit(" ", 1)[1][:-1])
                except ValueError:
                    pass
        o.pull(model, cb)
        j.update(status="done", text="downloaded", pct=100)
    except Exception as e:  # noqa: BLE001
        j.update(status="error", text=friendly(e))


def do_bench(jid, model):
    j = JOBS[jid]
    try:
        c = cfg()["llm"]
        o = Ollama(model, c["url"], c["temperature"], min(c["num_ctx"], 3072), timeout=600, think=next((p["think"] for p in P.PROFILES if p["model"] == model), None))
        o.ensure_server()
        r = o.bench()
        est = 2300 / max(r["out_tps"], 0.1) + 2500 / max(r["prompt_tps"], 0.1)
        r["full_run_min"] = round(est / 60, 1)
        f = STATE / "bench.json"
        have = json.loads(f.read_text("utf-8")) if f.exists() else {}
        have[model] = r
        STATE.mkdir(exist_ok=True)
        f.write_text(json.dumps(have), "utf-8")
        j.update(status="done", text=f"{r['out_tps']} tokens/s", pct=100)
    except Exception as e:  # noqa: BLE001
        j.update(status="error", text=friendly(e))


def do_run(jid, body):
    j = JOBS[jid]
    ce = str(HERE / "content_engine.py")
    stage = body.get("stage")
    if body.get("resume"):
        cmd = [sys.executable, ce, "--resume", str(OUT / Path(body["resume"]).name), "--stage", stage, "--platforms", ",".join(body["platforms"])]
        if stage == "script":
            cmd += ["--angle", str(body.get("angle", 1))]
    else:
        cmd = [sys.executable, ce, body["idea"], "--platforms", ",".join(body["platforms"]), "--top", str(body["top"])]
        if stage == "angles":
            cmd += ["--stage", "angles"]
    for flag in ("eco", "offline", "render"):
        if body.get(flag):
            cmd.append("--" + flag)
    rc = _stream(j, cmd)
    if rc is None:
        return
    j.update(status="done" if rc in (0, 2) else "error", text="finished" if rc in (0, 2) else (j["log"][-1] if j["log"] else f"exit {rc}"), pct=100)


def _stream(j, cmd, on_line=None):
    """Run cmd, stream its output lines into job j. Returns the exit code (None if it could not start)."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    try:
        pr = subprocess.Popen(cmd, cwd=str(HERE), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
        buf = b""
        while True:
            ch = pr.stdout.read(1)
            if not ch:
                break
            if ch in (b"\n", b"\r"):
                line = buf.decode("utf-8", "replace").strip()
                buf = b""
                if line:
                    j["log"].append(line)
                    j["text"] = line
                    if "RUN_DIR=" in line:
                        j["dir"] = Path(line.split("RUN_DIR=", 1)[1].split("  (")[0].strip()).name
                    if on_line:
                        on_line(line)
            else:
                buf += ch
        return pr.wait()
    except Exception as e:  # noqa: BLE001
        j.update(status="error", text=str(e))
        return None


def need_model():
    """The profile Make will use if its model is not on this computer yet, else None. Never downloads."""
    hw = P.detect_hw()
    sel = selected()
    want = P.resolve(sel.get("profile") or cfg()["llm"].get("profile", "auto"), hw)
    if sel.get("eco"):
        want = P.eco_profile(want)
    p = P.BY_ID[want]
    o = llm()
    if not o.reachable():
        try:
            o.ensure_server()
        except LLMError:
            return dict(p, no_ollama=True)
    return None if p["model"] in o.installed() else p


def do_make(jid, body):
    """Simple mode: idea -> research -> best angle -> storyboard -> posts -> finished motion video(s)."""
    import re
    j = JOBS[jid]
    apply_keys()
    j["videos"] = []
    j["step"] = "Starting"
    ce = str(HERE / "content_engine.py")
    if body.get("rerender"):
        j.update(dir=Path(body["rerender"]).name, pct=60, step="Using the saved storyboard")
    elif body.get("edit_of"):
        cmd = [sys.executable, ce, "--edit", str(OUT / Path(body["edit_of"]).name), "--comment", body["comment"], "--scope", body.get("scope", "both")]
        if body.get("platform") in PLATFORMS:
            cmd += ["--platform", body["platform"]]
        if body.get("eco"):
            cmd.append("--eco")
        en = {1: "Rewriting the storyboard", 2: "Rewriting the posts"}

        def on_e(line):
            m = re.match(r"^(\d)/2", line)
            if m:
                j["step"], j["pct"] = en[int(m.group(1))], int(m.group(1)) * 25
        rc = _stream(j, cmd, on_e)
        if rc is None:
            return
        if rc not in (0, 2) or not j["dir"]:
            return j.update(status="error", text=friendly(next((l[6:] for l in reversed(j["log"]) if l.startswith("ERROR:")), j["log"][-1] if j["log"] else f"exit {rc}")))
    elif body.get("demo"):
        name = time.strftime("%Y%m%d-%H%M") + "-demo-video"
        write_package(OUT / name, DEMO.build_package())
        j.update(dir=name, pct=60, step="Using the built-in demo storyboard")
    else:
        cmd = [sys.executable, ce, body["idea"], "--platforms", ",".join(body["platforms"]), "--top", "1"]
        if body.get("length") in ("micro", "short", "standard", "long", "xl"):
            cmd += ["--length", body["length"]]
        if str(body.get("trend", "")).strip():
            cmd += ["--trend", str(body["trend"])[:200]]
        if body.get("style") in ("auto", "myth", "before_after", "mistakes", "pov", "hot_take", "how_to", "story"):
            cmd += ["--style", body["style"]]
        for flag in ("eco", "offline"):
            if body.get(flag):
                cmd.append("--" + flag)
        names = {1: "Reading the trends", 2: "Finding the best angle", 3: "Writing the storyboard", 4: "Writing the posts", 5: "Checking the brand rules"}

        def on(line):
            m = re.match(r"^(\d)/5", line)
            if m:
                n = int(m.group(1))
                j["step"], j["pct"] = names.get(n, line), min(58, n * 11)
        rc = _stream(j, cmd, on)
        if rc is None:
            return
        if rc not in (0, 2) or not j["dir"]:
            return j.update(status="error", text=friendly(next((l[6:] for l in reversed(j["log"]) if l.startswith("ERROR:")), j["log"][-1] if j["log"] else f"exit {rc}")))
    if body.get("output") == "posts":
        return j.update(status="done", text="finished", pct=100, step="Done")
    rd = OUT / j["dir"]
    try:
        aspects = list(json.loads((rd / "package.json").read_text("utf-8"))["videos"])
    except (OSError, ValueError, KeyError):
        return j.update(status="error", text="The storyboard was not written.")
    fm = [f for f in (body.get("formats") or []) if f in ("9:16", "16:9", "1:1", "4:5")]
    aspects = fm or sorted(aspects, key=lambda a: a != "9:16")
    for k, asp in enumerate(aspects):
        base = 60 + 40 * k // len(aspects)
        span = 40 // len(aspects)
        j["step"] = f"Making the {asp} video ({k + 1} of {len(aspects)})"
        cmd = [sys.executable, str(HERE / "motion.py"), str(rd), "--aspect", asp, "--size", asp, "--quality", body.get("quality") if body.get("quality") in ("draft", "hd", "full") else ("draft" if body.get("draft") else "full")]

        def on2(line, base=base, span=span):
            m = re.search(r"drawing (\d+)%", line)
            if m:
                j["pct"] = base + span * int(m.group(1)) // 100
        rc = _stream(j, cmd, on2)
        out = rd / f"video-{asp.replace(':', 'x')}.mp4"
        if rc != 0 or not out.exists():
            return j.update(status="error", text=next((l for l in reversed(j["log"]) if "ffmpeg" in l or "Pillow" in l), "Could not make the video."))
        j["videos"].append({"aspect": asp, "file": out.name})
    j.update(status="done", text="finished", pct=100, step="Done")


BEATS = ("hook", "setup", "turn", "payoff", "cta")
FIELDS = ("subject_action", "setting", "camera", "lighting", "voiceover", "sfx", "on_screen_text")


def write_package(d, pkg):
    import content_engine as CE
    CE.write_package(d, pkg)


def save_storyboard(body):
    """Re-check an edited storyboard against the brand rules and rebuild the video prompts from it."""
    name, asp = Path(str(body.get("name", ""))).name, body.get("aspect")
    d = OUT / name
    if not (d / "package.json").exists():
        return 404, {"error": "run not found"}
    pkg = json.loads((d / "package.json").read_text("utf-8"))
    if asp not in pkg["videos"]:
        return 400, {"error": "unknown aspect"}
    shots_in = (body.get("script") or {}).get("shots")
    if not isinstance(shots_in, list) or not 3 <= len(shots_in) <= 16:
        return 400, {"error": "a storyboard needs 3 to 16 scenes"}
    shots = []
    for s in shots_in:
        try:
            sec = int(s.get("seconds"))
        except (TypeError, ValueError):
            sec = 6
        shot = {"beat": s.get("beat") if s.get("beat") in BEATS else "setup", "seconds": sec if sec in compose.CLIP_SECONDS else 6}
        for k in FIELDS:
            shot[k] = str(s.get(k, "")).strip()[:600]
        shots.append(shot)
    script = {"title": str(body["script"].get("title", ""))[:120] or pkg["videos"][asp]["title"], "shots": shots}
    brand, _ = B.load()
    evidence = "\n".join([pkg["idea"], json.dumps(brand["products"]), pkg["angle"].get("evidence", "")]
                         + [t.get("title", "") + " " + t.get("text", "") for t in pkg.get("research", {}).get("items", [])])
    tag = pkg["videos"][asp]["jobs"][0]["shot_id"].rsplit("-s", 1)[0]
    jobs = compose.render(script, brand, asp, tag)
    issues = lint.script_issues(script, brand, evidence) + [i for j in jobs for i in lint.prompt_issues(j)]
    pkg["videos"][asp] = {"title": script["title"], "script": script, "jobs": jobs, "issues": issues}
    pkg["edited"] = True
    write_package(d, pkg)
    return 200, {"ok": True, "issues": issues, "jobs": jobs}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def _ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")  # blocks DNS-rebinding

    def _media(self, path):
        from urllib.parse import parse_qs, urlparse
        if parse_qs(urlparse(self.path).query).get("t", [""])[0] != TOKEN:
            return self._send(403, {"error": "bad token"})
        parts = path.split("/")
        f = OUT / Path(parts[2]).name / Path(parts[3]).name if len(parts) == 4 else None
        if not f or f.suffix not in (".mp4", ".jpg") or not f.is_file():
            return self._send(404, {"error": "not found"})
        size, start, end = f.stat().st_size, 0, f.stat().st_size - 1
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            try:
                start = int(a) if a else max(0, size - int(b))
                end = min(int(b), size - 1) if a and b else end
            except ValueError:
                start, end = 0, size - 1
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "video/mp4" if f.suffix == ".mp4" else "image/jpeg")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if self.path.find("dl=1") > 0:
            self.send_header("Content-Disposition", f'attachment; filename="{f.name}"')
        self.end_headers()
        try:
            with open(f, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if not self._ok():
            return self._send(403, {"error": "bad host"})
        path = self.path.split("?")[0]
        if path.startswith("/media/"):
            return self._media(path)
        if path.startswith("/api/bundle/"):
            from urllib.parse import parse_qs, urlparse
            n = Path(path.rsplit("/", 1)[1]).name
            if parse_qs(urlparse(self.path).query).get("t", [""])[0] != TOKEN or not (OUT / n / "package.json").exists():
                return self._send(404, {"error": "not found"})
            b = make_bundle(n)
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Content-Disposition", f'attachment; filename="{n}.zip"')
            self.end_headers()
            self.wfile.write(b)
            return
        if path == "/api/preview.wav":
            from urllib.parse import parse_qs, urlparse
            f = STATE / "preview.wav"
            if parse_qs(urlparse(self.path).query).get("t", [""])[0] != TOKEN or not f.exists():
                return self._send(404, {"error": "not found"})
            return self._send(200, f.read_bytes(), "audio/wav")
        if path in ("/", "/advanced"):
            html = (HERE / ("ui.html" if path == "/" else "advanced.html")).read_text("utf-8").replace("__TOKEN__", TOKEN)
            return self._send(200, html.encode("utf-8"), "text/html")
        if self.headers.get("X-Token") != TOKEN:
            return self._send(403, {"error": "bad token"})
        if path == "/api/net":
            return self._send(200, net())
        if path == "/api/tools":
            return self._send(200, tools.status())
        if path == "/api/prefs":
            import motion
            return self._send(200, {"prefs": motion.load_prefs(), "voices": motion.list_voices(), "engine": motion.voice_engine()})
        if path == "/api/state":
            return self._send(200, state())
        if path.startswith("/api/job/"):
            j = JOBS.get(path.rsplit("/", 1)[1])
            return self._send(200, {**j, "log": j["log"][-60:]} if j else {"status": "missing"})
        if path.startswith("/api/angles/"):
            n = Path(path.rsplit("/", 1)[1]).name
            f = OUT / n / "angles.json"
            if not f.exists():
                return self._send(404, {"error": "not found"})
            return self._send(200, {"name": n, "angles": json.loads(f.read_text("utf-8"))})
        if path == "/api/trends":
            from urllib.parse import parse_qs, urlparse
            qq = parse_qs(urlparse(self.path).query)
            return self._send(200, live_trends(qq.get("q", [""])[0][:300], qq.get("geo", ["IN"])[0]))
        if path.startswith("/api/suggest/"):
            try:
                return self._send(200, {"suggestions": suggest(path.rsplit("/", 1)[1])})
            except (OSError, ValueError, KeyError) as e:
                return self._send(404, {"error": str(e)})
        if path.startswith("/api/package/"):
            name = Path(path.rsplit("/", 1)[1]).name
            d = OUT / name
            if not (d / "package.json").exists():
                return self._send(404, {"error": "not found"})
            pkg = json.loads((d / "package.json").read_text("utf-8"))
            md = (d / "package.md").read_text("utf-8") if (d / "package.md").exists() else ""
            br, _ = B.load()
            return self._send(200, {"name": name, "dir": str(d), "package": pkg, "markdown": md, "files": sorted(f.name for f in d.glob("video-*.mp4")),
                                    "brand": {"music": br["visual"]["music"], "narrator": br["visual"]["narrator"], "wps": lint.WPS}})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._ok() or self.headers.get("X-Token") != TOKEN:
            return self._send(403, {"error": "bad token"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        models = {p["model"] for p in P.PROFILES}
        path = self.path
        if path == "/api/select":
            if body.get("profile") not in P.BY_ID and body.get("profile") != "auto":
                return self._send(400, {"error": "unknown profile"})
            save_selected({"profile": "" if body["profile"] == "auto" else body["profile"], "eco": bool(body.get("eco"))})
            return self._send(200, {"ok": True})
        if path == "/api/pull":
            if body.get("model") not in models:
                return self._send(400, {"error": "unknown model"})
            with LOCK:
                if any(j["kind"] == "pull" and j["status"] == "running" for j in JOBS.values()):
                    return self._send(409, {"error": "a download is already running"})
                jid = new_job("pull")
            threading.Thread(target=do_pull, args=(jid, body["model"]), daemon=True).start()
            return self._send(200, {"job": jid})
        if path == "/api/bench":
            if body.get("model") not in models:
                return self._send(400, {"error": "unknown model"})
            with LOCK:
                if any(j["status"] == "running" and j["kind"] in ("bench", "pull") for j in JOBS.values()):
                    return self._send(409, {"error": "wait for the current download or speed test"})
                jid = new_job("bench")
            threading.Thread(target=do_bench, args=(jid, body["model"]), daemon=True).start()
            return self._send(200, {"job": jid})
        if path == "/api/remove":
            if body.get("model") not in models:
                return self._send(400, {"error": "unknown model"})
            try:
                Ollama(body["model"], cfg()["llm"]["url"], timeout=60).delete(body["model"])
                return self._send(200, {"ok": True})
            except LLMError as e:
                return self._send(500, {"error": str(e)})
        if path == "/api/run":
            idea = str(body.get("idea", "")).strip()
            plats = [p for p in body.get("platforms", []) if p in PLATFORMS]
            if body.get("stage") not in (None, "angles", "script", "copy"):
                return self._send(400, {"error": "unknown stage"})
            if body.get("resume") and not (OUT / Path(str(body["resume"])).name / "state.json").exists():
                return self._send(404, {"error": "run folder not found"})
            if (not idea and not body.get("resume")) or len(idea) > 2000 or not plats:
                return self._send(400, {"error": "give an idea (under 2000 characters) and at least one platform"})
            try:
                top = max(1, min(3, int(body.get("top", 1))))
            except (TypeError, ValueError):
                top = 1
            with LOCK:
                if any(j["kind"] == "run" and j["status"] == "running" for j in JOBS.values()):
                    return self._send(409, {"error": "a run is already going"})
                jid = new_job("run")
            threading.Thread(target=do_run, args=(jid, dict(body, idea=idea, platforms=plats, top=top)), daemon=True).start()
            return self._send(200, {"job": jid})
        if path == "/api/edit":
            src = OUT / Path(str(body.get("run", ""))).name
            comment = str(body.get("comment", "")).strip()
            if not (src / "package.json").exists():
                return self._send(404, {"error": "run not found"})
            if not body.get("rerender") and not (3 <= len(comment) <= 1500):
                return self._send(400, {"error": "Write what to change (a sentence is enough)."})
            out_ = "video" if body.get("rerender") else ("posts" if body.get("scope") == "posts" else "both")
            if out_ != "posts":
                ts = tools.status()
                if not (ts["ffmpeg"] and ts["pillow"]):
                    return self._send(200, {"need_tools": True})
            if not body.get("rerender"):
                nm = need_model()
                if nm:
                    return self._send(200, {"need_model": nm["model"], "gb": nm["est_gb"], "name": nm["name"], "no_ollama": bool(nm.get("no_ollama"))})
            with LOCK:
                if any(j["kind"] in ("run", "make") and j["status"] == "running" for j in JOBS.values()):
                    return self._send(409, {"error": "a run is already going"})
                jid = new_job("make")
            b = dict(body, output=out_, edit_of=None if body.get("rerender") else src.name, rerender=src.name if body.get("rerender") else None,
                     comment=comment, platform=body.get("platform"), scope=body.get("scope", "both") if body.get("scope") in ("video", "posts", "both") else "both")
            threading.Thread(target=do_make, args=(jid, b), daemon=True).start()
            return self._send(200, {"job": jid})
        if path == "/api/copy/save":
            n, pl = Path(str(body.get("run", ""))).name, body.get("platform")
            f = OUT / n
            if not (f / "package.json").exists():
                return self._send(404, {"error": "run not found"})
            pkg = json.loads((f / "package.json").read_text("utf-8"))
            cp = (pkg.get("copy") or {}).get(pl)
            if not cp:
                return self._send(400, {"error": "unknown platform"})
            fl, tp, x = body.get("fields") or {}, cp["type"], cp["copy"]
            title, text = str(fl.get("title", "")).strip()[:200], str(fl.get("body", "")).strip()[:5000]
            tg = [str(t).strip()[:40] for t in (fl.get("tags") or []) if str(t).strip()][:15]
            x["title"] = title
            if tp == "linkedin":
                x["post"], x["hashtags"] = text, [("#" + t.lstrip("#")) for t in tg]
            elif tp == "instagram":
                x["caption"], x["hashtags"] = text, [("#" + t.lstrip("#")) for t in tg]
            else:
                x["description"], x["tags"] = text, [t.lstrip("#") for t in tg]
            brand, _ = B.load()
            ev = "\n".join([pkg["idea"], json.dumps(brand["products"]), pkg["angle"].get("evidence", "")]
                            + [t.get("title", "") + " " + t.get("text", "") for t in pkg.get("research", {}).get("items", [])])
            cp["issues"] = lint.copy_issues(tp, x, brand, ev)
            pkg["edited"] = True
            write_package(f, pkg)
            return self._send(200, {"ok": True, "issues": cp["issues"]})
        if path == "/api/keys":
            cur_ = load_keys()
            for k in KEY_NAMES:
                if k in body:
                    v = str(body[k]).strip()[:300]
                    if v:
                        cur_[k] = v
                    else:
                        cur_.pop(k, None)
                        os.environ.pop(k, None)
            STATE.mkdir(exist_ok=True)
            KEYS_FILE.write_text(json.dumps(cur_), "utf-8")
            apply_keys()
            return self._send(200, {"saved": sorted(cur_)})
        if path == "/api/open":
            f = OUT / Path(str(body.get("run", ""))).name
            if not f.is_dir():
                return self._send(404, {"error": "not found"})
            try:
                if sys.platform == "win32":
                    os.startfile(str(f))  # noqa: S606
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", str(f)])
                else:
                    subprocess.Popen(["xdg-open", str(f)])
            except OSError as e:
                return self._send(500, {"error": str(e)})
            return self._send(200, {"ok": True, "path": str(f)})
        if path == "/api/prefs":
            import motion
            return self._send(200, {"prefs": motion.save_prefs(body), "voices": motion.list_voices()})
        if path == "/api/voice/preview":
            import motion
            motion.save_prefs(body) if body.get("voice") else None
            r = subprocess.run([sys.executable, str(HERE / "motion.py"), "--preview", "Most teams spend their best hours on the same small tasks. Agents can take that part on."],
                               capture_output=True, text=True, cwd=str(HERE), timeout=120, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            ok = "PREVIEW=" in (r.stderr or "")
            return self._send(200, {"ok": ok, "error": "" if ok else ((r.stderr or "").strip().splitlines() or ["No voice engine found."])[-1][:200]})
        if path == "/api/make":
            idea = str(body.get("idea", "")).strip()
            if not body.get("demo") and (not idea or len(idea) > 2000):
                return self._send(400, {"error": "Write your idea first (3 lines is plenty)."})
            if body.get("output", "both") != "posts":
                ts = tools.status()
                if not (ts["ffmpeg"] and ts["pillow"]):
                    return self._send(200, {"need_tools": True})
            pasted = INPUTS / "pasted.txt"
            if not body.get("demo"):
                if str(body.get("trends", "")).strip():
                    INPUTS.mkdir(exist_ok=True)
                    pasted.write_text(str(body["trends"])[:20000], "utf-8")
                elif pasted.exists():
                    pasted.unlink()
                nm = need_model()
                if nm:
                    return self._send(200, {"need_model": nm["model"], "gb": nm["est_gb"], "name": nm["name"], "no_ollama": bool(nm.get("no_ollama"))})
            with LOCK:
                if any(j["kind"] in ("run", "make") and j["status"] == "running" for j in JOBS.values()):
                    return self._send(409, {"error": "a run is already going"})
                jid = new_job("make")
            threading.Thread(target=do_make, args=(jid, dict(body, idea=idea, platforms=list(PLATFORMS))), daemon=True).start()
            return self._send(200, {"job": jid})
        if path == "/api/tools/install":
            with LOCK:
                if any(j["kind"] == "tools" and j["status"] == "running" for j in JOBS.values()):
                    return self._send(409, {"error": "already installing"})
                jid = new_job("tools")

            def work(j=JOBS[jid]):
                ok, msg = tools.install()
                j.update(status="done" if ok else "error", text=msg, pct=100)
            threading.Thread(target=work, daemon=True).start()
            return self._send(200, {"job": jid})
        if path == "/api/voice/install":
            with LOCK:
                if any(j["kind"] == "voice" and j["status"] == "running" for j in JOBS.values()):
                    return self._send(409, {"error": "already installing"})
                jid = new_job("voice")

            def vwork(j=JOBS[jid]):
                def prog(t):
                    j["text"] = t
                ok, msg = tools.install_voice(prog)
                j.update(status="done" if ok else "error", text=msg, pct=100)
            threading.Thread(target=vwork, daemon=True).start()
            return self._send(200, {"job": jid})
        if path == "/api/demo":
            pkg = DEMO.build_package()
            name = time.strftime("%Y%m%d-%H%M") + "-demo-storyboard"
            write_package(OUT / name, pkg)
            return self._send(200, {"name": name})
        if path == "/api/storyboard/save":
            return self._send(*save_storyboard(body))
        if path == "/api/quit":
            self._send(200, {"ok": True})
            threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
            return
        self._send(404, {"error": "not found"})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args(argv)
    tools.ensure_ffmpeg()
    apply_keys()
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    except OSError:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    url = f"http://127.0.0.1:{srv.server_port}"
    print(f"VentureFactory.AI Content Engine dashboard: {url}   (Ctrl+C to stop)", file=sys.stderr, flush=True)
    if not a.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
