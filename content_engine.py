#!/usr/bin/env python3
"""VentureFactory.AI Content Engine: raw idea -> trend research -> scored angles -> script -> video-model prompts + platform copy.
Local only (Ollama), no paid API.
  python content_engine.py "raw idea"                run (picks the model that fits this computer)
  python content_engine.py --setup                   show this computer, choose a model, download it
  python content_engine.py --profile accurate "..."  force a model profile (see: python profiles.py)"""
import argparse
import os
import shutil
import time
import json
import sys
from datetime import datetime
from pathlib import Path

import profiles as P
from cengine import tags as TG
from cengine import brand as B, compose, ideate, lint, research, score
from cengine.llm import LLMError, Ollama
from cengine.textutil import slug

HERE = Path(__file__).resolve().parent


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def repair(llm, brand, schema, obj, issues, system):
    user = ("Fix ONLY these problems in the JSON below. Keep everything else the same and keep the same fields.\n"
            f"{lint.fmt(issues)}\n\nJSON:\n{json.dumps(obj, ensure_ascii=False)}")
    return llm.json(system, user, schema, max_tokens=3000)


def _prog(what):
    """Progress callback: one updating line, e.g. 'writing script ... 640 characters'."""
    def cb(n):
        print(f"\r    writing {what} ... {n} characters", end="", file=sys.stderr, flush=True)
    return cb


def build_video(llm, angle, brand, aspect, tag, evidence, rounds, also=None, length="standard", style="auto"):
    script = compose.snap_seconds(compose.write_script(llm, angle, brand, aspect, also=also, progress=_prog("script"), length=length, style=style))
    for r in range(rounds + 1):
        jobs = compose.render(script, brand, aspect, tag)
        issues = compose.length_issue(script, length) + lint.script_issues(script, brand, evidence) + [i for j in jobs for i in lint.prompt_issues(j)]
        errs = [i for i in issues if i[0] == "error"]
        if not errs or r == rounds:
            break
        log(f"  repairing {aspect} script ({len(errs)} errors, round {r + 1})")
        script = compose.snap_seconds(repair(llm, brand, compose.SCRIPT_SCHEMA, script, issues, compose._sys(brand)))
    return script, jobs, issues


def build_copy(llm, platform, angle, script, brand, posts, evidence, rounds, pool=None, searches=None):
    c = compose.write_copy(llm, platform, angle, script, brand, posts, progress=_prog(platform + " copy"), tag_pool=pool, searches=searches)
    for r in range(rounds + 1):
        issues = lint.copy_issues(platform, c, brand, evidence)
        errs = [i for i in issues if i[0] == "error"]
        if not errs or r == rounds:
            break
        log(f"  repairing {platform} copy ({len(errs)} errors, round {r + 1})")
        c = repair(llm, brand, compose.COPY_SCHEMAS[platform], c, issues, compose._sys(brand))
    return c, issues


def markdown(pkg):
    a = pkg["angle"]
    L = [f"# {a['hook']}", "", f"Idea: {pkg['idea']}", f"Point: {a['point']}", f"Takeaway: {a['takeaway']}",
         f"Scores: {a['scores']}", ""]
    for aspect, v in pkg["videos"].items():
        L += [f"## Video {aspect}: {v['title']}", ""]
        for j in v["jobs"]:
            L += [f"**{j['shot_id']}** ({j['beat']}, {j['duration_seconds']}s)", "", j["prompt"], "",
                  f"Edit-in text: {j['post']['on_screen_text']}", ""]
        if v["issues"]:
            L += ["Issues:", lint.fmt(v["issues"]), ""]
    for p, c in pkg["copy"].items():
        L += [f"## {p}", "", json.dumps(c["copy"], indent=2, ensure_ascii=False), ""]
        if c["issues"]:
            L += ["Issues:", lint.fmt(c["issues"]), ""]
    L += ["## Research", "", json.dumps(pkg["research"]["status"], indent=2), ""]
    return "\n".join(L)


def next_version_dir(d):
    import re
    stem = re.sub(r"-v\d+$", "", d.name)
    n = 2
    while (d.parent / f"{stem}-v{n}").exists():
        n += 1
    return d.parent / f"{stem}-v{n}"


