#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
timeout 30s xvfb-run -a dbus-run-session -- env GSK_RENDERER=cairo GTK_A11Y=none GIO_USE_VFS=local /usr/bin/python3 tests/gtk_smoke.py
