"""VentureFactory.AI Content Engine: render stage. Turns a run's video_jobs.jsonl into an mp4 with the video tools already on this computer.
One step at a time, one model in memory at a time, resumable (finished clips are skipped).

  python render.py --probe                       find the tools and show what each one accepts
  python render.py out/<run-folder> --dry-run    print every command without running it
  python render.py out/<run-folder> --aspect 9:16
  python render.py out/<run-folder> --draft      shortest/cheapest clips, to check the look first

Tools are called from templates in render.json (the 'mac16' preset is for a 16 GB Apple Silicon Mac). ffmpeg is the only tool
whose command line is standard; the LTX, Z-Image and Kokoro templates are placeholders you confirm with --probe."""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def fill(tokens, **kw):
    """Format each argument separately, so prompts with quotes or spaces never go through a shell."""
    return [expand(str(t).format(**kw)) if str(t).startswith("~") else str(t).format(**kw) for t in tokens]


def run(cmd, dry, cwd=None, env=None):
    log("    $ " + " ".join(shlex.quote(c) for c in cmd)[:400])
    if dry:
        return 0
    e = dict(os.environ, **(env or {}))
    return subprocess.run(cmd, cwd=cwd, env=e).returncode


def expand(p):
    return os.path.expanduser(os.path.expandvars(p))


def dims(aspect, preset):
    long_, short_ = preset["long_side"], preset["short_side"]
    return (short_, long_) if aspect == "9:16" else (long_, short_)


def frames_for(seconds, fps):
    return max(9, round(seconds * fps / 8) * 8 + 1)  # LTX-style: 8n+1 frames


def os_tools(cfg):
    return cfg["tools"].get(sys.platform if sys.platform in cfg["tools"] else "linux")


def auto_preset(hw):
    """Pick a render preset from this computer's memory (estimates, not measurements)."""
    if hw["kind"] == "apple":
        ram_gb = hw["mb"] / 0.6 / 1024
        return "mac16" if ram_gb < 24 else "mac32" if ram_gb < 48 else "mac64"
    if hw["kind"] == "nvidia":
        return "gpu24" if hw["mb"] >= 23000 else "gpu12" if hw["mb"] >= 11500 else "gpu8"
    return "gpu8"


def usable(tool):
    c = tool.get("cmd")
    return bool(c) and not any("REPLACE_WITH" in str(x) for x in c)


def probe(cfg):
    tools = os_tools(cfg)
    log("Looking for tools (nothing is run except --help)\n")
    for name in ("ffmpeg", "ffprobe", "npx", "ollama", "llama-server", "whisper-cli"):
        log(f"  {name:14}{shutil.which(name) or 'not found'}")
    for key in ("ltx", "zimage", "kokoro"):
        t = tools.get(key, {})
        py = expand(t.get("python") or "")
        wd = expand(t.get("workdir") or "")
        log(f"    command set: {'yes' if usable(t) else 'NO (placeholder or null)'}")
        log(f"\n  {key}: python={py or '-'} {'(found)' if py and Path(py).exists() else '(missing)'}   workdir={wd or '-'} {'(found)' if wd and Path(wd).exists() else ''}")
        if wd and Path(wd).is_dir():
            files = sorted(p.name for p in Path(wd).iterdir() if p.suffix in (".py", ".sh", ".md"))[:15]
            log(f"    files: {', '.join(files) or 'none'}")
    log("\nNext: run each tool's script with --help, then put the real command in render.json under tools.<name>.cmd.")


def last_frame(clip, out, dry):
    return run(["ffmpeg", "-y", "-loglevel", "error", "-sseof", "-0.2", "-i", str(clip), "-frames:v", "1", str(out)], dry) == 0


def make_clip(job, cfg, preset, aspect, d, dry, prev_clip):
    t = os_tools(cfg)["ltx"]
    w, h = dims(aspect, preset)
    gen_s = min(job["duration_seconds"], preset["max_clip_seconds"])
    raw, fin = d / f"{job['shot_id']}.raw.mp4", d / f"{job['shot_id']}.clip.mp4"
    if fin.exists():
        return fin
    prompt = job["prompt"].split(" Audio:")[0]  # voice and music come from Kokoro and the edit, not from the video model
    img = None
    if job["chain"].get("use_last_frame_of") and prev_clip and t.get("cmd_i2v"):
        img = d / f"{job['shot_id']}.start.png"
        last_frame(prev_clip, img, dry)
    if not t.get("cmd") and dry:
        log("    (video command not set for this computer)")
        return fin
    cmd = fill(t["cmd_i2v"] if img else t["cmd"], prompt=prompt, negative=job["negative_prompt"], w=w, h=h,
               frames=frames_for(gen_s, preset["fps"]), fps=preset["fps"], seconds=gen_s, out=raw, image=img or "")
    if run(cmd, dry, cwd=expand(t.get("workdir") or "") or None, env={"PYTHONUNBUFFERED": "1"}) != 0:
        raise SystemExit(f"Video tool failed on {job['shot_id']}. Fix the template in render.json (python render.py --probe).")
    # hold the last frame if the shot is longer than the clip the machine can afford
    pad = job["duration_seconds"] - gen_s
    vf = f"tpad=stop_mode=clone:stop_duration={pad}" if pad > 0 else "null"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-vf", vf, "-an", "-r", str(preset["fps"]), "-pix_fmt", "yuv420p", str(fin)], dry)
    return fin