def edit_run(llm, cfg, brand, posts, src, comment, scope, platform=None):
    """Apply a written comment to a finished run. Writes a NEW version folder (the old one stays). Returns (folder, unresolved errors)."""
    pkg = json.loads((src / "package.json").read_text("utf-8"))
    try:
        res = json.loads((src / "research.json").read_text("utf-8"))
    except (OSError, ValueError):
        res = {"items": []}
    ev = evidence_for(pkg["idea"], brand, posts, res, pkg["angle"])
    pool = pkg.get("tag_pool") or []
    if scope in ("video", "both"):
        asps = list(pkg["videos"])
        log("1/2 rewriting the storyboard from your comment")
        script = compose.snap_seconds(compose.revise_script(llm, pkg["videos"][asps[0]]["script"], comment, brand, asps[0], also=asps[1:], progress=_prog("script")))
        for r in range(cfg["repair_rounds"] + 1):
            jobs = compose.render(script, brand, asps[0], "edit")
            issues = lint.script_issues(script, brand, ev) + [i for j in jobs for i in lint.prompt_issues(j)]
            errs = [i for i in issues if i[0] == "error"]
            if not errs or r == cfg["repair_rounds"]:
                break
            log(f"  repairing script ({len(errs)} errors, round {r + 1})")
            script = compose.snap_seconds(repair(llm, brand, compose.SCRIPT_SCHEMA, script, issues, compose._sys(brand)))
        for asp in asps:
            tag = f"{slug(pkg['angle']['hook'], 24)}-{asp.replace(':', 'x')}"
            jb = compose.render(script, brand, asp, tag)
            pkg["videos"][asp] = {"title": script["title"], "script": script, "jobs": jb,
                                  "issues": lint.script_issues(script, brand, ev) + [i for j in jb for i in lint.prompt_issues(j)]}
    if scope in ("posts", "both"):
        log("2/2 rewriting the posts")
        for p, cp in list(pkg["copy"].items()):
            if platform and p != platform:
                continue
            asp = cp["aspect"]
            script_ = pkg["videos"][asp]["script"]
            c = compose.write_copy(llm, cp["type"], pkg["angle"], script_, brand, posts, progress=_prog(p + " copy"), tag_pool=pool, note=comment, searches=res.get("searches"))
            for r in range(cfg["repair_rounds"] + 1):
                iss = lint.copy_issues(cp["type"], c, brand, ev)
                errs = [i for i in iss if i[0] == "error"]
                if not errs or r == cfg["repair_rounds"]:
                    break
                c = repair(llm, brand, compose.COPY_SCHEMAS[cp["type"]], c, iss, compose._sys(brand))
            pkg["copy"][p] = {"type": cp["type"], "aspect": asp, "copy": c, "issues": iss}
    dst = next_version_dir(src)
    write_package(dst, pkg)
    for f in ("research.json", "angles.json", "state.json"):
        if (src / f).exists():
            shutil.copy2(src / f, dst / f)
    hist = pkg.setdefault("edits", [])
    hist.append({"from": src.name, "comment": comment, "scope": scope})
    write_package(dst, pkg)
    log(f"RUN_DIR={dst}  ({count_errors(pkg)} unresolved errors)")
    return dst, count_errors(pkg)


def evidence_for(idea, brand, posts, res, ang=None):
    ev = "\n".join([idea, json.dumps(brand["products"])] + [t["title"] + " " + t.get("text", "") for t in res["items"]]
                   + [p["hook"] + " " + p["topic"] for p in posts])
    return ev + ("\n" + ang["evidence"] if ang else "")


def build_all_video(llm, cfg, brand, ang, plats, ev):
    """One script for every aspect ratio (one model call), then the prompts are rendered per aspect."""
    aspects = list(dict.fromkeys(cfg["platforms"][p]["aspect"] for p in plats)) or ["9:16"]
    tag = lambda asp: f"{slug(ang['hook'], 24)}-{asp.replace(':', 'x')}"  # noqa: E731
    script, jobs, iss = build_video(llm, ang, brand, aspects[0], tag(aspects[0]), ev, cfg["repair_rounds"], also=aspects[1:], length=cfg.get("video_length", "standard"), style=cfg.get("video_style", "auto"))
    vids = {aspects[0]: {"title": script["title"], "script": script, "jobs": jobs, "issues": iss}}
    for asp in aspects[1:]:
        sc = json.loads(json.dumps(script))
        js = compose.render(sc, brand, asp, tag(asp))
        vids[asp] = {"title": sc["title"], "script": sc, "jobs": js,
                     "issues": lint.script_issues(sc, brand, ev) + [i for j in js for i in lint.prompt_issues(j)]}
    return vids


