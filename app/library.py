"""Programs, links, published pages and the daily plan. Sits on top of core.py, which does the Google checks."""
import csv, gzip, json, os, re, sqlite3, time, unicodedata
from collections import defaultdict
from datetime import date, datetime
from urllib.parse import urlsplit
import requests
import core
from platforms import PLATFORMS

DATA = "."
HELD = ("Inactive", "No paid offer", "Unconfirmed", "Retiring")
FIELDS = ("name", "category", "link", "payout", "commission", "cookie", "network", "coupon", "page", "portal", "email", "notes", "domain", "state", "state_note")
PATTERNS = ("coupon code", "discount code", "promo code", "review", "pricing", "alternatives")
BANS = re.compile(r"(no|not|without|prohibit\w*|banned?|disallow\w*)[^.;]{0,60}\b(coupon|cashback)\b|\b(coupon|cashback)[^.;]{0,40}(not allowed|prohibited|banned|excluded)", re.I)

def key(name):
    return re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", re.sub(r"\s*\(.*?\)", "", name or "")).lower())

def good_url(u):
    try:
        p = urlsplit(u)
        return p.scheme in ("http", "https") and "." in (p.hostname or "") and not re.search(r"\s", u)
    except ValueError:
        return False

def held(p):
    return bool(p["archived"]) or p["state"] in HELD and not (p["state"] == "Retiring" and (p["retire_on"] or "9999") > date.today().isoformat())

def bans_coupons(p):
    m = BANS.search(" ".join([p["notes"], *(str(v) for x in json.loads(p["facts"] or "{}").values() for v in x.values())]))
    return bool(m)

def link_problems(rows):
    """The same tracking link saved on two programs means one of them earns nothing."""
    by, out = defaultdict(list), {}
    for p in rows:
        if p["link"]:
            by[p["link"].strip().rstrip("/")].append(p)
    for same in by.values():
        if len(same) < 2:
            continue
        host = core.norm(urlsplit(same[0]["link"]).hostname)
        owner = next((p for p in same if core.norm(p["name"]) and core.norm(p["name"]) in host), None)
        for p in same:
            if p is not owner:
                other = owner or next(x for x in same if x is not p)
                out[p["id"]] = f"This is {other['name']}'s link. {p['name']} sales will not be credited to you."
    return out

# ------------------------------------------------------------------ reading
def programs_view():
    kws = core.keywords_view()
    by = defaultdict(list)
    for k in kws:
        by[k["program_id"]].append(k)
    with core.db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM programs ORDER BY name COLLATE NOCASE")]
        pages = defaultdict(int)
        for r in c.execute("SELECT program_id, COUNT(*) n FROM pages GROUP BY program_id"):
            pages[r["program_id"]] = r["n"]
    bad, out = link_problems(rows), []
    for p in rows:
        ks = sorted(by.get(p["id"], []), key=lambda k: (k["mine"] or 99, -(k["chance"] if k["chance"] is not None else -1), k["id"]))
        dom = p["domain"] or next((x["site"] for k in ks for x in k["rail"] if x["kind"] == "brand"), "") or (core.registrable(urlsplit(p["page"]).hostname or "") if p["page"] and p["network"].startswith("In-house") else "")
        out.append(dict(id=p["id"], name=p["name"], category=p["category"], domain=dom, link=p["link"], problem=bad.get(p["id"], ""), payout=p["payout"], commission=p["commission"],
                        cookie=p["cookie"], state=p["state"], fav=p["fav"], archived=p["archived"], applied=p["applied"], pages=pages.get(p["id"], 0), bans=bans_coupons(p),
                        view="hold" if held(p) else "mine" if p["link"] else "join",
                        kws=[dict(id=k["id"], keyword=k["keyword"], gl=k["gl"], rail=[[x["site"], x["kind"], x["name"]] for x in sorted(k["rail"], key=lambda x: x["pos"])], chance=k["chance"],
                                  open=k["openings"], mine=k["mine"], ts=k["last_scan"], every=k["every"], freq=k["freq"], error=k["last_error"]) for k in ks]))
    return out

