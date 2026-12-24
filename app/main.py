"""Linkfolio for Windows. Opens the window, sits in the tray and runs the Google checks."""
import os, socket, subprocess, sys, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[1:]
WIN = sys.platform == "win32"
DEMO = "--demo" in ARGS
DATA = os.environ.get("LINKFOLIO_DATA") or os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Linkfolio", "sample" if DEMO else "data")
os.makedirs(os.path.join(DATA, "backups"), exist_ok=True)
if sys.stdout is None or WIN:                         # a windowed program has no console
    try:
        if os.path.getsize(os.path.join(DATA, "log.txt")) > 2_000_000: os.remove(os.path.join(DATA, "log.txt"))
    except OSError:
        pass
    sys.stdout = sys.stderr = open(os.path.join(DATA, "log.txt"), "a", encoding="utf-8", buffering=1)
sys.path.insert(0, HERE)

def call(port, path):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=b"{}", headers={"X-App": "1", "Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=3).status == 200

def already_running():
    try:
        with open(os.path.join(DATA, "port")) as f:
            return call(int(f.read()), "/api/show")
    except Exception:
        return False

if already_running():
    sys.exit(0)

import core, library, server
import waitress

library.DATA, core.DB, core.DEMO = DATA, os.path.join(DATA, "linkfolio.db"), DEMO
RUN, NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "Linkfolio"

def autostart_get():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return bool(winreg.QueryValueEx(k, NAME)[0])
    except OSError:
        return False

def autostart_set(on):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, f'"{sys.executable}" "{os.path.join(HERE, "main.py")}" --background')
        else:
            try: winreg.DeleteValue(k, NAME)
            except OSError: pass

def start_server():
    for port in (47821, 47822, 47823, 0):
        s = socket.socket()
        try:
            if WIN: s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            s.bind(("127.0.0.1", port)); s.listen(64)
            break
        except OSError:
            s.close()
    port = s.getsockname()[1]
    threading.Thread(target=waitress.serve, args=(server.app,), kwargs=dict(sockets=[s], threads=12, _quiet=True), daemon=True).start()
    with open(os.path.join(DATA, "port"), "w") as f:
        f.write(str(port))
    return port

def has_webview2():
    import winreg
    key = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root, base in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"), (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"), (winreg.HKEY_CURRENT_USER, "Software")):
        try:
            with winreg.OpenKey(root, base + "\\" + key) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"): return True
        except OSError:
            pass
    return False

class Shell:
    """The window and the tray icon."""
    window = tray = None
    quitting = False

    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}/"

    def show(self, *_):
        if self.window:
            self.window.show(); self.window.restore()
        else:
            self.browser()

    def browser(self):
        """No WebView2 on this PC: use an Edge app window, or the normal browser."""
        for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
            edge = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(edge):
                subprocess.Popen([edge, f"--app={self.url}", "--window-size=1360,860"]); return
        import webbrowser; webbrowser.open(self.url)

    def quit(self, *_):
        self.quitting = True
        core.stop_scan()
        if self.tray: self.tray.stop()
        if self.window: self.window.destroy()
        threading.Timer(3, lambda: os._exit(0)).start()

    def closing(self):
        if self.quitting or not self.tray:
            return True
        self.window.hide()                            # keeps checking from the tray
        s = core.cfg()
        if not s.get("tray_told"):
            core.set_cfg({"tray_told": "1"}); self.notify("Linkfolio is still running", "It checks Google from the tray, next to the clock. Right-click the icon there to quit.")
        return False

    def notify(self, title, body):
        if self.tray: self.tray.notify(body or " ", title[:63])

    def make_tray(self):
        import pystray
        from PIL import Image
        m = pystray.MenuItem
        self.tray = pystray.Icon("Linkfolio", Image.open(os.path.join(HERE, "linkfolio.ico")), "Linkfolio", pystray.Menu(m("Open Linkfolio", self.show, default=True), m("Quit", self.quit)))
        self.tray.run_detached()

    def run(self, hidden):
        if WIN:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Linkfolio.App")
        try:
            self.make_tray()
        except Exception as e:
            print("tray:", type(e).__name__, e)
        core.notify = self.notify
        server.hooks.update(show=self.show)
        if WIN: server.hooks.update(autostart_get=autostart_get, autostart_set=autostart_set)
        try:
            if WIN and not has_webview2(): raise RuntimeError("WebView2 not found")
            import webview
            webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
            small = False
            if WIN:                                   # fill small laptop screens
                import ctypes
                u = ctypes.windll.user32
                try: scale = u.GetDpiForSystem() / 96
                except AttributeError: scale = 1
                small = u.GetSystemMetrics(0) / scale < 1500 or u.GetSystemMetrics(1) / scale < 900
            self.window = webview.create_window("Linkfolio", self.url, width=1360, height=860, min_size=(960, 600), maximized=small, hidden=hidden, text_select=True, background_color="#EFF3EC")
            self.window.events.closing += self.closing
            webview.start(private_mode=False, storage_path=os.path.join(DATA, "window"), icon=os.path.join(HERE, "linkfolio.ico"), **({"gui": "edgechromium"} if WIN else {}))
            if self.quitting or self.tray is None: os._exit(0)
        except Exception as e:
            print("window:", type(e).__name__, e)
            self.window = None
            if not hidden: self.browser()
        while not self.quitting:                      # the tray keeps the app alive
            time.sleep(1)

def main():
    core.init()
    n = library.seed(os.path.join(HERE, "seed.json.gz"))
    if n: print(f"{n} programs loaded")
    library.daily_backup()
    port = start_server()
    print("ready on", port)
    if not DEMO:
        threading.Thread(target=core.scheduler, daemon=True).start()
    if "--serve" in ARGS:
        while True: time.sleep(60)
    Shell(port).run("--background" in ARGS)

if __name__ == "__main__":
    main()
