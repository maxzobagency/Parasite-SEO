"""The local web server behind the window. It listens on this computer only."""
import os, re, subprocess, sys
import requests
from flask import Flask, Response, abort, jsonify, request, send_file, send_from_directory
import core, library
import providers as P

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024
hooks = {}          # filled by main.py: show, autostart_get, autostart_set

@app.before_request
def guard():
    if request.host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost"):
        abort(403)
    if request.method != "GET" and request.headers.get("X-App") != "1":
        abort(403)

@app.errorhandler(ValueError)
def bad(e):
    return jsonify(error=str(e)), 400

@app.errorhandler(Exception)
def crash(e):
    if hasattr(e, "code"):
        return e
    import traceback; traceback.print_exc()
    return jsonify(error=f"Something went wrong ({type(e).__name__}). Your data is safe. Try again."), 500

def body():
    return request.get_json(force=True)

@app.get("/")
def home(): return send_from_directory(os.path.join(HERE, "ui"), "index.html")
@app.get("/ui/<path:f>")
def ui(f): return send_from_directory(os.path.join(HERE, "ui"), f)

@app.get("/icon")
def icon():
    f = library.icon(request.args.get("d", ""))
    if not f:
        return Response(status=404, headers={"Cache-Control": "max-age=600"})
    return send_file(f, mimetype="image/png", max_age=604800)

@app.get("/api/state")
def state():
    s = core.cfg()
    with core.db() as c:
        last = c.execute("SELECT * FROM scans ORDER BY id DESC LIMIT 1").fetchone()
        q = lambda sql: c.execute(sql).fetchone()[0]
        n = dict(keywords=q("SELECT COUNT(*) FROM keywords"), starred=q("SELECT COUNT(*) FROM keywords WHERE star=1"), checked=q("SELECT COUNT(*) FROM keywords WHERE last_scan IS NOT NULL"),
                 starred_new=q("SELECT COUNT(*) FROM keywords WHERE star=1 AND last_scan IS NULL"), unseen=q("SELECT COUNT(*) FROM alerts WHERE seen=0"))
    return jsonify(demo=core.DEMO, scan=dict(last) if last else None, **n, due=len(core.due_keywords(s)), used=core.used_30(s)[0], cap=int(s["month_cap"]), left=core.left_30(s), pool_left=core.pool_left(s),
                   estimate=core.estimate(s)["searches"], ready=core.configured(s), auto=s["auto"] == "1", theme=s["theme"], min_kw=int(s["min_kw"]))

@app.get("/api/today")
def today(): return jsonify(library.today())
@app.get("/api/programs")
def programs(): return jsonify(library.programs_view())
@app.get("/api/program/<int:pid>")
def program(pid): return jsonify(library.program(pid) or abort(404))
@app.get("/api/sites")
def sites():
    full = request.args.get("site")
    v = [x for x in core.sites_view() if x["live"]]
    if full:
        x = next((x for x in v if x["site"] == full), None)
        return jsonify(library.site_card(x, True) if x else abort(404))
    return jsonify([library.site_card(x) for x in v])
@app.get("/api/pages")
def pages(): return jsonify(library.pages_view())
@app.get("/api/brief")
def brief(): return jsonify(text=library.brief(int(request.args["keyword"]), request.args.get("site", "")))

@app.post("/api/program")
def program_save():
    library.save_program(body()); return jsonify(ok=True)
@app.post("/api/add")
def add():
    d = body()
    gl = d.get("gl", "us") if d.get("gl", "us") in P.COUNTRIES else "us"
    return jsonify(library.add_programs(d.get("text"), d.get("patterns"), d.get("own"), gl, bool(d.get("dry"))))
@app.post("/api/keyword")
def keyword():
    d = body()
    if d.get("delete"):
        library.drop_keyword(int(d["delete"])); return jsonify(ok=True)
    if d.get("freq") in core.FREQ:
        with core.db() as c: c.execute("UPDATE keywords SET freq=? WHERE id=?", (d["freq"], int(d["id"])))
        return jsonify(ok=True)
    return jsonify(added=library.add_keyword(int(d["program"]), d.get("text"), d.get("gl", "us")))
@app.post("/api/site")
def site():
    d = body()
    with core.db() as c:
        if d.get("status") in core.STATUSES:
            c.execute("UPDATE sites SET status=? WHERE site=?", (d["status"], d["site"]))
        elif d.get("kind") in core.KIND_LABEL:
            c.execute("UPDATE sites SET kind=?, how=CASE WHEN source='manual' THEN how ELSE 'You set this type' END, source='manual' WHERE site=?", (d["kind"], d["site"]))
    return jsonify(ok=True)
@app.post("/api/page")
def page():
    d = body()
    if d.get("delete"):
        with core.db() as c: c.execute("DELETE FROM pages WHERE id=?", (int(d["delete"]),))
    else:
        library.add_page(d.get("url"), d.get("program"), d.get("keyword"))
    return jsonify(ok=True)
@app.post("/api/skip")
def skip():
    d = body()
    with core.db() as c:
        c.execute("INSERT OR REPLACE INTO skips VALUES(?,?,?)", (int(d["keyword"]), d["site"], core.time.time() + 30 * 86400))
    return jsonify(ok=True)