def program(pid):
    with core.db() as c:
        p = c.execute("SELECT * FROM programs WHERE id=?", (pid,)).fetchone()
        if not p:
            return None
        allp = [dict(r) for r in c.execute("SELECT id,name,link FROM programs WHERE link<>''")]
        kids = [r["id"] for r in c.execute("SELECT id FROM keywords WHERE program_id=? ORDER BY id", (pid,))]
        pages = [dict(r) for r in c.execute("SELECT * FROM pages WHERE program_id=? ORDER BY id DESC", (pid,))]
        # where it still helps to know a site was used already
    d = dict(p)
    d["facts"], d["more_links"], d["extra"] = json.loads(d["facts"] or "{}"), json.loads(d["more_links"] or "[]"), json.loads(d["extra"] or "{}")
    d["problem"], d["bans"], d["held"] = link_problems(allp).get(pid, ""), bans_coupons(p), held(p)
    view = {k["id"]: k for k in core.keywords_view() if k["program_id"] == pid}
    d["kws"] = [dict(core.keyword_detail(k), id=k, chance=view[k]["chance"], open=view[k]["openings"], mine=view[k]["mine"], every=view[k]["every"], freq=view[k]["freq"], error=view[k]["last_error"]) for k in kids]
    d["pages"] = pages
    return d

def pages_view():
    with core.db() as c:
        latest = core.latest_results(c)
        rows = [dict(r) for r in c.execute("SELECT g.*, p.name program, p.link link FROM pages g LEFT JOIN programs p ON p.id=g.program_id ORDER BY g.id DESC")]
    out = []
    for r in rows:
        ranks = sorted(({"keyword": x["keyword"], "pos": x["pos"]} for x in latest if core.is_mine(x["url"], [r["pattern"]])), key=lambda x: x["pos"])
        out.append(dict(r, site=core.site_of(r["url"]), site_name=core.site_name(core.site_of(r["url"])), ranks=ranks[:5]))
    return out

def today():
    now, s = time.time(), core.cfg()
    progs = programs_view()
    by_kw = {k["id"]: (p, k) for p in progs for k in p["kws"]}
    with core.db() as c:
        sites = {r["site"]: dict(r) for r in c.execute("SELECT * FROM sites")}
        skips = {(r["keyword_id"], r["site"]) for r in c.execute("SELECT * FROM skips WHERE until>?", (now,))}
        used = {(r["program_id"], core.site_of(r["url"])) for r in c.execute("SELECT program_id,url FROM pages")}
        week = c.execute("SELECT COUNT(*) FROM pages WHERE added>?", (now - 7 * 86400,)).fetchone()[0]
    write = []
    for p, k in by_kw.values():
        if p["view"] != "mine" or p["problem"] or not k["rail"] or k["mine"]:
            continue
        best = None
        for i, (site, kind, name) in enumerate(k["rail"]):
            st = sites.get(site, {})
            if kind in core.CAN_POST and st.get("status") != "ignored" and (k["id"], site) not in skips and (p["id"], site) not in used:
                rank = (kind not in ("open", "likely"), i)
                if best is None or rank < best[0]:
                    best = (rank, site, kind, name, i + 1, st.get("how", ""), st.get("rule", ""))
        if best:
            write.append(dict(program=p["id"], name=p["name"], domain=p["domain"], link=p["link"], commission=p["commission"], bans=p["bans"], keyword_id=k["id"], keyword=k["keyword"], chance=k["chance"], open=k["open"],
                              rail=k["rail"], site=best[1], kind=best[2], site_name=best[3], pos=best[4], how=best[5], rule=best[6]))
    write.sort(key=lambda w: (-w["chance"], w["pos"], w["name"]))
    seen, plan = defaultdict(int), []
    for w in write:                                    # do not send you to the same site ten times in a row
        if seen[w["site"]] < 3:
            seen[w["site"]] += 1; plan.append(w)
    picked = {w["keyword_id"] for w in plan}
    plan += [w for w in write if w["keyword_id"] not in picked]
    join = []
    for p in progs:
        if p["view"] == "join" and not p["applied"] and not p["bans"]:
            ch = max((k["chance"] for k in p["kws"] if k["chance"] is not None), default=None)
            pts = (ch if ch is not None else 35) + (30 if p["payout"] == "Recurring" else 20 if p["payout"] == "Hybrid" else 0) + (8 if re.search(r"lifetime", p["commission"], re.I) else 0) + (5 if p["commission"] else 0) - (40 if p["category"] in ("Crypto", "Trading") else 0)
            join.append((-pts, p["name"].lower(), dict(id=p["id"], name=p["name"], domain=p["domain"], category=p["category"], commission=p["commission"], payout=p["payout"], cookie=p["cookie"], chance=ch)))
    join.sort(key=lambda x: x[:2])
    fresh = [x for x in core.sites_view() if x["live"] and not x["own"] and x["flagged"] and not x["baseline"] and now - x["flagged"] < 14 * 86400 and x["status"] != "ignored"]
    fix = [dict(id=p["id"], name=p["name"], domain=p["domain"], text=p["problem"]) for p in progs if p["problem"] and p["view"] != "hold"]
    for p in progs:
        if p["link"] and p["view"] == "hold" and not p["archived"]:
            fix.append(dict(id=p["id"], name=p["name"], domain=p["domain"], text=f"Marked {p['state'].lower()}, but you still have a link saved."))
    live = [p for p in progs if p["view"] == "mine"]
    return dict(write=plan[:40], total=len(write), join=[j[2] for j in join[:6]], sites=[site_card(x) for x in fresh[:8]], new_sites=len(fresh), fix=fix[:5], published_week=week,
                mine=len(live), ranking=sum(any(k["mine"] for k in p["kws"]) for p in live), checked=sum(any(k["ts"] for k in p["kws"]) for p in live), ready=core.configured(s))

