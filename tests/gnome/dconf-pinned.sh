#!/bin/bash
set -euo pipefail
umask 077
case "${DBUS_SESSION_BUS_ADDRESS:-}" in
 unix:path=/tmp/dbus-*) ;;
 *) echo 'Refusing to run outside a private dbus-run-session bus' >&2; exit 1;;
esac
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/.config"
export HOME="$root" XDG_CONFIG_HOME="$root/.config" GSETTINGS_BACKEND=dconf
dbus-update-activation-environment HOME XDG_CONFIG_HOME GSETTINGS_BACKEND
/usr/bin/python3 "$(dirname "$0")/dconf-pinned.py"
