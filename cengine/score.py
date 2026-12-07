import re

from . import lint
from .textutil import jaccard, tset, words

CONTRAST = re.compile(r"\b(but|vs|instead|than|without|before|still|yet|really)\b|\?|\d", re.I)
SITUATION = re.compile(r"\b(you|your|we|our|team|meeting|everyone|someone|ever)\b", re.I)


def hook_score(h, brand):
    n = words(h)
    s = 0.4 if 6 <= n <= 14 else (0.2 if 4 <= n <= 18 else 0.0)
    s += 0.2 if CONTRAST.search(h) else 0.0
    s += 0.2 if SITUATION.search(h) else 0.0
    s += 0.2 if not lint.text_issues(h, brand, "hook") else 0.0
    return s


def score(angles, trends, posts, brand, weights):
    by_id = {t["id"]: t for t in trends}
    past = [tset(p["topic"] + " " + p["hook"]) for p in posts]
    out = []
    for a in angles:
        refs = [by_id[r] for r in a["trend_refs"] if r in by_id]
        tf = min(1.0, sum(0.5 + t["heat"] / 2 for t in refs) / 2) if refs else 0.0
        issues = lint.text_issues(a["hook"] + " " + a["point"] + " " + a["takeaway"], brand, "angle")
        bf = max(0.0, 1.0 - 0.34 * sum(1 for lv, *_ in issues if lv == "error") - 0.1 * sum(1 for lv, *_ in issues if lv == "warn"))
        mine = tset(a["hook"] + " " + a["point"])
        nov = 1.0 - max([jaccard(mine, p) for p in past] or [0.0])
        hs = hook_score(a["hook"], brand)
        total = (weights["trend"] * tf + weights["brand"] * bf + weights["novelty"] * nov + weights["hook"] * hs)
        out.append(dict(a, scores=dict(trend=round(tf, 2), brand=round(bf, 2), novelty=round(nov, 2), hook=round(hs, 2),
                                       total=round(total, 3))))
    return sorted(out, key=lambda x: -x["scores"]["total"])