def site_card(x, pages=False):
    d = {k: x[k] for k in ("site", "name", "kind", "how", "rule", "link", "status", "flagged", "baseline", "first_seen", "n_kw", "best", "score", "sellers", "own", "source")}
    top = sorted(x["pages"], key=lambda p: (-p["star"], p["pos"]))
    d["programs"], d["at"] = x["products"], sorted({p["pos"] for p in x["pages"]})
    d["pages"] = top if pages else top[:1]
    return d

def brief(kid, site=""):
    """A ready prompt for writing the article."""
    k = core.keyword_detail(kid)
    with core.db() as c:
        r = c.execute("SELECT p.*, k.keyword FROM keywords k JOIN programs p ON p.id=k.program_id WHERE k.id=?", (kid,)).fetchone()
        st = c.execute("SELECT * FROM sites WHERE site=?", (site,)).fetchone() if site else None
    if not k or not r:
        return ""
    out = [f"Write an article for the keyword \"{r['keyword']}\".", "", f"Product: {r['name']}" + (f" ({r['category']})" if r["category"] else ""), f"Country: {core.P.COUNTRIES.get(k['gl'], ('United States',))[0]}"]
    if site:
        out.append(f"Publish on: {core.site_name(site)}" + (f". {st['how']}" if st and st["how"] else ""))
    if r["link"]:
        out.append(f"My affiliate link: {r['link']}")
    if r["coupon"]:
        out.append(f"My coupon: {r['coupon']}")
    if k["results"]:
        out += ["", "Ranking on page one right now:"] + [f"{x['pos']}. {x['title']}\n   {x['url']}" for x in k["results"]]
    out += ["", "Rules:", "- Use the exact keyword in the title, the first 100 words and one subheading.", "- Read the ranking pages first. Cover what they cover and add what they miss.",
            "- Use only real prices and real discounts from the official site. Do not invent coupon codes.", "- Say near the top that the article contains affiliate links."]
    if bans_coupons(r):
        out.append("- This program does not allow coupon or cashback pages. Write a review or comparison instead.")
    if st and st["rule"]:
        out.append(f"- Note for {core.site_name(site)}: {st['rule']}.")
    return "\n".join(out)

# ------------------------------------------------------------------ changing
def save_program(d):
    pid = d.get("id")
    vals = {f: " ".join(str(d[f]).split()) if f != "notes" else str(d[f]).strip() for f in FIELDS if f in d}
    for f in ("link", "page", "portal"):
        if vals.get(f) and not good_url(vals[f]):
            raise ValueError("That link does not look right. It should start with https://")
    if "name" in vals and not vals["name"]:
        raise ValueError("The program needs a name")
    if vals.get("domain"):
        vals["domain"] = core.bare(vals["domain"]).split("/")[0]
    with core.db() as c:
        if "name" in vals and c.execute("SELECT 1 FROM programs WHERE name=? AND id<>?", (vals["name"], pid)).fetchone():
            raise ValueError(f"{vals['name']} is already in your list")
        if vals:
            c.execute(f"UPDATE programs SET {','.join(f + '=?' for f in vals)} WHERE id=?", (*vals.values(), pid))
        for f in ("fav", "archived"):
            if f in d:
                c.execute(f"UPDATE programs SET {f}=? WHERE id=?", (int(bool(d[f])), pid))
        if "applied" in d:
            c.execute("UPDATE programs SET applied=? WHERE id=?", (time.time() if d["applied"] else None, pid))
        if "link" in vals:                              # a program with your link gets checked first
            c.execute("UPDATE keywords SET star=? WHERE program_id=?", (int(bool(vals["link"])), pid))

