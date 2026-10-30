#!/bin/bash
# Verify why client and dconf service environments must both be checked.
set -euo pipefail
case "${DBUS_SESSION_BUS_ADDRESS:-}" in
 unix:path=/tmp/dbus-*) ;;
 *) echo 'Refusing to run outside a private dbus-run-session bus' >&2; exit 1;;
esac
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/client/.config" "$root/service/.config"
export HOME="$root/service" XDG_CONFIG_HOME="$root/service/.config" GSETTINGS_BACKEND=dconf
dbus-update-activation-environment HOME XDG_CONFIG_HOME GSETTINGS_BACKEND
HOME="$root/client" XDG_CONFIG_HOME="$root/client/.config" gsettings set org.gnome.shell enabled-extensions "['test@invalid']"
client=$(HOME="$root/client" XDG_CONFIG_HOME="$root/client/.config" gsettings get org.gnome.shell enabled-extensions)
service=$(HOME="$root/service" XDG_CONFIG_HOME="$root/service/.config" gsettings get org.gnome.shell enabled-extensions)
[[ "$client" != *test@invalid* && "$service" == *test@invalid* ]]
printf 'Different client and dconf service profiles detected in isolated test.\n'
