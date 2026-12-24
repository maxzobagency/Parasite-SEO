"""Google top 10 from a SERP API. Each fetch returns [{pos,url,title,snippet}]."""
import time, random, hashlib
import requests

class ProviderError(Exception):
    """One keyword failed. The scan carries on."""
class FatalError(Exception):
    """Bad key or no credits. The scan stops."""

COUNTRIES = {"us": ("United States", 2840), "gb": ("United Kingdom", 2826), "in": ("India", 2356), "au": ("Australia", 2036),
             "ca": ("Canada", 2124), "de": ("Germany", 2276), "fr": ("France", 2250), "es": ("Spain", 2724), "br": ("Brazil", 2076),
             "sg": ("Singapore", 2702), "nz": ("New Zealand", 2554), "ae": ("UAE", 2784)}
PRICE = {"serper": 1.0, "dfs_queue": 0.6, "dfs_live": 2.0, "serpapi": 25.0, "demo": 0.0}   # USD per 1,000 searches
WORKERS = {"serper": 5, "dfs_live": 5, "serpapi": 2, "demo": 8}

def _request(method, url, **kw):
    """Retries network errors, 429 and 5xx. Never puts the key in an error message."""
    for i in range(3):
        try:
            r = requests.request(method, url, timeout=(10, 60), **kw)
        except requests.RequestException as e:
            err = f"Could not reach the SERP API ({type(e).__name__})"
        else:
            if r.status_code != 429 and r.status_code < 500:
                return r
            err = f"SERP API is busy or rate limited (HTTP {r.status_code})"
        if i < 2:
            time.sleep(2 * (i + 1))
    raise ProviderError(err)

def _json(r):
    try:
        return r.json()
    except ValueError:
        raise ProviderError(f"SERP API sent an unreadable reply (HTTP {r.status_code})")

def _clean(rows):
    out = []
    for url, title, snip in rows:
        if url and url.startswith("http"):
            out.append(dict(pos=len(out) + 1, url=url, title=title or url, snippet=snip or ""))
        if len(out) == 10:
            break
    if not out:
        raise ProviderError("No organic results came back")
    return out

def serper(kw, cfg):
    if not cfg.get("serper_key"):
        raise FatalError("Serper key is missing. Add it in Settings.")
    r = _request("POST", "https://google.serper.dev/search", headers={"X-API-KEY": cfg["serper_key"]},
                 json={"q": kw["keyword"], "gl": kw["gl"], "hl": kw["hl"], "num": 10})
    if r.status_code != 200:
        msg = str((_json(r) or {}).get("message", ""))[:150]
        if r.status_code in (401, 402, 403) or "credit" in msg.lower():
            raise FatalError(f"Serper refused the request: {msg.rstrip('.') or r.status_code}. Check your key and credits.")
        raise ProviderError(f"Serper error {r.status_code}: {msg}")
    return _clean((o.get("link"), o.get("title"), o.get("snippet")) for o in _json(r).get("organic") or [])

def serpapi(kw, cfg):
    if not cfg.get("serpapi_key"):
        raise FatalError("SerpApi key is missing. Add it in Settings.")
    r = _request("GET", "https://serpapi.com/search.json", params={"engine": "google", "q": kw["keyword"],
                 "gl": "uk" if kw["gl"] == "gb" else kw["gl"], "hl": kw["hl"], "api_key": cfg["serpapi_key"]})
    d = _json(r)
    if r.status_code in (401, 403) or "run out of searches" in str(d.get("error", "")):
        raise FatalError("SerpApi refused the request. Check your key and searches left.")
    if d.get("error") and not d.get("organic_results"):
        raise ProviderError("SerpApi: " + str(d["error"])[:150])
    return _clean((o.get("link"), o.get("title"), o.get("snippet")) for o in d.get("organic_results") or [])

# ---- DataForSEO
DFS = "https://api.dataforseo.com/v3/serp/google/organic/"
def _dfs(method, path, cfg, body=None):
    if not (cfg.get("dfs_login") and cfg.get("dfs_password")):
        raise FatalError("DataForSEO login or password is missing. Add it in Settings.")
    r = _request(method, DFS + path, auth=(cfg["dfs_login"], cfg["dfs_password"]), json=body)
    d = _json(r)
    code = d.get("status_code") or r.status_code
    if r.status_code in (401, 402, 403) or code in (40100, 40104, 40200, 40210):
        raise FatalError(f"DataForSEO refused the request: {str(d.get('status_message', r.status_code))[:150]}")
    if code != 20000:
        raise ProviderError(f"DataForSEO: {str(d.get('status_message', code))[:150]}")
    return d.get("tasks") or []

def _dfs_task(kw):
    return {"keyword": kw["keyword"], "location_code": COUNTRIES.get(kw["gl"], COUNTRIES["us"])[1],
            "language_code": kw["hl"], "depth": 10, "device": "desktop"}