def parse_lines(text):
    """'Name | link' lines. Also takes tabs, commas, or just a name."""
    out, seen = [], set()
    for line in (text or "").splitlines():
        m = re.search(r"https?://\S+", line)
        link = m.group(0).rstrip(",;|") if m else ""
        name = " ".join(re.sub(r"[|\t,;]+\s*$|^\s*[|\t,;]+", "", (line.replace(m.group(0), "") if m else line).strip()).replace("|", " ").split()).strip(" ,;-")
        if not name and link:
            host = urlsplit(link).hostname or ""
            name = core.registrable(host).split(".")[0].capitalize()
        if name and key(name) not in seen:
            seen.add(key(name)); out.append((name[:80], link))
    return out

def add_programs(text, patterns, own, gl, dry=False):
    rows = parse_lines(text)
    for n, l in rows:
        if l and not good_url(l):
            raise ValueError(f"The link for {n} does not look right")
    pats = [p.strip().lower() for p in list(patterns or []) + (own or "").splitlines() if p.strip()]
    with core.db() as c:
        have = {key(r["name"]): dict(r) for r in c.execute("SELECT id,name,link FROM programs")}
        new = [r for r in rows if key(r[0]) not in have]
        upd = [r for r in rows if key(r[0]) in have]
        if dry:
            return dict(new=len(new), update=len(upd), keywords=len(rows) * len(pats))
        n = 0
        for name, link in rows:
            old = have.get(key(name))
            if old:
                pid = old["id"]
                if link:
                    c.execute("UPDATE programs SET link=?, archived=0 WHERE id=?", (link, pid))
            else:
                pid = c.execute("INSERT INTO programs(name,link,added) VALUES(?,?,?)", (name, link, time.time())).lastrowid
            star = int(bool(link or (old and old["link"])))
            for p in pats:
                kw = p.replace("{name}", name.lower()) if "{name}" in p else f"{name.lower()} {p}"
                n += c.execute("INSERT OR IGNORE INTO keywords(program_id,keyword,gl,hl,star) VALUES(?,?,?,'en',?)", (pid, kw, gl, star)).rowcount
            c.execute("UPDATE keywords SET star=? WHERE program_id=?", (star, pid))
        # a new name can turn a "not checked" site into that brand's own site
        names = {core.norm(r["name"]) for r in c.execute("SELECT name FROM programs")}
        for r in c.execute("SELECT site FROM sites WHERE source='auto' AND kind IN('unknown','pitch','likely')").fetchall():
            if core.base_kind(r["site"], names)[0] == "brand":
                c.execute("UPDATE sites SET kind='brand',how='The product''s own site',link='' WHERE site=?", (r["site"],))
    return dict(new=len(new), update=len(upd), keywords=n)

def add_keyword(pid, text, gl):
    kws = [" ".join(l.split()).lower()[:200] for l in (text or "").splitlines() if l.strip()]
    if not kws:
        raise ValueError("Type a keyword first")
    with core.db() as c:
        star = c.execute("SELECT link<>'' s FROM programs WHERE id=?", (pid,)).fetchone()["s"]
        return sum(c.execute("INSERT OR IGNORE INTO keywords(program_id,keyword,gl,hl,star) VALUES(?,?,?,'en',?)", (pid, k, gl, star)).rowcount for k in kws)

def drop_keyword(kid):
    with core.db() as c:
        c.execute("DELETE FROM results WHERE snapshot_id IN (SELECT id FROM snapshots WHERE keyword_id=?)", (kid,))
        c.execute("DELETE FROM snapshots WHERE keyword_id=?", (kid,))
        c.execute("DELETE FROM keywords WHERE id=?", (kid,))

