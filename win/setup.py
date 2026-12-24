"""Installs Linkfolio for this Windows user. No admin rights needed. Your data is kept on reinstall and uninstall."""
import os, shutil, subprocess, sys, time, venv, winreg

HERE = os.path.dirname(os.path.abspath(__file__))
DEST = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "Linkfolio")
APP, ENV = os.path.join(DEST, "app"), os.path.join(DEST, "env")
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Linkfolio"

def powershell(script, **env):
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, env={**os.environ, **env})

def stop_running():
    # only processes started from Linkfolio's own folder
    powershell("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($env:LF_MAIN) }"
               " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }", LF_MAIN=os.path.join(APP, "main.py"))
    time.sleep(1)

def shortcuts():
    powershell("$s = New-Object -ComObject WScript.Shell; foreach ($d in 'Desktop','Programs') {"
               " $l = $s.CreateShortcut((Join-Path $s.SpecialFolders.Item($d) 'Linkfolio.lnk'));"
               " $l.TargetPath = $env:LF_EXE; $l.Arguments = '\"' + $env:LF_MAIN + '\"'; $l.WorkingDirectory = $env:LF_DEST; $l.IconLocation = $env:LF_ICO; $l.Save() }",
               LF_EXE=os.path.join(ENV, "Scripts", "pythonw.exe"), LF_MAIN=os.path.join(APP, "main.py"), LF_DEST=DEST, LF_ICO=os.path.join(APP, "linkfolio.ico"))

def uninstall():
    stop_running()
    powershell("$s = New-Object -ComObject WScript.Shell; foreach ($d in 'Desktop','Programs') { Remove-Item (Join-Path $s.SpecialFolders.Item($d) 'Linkfolio.lnk') -ErrorAction SilentlyContinue }")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k: winreg.DeleteValue(k, "Linkfolio")
    except OSError: pass
    try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL)
    except OSError: pass
    shutil.rmtree(APP, ignore_errors=True); shutil.rmtree(ENV, ignore_errors=True)
    print("\n  Linkfolio is removed. Your data is still in", os.path.join(os.environ["LOCALAPPDATA"], "Linkfolio"))

def install():
    print("  1 of 3  Copying the app"); os.makedirs(DEST, exist_ok=True); stop_running()
    shutil.rmtree(APP, ignore_errors=True); shutil.copytree(os.path.join(HERE, "app"), APP)
    shutil.copy(os.path.join(HERE, "setup.py"), DEST)
    print("  2 of 3  Downloading what it needs. This takes a minute or two")
    venv.create(ENV, with_pip=True, clear=True)
    subprocess.run([os.path.join(ENV, "Scripts", "python.exe"), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", os.path.join(HERE, "requirements.txt")], check=True)
    print("  3 of 3  Adding it to your desktop and Start menu"); shortcuts()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as k:
        for n, v in (("DisplayName", "Linkfolio"), ("DisplayVersion", "1.0"), ("DisplayIcon", os.path.join(APP, "linkfolio.ico")),
                     ("UninstallString", f'"{sys._base_executable}" "{os.path.join(DEST, "setup.py")}" --uninstall')): winreg.SetValueEx(k, n, 0, winreg.REG_SZ, v)
    if not os.environ.get("LF_TEST"): subprocess.Popen([os.path.join(ENV, "Scripts", "pythonw.exe"), os.path.join(APP, "main.py")])
    print("\n  Done. Linkfolio is on your desktop. You can delete this setup folder now.")

if __name__ == "__main__":
    try:
        uninstall() if "--uninstall" in sys.argv else install()
    except subprocess.CalledProcessError as e:
        print("\n  Setup stopped at:", os.path.basename(str(e.cmd[0])), "- check your internet connection and open Setup Linkfolio again."); sys.exit(1)