def _dfs_parse(t):
    code = t.get("status_code")
    if code in (40200, 40210):
        raise FatalError("DataForSEO balance is finished. Top up and scan again.")
    if code != 20000:
        raise ProviderError(f"DataForSEO: {str(t.get('status_message'))[:150]}")
    items = [i for res in t.get("result") or [] for i in (res.get("items") or []) if i.get("type") == "organic"]
    items.sort(key=lambda i: i.get("rank_absolute") or 0)
    return _clean((i.get("url"), i.get("title"), i.get("description")) for i in items)

def dfs_live(kw, cfg):
    t = _dfs("POST", "live/regular", cfg, [_dfs_task(kw)])
    if not t:
        raise ProviderError("DataForSEO sent an empty reply")
    return _dfs_parse(t[0])

def dfs_queue(kws, cfg, on_result, on_error, stopped, wait=3600, poll=15):
    """Cheapest mode: post everything, then collect results as they finish."""
    pending = {}
    for i in range(0, len(kws), 100):
        if stopped():
            break
        batch = kws[i:i + 100]
        try:
            tasks = _dfs("POST", "task_post", cfg, [dict(_dfs_task(k), tag=str(k["id"])) for k in batch])
        except ProviderError as e:
            for k in batch:
                on_error(k, e)
            continue
        by_tag, left = {str(k["id"]): k for k in batch}, {k["id"]: k for k in batch}
        for t in tasks:
            k = by_tag.get(str((t.get("data") or {}).get("tag")))
            if not k:
                continue
            left.pop(k["id"], None)
            if t.get("status_code") == 20100:
                pending[t["id"]] = k
            elif t.get("status_code") in (40200, 40210):
                raise FatalError("DataForSEO balance is finished. Top up and scan again.")
            else:
                on_error(k, ProviderError(str(t.get("status_message"))[:150]))
        for k in left.values():
            on_error(k, ProviderError("DataForSEO did not accept this keyword"))
    end = time.time() + wait
    while pending and time.time() < end and not stopped():
        time.sleep(poll)
        for tid, k in list(pending.items()):
            if stopped():
                return
            try:
                ts = _dfs("GET", f"task_get/regular/{tid}", cfg)
                if not ts or ts[0].get("status_code") in (40601, 40602):
                    continue                                    # still in their queue
                res = _dfs_parse(ts[0])
            except ProviderError as e:
                if "Could not reach" in str(e) or "busy" in str(e):
                    continue
                pending.pop(tid); on_error(k, e); continue
            pending.pop(tid); on_result(k, res)
    if not stopped():
        for k in pending.values():
            on_error(k, ProviderError("DataForSEO took too long"))

# ---- sample data, only used by: py app.py --demo
_POOL = [("medium.com/@dealwriter{n}/{s}", 7), ("www.reddit.com/r/SaaS/comments/{n}/{s}", 6), ("{s}.github.io/", 3), ("gamma.app/docs/{s}", 5),
         ("www.linkedin.com/pulse/{s}", 6), ("scribehow.com/page/{s}", 4), ("{s}.mystrikingly.com/", 3), ("www.youtube.com/watch?v={n}", 5),
         ("www.g2.com/products/{s}/reviews", 6), ("www.example-coupons.com/{s}", 6), ("{s}.example-pages.net/", 4), ("community.example-shop.com/t/{s}/{n}", 3),
         ("www.example-techmag.com/best/{s}", 5), ("news.example-daily.org/deals/{s}", 3), ("www.quora.com/{s}", 4), ("sites.google.com/view/{s}", 3),
         ("library.example-college.edu/uploads/{s}.pdf", 1), ("www.capterra.com/p/{n}/{s}", 3), ("{s}.substack.com/p/{s}", 2), ("www.example-mysite.com/{s}/", 2)]
def demo(kw, cfg):
    day = cfg.get("_demo_day", 0)
    slug = kw["keyword"].lower().replace(" ", "-")
    rnd = random.Random(hashlib.md5(slug.encode()).hexdigest())
    names = [p for p, _ in _POOL]
    order = sorted(names[: len(names) - (0 if day else 3)], key=lambda p: rnd.random() ** (1 / dict(_POOL)[p]), reverse=True)
    if day:
        r2 = random.Random(slug + str(day))
        for _ in range(3):
            i = r2.randrange(9); order[i], order[i + 1] = order[i + 1], order[i]
        if r2.random() < .5:
            order.insert(r2.randrange(3, 9), ["{s}.example-newhost.app/", "www.example-dealboard.io/offers/{s}"][r2.randrange(2)])
    brand = slug.split("-")[0]
    seen, urls = set(), [f"www.{brand}.com/pricing"]
    for p in order:
        if p not in seen:
            seen.add(p); urls.append(p.format(s=slug, n=rnd.randrange(1000, 9999)))
    return _clean((f"https://{u}", f"{kw['keyword'].title()} (sample result)", "") for u in urls)

FETCH = {"serper": serper, "serpapi": serpapi, "dfs_live": dfs_live, "demo": demo}