def add_page(url, pid=None, kid=None):
    url = (url or "").strip()
    if not url.startswith("http"):
        url = "https://" + url
    if not good_url(url):
        raise ValueError("Paste the full link of your page")
    pat = core.bare(url)
    if "/" not in pat and "?" not in pat:
        host = pat
        if host in PLATFORMS:
            raise ValueError(f"{host} is the whole platform. Paste the full link of your page")
    with core.db() as c:
        if kid and not pid:
            r = c.execute("SELECT program_id FROM keywords WHERE id=?", (kid,)).fetchone(); pid = r and r["program_id"]
        if not pid:                                   # guess the program from the link
            slug, best = core.norm(pat), None
            for r in c.execute("SELECT id,name FROM programs"):
                n = core.norm(r["name"])
                if len(n) > 2 and n in slug and (best is None or len(n) > best[1]):
                    best = (r["id"], len(n))
            pid = best and best[0]
        if not c.execute("INSERT OR IGNORE INTO pages(url,pattern,program_id,keyword_id,added) VALUES(?,?,?,?,?)", (url, pat, pid, kid, time.time())).rowcount:
            raise ValueError("This page is already saved")

# ------------------------------------------------------------------ files
def seed(path):
    """First start: load the prepared library."""
    with core.db() as c:
        if c.execute("SELECT 1 FROM programs LIMIT 1").fetchone() or not os.path.exists(path):
            return 0
    d = json.loads(gzip.open(path, "rt", encoding="utf-8").read())
    cols = ("uid", "name", "category", "link", "more_links", "payout", "commission", "cookie", "network", "coupon", "page", "portal", "email", "notes", "domain", "state", "state_note", "retire_on", "archived", "facts", "extra")
    with core.db() as c:
        for p in d["programs"]:
            pid = c.execute(f"INSERT INTO programs({','.join(cols)},added) VALUES({','.join('?' * len(cols))},?)", (*(p[k] for k in cols), time.time())).lastrowid
            for k in p["keywords"]:
                c.execute("INSERT OR IGNORE INTO keywords(program_id,keyword,gl,hl,star) VALUES(?,?,'us','en',?)", (pid, k, int(bool(p["link"]))))
        for k, v in d["settings"].items():
            c.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))
    return len(d["programs"])

def _copy(dst):
    a, b = sqlite3.connect(core.DB, timeout=30), sqlite3.connect(dst)
    try:
        a.backup(b); b.execute("PRAGMA journal_mode=DELETE")
    finally:
        a.close(); b.close()

def daily_backup():
    d = os.path.join(DATA, "backups"); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, f"linkfolio-{date.today().isoformat()}.db")
    if not os.path.exists(f):
        _copy(f)
        for old in sorted(x for x in os.listdir(d) if x.startswith("linkfolio-"))[:-10]:
            os.remove(os.path.join(d, old))

def downloads():
    d = os.path.join(os.path.expanduser("~"), "Downloads")
    return d if os.path.isdir(d) else os.path.expanduser("~")

def free_name(name):
    base, ext = os.path.splitext(os.path.join(downloads(), name)); f, i = base + ext, 2
    while os.path.exists(f):
        f = f"{base} ({i}){ext}"; i += 1
    return f

def save_backup():
    f = free_name(f"Linkfolio backup {datetime.now():%Y-%m-%d}.db"); _copy(f); return f

def export_csv():
    safe = lambda v: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t")) else v
    f = free_name(f"Linkfolio links {datetime.now():%Y-%m-%d}.csv")
    with open(f, "w", newline="", encoding="utf-8-sig") as h:
        w = csv.writer(h)
        w.writerow(["Program", "Affiliate link", "Commission type", "Commission", "Cookie", "Category", "Status", "Keyword", "Chance", "Your rank", "Sites on page one you can use"])
        for p in programs_view():
            for k in p["kws"] or [None]:
                w.writerow([safe(v) for v in (p["name"], p["link"], p["payout"], p["commission"], p["cookie"], p["category"], {"mine": "Have link", "join": "To join", "hold": p["state"] or "Archived"}[p["view"]],
                            k and k["keyword"], k and k["chance"], k and k["mine"], k and ", ".join(n for _, kd, n in k["rail"] if kd in core.CAN_POST))])
    return f

