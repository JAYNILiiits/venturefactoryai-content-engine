"""Trend research from public sources only. Every source is optional; failures never stop the run.
Reliability: per-request retry with backoff, on-disk cache (fresh or stale fallback), YouTube quota counter,
Instagram 30-hashtag/7-day limiter, and a health report per source."""
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .llm import LLMError
from .textutil import tokens, tset

UA = "venturefactoryai-content-engine/0.1 (internal research tool; contact: set VF_CONTACT)"
STATE = Path(__file__).resolve().parent.parent / "state"


def _redact(s):
    return re.sub(r"(key|access_token|token)=[^&\s'\"]+", r"\1=REDACTED", str(s))


def _fetch(url, headers=None, timeout=8):
    h = {"User-Agent": os.environ.get("VF_UA", UA)}
    h.update(headers or {})
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


_get = _fetch  # tests replace this


def get_text(url, headers=None, ttl=3600, retries=1, cache=True):
    """GET with retry, then cache. Fresh cache is used first; a stale cache is the fallback when the network fails."""
    cdir = STATE / "cache"
    cf = cdir / (re.sub(r"[^a-z0-9]+", "_", _redact(url).lower())[-150:] + ".txt")
    if cache and cf.exists() and time.time() - cf.stat().st_mtime < ttl:
        return cf.read_text("utf-8")
    last = None
    for i in range(retries + 1):
        try:
            txt = _get(url, headers=headers)
            if cache:
                cdir.mkdir(parents=True, exist_ok=True)
                cf.write_text(txt, "utf-8")
            return txt
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404):  # retrying will not help
                break
            time.sleep(0.8 * (i + 1))
        except (urllib.error.URLError, OSError) as e:
            last = e
            time.sleep(0.8 * (i + 1))
    if cache and cf.exists():
        return cf.read_text("utf-8")  # stale beats nothing
    raise RuntimeError(_redact(last))


def get_json(url, **kw):
    return json.loads(get_text(url, **kw))


# ------------------------------------------------------------------ sources (keyless first)
def src_hackernews(queries, days=21, n=10):
    since = int(time.time() - days * 86400)
    out = []
    for q in queries[:4]:
        u = "https://hn.algolia.com/api/v1/search?" + urllib.parse.urlencode(
            {"query": q, "tags": "story", "numericFilters": f"created_at_i>{since}", "hitsPerPage": n})
        for h in get_json(u).get("hits", []):
            if h.get("title"):
                out.append(dict(source="hackernews", title=h["title"], text="",
                                url=h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                                score=(h.get("points") or 0) + 2 * (h.get("num_comments") or 0)))
    return out


def src_mastodon(instance="mastodon.social", n=20):
    out = []
    for t in get_json(f"https://{instance}/api/v1/trends/links?limit={n}", ttl=1800):
        hist = t.get("history") or []
        acc = sum(int(x.get("accounts", 0)) for x in hist[:2])
        out.append(dict(source="mastodon", title=t.get("title", ""), text=(t.get("description") or "")[:300],
                        url=t.get("url", ""), score=acc))
    return out


def src_mastodon_tags(instance="mastodon.social", n=20):
    """Hashtags that are trending on Mastodon right now (open API). Feeds the hashtag pool only."""
    out = []
    for t in get_json(f"https://{instance}/api/v1/trends/tags?limit={n}", ttl=1800):
        hist = t.get("history") or []
        acc = sum(int(x.get("uses", 0)) for x in hist[:2])
        out.append(dict(source="tagpool", title="#" + t.get("name", ""), text="", url=t.get("url", ""), score=acc))
    return out


def src_wikipedia(lang="en", n=40):
    skip = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "Help:", "File:", "-")
    for back in (1, 2, 3):
        d = datetime.now(timezone.utc) - timedelta(days=back)
        u = f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{lang}.wikipedia/all-access/{d:%Y/%m/%d}"
        try:
            arts = get_json(u, ttl=6 * 3600)["items"][0]["articles"]
        except Exception:
            continue
        out = [dict(source="wikipedia", title=a["article"].replace("_", " "), text="", score=int(a["views"]),
                    url=f"https://{lang}.wikipedia.org/wiki/{a['article']}")
               for a in arts if not a["article"].startswith(skip)]
        return out[:n]
    raise RuntimeError("no recent Wikipedia data")


