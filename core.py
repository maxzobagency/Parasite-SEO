import hashlib, json, os, re, smtplib, sqlite3, ssl, threading, time, traceback
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from html import unescape
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo
import requests
import providers as P
import store
from platforms import PLATFORMS, ALIASES, TWO_LEVEL

DB, DEMO = "scout.db", False
SECRETS = ("serper_key", "serpapi_key", "dfs_login", "dfs_password", "tg_token", "webhook", "smtp_password")
DEFAULTS = dict(provider="serper", scan_time="08:10", timezone="Asia/Kolkata", month_cap="2500", pool="2500", pool_mark="0", auto="1", probe="1",
                ping_sites="all", min_kw="2", ping_moves="0", serper_key="", serpapi_key="", dfs_login="", dfs_password="",
                tg_token="", tg_chat="", webhook="", smtp_host="smtp.gmail.com", smtp_port="465", smtp_user="",
                smtp_password="", email_to="")
FREQ = {"smart": 7, "6h": 0.25, "daily": 1, "3days": 3, "weekly": 7, "2weeks": 14, "monthly": 30, "manual": 0}
KIND_LABEL = dict(open="Publish yourself", likely="Looks open", submit="Submit a listing", community="Community",
                  pitch="Pitch or pay", unknown="Not checked", risky="School or gov site", brand="Brand site", closed="No open posting")
EASE = dict(open=25, likely=18, submit=18, community=12, pitch=8, unknown=5, closed=0, risky=0)
CAN_POST = ("open", "likely", "submit", "community")          # anyone can get content up here
LISTED = tuple(EASE)                                          # everything except the brand's own site
STATUSES = ("", "shortlist", "published", "ignored")

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, link TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS keywords(id INTEGER PRIMARY KEY, product_id INTEGER, keyword TEXT COLLATE NOCASE, gl TEXT, hl TEXT,
  freq TEXT DEFAULT 'smart', last_scan REAL, last_error TEXT, last_try REAL, gap INTEGER DEFAULT 3, checks INTEGER DEFAULT 0, star INTEGER DEFAULT 0, UNIQUE(keyword,gl,hl));
CREATE TABLE IF NOT EXISTS scans(id INTEGER PRIMARY KEY, started REAL, finished REAL, trigger TEXT, provider TEXT, total INTEGER,
  done INTEGER DEFAULT 0, failed INTEGER DEFAULT 0, state TEXT, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY, scan_id INTEGER, keyword_id INTEGER, ts REAL);
CREATE INDEX IF NOT EXISTS ix_snap ON snapshots(keyword_id, id);
CREATE TABLE IF NOT EXISTS results(snapshot_id INTEGER, pos INTEGER, url TEXT, title TEXT, snippet TEXT, site TEXT);
CREATE INDEX IF NOT EXISTS ix_res ON results(snapshot_id);
CREATE INDEX IF NOT EXISTS ix_res_site ON results(site);
CREATE TABLE IF NOT EXISTS sites(site TEXT PRIMARY KEY, kind TEXT, how TEXT DEFAULT '', rule TEXT DEFAULT '', link TEXT DEFAULT '',
  source TEXT, status TEXT DEFAULT '', first_seen REAL, last_seen REAL, first_scan INTEGER, baseline INTEGER, probed REAL, flagged REAL, flag_scan INTEGER);