def restore(raw):
    """A backup of this app, a Linkfolio web export (.json) or a Top 10 Scout file."""
    if raw[:1] == b"{":
        d = json.loads(raw)
        if d.get("format") != "linkfolio1":
            raise ValueError("This is not a Linkfolio file")
        with core.db() as c:
            have, n = {key(r["name"]): r["id"] for r in c.execute("SELECT id,name FROM programs")}, 0
            for p in d["items"]:
                pid = have.get(key(p["name"])) or c.execute("INSERT INTO programs(name,added) VALUES(?,?)", (p["name"], time.time())).lastrowid
                v = {f: p[f] for f in ("category", "payout", "commission", "cookie", "network", "coupon", "page", "portal", "email", "notes") if p.get(f)}
                if p.get("links"):
                    v["link"] = p["links"][0]["url"]; n += 1
                    c.execute("UPDATE keywords SET star=1 WHERE program_id=?", (pid,))
                if v:
                    c.execute(f"UPDATE programs SET {','.join(k + '=?' for k in v)} WHERE id=?", (*v.values(), pid))
        return f"Updated {len(d['items'])} programs, {n} with links"
    if raw[:15] != b"SQLite format 3":
        raise ValueError("This file is not a Linkfolio backup")
    tmp = os.path.join(DATA, "restore.tmp")
    with open(tmp, "wb") as h:
        h.write(raw)
    src = sqlite3.connect(tmp); src.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master")}
        if {"programs", "pages", "keywords"} <= tables:
            _copy(os.path.join(DATA, "backups", f"before-restore-{int(time.time())}.db"))
            dst = sqlite3.connect(core.DB, timeout=30)
            src.backup(dst); dst.close()
            core.init()
            return "Backup restored"
        if {"products", "snapshots", "sites"} <= tables:
            return _from_scout(src)
        raise ValueError("This file is not a Linkfolio backup")
    finally:
        src.close(); os.remove(tmp)

def _from_scout(src):
    n = 0
    with core.db() as c:
        ids = {(r["keyword"].lower(), r["gl"]): r["id"] for r in c.execute("SELECT id,keyword,gl FROM keywords")}
        for r in src.execute("SELECT * FROM sites"):
            c.execute("INSERT OR IGNORE INTO sites(site,kind,how,rule,link,source,status,first_seen,last_seen,first_scan,baseline,probed,flagged) VALUES(?,?,?,?,?,?,?,?,?,0,?,?,?)",
                      tuple(r[k] for k in ("site", "kind", "how", "rule", "link", "source", "status", "first_seen", "last_seen", "baseline", "probed", "flagged")))
        for k in src.execute("SELECT * FROM keywords WHERE last_scan IS NOT NULL"):
            kid = ids.get((k["keyword"].lower(), k["gl"]))
            if not kid or c.execute("SELECT 1 FROM snapshots WHERE keyword_id=?", (kid,)).fetchone():
                continue
            for s in src.execute("SELECT * FROM snapshots WHERE keyword_id=? ORDER BY id", (k["id"],)):
                sid = c.execute("INSERT INTO snapshots(scan_id,keyword_id,ts) VALUES(0,?,?)", (kid, s["ts"])).lastrowid
                c.executemany("INSERT INTO results VALUES(?,?,?,?,?)", [(sid, r["pos"], r["url"], r["title"], r["site"]) for r in src.execute("SELECT * FROM results WHERE snapshot_id=?", (s["id"],))])
            c.execute("UPDATE keywords SET last_scan=?, gap=?, checks=? WHERE id=?", (k["last_scan"], k["gap"], k["checks"], kid)); n += 1
        for r in src.execute("SELECT * FROM usage"):
            c.execute("INSERT INTO usage VALUES(?,?) ON CONFLICT(day) DO UPDATE SET n=MAX(n,excluded.n)", (r["day"], r["n"]))
    return f"Brought over {n} checked keywords"

_misses = {}
def icon(domain):
    """Site logos, saved on disk after the first time."""
    domain = core.bare(domain).split("/")[0]
    if not re.fullmatch(r"[a-z0-9.-]{3,100}", domain) or core.DEMO:
        return None
    d = os.path.join(DATA, "icons"); os.makedirs(d, exist_ok=True)
    f = os.path.join(d, domain + ".png")
    if os.path.exists(f):
        return f
    if time.time() - _misses.get(domain, 0) < 3600:
        return None
    try:
        r = requests.get("https://www.google.com/s2/favicons", params={"sz": 64, "domain": domain}, timeout=8)
        if r.status_code == 200 and r.content and "image" in r.headers.get("Content-Type", ""):
            with open(f + ".tmp", "wb") as h:
                h.write(r.content)
            os.replace(f + ".tmp", f)
            return f
    except requests.RequestException:
        pass
    _misses[domain] = time.time()
    return None