def src_gtrends(geo="IN"):
    root = ET.fromstring(get_text(f"https://trends.google.com/trending/rss?geo={geo}", ttl=1800))
    out = []
    for it in root.iter("item"):
        title, traffic, news = it.findtext("title") or "", "0", []
        for ch in it:
            tag = ch.tag.split("}")[-1]
            if tag == "approx_traffic":
                traffic = ch.text or "0"
            elif tag == "news_item":
                for sub in ch:
                    if sub.tag.split("}")[-1] == "news_item_title" and sub.text:
                        news.append(sub.text)
        out.append(dict(source="google_trends", title=title, text=" | ".join(news)[:300], url="",
                        score=int(re.sub(r"\D", "", traffic) or 0)))
    return out


def src_gnews(queries, hl="en-IN", gl="IN", n=12):
    """Google News search RSS: what is in the news on this topic in the last few days. No key."""
    out = []
    for q in queries[:2]:
        u = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": q + " when:7d", "hl": hl, "gl": gl, "ceid": f"{gl}:{hl.split('-')[0]}"})
        root = ET.fromstring(get_text(u, ttl=1800))
        for k, it in enumerate(root.iter("item")):
            if k >= n:
                break
            t = it.findtext("title") or ""
            src = it.findtext("source") or ""
            out.append(dict(source="google_news", title=t.rsplit(" - ", 1)[0], text=src, url=it.findtext("link") or "", score=max(1, 1000 - k * 60)))
    return out


def src_suggest(q, yt=False, hl="en", gl="IN"):
    """What people type into Google or YouTube search right now for this topic (public autocomplete, no key)."""
    p = {"client": "firefox", "q": q, "hl": hl, "gl": gl}
    if yt:
        p["ds"] = "yt"
    d = get_json("https://suggestqueries.google.com/complete/search?" + urllib.parse.urlencode(p), ttl=6 * 3600)
    return [s for s in (d[1] if isinstance(d, list) and len(d) > 1 else []) if s.lower() != q.lower()]


def searches(queries, gl="IN"):
    """Search phrases for the idea, most common first: Google, YouTube, and Instagram-style searches (Google searches that mention
    reels or Instagram, since Instagram has no open search feed)."""
    out = {"google": [], "youtube": [], "instagram": []}
    jobs = []
    for q in queries[:2]:
        for s in (q, "how to " + q, q + " for"):
            jobs += [("google", s, False), ("youtube", s, True)]
        jobs += [("instagram", q + " reels", False), ("instagram", q + " instagram", False)]
    from concurrent.futures import ThreadPoolExecutor

    def one(arg):
        key, s, yt = arg
        try:
            return key, src_suggest(s, yt, gl=gl)
        except Exception:  # noqa: BLE001
            return key, []
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(one, jobs))
    for key, got in res:
        for x in got:
            if key == "instagram":
                x = re.sub(r"\b(instagram|insta|reels?|ig)\b", "", x, flags=re.I)
                x = re.sub(r"\s+", " ", x).strip()
                if len(x.split()) < 2:
                    continue
            if x.lower() not in {y.lower() for y in out[key]}:
                out[key].append(x)
    return {k: v[:12] for k, v in out.items()}


def src_gtrends_multi(geos):
    out = []
    for g in geos:
        try:
            for it in src_gtrends(g):
                it["text"] = (f"[{g}] " + it["text"])[:300]
                out.append(it)
        except Exception:  # noqa: BLE001
            continue
    if not out:
        raise RuntimeError("Google Trends not reachable")
    return out


def src_bluesky_trends(n=15):
    """Bluesky trending topics (public API, no key)."""
    d = get_json(f"https://public.api.bsky.app/xrpc/app.bsky.unspecced.getTrendingTopics?limit={n}", ttl=1800)
    out = []
    for k, t in enumerate((d.get("topics") or []) + (d.get("suggested") or [])):
        out.append(dict(source="bluesky", title=t.get("displayName") or t.get("topic", ""), text="", url="https://bsky.app" + t.get("link", ""), score=max(1, 500 - k * 25)))
    return out


