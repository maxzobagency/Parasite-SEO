"""Top 10 Scout. Run: py app.py      Sample data: py app.py --demo"""
import csv, hmac, io, os, re, sys, threading, time, webbrowser
import requests
from flask import Flask, Response, jsonify, request, send_from_directory
import core
import providers as P
import store

HERE = os.path.dirname(os.path.abspath(__file__))
core.DEMO = "--demo" in sys.argv
core.DB = os.path.join(os.environ.get("DATA_DIR", HERE), "demo.db" if core.DEMO else "scout.db")
HOST, PORT = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "5057"))
PASSWORD = os.environ.get("APP_PASSWORD", "")
LOCKED = [] if core.DEMO else store.needs_setup(PASSWORD)
app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024

@app.before_request
def guard():
    if request.path == "/healthz":
        return
    if LOCKED:
        return Response("Top 10 Scout is almost ready.\n\nOn Render, open this service, go to Environment and add:\n\n" + "\n".join("  " + {"APP_PASSWORD": "APP_PASSWORD    any long password you choose. You will type it to open this tool.", "RENDER_DB_URL": "RENDER_DB_URL   the Internal Database URL from the page of the database top10-scout-db."}[k] for k in LOCKED) + "\n\nSave, wait a minute, and reload this page.", 503, mimetype="text/plain")
    if PASSWORD:
        a = request.authorization
        if not (a and a.password and hmac.compare_digest(a.password.encode(), PASSWORD.encode())):
            return Response("Password needed", 401, {"WWW-Authenticate": 'Basic realm="Top 10 Scout"'})
    elif request.host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
        return Response("Open this tool on localhost", 403)
    if request.method != "GET" and request.headers.get("X-Scout") != "1":
        return Response("Blocked", 403)

@app.after_request
def saved(r):
    if request.method != "GET" and r.status_code < 400:
        store.touch()
    return r

def err(msg, code=400):
    return jsonify(error=msg), code

@app.get("/healthz")
def health(): return "ok"
@app.get("/")
def home(): return send_from_directory("static", "index.html")

configured = core.configured

@app.get("/api/status")
def status():
    s = core.cfg()
    with core.db() as c:
        last = c.execute("SELECT * FROM scans ORDER BY id DESC LIMIT 1").fetchone()
        n = c.execute("SELECT COUNT(*) FROM keywords").fetchone()[0]
        unseen = c.execute("SELECT COUNT(*) FROM alerts WHERE seen=0").fetchone()[0]
        prods = [dict(r) for r in c.execute("SELECT id,name,link FROM products ORDER BY name COLLATE NOCASE")]
    return jsonify(hosted=store.ON, save_error=store.last_error, db_days=store.days_left(), demo=core.DEMO, scan=dict(last) if last else None, keywords=n, unseen=unseen, products=prods, used=core.used_30(s)[0], left=core.left_30(s), pool=int(s["pool"]), pool_left=core.pool_left(s),
                   due=len(core.due_keywords(s)), min_kw=int(s["min_kw"]), cap=int(s["month_cap"]), estimate=core.estimate(s), scan_time=s["scan_time"], auto=s["auto"] == "1" and os.environ.get("PAUSE_AUTO") != "1", ready=configured(s),
                   channels=bool((s["tg_token"] and s["tg_chat"]) or s["webhook"] or (s["smtp_password"] and s["email_to"])))

@app.get("/api/sites")
def sites(): return jsonify(core.sites_view())
@app.get("/api/keywords")
def keywords(): return jsonify(core.keywords_view())
@app.get("/api/keywords/<int:kid>")
def keyword(kid):
    d = core.keyword_detail(kid)
    return jsonify(d) if d else err("Keyword not found", 404)

@app.post("/api/keywords")
def add():
    d = request.get_json(force=True)
    prods, kws = core.parse_add(d.get("products"), d.get("templates"), d.get("keywords"))
    gl, hl, freq = d.get("gl", "us"), d.get("hl", "en"), d.get("freq", "smart")
    if gl not in P.COUNTRIES or freq not in core.FREQ or not re.fullmatch(r"[a-z]{2}", hl):
        return err("Pick a country, a two-letter language and a check frequency")
    if d.get("preview"):
        s = core.cfg(); days = 5 if freq == "smart" else core.FREQ[freq]; per = 30 / days if days else 0
        return jsonify(count=len(kws), products=len(prods), sample=kws[:5], searches=round(len(kws) * per), usd=round(len(kws) * per / 1000 * P.PRICE[s["provider"]], 2))
    if not kws:
        return err("Add at least one product with a keyword pattern, or paste keywords")
    n = core.add_keywords(prods, kws, gl, hl, freq)
    return jsonify(added=n, skipped=len(kws) - n)

