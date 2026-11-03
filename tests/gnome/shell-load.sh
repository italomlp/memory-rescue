#!/bin/bash
# Runs inside a throwaway private D-Bus session with a private home and settings.
set -euo pipefail
case "${DBUS_SESSION_BUS_ADDRESS:-}" in
 unix:path=/tmp/dbus-*) ;;
 *) echo 'Refusing to run outside a private dbus-run-session bus' >&2; exit 1;;
esac
repo=$(cd "$(dirname "$0")/../.." && pwd)
runtime=$(mktemp -d)
cleanup() {
  if [ -n "${shell_pid:-}" ]; then kill "$shell_pid" 2>/dev/null || true; wait "$shell_pid" 2>/dev/null || true; fi
  if mountpoint -q "$runtime/run/doc" 2>/dev/null; then
    fusermount3 -uz "$runtime/run/doc" 2>/dev/null || true
  fi
  rm -rf "$runtime"
}
trap cleanup EXIT
chmod 700 "$runtime"
export XDG_RUNTIME_DIR="$runtime/run" XDG_CONFIG_HOME="$runtime/config" XDG_DATA_HOME="$runtime/data" XDG_CACHE_HOME="$runtime/cache" HOME="$runtime/home" GSETTINGS_BACKEND=memory XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_TYPE=wayland
mkdir -p "$XDG_RUNTIME_DIR" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME/gnome-shell/extensions" "$XDG_CACHE_HOME" "$HOME"
chmod 700 "$XDG_RUNTIME_DIR"
cp -a "$repo/gnome-extension" "$XDG_DATA_HOME/gnome-shell/extensions/memory-rescue@io.github.memoryrescue"
cp -a "$repo/tests/gnome/shell-probe" "$XDG_DATA_HOME/gnome-shell/extensions/memory-rescue-probe@tests.invalid"
if [ "${MEMORY_RESCUE_SHELL_BACKEND:-wayland}" = x11 ]; then
 export XDG_SESSION_TYPE=x11 GDK_BACKEND=x11
 gnome-shell --x11 >"$runtime/shell.log" 2>&1 & shell_pid=$!
else
 gnome-shell --headless --wayland --virtual-monitor=1024x768 >"$runtime/shell.log" 2>&1 & shell_pid=$!
fi
if [ "${MEMORY_RESCUE_SHELL_BACKEND:-wayland}" = x11 ]; then
 dbus-update-activation-environment HOME XDG_RUNTIME_DIR XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME GSETTINGS_BACKEND XDG_CURRENT_DESKTOP XDG_SESSION_TYPE DISPLAY XAUTHORITY
else
 export WAYLAND_DISPLAY=wayland-0
 for i in $(seq 1 50); do
  [ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ] && break
  if ! kill -0 "$shell_pid" 2>/dev/null; then cat "$runtime/shell.log" >&2; exit 1; fi
  sleep .2
 done
 dbus-update-activation-environment HOME XDG_RUNTIME_DIR XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME GSETTINGS_BACKEND XDG_CURRENT_DESKTOP XDG_SESSION_TYPE WAYLAND_DISPLAY
fi
for i in $(seq 1 50); do
 if gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.ListExtensions >"$runtime/list" 2>/dev/null && grep -q 'memory-rescue@io.github.memoryrescue' "$runtime/list"; then break; fi
 if ! kill -0 "$shell_pid" 2>/dev/null; then cat "$runtime/shell.log" >&2; exit 1; fi
 sleep .2
done
if ! grep -q 'memory-rescue@io.github.memoryrescue' "$runtime/list"; then cat "$runtime/shell.log" >&2; echo 'Extension not discovered' >&2; exit 1; fi
gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.EnableExtension 'memory-rescue@io.github.memoryrescue'
for i in $(seq 1 100); do
 result=$(gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.GetExtensionInfo 'memory-rescue@io.github.memoryrescue')
 if [[ "$result" == *"'state': <1.0>"* ]]; then
   echo 'Extension loaded in isolated GNOME Shell'
   PYTHONPATH="$repo/frontend" /usr/bin/python3 -c 'import time; from workspace import read_integration_status
for attempt in range(30):
 status=read_integration_status()
 if status[0] and status[1] and status[1].split(".")[0] in ("46", "50") and status[2] == 1: break
 time.sleep(1)
else: raise AssertionError(status)'
   gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.EnableExtension 'memory-rescue-probe@tests.invalid'
   probe_ready=false
   for attempt in $(seq 1 30); do
     probe=$(gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.GetExtensionInfo 'memory-rescue-probe@tests.invalid')
     if [[ "$probe" == *"'state': <1.0>"* ]]; then probe_ready=true; break; fi
     sleep .2
   done
   if [ "$probe_ready" != true ]; then printf 'Test probe did not load: %s\n' "$probe" >&2; exit 1; fi
   if [ "${MEMORY_RESCUE_SHELL_BACKEND:-wayland}" != x11 ]; then export WAYLAND_DISPLAY=wayland-0; fi
   export MEMORY_RESCUE_TEST_SHELL_PID="$shell_pid"
   if [ "${MEMORY_RESCUE_TEST_BACKEND:-wayland}" = x11 ]; then
     export GDK_BACKEND=x11
     if [ "${MEMORY_RESCUE_SHELL_BACKEND:-wayland}" != x11 ]; then
       DISPLAY=$(sed -n 's/.*Using public X11 display \(:[0-9]*\).*/\1/p' "$runtime/shell.log" | head -1)
       test -n "$DISPLAY"
       export DISPLAY
       XAUTHORITY=$(find "$XDG_RUNTIME_DIR" -maxdepth 1 -name '.mutter-Xwaylandauth.*' -print -quit)
       test -n "$XAUTHORITY"
       export XAUTHORITY
     fi
   else
     export GDK_BACKEND=wayland
   fi
   /usr/bin/python3 "$repo/tests/gnome/integration.py" || { cat "$runtime/shell.log" >&2; exit 1; }
   exit 0
 fi
 if (( i % 10 == 0 )); then
   gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions --method org.gnome.Shell.Extensions.EnableExtension 'memory-rescue@io.github.memoryrescue' >/dev/null || true
 fi
 sleep .2
done
printf '%s\n' "$result" >&2
cat "$runtime/shell.log" >&2
exit 1