def live_now(items, idea_tokens, n=6):
    """The hottest live items from today's trend feeds, kept even when they do not share words with the idea,
    so the writer can decide whether one genuinely connects."""
    live = [i for i in items if i["source"] in ("google_trends", "youtube", "instagram", "bluesky", "reddit", "hackernews")]
    live.sort(key=lambda i: (-(len(tset(i["title"] + " " + i.get("text", "")) & idea_tokens)), -i.get("score", 0)))
    seen, out = set(), []
    for i in live:
        k = i["title"].lower()[:60]
        if k not in seen:
            seen.add(k)
            out.append({x: i.get(x) for x in ("source", "title", "text", "url", "score")})
        if len(out) >= n:
            break
    return out


class Quota:
    """YouTube Data API: default 10,000 units/day, resets at midnight Pacific. Counted locally."""
    def __init__(self, limit=9000):
        self.f, self.limit = STATE / "youtube_quota.json", limit

    def _day(self):
        return (datetime.now(timezone.utc) - timedelta(hours=8)).strftime("%Y-%m-%d")

    def used(self):
        try:
            d = json.loads(self.f.read_text("utf-8"))
            return d["used"] if d["day"] == self._day() else 0
        except Exception:
            return 0

    def spend(self, units):
        if self.used() + units > self.limit:
            return False
        self.f.parent.mkdir(parents=True, exist_ok=True)
        self.f.write_text(json.dumps({"day": self._day(), "used": self.used() + units}), "utf-8")
        return True


def src_youtube(key, region, cats, n=25, search_q=None, quota=None):
    quota = quota or Quota()
    out = []
    for c in cats:  # videos.list costs 1 unit
        if not quota.spend(1):
            raise RuntimeError("local YouTube quota guard reached")
        try:
            d = get_json("https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode(
                dict(part="snippet,statistics", chart="mostPopular", regionCode=region, videoCategoryId=c,
                     maxResults=n, key=key)), ttl=3600)
        except RuntimeError:
            continue  # some region/category pairs have no chart
        for v in d.get("items", []):
            out.append(dict(source="youtube", title=v["snippet"]["title"], text=v["snippet"].get("description", "")[:300],
                            url="https://youtu.be/" + v["id"], score=int(v.get("statistics", {}).get("viewCount", 0))))
    if search_q:  # search.list costs 100 units: opt-in, once per run
        if quota.spend(101):
            since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT00:00:00Z")
            d = get_json("https://www.googleapis.com/youtube/v3/search?" + urllib.parse.urlencode(
                dict(part="snippet", q=search_q, type="video", order="viewCount", publishedAfter=since,
                     maxResults=10, key=key)), ttl=6 * 3600)
            ids = ",".join(i["id"]["videoId"] for i in d.get("items", []) if i.get("id", {}).get("videoId"))
            if ids:
                s = get_json("https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode(
                    dict(part="snippet,statistics", id=ids, key=key)), ttl=6 * 3600)
                for v in s.get("items", []):
                    out.append(dict(source="youtube", title=v["snippet"]["title"], text=v["snippet"].get("description", "")[:300],
                                    url="https://youtu.be/" + v["id"], score=int(v.get("statistics", {}).get("viewCount", 0))))
    return out


class IGLimiter:
    """Instagram hashtag search: at most 30 unique hashtags per rolling 7 days per account."""
    def __init__(self):
        self.f = STATE / "ig_hashtags.json"

    def allow(self, tag):
        try:
            d = json.loads(self.f.read_text("utf-8"))
        except Exception:
            d = {}
        now = time.time()
        d = {k: v for k, v in d.items() if now - v < 7 * 86400}
        ok = tag in d or len(d) < 30
        if ok and tag not in d:
            d[tag] = now
        self.f.parent.mkdir(parents=True, exist_ok=True)
        self.f.write_text(json.dumps(d), "utf-8")
        return ok