@app.post("/api/keywords/bulk")
def bulk():
    d = request.get_json(force=True)
    ids = [(int(i),) for i in d.get("ids", [])]
    with core.db() as c:
        if d.get("action") == "delete":
            c.executemany("DELETE FROM results WHERE snapshot_id IN (SELECT id FROM snapshots WHERE keyword_id=?)", ids)
            c.executemany("DELETE FROM snapshots WHERE keyword_id=?", ids)
            c.executemany("DELETE FROM keywords WHERE id=?", ids)
        elif d.get("action") == "freq" and d.get("freq") in core.FREQ:
            c.executemany("UPDATE keywords SET freq=? WHERE id=?", [(d["freq"], i[0]) for i in ids])
        elif d.get("action") == "star":
            c.executemany("UPDATE keywords SET star=? WHERE id=?", [(int(bool(d.get("on"))), i[0]) for i in ids])
        else:
            return err("Unknown action")
    return jsonify(ok=True)

@app.post("/api/sites/update")
def site_update():
    d = request.get_json(force=True)
    with core.db() as c:
        if d.get("status") in core.STATUSES:
            c.execute("UPDATE sites SET status=? WHERE site=?", (d["status"], d.get("site")))
        elif d.get("kind") in core.KIND_LABEL:
            c.execute("UPDATE sites SET kind=?, source='manual', how=CASE WHEN source='manual' THEN how ELSE 'You set this type' END WHERE site=?", (d["kind"], d.get("site")))
        else:
            return err("Unknown change")
    return jsonify(ok=True)

@app.route("/api/mypages", methods=["GET", "POST"])
def mypages():
    with core.db() as c:
        if request.method == "POST":
            d = request.get_json(force=True)
            if d.get("delete"):
                c.execute("DELETE FROM mypages WHERE id=?", (int(d["delete"]),))
            else:
                pats = [core.bare(l.strip()) for l in (d.get("urls") or "").splitlines() if l.strip()]
                pats = [p for p in pats if "." in p.split("/")[0]]
                bad = [p for p in pats if p in core.PLATFORMS]
                if bad:
                    return err(f"{bad[0]} is the whole platform. Paste the full link of your page instead")
                if not pats:
                    return err("Paste a page link or a domain")
                c.executemany("INSERT OR IGNORE INTO mypages(pattern) VALUES(?)", [(p,) for p in pats])
        rows = [dict(r) for r in c.execute("SELECT * FROM mypages ORDER BY pattern")]
        latest = core.latest_results(c)
    for r in rows:
        r["ranks"] = [dict(keyword=x["keyword"], pos=x["pos"], url=x["url"]) for x in latest if core.is_mine(x["url"], [r["pattern"]])]
    return jsonify(rows)

@app.post("/api/scan")
def scan():
    d = request.get_json(force=True)
    if d.get("stop"):
        core.stop_scan(); return jsonify(ok=True)
    if not configured(core.cfg()):
        return err("Add your SERP API key in Settings first")
    sid, msg = core.start_scan(d.get("ids"), kws=core.due_keywords(core.cfg()) if d.get("due") else None)
    return jsonify(id=sid, note=msg) if sid else err(msg)

@app.get("/api/alerts")
def alerts():
    with core.db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 100")]
        c.execute("UPDATE alerts SET seen=1 WHERE seen=0")
    return jsonify(rows)

@app.route("/api/settings", methods=["GET", "POST"])
def settings():
    if request.method == "POST":
        d = {k: str(v).strip() for k, v in request.get_json(force=True).items() if k in core.DEFAULTS}
        d = {k: v for k, v in d.items() if not (k in core.SECRETS and v == "")}       # blank means keep the saved one
        d = {k: ("" if k in core.SECRETS and v == "-" else v) for k, v in d.items()}  # a single dash removes it
        if d.get("serper_key"):
            k = d["serper_key"] = re.sub(r"(?i)x-api-key|[\s\"':=]", "", d["serper_key"])
            if PASSWORD and hmac.compare_digest(k.encode(), PASSWORD.encode()):
                return err("That is this tool's password, not your Serper key. Your browser may have filled it in. Clear the box and paste the key from serper.dev")
            try:                                                              # one real search, so a wrong key never gets saved
                core.add_usage(1, core.cfg())
                P.serper({"keyword": "canva coupon code", "gl": "us", "hl": "en"}, {"serper_key": k})
            except P.FatalError as e:
                hint = " It looks like a SerpApi key. That is a different company, choose SerpApi above for it." if re.fullmatch(r"[0-9a-f]{64}", k) else " Copy it again from the API key page on serper.dev."
                return err(f"Serper did not accept this key (it has {len(k)} characters and ends in {k[-4:]}), so it was not saved.{hint}" if "credit" not in str(e).split(". Check")[0].lower() else "This Serper account has no searches left, so the key was not saved.")
            except P.ProviderError as e:
                return err(f"Could not check the key right now, so it was not saved. {e}")
        if "scan_time" in d and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", d["scan_time"]): return err("Scan time should look like 08:10")
        for k in ("month_cap", "smtp_port", "min_kw", "pool"):
            if k in d and not (d[k].isdigit() and int(d[k]) > 0): return err({"month_cap": "Monthly search limit", "smtp_port": "SMTP port", "min_kw": "Keywords needed", "pool": "Credits you have"}[k] + " should be a number above 0")
        if "timezone" in d:
            try: core.ZoneInfo(d["timezone"])
            except Exception: return err("Timezone not recognised. Example: Asia/Kolkata")
        if "provider" in d and (d["provider"] not in P.PRICE or d["provider"] == "demo"): return err("Unknown SERP API")
        if d.get("webhook") and not d["webhook"].startswith("https://"): return err("The webhook should start with https://")
        d.pop("pool_mark", None)
        if "pool" in d:
            if int(d["pool"]) == core.pool_left(core.cfg()): d.pop("pool")                   # not touched
            else: d["pool_mark"] = core.total_used()
        core.set_cfg(d)
    s = core.cfg()
    s["pool"] = core.pool_left(s)
    tail = s["serper_key"][-4:]
    return jsonify({k: (bool(v) if k in core.SECRETS else v) for k, v in s.items()} | {"serper_tail": tail})

