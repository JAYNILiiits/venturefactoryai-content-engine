import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name="venturefactory"):
    brand = json.loads((ROOT / "brand" / f"{name}.json").read_text("utf-8"))
    posts = json.loads((ROOT / "brand" / "posts.json").read_text("utf-8"))["posts"]
    return brand, posts


def voice_block(brand):
    return "\n".join("- " + r for r in brand["voice"]["rules"])


def sample_hooks(posts, k=3):
    best = sorted(posts, key=lambda p: -(p["reactions"] + 2 * p["comments"]))[:k]
    return [p["hook"] for p in best]


def past_topics(posts):
    return [p["topic"] for p in posts]


def stats(posts):
    n = len(posts)
    eng = [p["reactions"] + 2 * p["comments"] for p in posts]
    return {"posts": n, "mean_engagement": round(sum(eng) / n, 1), "best": max(posts, key=lambda p: p["reactions"] + 2 * p["comments"])["topic"]}