def src_instagram(token, user_id, tags, limiter=None, n=25):
    limiter = limiter or IGLimiter()
    base = "https://graph.facebook.com"  # unversioned: uses the app's default Graph version
    out = []
    for tag in tags:
        tag = re.sub(r"[^A-Za-z0-9_]", "", tag).lower()
        if not tag or not limiter.allow(tag):
            continue
        h = get_json(f"{base}/ig_hashtag_search?" + urllib.parse.urlencode(
            {"user_id": user_id, "q": tag, "access_token": token}), ttl=86400)
        if not h.get("data"):
            continue
        m = get_json(f"{base}/{h['data'][0]['id']}/top_media?" + urllib.parse.urlencode(
            {"user_id": user_id, "fields": "id,caption,like_count,comments_count,media_type,permalink", "limit": n,
             "access_token": token}), ttl=6 * 3600)
        for x in m.get("data", []):
            out.append(dict(source="instagram", title=(x.get("caption") or "")[:100], text=(x.get("caption") or "")[:300],
                            url=x.get("permalink", ""), score=int(x.get("like_count", 0)) + 2 * int(x.get("comments_count", 0))))
    return out


def src_reddit(subs, q, n=10):
    out = []
    for s in subs[:3]:
        u = f"https://www.reddit.com/r/{s}/search.json?" + urllib.parse.urlencode(
            {"q": q, "restrict_sr": 1, "sort": "top", "t": "month", "limit": n})
        for c in get_json(u)["data"]["children"]:
            d = c["data"]
            out.append(dict(source="reddit", title=d.get("title", ""), text=(d.get("selftext") or "")[:300],
                            url="https://reddit.com" + d.get("permalink", ""), score=d.get("ups", 0) + 2 * d.get("num_comments", 0)))
    return out


def src_manual(folder):
    """Text you paste from LinkedIn / Instagram / anywhere. One file per source, blank line between items."""
    out = []
    p = Path(folder)
    if not p.is_dir():
        return out
    for f in sorted(list(p.glob("*.txt")) + list(p.glob("*.md"))):
        if f.name.lower().startswith("readme") or ".example" in f.name:
            continue
        for block in re.split(r"\n\s*\n", f.read_text("utf-8", "replace")):
            block = block.strip()
            if len(block) < 20:
                continue
            m = re.search(r"([\d,]+)\s*(reactions?|likes?|views?|comments?)", block, re.I)
            out.append(dict(source="manual:" + f.stem, title=block.split("\n")[0][:120], text=block[:600], url="",
                            score=int(m.group(1).replace(",", "")) if m else 0))
    return out


# ------------------------------------------------------------------ query expansion + ranking
QUERY_SCHEMA = {"title": "queries", "type": "object", "required": ["queries", "subreddits", "hashtags"], "properties": {
    "queries": {"type": "array", "minItems": 3, "maxItems": 8, "items": {"type": "string"}},
    "subreddits": {"type": "array", "maxItems": 4, "items": {"type": "string"}},
    "hashtags": {"type": "array", "maxItems": 4, "items": {"type": "string"}}}}


def expand_fast(idea):
    """Search terms without a model call: the most distinctive words and word pairs of the idea."""
    toks = list(dict.fromkeys(tokens(idea)))
    qs = [" ".join(toks[i:i + 2]) for i in range(0, min(len(toks), 8), 2)] or [idea[:40]]
    return {"queries": qs[:4], "subreddits": [], "hashtags": [t for t in toks[:3]]}


def expand(idea, audience, llm):
    try:
        o = llm.json("You turn a content idea into search terms for trend research. Reply with JSON only.",
                     f"Idea: {idea}\nAudience: {audience}\nGive 3 to 8 short search queries (2 to 4 words each, plain words people really search), "
                     "up to 4 subreddit names, up to 4 hashtags without the # sign.", QUERY_SCHEMA)
        return o
    except LLMError:
        toks = list(dict.fromkeys(tokens(idea)))
        return {"queries": [" ".join(toks[:3])] if toks else [idea], "subreddits": [], "hashtags": []}


def dedupe(items):
    seen, out = set(), []
    for it in items:
        k = it.get("url") or re.sub(r"\W+", " ", it["title"].lower()).strip()
        if k in seen or not it["title"].strip():
            continue
        seen.add(k)
        out.append(it)
    return out


