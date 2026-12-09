"""Builds a full package (video prompts, lint, copy) from the hand-written demo storyboard, so the storyboard screen can be tried
without any model downloaded."""
import json
from pathlib import Path

from . import brand as B, compose, lint
from .textutil import slug

ROOT = Path(__file__).resolve().parent.parent


def build_package(aspects=("9:16", "16:9")):
    demo = json.loads((ROOT / "demo" / "demo_storyboard.json").read_text("utf-8"))
    brand, posts = B.load()
    evidence = "\n".join([demo["idea"], json.dumps(brand["products"]), demo["angle"]["evidence"]])
    videos, copies = {}, {}
    for asp in aspects:
        script = compose.snap_seconds(json.loads(json.dumps(demo["script"])))
        tag = f"demo-{asp.replace(':', 'x')}"
        jobs = compose.render(script, brand, asp, tag)
        issues = lint.script_issues(script, brand, evidence) + [i for j in jobs for i in lint.prompt_issues(j)]
        videos[asp] = {"title": script["title"], "script": script, "jobs": jobs, "issues": issues}
    plat = {"linkedin": ("16:9", "linkedin"), "reel": ("9:16", "instagram"), "short": ("9:16", "youtube")}
    for p, (asp, ctype) in plat.items():
        c = demo["copy"][ctype]
        copies[p] = {"type": ctype, "aspect": asp, "copy": c, "issues": lint.copy_issues(ctype, c, brand, evidence)}
    car = demo.get("carousel")
    if car:
        car = dict(car, n=len(car["slides"]), design={"style": "guide", "theme": "venturefactory-dark"},
                   issues=lint.carousel_issues(car, brand, evidence, len(car["slides"]), "guide"))
    return {"idea": demo["idea"], "angle": demo["angle"], "storyline": demo["angle"], "videos": videos, "copy": copies, "carousel": car,
            "outputs": ["video", "posts", "carousel"], "theme": "venturefactory",
            "research": {"status": {"demo": "hand-written example, no research run"}, "items": []},
            "model": "none (demo)", "profile": "demo", "generated_at": "demo"}
