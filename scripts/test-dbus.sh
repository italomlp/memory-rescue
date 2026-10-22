#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
timeout 30s dbus-run-session -- env MEMORY_RESCUE_PRIVATE_BUS_TEST=1 mise exec -- cargo test --locked --test dbus -- --ignored --nocapture