CREATE TABLE IF NOT EXISTS mypages(id INTEGER PRIMARY KEY, pattern TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, title TEXT, body TEXT, delivery TEXT DEFAULT '', seen INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS usage(day TEXT PRIMARY KEY, n INTEGER);
"""

class Conn(sqlite3.Connection):
    def __exit__(self, *a):
        try:
            return super().__exit__(*a)
        finally:
            self.close()

def db():
    c = sqlite3.connect(DB, timeout=30, factory=Conn)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c

def init():
    with db() as c:
        new = not c.execute("SELECT 1 FROM sqlite_master WHERE name='settings'").fetchone()
        c.executescript(SCHEMA)
        have = lambda t: {r["name"] for r in c.execute(f"PRAGMA table_info({t})")}
        for t, col, d in (("keywords", "last_try", "REAL"), ("keywords", "gap", "INTEGER DEFAULT 3"), ("keywords", "checks", "INTEGER DEFAULT 0"), ("keywords", "star", "INTEGER DEFAULT 0"),
                          ("sites", "flagged", "REAL"), ("sites", "flag_scan", "INTEGER")):
            if col not in have(t):
                c.execute(f"ALTER TABLE {t} ADD COLUMN {col} {d}")
                if col == "gap":                                                # database from version 1
                    c.execute("UPDATE keywords SET freq='smart' WHERE freq='daily'")
                if col == "flagged":                                            # sites version 1 already told you about
                    c.execute("""UPDATE sites SET flagged=first_seen, baseline=1 WHERE site IN (SELECT r.site FROM results r JOIN snapshots s
                                 ON s.id=r.snapshot_id GROUP BY r.site HAVING COUNT(DISTINCT s.keyword_id)>1)""")
        # refresh our own notes on known platforms, keep types you changed yourself
        for site, p in PLATFORMS.items():
            c.execute("UPDATE sites SET kind=?,how=?,rule=? WHERE site=? AND source='known'", (p["kind"], p["how"], p["rule"], site))
        if new:
            c.executemany("INSERT OR IGNORE INTO mypages(pattern) VALUES(?)", [(p.strip().lower(),) for p in os.environ.get("MY_SITES", "").split(",") if p.strip()])
        c.execute("UPDATE scans SET state='stopped', finished=?, note='The tool was closed during this scan' WHERE state='running'", (time.time(),))

def cfg():
    with db() as c:
        s = dict(DEFAULTS, **{r["key"]: r["value"] for r in c.execute("SELECT * FROM settings")})
    if DEMO:
        s["provider"] = "demo"
    return s

def set_cfg(d):
    with db() as c:
        c.executemany("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      [(k, str(v)) for k, v in d.items()])

def tz(s=None):
    try:
        return ZoneInfo((s or cfg())["timezone"])
    except Exception:
        return timezone(timedelta(hours=5, minutes=30))

def today(s=None):
    return datetime.now(tz(s)).strftime("%Y-%m-%d")

def used_today(s=None):
    with db() as c:
        r = c.execute("SELECT n FROM usage WHERE day=?", (today(s),)).fetchone()
    return r["n"] if r else 0

def used_30(s=None):
    """Searches spent in the last 30 days, today included."""
    start = (datetime.now(tz(s)) - timedelta(days=29)).strftime("%Y-%m-%d")
    with db() as c:
        r = c.execute("SELECT COALESCE(SUM(n),0) n, MIN(day) d FROM usage WHERE day>=?", (start,)).fetchone()
    return r["n"], r["d"]

def total_used():
    with db() as c:
        return c.execute("SELECT COALESCE(SUM(n),0) FROM usage").fetchone()[0]

def left_30(s):
    return max(0, int(s["month_cap"]) - used_30(s)[0])

def pool_left(s):
    return max(0, int(s["pool"]) - (total_used() - int(s["pool_mark"])))

def day_pace(s):
    """How many repeat checks today may use, so the monthly limit lasts the whole month."""
    n, first = used_30(s)
    gone = (datetime.now(tz(s)).date() - datetime.strptime(first, "%Y-%m-%d").date()).days if first else 0
    cap = int(s["month_cap"])
    return min(-(-(cap - n) // max(1, 30 - gone)), -(-cap * 5 // 120)) if cap > n else 0

def add_usage(n, s):
    with db() as c:
        c.execute("INSERT INTO usage VALUES(?,?) ON CONFLICT(day) DO UPDATE SET n=n+excluded.n", (today(s), n))

# ------------------------------------------------------------------ site recognition
def norm(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())

def bare(url):
    """host/path without scheme, www, query and trailing slash. YouTube keeps its video id."""
    u = urlsplit(url if "://" in url else "https://" + url)
    host = (u.hostname or "").lower().removeprefix("www.")
    q = "?" + u.query if u.query and "v=" in u.query and "youtube" in host else ""
    return (host + u.path.rstrip("/") + q).lower()

def registrable(host):
    p = host.split(".")
    n = 3 if len(p) > 2 and ".".join(p[-2:]) in TWO_LEVEL else 2
    return ".".join(p[-n:])

FORUM = re.compile(r"^(community|communities|forum|forums|discuss|discussions)\.")
def site_of(url):
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    if FORUM.match(host):
        return host
    parts = host.split(".")
    for i in range(len(parts) - 1):
        h = ".".join(parts[i:])
        h = ALIASES.get(h, h)
        if h in PLATFORMS:
            return h
    return registrable(host)

PROFILE = re.compile(r"/(@[\w.-]+|u|user|users|profile|profiles|author|authors|member|members|pulse|space|spaces)/", re.I)
THREAD = re.compile(r"/(forum|forums|community|threads?|topic|t|questions?|discussion|discussions)/", re.I)
def site_name(site):
    return PLATFORMS.get(site, {}).get("name", site)

def base_kind(site, product_names):
    if site in PLATFORMS:
        p = PLATFORMS[site]
        return p["kind"], p["how"], p["rule"], "known"
    if FORUM.match(site):
        return "community", "Join and answer questions. Promo-only posts usually get removed", "", "auto"
    if re.search(r"\.(edu|gov|mil)(\.[a-z]{2})?$|\.ac\.[a-z]{2}$", site):
        return "risky", "School or government site. The ranking page probably got in through an upload form, which is not open publishing", "", "auto"
    label = norm(registrable(site).split(".")[0])
    if label and label in product_names:
        return "brand", "The product's own site", "", "auto"
    return "unknown", "", "", "auto"

def page_evidence(urls, site):
    """Does the ranking URL pattern itself show that many people can publish here?"""
    subs = {(urlsplit(u).hostname or "").lower().removeprefix("www.") for u in urls}
    subs = {h for h in subs if h != site and not re.match(r"^(blog|help|support|docs|news|shop|store|app|www\d?|en|us|uk|in|m|amp)\.", h)}
    if len(subs) >= 2:
        return "likely", f"{len(subs)} different sub-sites of this domain rank, so users seem to host their own pages here"
    if any(PROFILE.search(urlsplit(u).path + "/") for u in urls):
        return "likely", "The ranking URL sits under a user profile, so members seem to publish here"
    if any(THREAD.search(urlsplit(u).path) for u in urls):
        return "community", "The ranking URL looks like a forum or Q&A thread"
    return None

A_TAG = re.compile(r"<a\b[^>]*?href\s*=\s*[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
PROBES = [
 ("submit", re.compile(r"\b(submit|add|share|post) (a |an |your |my )?(new )?(coupon|deal|offer|promo|code|tool|product|listing|startup|software)s?\b", re.I), "Has a page to submit a coupon, deal or listing"),
 ("pitch", re.compile(r"\b(write for us|guest post(ing|s)?|become an? (contributor|author|writer)|contribute( to us| an article)?|submit (a |an |your )?(guest )?(article|post|story))\b", re.I), "Accepts guest writers"),
 ("likely", re.compile(r"\b(start (writing|publishing|a blog|your blog)|create (a |your )?(free )?(blog|site|website|page)|publish (your|a) (story|article|page|post))\b", re.I), "Lets members publish their own pages"),
 ("pitch", re.compile(r"\b(sponsored (post|content)s?|advertise( with us)?|partner with us|media kit)\b", re.I), "Sells ads or sponsored placement"),
]
def read_page(site, html):
    links = [(unescape(h), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", unescape(t))).strip()) for h, t in A_TAG.findall(html)]
    for kind, rx, why in PROBES:
        for href, text in links:
            if len(text) < 80 and rx.search(text):
                link = urljoin(f"https://{site}/", href)
                return kind, f'{why} ("{text[:40]}" link on the homepage)', link if link.startswith("http") else ""
    return None

def probe(site):
    try:
        with requests.get(f"https://{site}/", timeout=(6, 10), stream=True, headers={"User-Agent": "Mozilla/5.0 (compatible; Top10Scout/1.0)"}) as r:
            if r.status_code >= 400:
                return ("unknown", f"Homepage did not open for the tool (HTTP {r.status_code}). Look yourself", "")
            buf = b""
            for chunk in r.iter_content(65536):
                buf += chunk
                if len(buf) > 1_500_000:
                    break
        return read_page(site, buf.decode(r.encoding or "utf-8", "replace")) or \
            ("unknown", "No submit or write-for-us link on the homepage. Look yourself", "")
    except requests.RequestException:
        return ("unknown", "Homepage did not open for the tool. Look yourself", "")

def is_mine(url, patterns):
    b = bare(url)
    for p in patterns:
        if "/" in p or "?" in p:
            if b == p or b.startswith(p + "/"):
                return True
        else:
            h = re.split(r"[/?]", b)[0]
            if h == p or h.endswith("." + p):
                return True
    return False

def my_patterns(c):
    return [r["pattern"] for r in c.execute("SELECT pattern FROM mypages")]

# ------------------------------------------------------------------ scanning
_lock, _stop = threading.Lock(), threading.Event()
current = None

class Scan:
    def __init__(self, sid, kws, s):
        self.id, self.kws, self.s = sid, kws, s
        self.w = threading.Lock()
        with db() as c:
            self.known = {r["site"] for r in c.execute("SELECT site FROM sites")}
            self.first_time = sum(k["last_scan"] is None for k in kws) * 2 > len(kws)
            self.names = {norm(r["name"]) for r in c.execute("SELECT name FROM products")} - {""}
            self.mine = my_patterns(c)
        self.moves, self.done, self.failed = [], 0, 0

    def ok(self, kw, rows):
        now = time.time()
        with self.w, db() as c:
            prev = c.execute("SELECT id FROM snapshots WHERE keyword_id=? ORDER BY id DESC LIMIT 1", (kw["id"],)).fetchone()
            old = {r["site"]: r for r in c.execute("SELECT site,pos,url FROM results WHERE snapshot_id=? ORDER BY pos DESC", (prev["id"],))} if prev else {}
            old_urls = {r["url"]: r["pos"] for r in c.execute("SELECT url,pos FROM results WHERE snapshot_id=?", (prev["id"],))} if prev else {}
            snap = c.execute("INSERT INTO snapshots(scan_id,keyword_id,ts) VALUES(?,?,?)", (self.id, kw["id"], now)).lastrowid
            seen = set()
            for r in rows:
                site = site_of(r["url"])
                c.execute("INSERT INTO results VALUES(?,?,?,?,?,?)", (snap, r["pos"], r["url"], r["title"], "", site))
                if site not in self.known:
                    k, how, rule, src = base_kind(site, self.names)
                    c.execute("INSERT INTO sites(site,kind,how,rule,source,first_seen,last_seen,first_scan,baseline) VALUES(?,?,?,?,?,?,?,?,?)",
                              (site, k, how, rule, src, now, now, self.id, int(prev is None)))
                    self.known.add(site)
                elif site not in seen:
                    c.execute("UPDATE sites SET last_seen=? WHERE site=?", (now, site))
                if prev and site not in old and site not in seen:
                    self.moves.append(("enter", site, kw["keyword"], r["pos"], r["url"]))
                seen.add(site)
            if prev:
                was = min((p for u, p in old_urls.items() if is_mine(u, self.mine)), default=None)
                is_ = min((r["pos"] for r in rows if is_mine(r["url"], self.mine)), default=None)
                if (was is None) != (is_ is None):
                    self.moves.append(("mine_in" if is_ else "mine_out", "", kw["keyword"], is_ or was, ""))
            c.execute("""DELETE FROM results WHERE snapshot_id IN (SELECT id FROM snapshots WHERE keyword_id=? ORDER BY id DESC LIMIT -1 OFFSET 12)""", (kw["id"],))
            c.execute("DELETE FROM snapshots WHERE keyword_id=? AND id NOT IN (SELECT id FROM snapshots WHERE keyword_id=? ORDER BY id DESC LIMIT 12)", (kw["id"], kw["id"]))
            store.touch()
            gap = self.next_gap(c, kw, prev, snap, seen, now)
            c.execute("UPDATE keywords SET last_scan=?, last_error=NULL, gap=?, checks=checks+1 WHERE id=?", (now, gap, kw["id"]))
            self.done += 1
            c.execute("UPDATE scans SET done=? WHERE id=?", (self.done, self.id))

    def next_gap(self, c, kw, prev, snap, seen, now):
        """Smart schedule, see also every(). Search volume is not used, a keyword that shows 0 can still sell.
        Results that keep changing: 3 days. Calm: 7. Frozen: 14, then 30 when nobody can post there.
        Never slower than 3 days for priority keywords, or 7 when 3+ sites you can post on already rank."""
        old = kw.get("gap") or 3
        if kw.get("star"):
            return 3
        q = ",".join("?" * len(seen))
        can = c.execute(f"SELECT COUNT(*) FROM sites WHERE site IN ({q}) AND kind IN ('open','likely','submit','community')", list(seen)).fetchone()[0]
        if not prev or not kw["last_scan"]:
            return 3
        days = (now - kw["last_scan"]) / 86400
        if days < 1.5:                                   # too soon after the last check to learn anything
            return old
        known = {r["site"] for r in c.execute("""SELECT DISTINCT site FROM results WHERE snapshot_id IN
                 (SELECT id FROM snapshots WHERE keyword_id=? AND id<? ORDER BY id DESC LIMIT 3)""", (kw["id"], snap))}
        per_week = len(seen - known) * 7 / days          # a site that only flickers in and out does not count
        gap = 3 if per_week >= 1.9 else 7 if per_week or old < 7 else 14 if can or old < 14 else 30
        return min(gap, 7) if can >= 3 else gap

    def bad(self, kw, err):
        with self.w, db() as c:
            self.failed += 1
            c.execute("UPDATE keywords SET last_error=?, last_try=? WHERE id=?", (str(err)[:200], time.time(), kw["id"]))
            c.execute("UPDATE scans SET failed=? WHERE id=?", (self.failed, self.id))

    def fetch_all(self):
        prov = self.s["provider"]
        if prov == "dfs_queue":
            add_usage(len(self.kws), self.s)
            return P.dfs_queue(self.kws, self.s, self.ok, self.bad, _stop.is_set)
        fatal = []
        def one(k):
            if _stop.is_set() or fatal:
                return
            add_usage(1, self.s)
            try:
                self.ok(k, P.FETCH[prov](k, self.s))
            except P.ProviderError as e:
                self.bad(k, e)
            except P.FatalError as e:
                fatal.append(e)
            except Exception as e:
                traceback.print_exc(); self.bad(k, f"Unexpected problem: {type(e).__name__}")
        with ThreadPoolExecutor(P.WORKERS[prov]) as ex:
            list(ex.map(one, self.kws))
        if fatal:
            raise fatal[0]

def classify_unknown(s, limit=60):
    """URL evidence first, then read the homepage of what is left."""
    with db() as c:
        sites = [r["site"] for r in c.execute("SELECT site FROM sites WHERE source='auto' AND kind='unknown' AND probed IS NULL ORDER BY first_seen DESC")]
        todo = []
        for st in sites:
            urls = [r["url"] for r in c.execute("SELECT DISTINCT url FROM results WHERE site=? LIMIT 200", (st,))]
            ev = page_evidence(urls, st)
            if ev:
                c.execute("UPDATE sites SET kind=?,how=?,probed=? WHERE site=?", (*ev, time.time(), st))
            else:
                todo.append(st)
    if s["probe"] != "1" or DEMO:
        return
    with ThreadPoolExecutor(8) as ex:
        futs = {ex.submit(probe, st): st for st in todo[:limit]}
        for f in as_completed(futs):
            k, how, link = f.result()
            with db() as c:
                c.execute("UPDATE sites SET kind=?,how=?,link=?,probed=? WHERE site=? AND source='auto'", (k, how, link, time.time(), futs[f]))

SLOWER = {3: 7, 7: 14, 14: 30, 30: 30}
def every(k, has_star):
    """Days between checks. Once some keywords are marked as priority, the others step back one level so priority gets the searches."""
    if k["freq"] != "smart":
        return FREQ[k["freq"]]
    return 3 if k["star"] else SLOWER.get(k["gap"], 7) if has_star else k["gap"]

def due_keywords(s, only_6h=False):
    tzinfo, now = tz(s), time.time()
    d0 = datetime.now(tzinfo).date()
    out = []
    with db() as c:
        has_star = c.execute("SELECT 1 FROM keywords WHERE star=1 LIMIT 1").fetchone()
        for r in c.execute("SELECT * FROM keywords ORDER BY COALESCE(last_scan,0), id"):
            if r["freq"] == "manual" or (only_6h and r["freq"] != "6h"):
                continue
            if r["last_error"] and now - (r["last_try"] or 0) < 2 * 3600:      # failed recently, do not burn searches on it
                continue
            if r["last_scan"] is None:
                out.append(dict(r))
            elif r["freq"] == "6h":
                if now - r["last_scan"] >= 6 * 3600 - 300:
                    out.append(dict(r))
            else:
                gap = every(r, has_star)
                days = (d0 - datetime.fromtimestamp(r["last_scan"], tzinfo).date()).days
                if days >= gap:
                    out.append(dict(r, late=days / gap))
    out.sort(key=lambda k: (k["last_scan"] is not None, -k["star"], -k.get("late", 9), k["gap"]))     # never checked first, then priority, then most overdue
    return out

def configured(s):
    return {"serper": bool(s["serper_key"]), "serpapi": bool(s["serpapi_key"]), "demo": True}.get(s["provider"], bool(s["dfs_login"] and s["dfs_password"]))

def start_scan(ids=None, trigger="manual", kws=None):
    """Returns (scan_id, message)."""
    global current
    s = cfg()
    if kws is None:
        with db() as c:
            kws = [dict(r) for r in c.execute("SELECT * FROM keywords ORDER BY COALESCE(last_scan,0), id")]
        if ids is not None:
            ids = set(ids); kws = [k for k in kws if k["id"] in ids]
    if not kws:
        return None, "No keywords to scan. Add some first."
    left = left_30(s)
    if left == 0:
        return None, "Your monthly search limit is used up. Raise it in Settings or wait."
    note = "" if len(kws) <= left else f"Only {left} of {len(kws)} keywords fit in your monthly search limit"
    kws = kws[:left]
    if not _lock.acquire(blocking=False):
        return None, "A scan is already running."
    try:
        _stop.clear()
        with db() as c:
            sid = c.execute("INSERT INTO scans(started,trigger,provider,total,state,note) VALUES(?,?,?,?,'running',?)",
                            (time.time(), trigger, s["provider"], len(kws), note)).lastrowid
        current = sid
        threading.Thread(target=_run, args=(sid, kws, s, note), daemon=True).start()
    except Exception:
        _lock.release(); raise
    return sid, note

def stop_scan():
    _stop.set()

def _run(sid, kws, s, note):
    global current
    state = "done"
    try:
        if DEMO:
            with db() as c:
                s["_demo_day"] = c.execute("SELECT COUNT(*) FROM scans WHERE state='done'").fetchone()[0]
        sc = Scan(sid, kws, s)
        try:
            sc.fetch_all()
        except P.FatalError as e:
            state, note = "failed", str(e)
        if _stop.is_set() and state == "done":
            state, note = "stopped", "You stopped this scan"
        if state == "done" and not sc.done:
            state, note = "failed", "Every keyword failed. Open Keywords to see why"
        if sc.done:
            classify_unknown(s)
            report(sc)
            low_credit(s)
        if state == "failed":
            fail_alert(note, s)
    except Exception as e:
        traceback.print_exc()
        state, note = "failed", f"Unexpected problem: {type(e).__name__}. See the black window for details"
    finally:
        with db() as c:
            c.execute("UPDATE scans SET state=?,note=?,finished=? WHERE id=?", (state, note, time.time(), sid))
        store.touch()
        current = None
        _lock.release()

# ------------------------------------------------------------------ reading the data
def latest_results(c):
    return c.execute("""SELECT r.*, s.keyword_id, s.ts, k.keyword, k.gl, k.product_id, k.star FROM results r JOIN snapshots s ON s.id=r.snapshot_id
        JOIN keywords k ON k.id=s.keyword_id WHERE s.id IN (SELECT MAX(id) FROM snapshots GROUP BY keyword_id) ORDER BY r.pos""").fetchall()

def score(kind, n_kw, avg_pos, first_seen):
    """How widely it ranks (40, a priority keyword counts twice) + how high (25) + how easy to get in (25) + is it new (10)."""
    reach = min(40, 12 + 7 * (n_kw - 1)) if n_kw else 0
    return max(1, round(reach + 25 * (10 - avg_pos) / 9 + EASE.get(kind, 0) + (10 if time.time() - first_seen < 7 * 86400 else 0)))

def sites_view():
    with db() as c:
        mine, rows = my_patterns(c), latest_results(c)
        meta = {r["site"]: dict(r) for r in c.execute("SELECT * FROM sites")}
    group = defaultdict(list)
    for r in rows:
        group[r["site"]].append(r)
    out = []
    for site, m in meta.items():
        rs = group.get(site, [])
        best = {}
        for r in rs:
            best.setdefault(r["keyword_id"], r)
        own = bool(rs) and all(is_mine(r["url"], mine) for r in rs)
        avg = sum(r["pos"] for r in best.values()) / len(best) if best else 10
        out.append(dict(site=site, name=site_name(site), kind=m["kind"], how=m["how"], rule=m["rule"], link=m["link"], status=m["status"],
            source=m["source"], flagged=m["flagged"], first_seen=m["first_seen"], last_seen=m["last_seen"], baseline=m["baseline"], first_scan=m["first_scan"],
            own=own, live=bool(rs), n_kw=len(best), best=min((r["pos"] for r in best.values()), default=None), avg=round(avg, 1),
            score=score(m["kind"], len(best) + sum(1 for r in best.values() if r["star"]), avg, 0 if m["baseline"] else m["first_seen"]) if best and m["kind"] in EASE and not own else 0,
            sellers=len({r["keyword_id"] for r in rs if r["star"]}), products=sorted({r["product_id"] for r in best.values() if r["product_id"]}),
            pages=[dict(star=r["star"], keyword=r["keyword"], keyword_id=r["keyword_id"], gl=r["gl"], pos=r["pos"], url=r["url"], title=r["title"], mine=is_mine(r["url"], mine)) for r in rs]))
    out.sort(key=lambda x: (-x["score"], -x["n_kw"], x["site"]))
    return out

def chance(rail, openings):
    """How winnable is this keyword with a third-party page, 0 to 100. More open sites and higher spots mean Google already accepts them here."""
    if not rail:
        return None
    best = min((x["pos"] for x in rail if x["kind"] in CAN_POST), default=None)
    return min(100, 15 * min(openings, 4) + round(40 * (11 - best) / 10)) if best else 0

def keywords_view():
    with db() as c:
        mine, rows = my_patterns(c), latest_results(c)
        kinds = {r["site"]: r["kind"] for r in c.execute("SELECT site,kind FROM sites")}
        kws = [dict(r) for r in c.execute("""SELECT k.*, p.name product FROM keywords k LEFT JOIN products p ON p.id=k.product_id
                                            ORDER BY p.name IS NULL, p.name COLLATE NOCASE, k.keyword""")]
    has_star, rails = any(k["star"] for k in kws), defaultdict(list)
    for r in rows:
        rails[r["keyword_id"]].append(dict(pos=r["pos"], site=r["site"], name=site_name(r["site"]), kind="mine" if is_mine(r["url"], mine) else kinds.get(r["site"], "unknown")))
    for k in kws:
        k["rail"] = rails.get(k["id"], [])
        k["openings"] = len({x["site"] for x in k["rail"] if x["kind"] in ("open", "likely", "submit", "community")})
        k["mine"] = min((x["pos"] for x in k["rail"] if x["kind"] == "mine"), default=None)
        k["every"] = every(k, has_star)
        k["chance"] = chance(k["rail"], k["openings"])
    return kws

def keyword_detail(kid):
    with db() as c:
        mine = my_patterns(c)
        k = c.execute("SELECT * FROM keywords WHERE id=?", (kid,)).fetchone()
        if not k:
            return None
        snaps = c.execute("SELECT id,ts FROM snapshots WHERE keyword_id=? ORDER BY id DESC LIMIT 2", (kid,)).fetchall()
        prev = {r["url"]: r["pos"] for r in c.execute("SELECT url,pos FROM results WHERE snapshot_id=?", (snaps[1]["id"],))} if len(snaps) > 1 else {}
        cur = c.execute("SELECT r.*, s.kind, s.how FROM results r JOIN sites s ON s.site=r.site WHERE snapshot_id=? ORDER BY pos", (snaps[0]["id"],)).fetchall() if snaps else []
        gone = [dict(url=u, pos=p) for u, p in prev.items() if u not in {r["url"] for r in cur}]
    return dict(keyword=k["keyword"], gl=k["gl"], ts=snaps[0]["ts"] if snaps else None, prev_ts=snaps[1]["ts"] if len(snaps) > 1 else None,
                results=[dict(pos=r["pos"], url=r["url"], title=r["title"], site=r["site"], name=site_name(r["site"]), how=r["how"],
                              kind="mine" if is_mine(r["url"], mine) else r["kind"], was=prev.get(r["url"])) for r in cur], gone=gone)

def estimate(s=None):
    s = s or cfg()
    with db() as c:
        rows = c.execute("SELECT freq, gap, star, checks>1 known, COUNT(*) n FROM keywords GROUP BY freq, gap, star, known").fetchall()
    month, has_star = 0, any(r["star"] for r in rows)
    for r in rows:
        days = every(r, has_star) if r["freq"] != "smart" or r["star"] or r["known"] else 10 if has_star else 5      # a guess until we know how it behaves
        month += r["n"] * 30 / days if days else 0
    month = min(month, int(s["month_cap"]))
    return dict(searches=round(month), usd=round(month / 1000 * P.PRICE[s["provider"]], 2))

# ------------------------------------------------------------------ keywords
def match_product(c, keyword):
    k = f" {re.sub(r'[^a-z0-9]+', ' ', keyword.lower())} "
    best = None
    for r in c.execute("SELECT id,name FROM products"):
        n = re.sub(r"[^a-z0-9]+", " ", r["name"].lower()).strip()
        if n and f" {n} " in k and (best is None or len(n) > best[1]):
            best = (r["id"], len(n))
    return best[0] if best else None

def parse_add(products_text, templates, keywords_text):
    prods, seen = [], set()
    for line in (products_text or "").splitlines():
        name, _, link = line.partition("|")
        name = " ".join(name.split())
        if name and name.lower() not in seen:
            seen.add(name.lower()); prods.append((name[:80], link.strip()[:500]))
    kws, have = [], set()
    def add(k):
        k = " ".join(k.split())[:200]
        if k and k.lower() not in have:
            have.add(k.lower()); kws.append(k)
    for name, _ in prods:
        for t in templates or []:
            if "{product}" in t:
                add(t.replace("{product}", name.lower()))
    for line in (keywords_text or "").splitlines():
        add(line)
    return prods, kws

def add_keywords(prods, kws, gl, hl, freq):
    with db() as c:
        for n, l in prods:
            c.execute("INSERT INTO products(name,link) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET link=CASE WHEN excluded.link<>'' THEN excluded.link ELSE link END", (n, l))
        n = 0
        for k in kws:
            n += c.execute("INSERT OR IGNORE INTO keywords(product_id,keyword,gl,hl,freq) VALUES(?,?,?,?,?)", (match_product(c, k), k, gl, hl, freq)).rowcount
        for r in c.execute("SELECT id,keyword FROM keywords WHERE product_id IS NULL").fetchall():
            pid = match_product(c, r["keyword"])
            if pid:
                c.execute("UPDATE keywords SET product_id=? WHERE id=?", (pid, r["id"]))
        # a new product name can turn a "not checked" site into that brand's own site
        names = {norm(r["name"]) for r in c.execute("SELECT name FROM products")}
        for r in c.execute("SELECT site FROM sites WHERE source='auto' AND kind IN('unknown','pitch','likely')").fetchall():
            if base_kind(r["site"], names)[0] == "brand":
                c.execute("UPDATE sites SET kind='brand',how='The product''s own site',link='' WHERE site=?", (r["site"],))
    return n

def load_seed(folder):
    """Adds the prepared list in keywords.enc once. The file is encrypted, SEED_KEY opens it.
    A changed list is read again. Keywords you deleted come back only then. Lines: frequency|product|keyword, with a * after the frequency for priority"""
    path, key = os.path.join(folder, "keywords.enc"), os.environ.get("SEED_KEY", "").strip()
    if DEMO or not key or not os.path.exists(path):
        return 0
    raw = open(path, "rb").read()
    mark = hashlib.sha256(raw).hexdigest()
    if cfg().get("seed") == mark:
        return 0
    try:
        from cryptography.fernet import Fernet
        rows = [l.split("|", 2) for l in Fernet(key).decrypt(raw).decode().splitlines() if l.count("|") >= 2]
    except Exception as e:
        print(f"Could not read the prepared keyword list ({type(e).__name__}). Check SEED_KEY", flush=True)
        return 0
    with db() as c:
        c.executemany("INSERT OR IGNORE INTO products(name) VALUES(?)", [(r[1],) for r in rows])
        ids = {r["name"].lower(): r["id"] for r in c.execute("SELECT id,name FROM products")}
        n = 0
        for f, p, k in rows:
            n += c.execute("INSERT OR IGNORE INTO keywords(product_id,keyword,gl,hl,freq,star) VALUES(?,?,'us','en',?,?)", (ids[p.lower()], k, f.strip("*") if f.strip("*") in FREQ else "smart", int(f.endswith("*")))).rowcount
            if f.endswith("*"):
                c.execute("UPDATE keywords SET star=1 WHERE keyword=?", (k,))
        c.execute("INSERT INTO settings VALUES('seed',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (mark,))
    store.touch()
    print(f"{n} keywords added from the prepared list", flush=True)
    return n

# ------------------------------------------------------------------ pings
def _line(i, x):
    top = min(x["pages"], key=lambda p: (-p["star"], p["pos"]))
    star = " (priority)" if top["star"] else ""
    more = f" (+{x['n_kw'] - 1} more keywords)" if x["n_kw"] > 1 else ""
    return f"{i}. {x['name']} - {KIND_LABEL[x['kind']]}\n   #{top['pos']} for \"{top['keyword']}\"{star}{more}\n   {top['url']}"

def report(sc):
    s, now, need = sc.s, time.time(), int(sc.s["min_kw"])
    view = [x for x in sites_view() if x["live"] and not x["own"] and x["kind"] != "brand"]
    by = {x["site"]: x for x in view}
    # a site is flagged once: the first time it ranks for enough keywords
    new = [x for x in view if not x["flagged"] and (x["n_kw"] >= need or x["sellers"]) and x["status"] != "ignored"]
    start = {x["site"] for x in new if sc.first_time}
    with db() as c:
        for x in new:
            c.execute("UPDATE sites SET flagged=?, flag_scan=?, baseline=? WHERE site=?", (now, sc.id, int(x["site"] in start), x["site"]))
    new.sort(key=lambda x: (-x["sellers"], -x["score"]))
    can, other = [x for x in new if x["kind"] in CAN_POST], [x for x in new if x["kind"] not in CAN_POST]
    if s["ping_sites"] == "can_post":
        other = []
    if can or other:
        parts, n = [], 0
        for head, xs in (("Anyone can post here:", can), ("Also ranking, you decide:", other)):
            if xs and n < 10:
                show = xs[:10 - n]
                parts.append(head + "\n" + "\n".join(_line(n + i + 1, x) for i, x in enumerate(show)))
                n += len(show)
        total = len(can) + len(other)
        if total > n:
            parts.append(f"...and {total - n} more in the tool")
        what = f"{total} site{'s' if total > 1 else ''}"
        title = (f"First check done. {what} rank" if sc.first_time else f"{total} new site{'s' if total > 1 else ''} ranking") + f" for {need}+ keywords" + (" or a priority keyword" if any(x["n_kw"] < need for x in can + other) else "")
        alert("start" if sc.first_time else "new", title, "\n\n".join(parts), s)
    if sc.first_time:
        return
    if s["ping_moves"] == "1":
        fresh = {x["site"] for x in new}
        moves = [m for m in sc.moves if m[0] == "enter" and m[1] in by and m[1] not in fresh
                 and by[m[1]]["kind"] in CAN_POST and by[m[1]]["status"] != "ignored"]
        moves.sort(key=lambda m: m[3])
        if moves:
            lines = [f"{site_name(m[1])} is now #{m[3]} for \"{m[2]}\"\n   {m[4]}" for m in moves[:10]]
            if len(moves) > 10:
                lines.append(f"...and {len(moves) - 10} more in the tool")
            alert("entry", f"{len(moves)} new ranking{'s' if len(moves) > 1 else ''} on sites you can use", "\n".join(lines), s)
    mine = [m for m in sc.moves if m[0].startswith("mine")]
    if mine:
        alert("mine", "Your pages moved", "\n".join(f"\"{m[2]}\": " + (f"you are in the top 10 at #{m[3]}" if m[0] == "mine_in" else f"you dropped out, you were #{m[3]}") for m in mine[:20]), s)

def low_credit(s):
    left, mark = pool_left(s), "low_" + s["pool_mark"]
    if not DEMO and left < int(s["pool"]) * .15 and s.get("low_sent") != mark:
        set_cfg({"low_sent": mark})
        alert("error", "Search credits are running low", f"About {left} of {s['pool']} searches are left. Add credits, or lower the monthly limit in Settings.", s)

def expiry_ping(s):
    """Render deletes its free database after 30 days. Say so in time."""
    d = store.days_left()
    if d is None or d > 8:
        return
    key = f"expiry_{'last' if d <= 2 else 'first'}"
    if s.get(key) != str(int(store.started)):
        set_cfg({key: str(int(store.started))})
        store.touch()
        alert("error", f"Move your data in {d} days", "Render's free database expires after 30 days. Make a free database on neon.tech, then add its connection link as SAVE_DB_URL under Environment on Render. The tool moves everything by itself.", s)

def fail_alert(note, s):
    with db() as c:
        r = c.execute("SELECT 1 FROM alerts WHERE kind='error' AND body=? AND ts>?", (note, time.time() - 20 * 3600)).fetchone()
    if not r:
        alert("error", "Scan failed", note, s)

def alert(kind, title, body, s):
    res = deliver(title, body, s)
    with db() as c:
        c.execute("INSERT INTO alerts(ts,kind,title,body,delivery) VALUES(?,?,?,?,?)", (time.time(), kind, title, body, json.dumps(res)))

def _post(url, body):
    try:
        r = requests.post(url, json=body, timeout=15)
    except requests.RequestException as e:
        raise RuntimeError(f"could not connect ({type(e).__name__})")       # never leak the token in the URL
    if r.status_code >= 300:
        try: why = r.json().get("description", "")
        except Exception: why = ""
        raise RuntimeError(f"HTTP {r.status_code} {why}".strip())

def _email(s, title, text):
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = title, s["smtp_user"], s["email_to"]
    m.set_content(text)
    port, ctx = int(s["smtp_port"]), ssl.create_default_context()
    with (smtplib.SMTP_SSL(s["smtp_host"], port, timeout=20, context=ctx) if port == 465 else smtplib.SMTP(s["smtp_host"], port, timeout=20)) as m_:
        if port != 465:
            m_.starttls(context=ctx)
        m_.login(s["smtp_user"], s["smtp_password"])
        m_.send_message(m)

def deliver(title, body, s):
    """Send to every channel that is set up. Returns {channel: 'ok' or the problem}."""
    title = f"Top 10 Scout{' (sample data)' if DEMO else ''}: {title}"
    text, jobs = f"{title}\n\n{body}", {}
    if s["tg_token"] and s["tg_chat"]:
        jobs["Telegram"] = lambda: _post(f"https://api.telegram.org/bot{s['tg_token']}/sendMessage",
                                         {"chat_id": s["tg_chat"], "text": text[:4000], "disable_web_page_preview": True})
    if s["webhook"]:
        discord = "discord" in (urlsplit(s["webhook"]).hostname or "")
        jobs["Discord" if discord else "Slack"] = lambda: _post(s["webhook"], {"content": text[:1950]} if discord else {"text": text[:3900]})
    if s["smtp_user"] and s["smtp_password"] and s["email_to"]:
        jobs["Email"] = lambda: _email(s, title, text)
    out = {}
    for name, f in jobs.items():
        try:
            f(); out[name] = "ok"
        except Exception as e:
            out[name] = str(e)[:150] or type(e).__name__
    return out

# ------------------------------------------------------------------ daily run
def tick(state={}):
    s = cfg()
    expiry_ping(s)
    if os.environ.get("PAUSE_AUTO") == "1" or s["auto"] != "1" or not configured(s) or _lock.locked() or time.time() < state.get("wait", 0):
        return None
    late = datetime.now(tz(s)).strftime("%H:%M") >= s["scan_time"]
    due = due_keywords(s, only_6h=not late)
    first = [k for k in due if k["last_scan"] is None]
    room = max(0, day_pace(s) - used_today(s))
    due = (first or [k for k in due if k["last_scan"] is not None][:room])[:left_30(s)]
    if not due:
        return None
    state["wait"] = time.time() + 1800
    return start_scan(kws=due, trigger="daily")

def scheduler():
    while True:
        try:
            tick()
        except Exception:
            traceback.print_exc()
        time.sleep(30)
