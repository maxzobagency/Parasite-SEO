#!/usr/bin/env bash
# Linkfolio.zip: plain code + setup. Usage: win/make_zip.sh OUT.zip [seed.json.gz]
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); T=$(mktemp -d); O=$(realpath -m "$1"); mkdir -p "$T/Linkfolio/app"
cp -r "$R"/app/*.py "$R"/app/ui "$R"/app/linkfolio.ico "$T/Linkfolio/app/"
[ -n "${2:-}" ] && cp "$2" "$T/Linkfolio/app/seed.json.gz"
cp "$R/win/Setup Linkfolio.cmd" "$R/win/setup.py" "$R/win/requirements.txt" "$T/Linkfolio/"
rm -f "$O"; cd "$T"; zip -qr "$O" Linkfolio; ls -la "$O"
