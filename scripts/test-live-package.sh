#!/bin/bash
# Only for a fresh, disposable GitHub-hosted runner; this installs the package.
set -euo pipefail
if [ "${GITHUB_ACTIONS:-}" != true ] || [ "${RUNNER_ENVIRONMENT:-}" != github-hosted ] || [ "$(id -u)" != 0 ]; then
 echo 'Refusing live package test outside a root GitHub-hosted runner' >&2; exit 1
fi
if dpkg-query -W -f='${Status}' memory-rescue 2>/dev/null | grep -q 'install ok installed'; then
 echo 'Refusing to replace an existing Memory Rescue installation' >&2; exit 1
fi
cd "$(dirname "$0")/.."
version=$(/usr/bin/python3 scripts/release-metadata.py)
apt-get install -y "./dist/memory-rescue_${version}_$(dpkg --print-architecture).deb"
systemctl stop memory-rescue-controller.service
cat > /var/lib/memory-rescue/state.json <<'JSON'
{"extension_records":{"424242":{"uid":424242,"username":"offline-test","home":"/home/offline-test","config_home":"/home/offline-test/.config","profile":"user","enabled":false,"disabled":false,"changed_enabled":true,"changed_disabled":false,"db_dir_dev":1,"db_dir_ino":1,"owner_pid":0,"owner_start":0,"inflight":false,"abort_allowed":false}}}
JSON
if dpkg --purge memory-rescue > /tmp/memory-rescue-purge-test.log 2>&1; then
 echo 'Purge unexpectedly accepted an unrestored offline-user record' >&2; exit 1
fi
grep -q '424242' /tmp/memory-rescue-purge-test.log
grep -q '424242' /var/lib/memory-rescue/state.json
printf '{}\n' > /var/lib/memory-rescue/state.json
dpkg --purge memory-rescue
test ! -e /var/lib/memory-rescue
test ! -e /usr/bin/memory-rescue-controller
test ! -e /usr/share/gnome-shell/extensions/memory-rescue@io.github.memoryrescue
echo 'Live package guard and purge passed on disposable runner.'
