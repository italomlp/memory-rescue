#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
timeout 20s dbus-run-session -- env MEMORY_RESCUE_PRIVATE_TRAY_TEST=1 /usr/bin/python3 -m unittest discover -s tests -p test_tray_bus.py -v