@app.post("/api/test-ping")
def test_ping():
    r = core.deliver("Test ping", "Pings are working. You will get a message like this when a new site enters the top 10.", core.cfg())
    return jsonify(r) if r else err("No channel is set up yet. Save Telegram, Slack, Discord or email first")

@app.post("/api/telegram-chat")
def tg_chat():
    t = core.cfg()["tg_token"]
    if not t: return err("Save the bot token first")
    try:
        d = requests.get(f"https://api.telegram.org/bot{t}/getUpdates", timeout=15).json()
    except (requests.RequestException, ValueError):
        return err("Could not reach Telegram")
    if not d.get("ok"): return err("Telegram did not accept this token")
    for u in reversed(d.get("result", [])):
        m = u.get("message") or u.get("channel_post") or {}
        if m.get("chat"):
            core.set_cfg({"tg_chat": m["chat"]["id"]}); return jsonify(chat=str(m["chat"]["id"]))
    return err("No message found. Open your bot in Telegram, send it any message, then try again")

@app.get("/api/export.csv")
def export():
    f = io.StringIO(); w = csv.writer(f)
    safe = lambda v: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t")) else v
    w.writerow(["Score", "Site", "Type", "How to get in", "Affiliate link rule", "Your status", "First seen", "Keyword", "Country", "Position", "Ranking URL"])
    for x in core.sites_view():
        if x["live"] and not x["own"]:
            for p in x["pages"]:
                w.writerow([safe(v) for v in (x["score"], x["site"], core.KIND_LABEL[x["kind"]], x["how"], x["rule"], x["status"], time.strftime("%Y-%m-%d", time.localtime(x["first_seen"])), p["keyword"], p["gl"], p["pos"], p["url"])])
    return Response("\ufeff" + f.getvalue(), mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=top10-scout.csv"})

if __name__ == "__main__":
    if HOST not in ("127.0.0.1", "localhost") and not PASSWORD and not LOCKED:
        sys.exit("Set APP_PASSWORD before you open this tool to the internet.")
    if store.ON and not core.DEMO and not LOCKED:
        store.restore(core.DB)
        store.start()
    core.init()
    if not LOCKED:
        core.load_seed(HERE)
    if core.DEMO:
        with core.db() as c: empty = not c.execute("SELECT 1 FROM keywords").fetchone()
        if empty:
            with core.db() as c: c.execute("INSERT OR IGNORE INTO mypages(pattern) VALUES('example-mysite.com')")
            core.add_keywords(*core.parse_add("ExampleMail\nExampleCRM\nExampleDesk\nExampleForms\nExampleHost\nExampleCourses", ["{product} coupon code", "{product} discount code", "{product} review"], ""), "us", "en", "smart")
            for _ in range(2):
                core.start_scan()
                while core._lock.locked(): time.sleep(.1)
    elif not LOCKED:
        threading.Thread(target=core.scheduler, daemon=True).start()
    url = f"http://localhost:{PORT}"
    print(f"\n  Top 10 Scout is running at {url}\n  Keep this window open so the daily check can run. Ctrl+C stops it.\n")
    if HOST in ("127.0.0.1", "localhost") and "--no-browser" not in sys.argv:
        threading.Timer(1, webbrowser.open, [url]).start()
    try:
        from waitress import serve
        serve(app, host=HOST, port=PORT, threads=8, _quiet=True)
    except ImportError:
        app.run(host=HOST, port=PORT, threaded=True)
