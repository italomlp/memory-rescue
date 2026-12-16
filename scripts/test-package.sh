#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(/usr/bin/python3 scripts/release-metadata.py)
deb="dist/memory-rescue_${version}_$(dpkg --print-architecture).deb"
dpkg-deb -f "$deb" Depends | grep -Eq '(^|, )gjs(,|$)'
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/var/lib/dpkg" "$root/var/log"
: > "$root/var/lib/dpkg/status"
dpkg --log="$root/var/log/dpkg.log" --root="$root" --force-script-chrootless --force-not-root --force-depends --install "$deb"
test -x "$root/usr/bin/memory-rescue-controller"
test -f "$root/usr/share/dbus-1/system.d/io.github.memoryrescue.Controller.conf"
test -f "$root/usr/share/gnome-shell/extensions/memory-rescue@io.github.memoryrescue/extension.js"
test -f "$root/usr/share/doc/memory-rescue/docs/user-guide.md"
test ! -d "$root/usr/share/doc/memory-rescue/docs/images"
test -f "$root/usr/lib/memory-rescue/locales/en.json"
test -f "$root/usr/lib/memory-rescue/locales/pt_BR.json"
/usr/bin/python3 - "$root/usr/share/doc/memory-rescue" <<'PY'
import re, sys
from pathlib import Path
root = Path(sys.argv[1])
# Verify document links exist in the installed package; README screenshots stay repository-only.
for target in re.findall(r'(?<!!)\[[^\]]*\]\(([^)]+)\)', (root / 'README.md').read_text()):
    if '://' in target or target.startswith('#'):
        continue
    if not (root / target.split('#', 1)[0]).is_file():
        raise SystemExit(f'Missing installed README link: {target}')
PY
mkdir -p "$root/var/lib/memory-rescue"
printf '{}\n' > "$root/var/lib/memory-rescue/state.json"
printf '{}\n' > "$root/var/lib/memory-rescue/events.jsonl"
printf 'keep\n' > "$root/var/lib/unrelated-fixture"
dpkg --log="$root/var/log/dpkg.log" --root="$root" --force-script-chrootless --force-not-root --purge memory-rescue
test ! -e "$root/usr/bin/memory-rescue-controller"
test ! -e "$root/var/lib/memory-rescue"
test -e "$root/var/lib/unrelated-fixture"
for tree in usr etc; do
 if [ -d "$root/$tree" ] && [ -n "$(find "$root/$tree" -iname '*memory*rescue*' -print -quit)" ]; then
  echo 'Unexpected application payload remains after purge' >&2; exit 1
 fi
done
printf 'Isolated dpkg install/purge passed; no host services were changed.\n'
