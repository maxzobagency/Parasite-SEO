#!/usr/bin/env bash
# Builds Linkfolio-Setup.exe on Linux. Needs: makensis, node, python3, zstd, unzip. Usage: build/build.sh [seed.json.gz]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd); W=${WORK:-/tmp/lfbuild}; OUT=$W/app; SEED=${1:-}
rm -rf "$OUT"; mkdir -p "$W" "$OUT"; cd "$W"
if [ ! -x "$W/mm/bin/micromamba" ]; then
python3 - <<'P'
import json,urllib.request as u
b='https://conda.anaconda.org/conda-forge/linux-64/'
r=json.load(u.urlopen(b+'current_repodata.json'))
k=max((v['timestamp'],k) for k,v in r['packages'].items() if v['name']=='micromamba')[1]
u.urlretrieve(b+k,'mm.tar.bz2')
P
mkdir -p mm; tar xjf mm.tar.bz2 -C mm; fi
[ -f "$W/winpy/python.exe" ] || ./mm/bin/micromamba create -y -q --platform win-64 -r "$W/mmr" -p "$W/winpy" -c conda-forge --override-channels python=3.12
cp -r winpy/. "$OUT/"
cp "$OUT"/Library/bin/*.dll "$OUT/" 2>/dev/null || true
cd "$OUT"
rm -rf Tools include libs lib bin Library Scripts conda-meta share etc tcl python.pdb Lib/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3,venv,pydoc_data} Lib/site-packages/* DLLs/{_tkinter,tcl*,tk*,_test*}* tcl*.dll tk*.dll
find . -name '*.pdb' -delete; find . -name __pycache__ -type d -prune -exec rm -rf {} +
P="python3 -m pip install -q --no-compile --target Lib/site-packages --upgrade --disable-pip-version-check --root-user-action=ignore"
$P --platform win_amd64 --python-version 3.12 --implementation cp --only-binary=:all: flask waitress requests pillow pythonnet bottle typing_extensions six
$P --no-deps pywebview pystray proxy_tools
rm -rf Lib/site-packages/bin lib bin
find Lib/site-packages -name __pycache__ -type d -prune -exec rm -rf {} +
mkdir app; cp -r "$ROOT"/app/*.py "$ROOT"/app/ui "$ROOT"/app/linkfolio.ico app/
[ -n "$SEED" ] && cp "$SEED" app/seed.json.gz
# started without arguments, for example from a pinned taskbar icon: open the app
cat > Lib/site-packages/sitecustomize.py <<'P'
import os, sys
if os.path.basename(sys.executable).lower() == "linkfolio.exe" and len(sys.orig_argv) == 1:
    import subprocess
    subprocess.Popen([sys.executable, os.path.join(os.path.dirname(sys.executable), "app", "main.py")])
    os._exit(0)
P
cd "$W"; [ -d node_modules/resedit ] || npm i --silent --no-fund --no-audit resedit@2 >/dev/null
cat > icon.mjs <<'J'
import * as R from 'resedit'; import fs from 'fs';
const [,,src,dst,ico]=process.argv; const exe=R.NtExecutable.from(fs.readFileSync(src),{ignoreCert:true}), res=R.NtExecutableResource.from(exe);
const icons=R.Data.IconFile.from(fs.readFileSync(ico)).icons.map(i=>i.data), g=R.Resource.IconGroupEntry.fromEntries(res.entries);
for(const e of g.length?g:[{id:1,lang:1033}]) R.Resource.IconGroupEntry.replaceIconsForResource(res.entries,e.id,e.lang,icons);
const v=R.Resource.VersionInfo.fromEntries(res.entries)[0]; if(v){for(const l of v.getAllLanguagesForStringValues()) v.setStringValues(l,{FileDescription:'Linkfolio',ProductName:'Linkfolio',CompanyName:'Aman Jha',OriginalFilename:'Linkfolio.exe',InternalName:'Linkfolio',LegalCopyright:''}); v.outputToResourceEntries(res.entries)}
res.outputResource(exe); fs.writeFileSync(dst,Buffer.from(exe.generate()));
J
node icon.mjs "$OUT/pythonw.exe" "$OUT/Linkfolio.exe" "$ROOT/app/linkfolio.ico"
rm -f "$OUT/pythonw.exe"
du -sh "$OUT"
makensis -V2 -DSRC="$OUT" -DICO="$ROOT/app/linkfolio.ico" -DOUTFILE="$W/Linkfolio-Setup.exe" "$ROOT/build/setup.nsi"
ls -la "$W/Linkfolio-Setup.exe"