def make_voice(job, cfg, d, dry):
    vo = job["post"]["voiceover"].strip()
    wav = d / f"{job['shot_id']}.vo.wav"
    if not vo or wav.exists():
        return wav if vo else None
    t = os_tools(cfg)["kokoro"]
    if not t.get("cmd") and dry:
        log("    (voiceover command not set for this computer)")
        return None
    cmd = fill(t["cmd"], text=vo, voice=t.get("voice", "af_sarah"), out=wav)
    if run(cmd, dry, cwd=expand(t.get("workdir") or "") or None) != 0:
        raise SystemExit("Voiceover tool failed. Fix tools.kokoro.cmd in render.json.")
    return wav


def join(jobs, clips, voices, d, final, preset, dry):
    parts = []
    for j, c, v in zip(jobs, clips, voices):
        out = d / f"{j['shot_id']}.mix.mp4"
        dur = str(j["duration_seconds"])
        if v:
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(c), "-i", str(v), "-filter_complex", "[1:a]apad[a]", "-map", "0:v", "-map", "[a]",
                   "-t", dur, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", str(out)]
        else:
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(c), "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-map", "0:v", "-map", "1:a",
                   "-t", dur, "-c:v", "copy", "-c:a", "aac", str(out)]
        run(cmd, dry)
        parts.append(out)
    lst = d / "concat.txt"
    if not dry:
        lst.write_text("".join(f"file '{p.name}'\n" for p in parts), "utf-8")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-crf", "20", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", "-c:a", "aac", str(final)], dry)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", nargs="?", help="a folder from out/ that has video_jobs.jsonl")
    ap.add_argument("--config", default=str(HERE / "render.json"))
    ap.add_argument("--preset", help="override the preset (default: chosen by this computer's memory)")
    ap.add_argument("--aspect", help="9:16 or 16:9 (default: the first aspect in the file)")
    ap.add_argument("--draft", action="store_true", help="shortest clips and lowest size, to check the look")
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cfg = json.loads(Path(a.config).read_text("utf-8"))
    if a.probe:
        probe(cfg)
        return 0
    if not a.run_dir:
        ap.error("give a run folder, or --probe")
    d = Path(a.run_dir)
    jobs = [json.loads(x) for x in (d / "video_jobs.jsonl").read_text("utf-8").splitlines() if x.strip()]
    aspects = list(dict.fromkeys(j["aspect_ratio"] for j in jobs))
    aspect = a.aspect or aspects[0]
    jobs = [j for j in jobs if j["aspect_ratio"] == aspect]
    if not jobs:
        raise SystemExit(f"No jobs with aspect {aspect}. This run has: {', '.join(aspects)}")
    import profiles
    hw = profiles.detect_hw()
    pname = a.preset or (auto_preset(hw) if cfg["default_preset"] == "auto" else cfg["default_preset"])
    preset = dict(cfg["presets"][pname])
    if a.draft:
        preset.update(cfg["draft"])
    from cengine import tools
    if not a.dry_run and not tools.ensure_ffmpeg():
        raise SystemExit("ffmpeg not found. Windows: winget install Gyan.FFmpeg   Mac: brew install ffmpeg")
    need_gb = len(jobs) * 0.05 + 1
    if not a.dry_run and shutil.disk_usage(d).free / 1e9 < need_gb + 2:
        raise SystemExit("Not enough free disk to render.")
    tl = os_tools(cfg)
    if not a.dry_run and not usable(tl["ltx"]):
        raise SystemExit(
            "No local video tool is set up on this computer, so nothing was rendered.\n"
            f"  Your prompts are ready: {d / 'video_jobs.jsonl'}. Hand that file to your video agent or video service.\n"
            "  To render here instead, put the real command for your video model in render.json (tools." + (sys.platform if sys.platform in cfg["tools"] else "linux") + ".ltx.cmd). See: python render.py --probe")
    work = d / f"render-{aspect.replace(':', 'x')}"
    work.mkdir(exist_ok=True)
    log(f"This computer: {hw['name']}")
    log(f"Rendering {len(jobs)} shots, {aspect}, preset '{pname}'{' (draft)' if a.draft else ''}, {dims(aspect, preset)[0]}x{dims(aspect, preset)[1]}, "
        f"clips capped at {preset['max_clip_seconds']} s")
    clips, voices, prev = [], [], None
    for i, j in enumerate(jobs, 1):
        log(f"[{i}/{len(jobs)}] {j['shot_id']}")
        prev = make_clip(j, cfg, preset, aspect, work, a.dry_run, prev)
        clips.append(prev)
        voices.append(make_voice(j, cfg, work, a.dry_run))
    final = d / f"final-{aspect.replace(':', 'x')}.mp4"
    join(jobs, clips, voices, work, final, preset, a.dry_run)
    log(f"Done: {final}" if not a.dry_run else "Dry run only. Nothing was run.")
    log("On-screen text, music and captions are added in the edit (HyperFrames or Remotion), not here.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
