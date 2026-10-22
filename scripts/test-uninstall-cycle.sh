#!/bin/bash
# Root-only verification: remove Memory Rescue completely, verify its manifest,
# then reinstall the tested package in observation mode. No other package is removed.
set -euo pipefail
(( EUID == 0 )) || { echo 'Administrator authentication required' >&2; exit 1; }
cd "$(dirname "$0")/.."
version=$(/usr/bin/python3 scripts/release-metadata.py)
deb="$PWD/dist/memory-rescue_${version}_$(dpkg --print-architecture).deb"
test -f "$deb"
/usr/bin/apt-get install -y --reinstall "$deb"
manifest=$(mktemp)
trap 'rm -f "$manifest"' EXIT
cat /usr/share/doc/memory-rescue/installed-files.txt > "$manifest"
/usr/bin/memory-rescue-controller --uninstall
while read -r path; do
 if [[ -e "/$path" || -L "/$path" ]]; then echo "Residual package file: /$path" >&2; exit 1; fi
done < "$manifest"
for path in /var/lib/memory-rescue /usr/lib/memory-rescue /usr/share/doc/memory-rescue /etc/systemd/system/multi-user.target.wants/memory-rescue-controller.service; do
 [[ ! -e "$path" && ! -L "$path" ]] || { echo "Residual artifact: $path" >&2; exit 1; }
done
if systemctl is-active --quiet memory-rescue-controller.service; then echo 'Controller remained active' >&2; exit 1; fi
if systemctl is-active --quiet memoryrescue.slice; then echo 'Infrastructure slice remained active' >&2; exit 1; fi
[[ ! -d /sys/fs/cgroup/memoryrescue.slice ]] || { echo 'Infrastructure cgroup remains' >&2; exit 1; }
printf 'HOST UNINSTALL CHECK PASSED: package manifest, runtime state, service and boot link removed.\n'
/usr/bin/apt-get install -y "$deb"
printf 'REINSTALL COMPLETE: observer defaults restored.\n'