def write_package(d, pkg):
    """Write package.json, package.md and video_jobs.jsonl for a run folder."""
    d.mkdir(parents=True, exist_ok=True)
    (d / "package.json").write_text(json.dumps(pkg, indent=2, ensure_ascii=False), "utf-8")
    (d / "package.md").write_text(markdown(pkg), "utf-8")
    with open(d / "video_jobs.jsonl", "w", encoding="utf-8") as f:
        for v in pkg["videos"].values():
            for j in v["jobs"]:
                f.write(json.dumps(j, ensure_ascii=False) + "\n")


def count_errors(pkg):
    return sum(1 for v in pkg["videos"].values() for i in v["issues"] if i[0] == "error") + \
        sum(1 for c in pkg["copy"].values() for i in c["issues"] if i[0] == "error")


def lower_priority():
    """Run this process at low priority so other apps stay responsive (Ollama keeps its own)."""
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
        else:
            os.nice(10)
    except Exception:
        pass


def prepare_model(cfg, args, hw):
    """Pick a profile, make sure its model is downloaded and loads. Falls back to lighter profiles when memory runs out.
    Returns (Ollama, profile dict)."""
    base = cfg["llm"]
    sel = P.load_selected(HERE / "state")
    eco = getattr(args, "eco", False) or bool(sel.get("eco"))
    ctx = min(base["num_ctx"], 3072) if eco else base["num_ctx"]
    threads = max(1, (os.cpu_count() or 2) // 2) if eco else None
    mk = lambda model, think: Ollama(model, base["url"], base["temperature"], ctx, think=think, num_thread=threads)  # noqa: E731
    if args.model:  # explicit model: no ladder, licence not checked
        llm = mk(args.model, None)
        llm.ensure_server()
        _ensure_pulled(llm, args.model, args.yes)
        llm.warm()
        return llm, {"id": "custom", "name": "Custom", "model": args.model, "licence": "not checked"}
    want = P.resolve(args.profile or sel.get("profile") or base.get("profile", "auto"), hw)
    if eco and not args.profile:
        want = P.eco_profile(want)
        log(f"    eco mode: lighter profile ({want}), smaller context, half the CPU threads")
    chain = P.fallback_chain(want, hw)
    err = None
    for pid in chain:
        p = P.BY_ID[pid]
        llm = mk(p["model"], p["think"])
        try:
            llm.ensure_server()
            _ensure_pulled(llm, p["model"], args.yes)
            log(f"    loading {p['model']} ({p['name']}) ...")
            llm.warm()
            return llm, p
        except LLMError as e:
            if getattr(e, "oom", False):
                log(f"    {p['model']} does not fit in memory here; trying a lighter profile")
                err = e
                continue
            raise
    raise err or LLMError("No model could be loaded.")


def _ensure_pulled(llm, model, yes):
    if llm.has(model):
        return
    if not yes:
        if not sys.stdin.isatty():
            raise LLMError(f"Model '{model}' is not downloaded. Run with --yes to download it, or: ollama pull {model}")
        if input(f"Download {model} now? [Y/n] ").strip().lower() in ("n", "no"):
            raise LLMError(f"Model '{model}' is needed. Run: ollama pull {model}")
    need = next((p["est_gb"] for p in P.PROFILES if p["model"] == model), 0) * 1.2 + 0.5
    if P.free_gb(str(HERE)) < need:
        raise LLMError(f"Not enough free disk for {model}: need about {need:.1f} GB. Free space or choose a lighter profile (--profile lite).")
    log(f"    downloading {model} (one time)")
    llm.pull(model, lambda t: print("\r    " + t.ljust(48), end="", file=sys.stderr, flush=True))
    log("")


def choose_profile_interactive(hw):
    """Show the table and let a person choose. Enter accepts the suggestion."""
    print(f"\nThis computer: {hw['name']}", file=sys.stderr)
    for r in P.table(hw):
        print(f"  {r[0]:9}{r[2]:14}{r[3]:9}{r[4]:12}{r[5]}", file=sys.stderr)
    rec = P.auto_profile(hw)
    ans = input(f"Profile [{rec}]: ").strip().lower()
    return ans or rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("idea", nargs="?", help="the raw idea, in your own words")
    ap.add_argument("--idea-file")
    ap.add_argument("--platforms", default="linkedin,reel,short")
    ap.add_argument("--top", type=int, default=1, help="how many of the best-scoring angles to produce")
    ap.add_argument("--offline", action="store_true", help="skip network trend sources (manual inputs still used)")
    ap.add_argument("--profile", help="auto | " + " | ".join(p["id"] for p in P.PROFILES))
    ap.add_argument("--model", help="use this exact Ollama model instead of a profile (licence not checked)")
    ap.add_argument("--cpu", action="store_true", help="ignore the GPU")
    ap.add_argument("--eco", action="store_true", help="light on the computer: one profile lighter, smaller context, half the CPU threads, low priority")
    ap.add_argument("--keep-loaded", action="store_true", help="leave the model in memory after the run")
    ap.add_argument("--render", action="store_true", help="after writing files, render the video with render.py (model is unloaded first)")
    ap.add_argument("--draft", action="store_true", help="with --render: cheapest clips, to check the look")
    ap.add_argument("--stage", choices=["angles", "script", "copy"], help="step by step: angles (research + angle list), script (storyboard for one angle), copy (post text)")
    ap.add_argument("--edit", help="a finished run folder to change with --comment")
    ap.add_argument("--comment", help="what to change, in plain words")
    ap.add_argument("--trend", help="a live trend to connect the idea to (from the dashboard's Live today list)")
    ap.add_argument("--style", choices=["auto", "myth", "before_after", "mistakes", "pov", "hot_take", "how_to", "story"], help="video format; auto picks the best fit")
    ap.add_argument("--length", choices=["micro", "short", "standard", "long", "xl"], help="video length: micro 15 s, short 30 s, standard 45-60 s, long 70-90 s, xl about 2 min")
    ap.add_argument("--platform", help="with --edit and --scope posts: only this platform (linkedin, reel, short)")
    ap.add_argument("--scope", default="both", choices=["video", "posts", "both"])
    ap.add_argument("--resume", help="a run folder created by --stage angles")
    ap.add_argument("--angle", type=int, default=1, help="with --stage script: which angle number to use")
    ap.add_argument("--bench", action="store_true", help="measure this computer's real speed with the chosen model and exit")
    ap.add_argument("--yes", action="store_true", help="download models without asking")
    ap.add_argument("--setup", action="store_true", help="open the dashboard in your browser: see this computer, choose and download a model")
    ap.add_argument("--cli", action="store_true", help="with --setup: choose in the terminal instead of the dashboard")
    ap.add_argument("--config", default=str(HERE / "config.json"))
    ap.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text("utf-8"))
    if a.length:
        cfg["video_length"] = a.length
    if a.style:
        cfg["video_style"] = a.style
    if a.trend:
        cfg["ride_trend"] = a.trend[:200]
    if a.setup and not a.cli and not a.profile and not a.model:
        import dashboard
        return dashboard.main([])
    hw = P.detect_hw(a.cpu)
    if a.eco:
        lower_priority()
    if a.setup and not a.profile and not a.model and sys.stdin.isatty() and not a.yes:
        a.profile = choose_profile_interactive(hw)
    idea = ""
    state = {}
    if a.resume:
        rd = Path(a.resume)
        state = json.loads((rd / "state.json").read_text("utf-8"))
        idea = state["idea"]
    elif not a.setup and not a.bench and not a.edit:
        idea = (Path(a.idea_file).read_text("utf-8") if a.idea_file else a.idea or sys.stdin.read()).strip()
        if not idea:
            ap.error("give an idea")
    brand, posts = B.load()
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    t0 = time.time()
    unresolved, outdirs = 0, []
    try:
        log(f"0/5 model  ({hw['name']})")
        llm, prof = prepare_model(cfg, a, hw)
        log(f"    using {prof['name']}: {prof['model']}  [{prof['licence']}]")
        if a.edit:
            _, bad = edit_run(llm, cfg, brand, posts, Path(a.edit), a.comment or "", a.scope, a.platform)
            return 2 if bad else 0
        if a.setup:
            log("Ready. Run:  python content_engine.py \"your idea\"")
            return 0
        if a.bench:
            r = llm.bench()
            est = 2300 / max(r["out_tps"], 0.1) + 2500 / max(r["prompt_tps"], 0.1)
            log(f"    speed: {r['out_tps']} tokens/s writing, {r['prompt_tps']} tokens/s reading")
            log(f"    a full run (angles, storyboard, 3 posts) should take about {est / 60:.1f} minutes (estimate)")
            return 0
        plats = [p for p in (a.platforms or ",".join(state.get("platforms", ["linkedin", "reel", "short"]))).split(",") if p in cfg["platforms"]]
        if a.resume:
            res = json.loads((rd / "research.json").read_text("utf-8"))
            angles = json.loads((rd / "angles.json").read_text("utf-8"))
        else:
            log("1/5 research")
            res = research.run(idea, cfg, llm, brand["audience"], a.offline, str(HERE / "inputs"))
            for k, v in res["status"].items():
                log(f"    {k}: {v}")
            log("2/5 angles")
            angles = score.score(ideate.run(idea, brand, posts, res["items"], llm, cfg.get("angles", 4), progress=_prog("angles"), live=res.get("live"), ride=cfg.get("ride_trend")),
                                 res["items"], posts, brand, cfg["weights"])
            log("")
        if a.stage == "angles":
            d = Path(a.out) / f"{stamp}-{slug(idea, 30)}-draft"
            d.mkdir(parents=True, exist_ok=True)
            (d / "research.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), "utf-8")
            (d / "angles.json").write_text(json.dumps(angles, indent=2, ensure_ascii=False), "utf-8")
            (d / "state.json").write_text(json.dumps({"idea": idea, "platforms": plats, "model": prof["model"], "profile": prof["id"]}), "utf-8")
            log(f"RUN_DIR={d}")
            log(f"done in {time.time() - t0:.0f}s")
            return 0
        if a.stage == "copy":
            pkg = json.loads((rd / "package.json").read_text("utf-8"))
            ev = evidence_for(idea, brand, posts, res, pkg["angle"])
            pool = TG.build_pool(res, idea, brand, pkg["angle"]["hook"] + " " + pkg["angle"]["point"])
            pkg["tag_pool"] = pool
            for p in plats:
                aspect, ctype = cfg["platforms"][p]["aspect"], cfg["platforms"][p]["copy"]
                if aspect not in pkg["videos"]:
                    continue
                log(f"4/5 {p} copy")
                c_, iss = build_copy(llm, ctype, pkg["angle"], pkg["videos"][aspect]["script"], brand, posts, ev, cfg["repair_rounds"], pool, res.get("searches"))
                pkg["copy"][p] = {"type": ctype, "aspect": aspect, "copy": c_, "issues": iss}
                log("")
            write_package(rd, pkg)
            unresolved = count_errors(pkg)
            log(f"RUN_DIR={rd}")
        else:
            picks = [angles[max(0, min(len(angles), a.angle) - 1)]] if a.stage == "script" else angles[: a.top]
            for n, ang in enumerate(picks, 1):
                ev = evidence_for(idea, brand, posts, res, ang)
                pool = TG.build_pool(res, idea, brand, ang["hook"] + " " + ang["point"])
                log(f"3/5 storyboard for angle: {ang['hook']}")
                vids = build_all_video(llm, cfg, brand, ang, plats, ev)
                log("")
                copies = {}
                if a.stage != "script":
                    log("4/5 platform copy")
                    for p in plats:
                        aspect, ctype = cfg["platforms"][p]["aspect"], cfg["platforms"][p]["copy"]
                        c_, iss = build_copy(llm, ctype, ang, vids[aspect]["script"], brand, posts, ev, cfg["repair_rounds"], pool, res.get("searches"))
                        copies[p] = {"type": ctype, "aspect": aspect, "copy": c_, "issues": iss}
                        log("")
                pkg = {"idea": idea, "angle": ang, "videos": vids, "copy": copies, "tag_pool": pool, "research": res, "model": prof["model"],
                       "profile": prof["id"], "generated_at": datetime.now().isoformat(timespec="seconds")}
                d = rd if a.resume else Path(a.out) / f"{stamp}-{slug(idea, 30)}-{n}"
                if not a.resume:
                    (d).mkdir(parents=True, exist_ok=True)
                    (d / "research.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), "utf-8")
                    (d / "angles.json").write_text(json.dumps(angles, indent=2, ensure_ascii=False), "utf-8")
                write_package(d, pkg)
                (d / "state.json").write_text(json.dumps({"idea": idea, "platforms": plats, "model": prof["model"], "profile": prof["id"]}), "utf-8")
                e = count_errors(pkg)
                unresolved += e
                outdirs.append(d)
                log(f"RUN_DIR={d}  ({e} unresolved errors)")
        tps = f", {llm.out_tokens / llm.out_seconds:.0f} tokens/s" if llm.out_seconds else ""
        log(f"done in {time.time() - t0:.0f}s, {llm.calls} model calls{tps}")
    except LLMError as e:
        log("ERROR:", e)
        return 1
    except KeyboardInterrupt:
        log("stopped")
        return 130
    finally:
        if "llm" in locals() and not a.keep_loaded and not a.stage:
            llm.unload()
    if a.render:
        import render as R
        for d in outdirs:
            pkg = json.loads((d / "package.json").read_text("utf-8"))
            for asp in pkg["videos"]:
                try:
                    R.main([str(d), "--aspect", asp] + (["--draft"] if a.draft else []))
                except SystemExit as e:  # no local video tool: the prompt files are still written
                    log(str(e.code))
    return 2 if unresolved else 0


if __name__ == "__main__":
    sys.exit(main())
