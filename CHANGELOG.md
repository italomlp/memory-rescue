# Changelog

## 0.1.2 — release automation and product cleanup

- Removed the preview button, tray action and CLI command. Synthetic recovery fixtures now exist only in tests.
- Added Ubuntu 24.04 GitHub Actions tests, package checks and tag-triggered prereleases with source and SHA256 checksums.
- Derive artifact names from validated package metadata instead of hardcoded versions.

## 0.1.1 — tray and safe recovery preview

- Added a resident status indicator with mode, pause count, disconnection status and Open/Preview/Quit actions.
- Added guarded Quit that persistently disables the caller's automation without abandoning paused applications or affecting other users.
- Added an isolated recovery simulation with paused examples, headroom checks and recovery hysteresis.
- Added real private-bus tray protocol tests and quit-policy regressions.

## 0.1.0 — initial personal trial

- Added Ubuntu memory-pressure observation, scope accounting and configurable policy.
- Added privileged recovery controller, GTK4 dialog and CLI.
- Added opt-in pause and bounded emergency escalation with persistent recovery state.
- Added Debian packaging, guarded complete uninstall and isolated validation scripts.
- Documented implementation decisions, local validation and outstanding acceptance work.

This release is experimental and installs in observation mode. Real pressure acceptance and Ubuntu 24.04 VM validation remain pending.