@app.post("/api/scan")
def scan():
    d = body()
    if d.get("stop"):
        core.stop_scan(); return jsonify(ok=True)
    s = core.cfg()
    if not core.configured(s):
        raise ValueError("Add your Serper key in Settings first")
    kw = None
    if d.get("scope") == "due":
        kw = core.due_keywords(s)
    elif d.get("scope") == "mine":
        with core.db() as c: kw = [dict(r) for r in c.execute("SELECT * FROM keywords WHERE star=1 ORDER BY COALESCE(last_scan,0), id")]
    elif d.get("scope") == "new":
        with core.db() as c: kw = [dict(r) for r in c.execute("SELECT * FROM keywords WHERE last_scan IS NULL ORDER BY star DESC, id")]
    sid, msg = core.start_scan(d.get("ids"), kws=kw)
    if not sid:
        raise ValueError(msg)
    return jsonify(id=sid, note=msg)

@app.get("/api/pings")
def pings():
    with core.db() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT 60")]
        c.execute("UPDATE alerts SET seen=1 WHERE seen=0")
    return jsonify(rows)

def check_key(k):
    k = re.sub(r"(?i)x-api-key|[\s\"':=]", "", k)
    try:                                             # one real search, so a wrong key is never saved
        core.add_usage(1, core.cfg())
        P.serper({"keyword": "canva coupon code", "gl": "us", "hl": "en"}, {"serper_key": k})
    except P.FatalError as e:
        if "credit" in str(e).split(". Check")[0].lower():
            raise ValueError("This Serper account has no searches left, so the key was not saved.")
        raise ValueError(f"Serper did not accept this key. It has {len(k)} characters and ends in {k[-4:]}. " +
                         ("It looks like a SerpApi key, which is a different company. Pick SerpApi in the list above." if re.fullmatch(r"[0-9a-f]{64}", k) else "Copy it again from the API key page on serper.dev."))
    except P.ProviderError as e:
        raise ValueError(f"Could not check the key right now, so it was not saved. {e}.")
    return k

@app.route("/api/settings", methods=["GET", "POST"])
def settings():
    if request.method == "POST":
        raw = body()
        d = {k: str(v).strip() for k, v in raw.items() if k in core.DEFAULTS and k != "pool_mark"}
        d = {k: ("" if k in core.SECRETS and v == "-" else v) for k, v in d.items() if not (k in core.SECRETS and v == "")}
        for k, n in (("month_cap", "Monthly limit"), ("min_kw", "Number of keywords"), ("pool", "Searches left")):
            if k in d and not (d[k].isdigit() and int(d[k]) > 0): raise ValueError(f"{n} should be a number above 0")
        if "provider" in d and (d["provider"] not in P.PRICE or d["provider"] == "demo"): raise ValueError("Pick a search data source")
        if d.get("webhook") and not d["webhook"].startswith("https://"): raise ValueError("The webhook should start with https://")
        if d.get("serper_key"): d["serper_key"] = check_key(d["serper_key"])
        if "pool" in d:
            if int(d["pool"]) == core.pool_left(core.cfg()): d.pop("pool")
            else: d["pool_mark"] = core.total_used()
        if "autostart" in raw and hooks.get("autostart_set"): hooks["autostart_set"](bool(raw["autostart"]))
        core.set_cfg(d)
    s = core.cfg(); tail = s["serper_key"][-4:]
    s["pool"] = core.pool_left(s)
    return jsonify({k: (bool(v) if k in core.SECRETS else v) for k, v in s.items()} | dict(serper_tail=tail, autostart=hooks["autostart_get"]() if hooks.get("autostart_get") else None, folder=library.DATA))

@app.post("/api/test-ping")
def test_ping():
    r = core.deliver("Test from Linkfolio", "Pings work. You get one like this when a new site starts ranking.", core.cfg())
    if not r: raise ValueError("Turn on Windows notifications or connect Telegram first")
    return jsonify(r)

@app.post("/api/telegram-chat")
def tg_chat():
    t = core.cfg()["tg_token"]
    if not t: raise ValueError("Save the bot token first")
    try:
        d = requests.get(f"https://api.telegram.org/bot{t}/getUpdates", timeout=15).json()
    except (requests.RequestException, ValueError):
        raise ValueError("Could not reach Telegram")
    if not d.get("ok"): raise ValueError("Telegram did not accept this token")
    for u in reversed(d.get("result", [])):
        m = u.get("message") or u.get("channel_post") or {}
        if m.get("chat"):
            core.set_cfg({"tg_chat": m["chat"]["id"]}); return jsonify(chat=str(m["chat"]["id"]))
    raise ValueError("No message found. Send your bot any message in Telegram, then try again")

@app.post("/api/file")
def files():
    what = body().get("do")
    if what == "folder":
        if sys.platform == "win32": os.startfile(library.DATA)
        return jsonify(ok=True)
    f = {"backup": library.save_backup, "csv": library.export_csv}[what]()
    if sys.platform == "win32": subprocess.Popen(["explorer", "/select,", f])
    return jsonify(name=os.path.basename(f))

@app.post("/api/restore")
def restore():
    return jsonify(text=library.restore(request.files["file"].read()))

@app.post("/api/show")
def show():
    if hooks.get("show"): hooks["show"]()
    return jsonify(ok=True)
