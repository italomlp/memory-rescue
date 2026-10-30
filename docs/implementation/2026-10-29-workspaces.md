# 0.1.4 workspace recovery: implementation ledger

The approved plan covers concise documentation, GNOME workspace recovery, automatic extension setup, reversible removal, and isolated validation. Changes on this branch are not installed or released.

The package now contains the GNOME extension and linked documentation. The frontend publishes recovery state and the Shell verifies its session-bus owner, process and window identity. A read-only Shell status reports whether a recognized recovery window is being managed. The frontend records Shell-owned sticky changes in memory; the extension reloads that state when its policy is replaced. An abrupt Shell crash between changing a window and notifying the frontend remains an untested edge.

The controller stores per-user extension setup intent before mutation, records which memberships were changed, and blocks removal until those memberships are restored. It validates the session account and accepts the default dconf profile only. In-flight setup survives crashes; upgrades retain records and are distinct from removal. The frontend respects later user disabling of the extension. Logged-out users must sign in for restoration; the package operation fails safely when restoration cannot be verified.

GSettings exposes atomic writes to multiple keys but no compare-and-swap on its extension arrays. The frontend detects observed concurrent changes and verifies the result; another settings writer can still race between the final read and write. This limitation must be considered before release. Complete uninstall must never remove an unresolved record.

Local validation so far: Python and Rust checks, isolated GTK and D-Bus tests, in-memory GSettings operations, and isolated Debian install/purge. Synthetic windows passed GNOME 50 Wayland and X11-through-Xwayland tests, including unrelated windows, prior stickiness, forged ownership signals, minimize, workspace switching and policy replacement. This does not establish a native X11 session or a real Shell crash. GNOME 46 tests are configured in the Ubuntu 24.04 CI workflow and remain unverified until that workflow succeeds. No test deliberately exhausts desktop memory.

Remaining: independently review the user-session and package-removal protocol, validate actual installation/removal with active and logged-out users and profile failures, run GNOME 46 CI and native X11 where available, and confirm complete removal of owned artifacts. Do not tag or publish until the acceptance checks pass.