def rank(items, idea_tokens, top=12):
    items = dedupe(items)
    peak = {}
    for it in items:
        h = math.log10(1 + max(it["score"], 0))
        it["_h"] = h
        peak[it["source"]] = max(peak.get(it["source"], 0.0), h)
    scored = []
    for it in items:
        ov = len(tset(it["title"] + " " + it.get("text", "")) & idea_tokens)
        manual = it["source"].startswith("manual")
        if ov == 0 and not manual:
            continue
        norm = it["_h"] / peak[it["source"]] if peak[it["source"]] else 0.0
        it["overlap"], it["heat"] = ov, round(norm, 2)
        scored.append((ov * (0.5 + norm) + (1.0 if manual else 0.0), it))
    scored.sort(key=lambda x: -x[0])
    res = []
    for i, (_, it) in enumerate(scored[:top], 1):
        it.pop("_h", None)
        it["id"] = f"T{i}"
        res.append(it)
    return res


def run(idea, cfg, llm, audience="", offline=False, inputs_dir="inputs"):
    rc = cfg.get("research", {})
    q = expand(idea, audience, llm) if rc.get("use_llm_queries") else expand_fast(idea)
    idea_tokens = tset(idea) | tset(" ".join(q["queries"]))
    items, status = [], {}
    tasks = []  # (name, function, needed env vars); all sources run at the same time, so research takes as long as the slowest one

    def go(name, fn, need=None):
        tasks.append((name, fn, need))

    enabled = rc.get("sources", [])
    if not offline:
        if "hackernews" in enabled:
            go("hackernews", lambda: src_hackernews(q["queries"]))
        if "mastodon" in enabled:
            go("mastodon", lambda: src_mastodon(rc.get("mastodon_instance", "mastodon.social")))
        if "mastodon" in enabled:
            go("mastodon_tags", lambda: src_mastodon_tags(rc.get("mastodon_instance", "mastodon.social")))
        if "wikipedia" in enabled:
            go("wikipedia", lambda: src_wikipedia(rc.get("wiki_lang", "en")))
        if "google_trends" in enabled:
            go("google_trends", lambda: src_gtrends_multi(rc.get("trend_geos") or [rc.get("geo", "IN")]))
        if "google_news" in enabled:
            go("google_news", lambda: src_gnews(q["queries"], rc.get("news_hl", "en-IN"), rc.get("geo", "IN")))
        if "bluesky" in enabled:
            go("bluesky", lambda: src_bluesky_trends())
        if "youtube" in enabled:
            go("youtube", lambda: src_youtube(os.environ.get("YOUTUBE_API_KEY"), rc.get("region", "IN"),
                                              rc.get("youtube_categories", ["28", "27"]),
                                              search_q=q["queries"][0] if rc.get("youtube_search") else None),
               need=["YOUTUBE_API_KEY"])
        if "instagram" in enabled:
            go("instagram", lambda: src_instagram(os.environ.get("IG_ACCESS_TOKEN"), os.environ.get("IG_USER_ID"),
                                                   q["hashtags"]), need=["IG_ACCESS_TOKEN", "IG_USER_ID"])
        if "reddit" in enabled:
            go("reddit", lambda: src_reddit(q["subreddits"] or rc.get("reddit_subs", ["Entrepreneur", "smallbusiness", "artificial"]), q["queries"][0]))
    go("manual", lambda: src_manual(inputs_dir))

    def work(t):
        name, fn, need = t
        if need and not all(os.environ.get(k) for k in need):
            return name, None, "skipped (set " + ", ".join(need) + ")"
        try:
            got = fn()
            return name, got, f"ok, {len(got)} items"
        except Exception as e:  # noqa: BLE001  one bad source must not stop the run
            return name, None, "failed: " + _redact(e)[:140]

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, len(tasks))) as ex:
        for name, got, st in ex.map(work, tasks):
            status[name] = st
            if got:
                items.extend(got)
    tag_items = [i for i in items if i["source"] == "tagpool"]
    items = [i for i in items if i["source"] != "tagpool"]
    live = live_now(items, idea_tokens)
    srch = {"google": [], "youtube": [], "instagram": []} if offline else searches(q["queries"], rc.get("geo", "IN"))
    status["google_search"] = f"{len(srch['google'])} phrases" if srch["google"] else "none"
    status["youtube_search"] = f"{len(srch['youtube'])} phrases" if srch["youtube"] else "none"
    status["instagram_search"] = f"{len(srch['instagram'])} phrases (via Google)" if srch["instagram"] else "none"
    return {"searches": srch, "queries": q, "status": status, "items": rank(items, idea_tokens, rc.get("top", 12)), "tag_items": tag_items, "live": live}
