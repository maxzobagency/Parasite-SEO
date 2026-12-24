"""Keeps the data safe on hosts that wipe their files (Render's free plan).

The tool works on its normal local file. After every change a compressed copy goes to a Postgres database,
and on start the latest copy comes back. Used only when SAVE_DB_URL or RENDER_DB_URL is set.
SAVE_DB_URL wins. If it is still empty, the copy in RENDER_DB_URL is moved over, so changing databases loses nothing.
"""
import gzip, os, signal, sqlite3, sys, tempfile, threading, time, traceback

URLS = [u for u in (os.environ.get("SAVE_DB_URL", "").strip(), os.environ.get("RENDER_DB_URL", "").strip()) if u]
FREE_DAYS = 30 if len(URLS) == 1 and URLS[0] == os.environ.get("RENDER_DB_URL", "").strip() else 0
ON = bool(URLS)
last_error, started = "", None
_dirty, _lock, _path = threading.Event(), threading.Lock(), None

def _connect(url):
    import psycopg
    return psycopg.connect(url, connect_timeout=15)

def _read(url):
    with _connect(url) as c:
        c.execute("CREATE TABLE IF NOT EXISTS scout_copy(id int PRIMARY KEY, data bytea NOT NULL, saved timestamptz DEFAULT now(), created timestamptz DEFAULT now())")
        return c.execute("SELECT data, extract(epoch FROM created) FROM scout_copy WHERE id=1").fetchone()

def restore(path):
    """Bring the latest copy back. Stops the tool if the database cannot be read, so an empty file never replaces good data."""
    global _path, started
    _path = path
    for i, url in enumerate(URLS):
        for attempt in range(6):
            try:
                row = _read(url)
                break
            except Exception as e:
                print(f"Database not ready ({type(e).__name__}), trying again", flush=True)
                time.sleep(5)
        else:
            if i == 0:
                sys.exit("Could not open the save database, so the tool did not start. Your data was not touched.")
            print("The old database cannot be read. Starting without it.", flush=True)
            continue
        if i == 0 and row:
            started = float(row[1])
        if row:
            for ext in ("-wal", "-shm"):
                if os.path.exists(path + ext):
                    os.remove(path + ext)
            with open(path, "wb") as f:
                f.write(gzip.decompress(bytes(row[0])))
            print("Your saved data is back." + ("" if i == 0 else " Moved it to the new database."), flush=True)
            if i:
                _dirty.set()
            return

def touch():
    if ON:
        _dirty.set()

def save():
    global last_error, started
    with _lock:
        if not _dirty.is_set():
            return
        _dirty.clear()
        fd, tmp = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            src, dst = sqlite3.connect(_path, timeout=30), sqlite3.connect(tmp)
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE"); dst.close(); src.close()
            with open(tmp, "rb") as f:
                data = gzip.compress(f.read(), 6)
            with _connect(URLS[0]) as c:
                r = c.execute("""INSERT INTO scout_copy(id,data) VALUES(1,%s) ON CONFLICT(id) DO UPDATE SET data=excluded.data, saved=now()
                                 RETURNING extract(epoch FROM created)""", (data,)).fetchone()
            started, last_error = float(r[0]), ""
        except Exception as e:
            _dirty.set()
            last_error = type(e).__name__
            traceback.print_exc()
        finally:
            os.remove(tmp)

def needs_setup(password):
    """On Render nothing opens until the password and the database link are in, so no data can leak or get lost."""
    if not os.environ.get("RENDER"):
        return []
    return [k for k, ok in (("APP_PASSWORD", password), ("RENDER_DB_URL", ON)) if not ok]

def days_left():
    return max(0, round(FREE_DAYS - (time.time() - started) / 86400)) if FREE_DAYS and started else None

def _loop():
    while True:
        _dirty.wait()
        time.sleep(4)                       # collect quick changes into one save
        save()
        time.sleep(20 if last_error else 1)

def start():
    threading.Thread(target=_loop, daemon=True).start()
    def bye(*_):
        save()
        os._exit(0)
    signal.signal(signal.SIGTERM, bye)
