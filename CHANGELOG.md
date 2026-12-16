# Changelog

## 0.2.1

- Scope `quit_at` per user in controller status responses and prune stale entries after scopes exit.
- Harden the unprivileged native Quit helper with process start-time verification, resource limits (`RLIMIT_AS`, `RLIMIT_NOFILE`, `RLIMIT_CORE`, `RLIMIT_FSIZE`), `PR_SET_DUMPABLE=0`, and bounded timeout reaping.
- Serve system D-Bus controller methods asynchronously so interactive Polkit prompts do not block status or recovery calls; cache session checks, deduplicate per-UID Polkit requests, and rate-limit and bound `ExportEvents`.
- Separate Polkit actions for settings, uninstall/upgrade, and `pkexec --uninstall` using `auth_admin` without caching.
- Add further systemd hardening directives to `memory-rescue-controller.service`, update Debian maintainer metadata, and ship `SECURITY.md`.

## 0.2.0

- Show GNOME applications and window counts alongside verified process scopes. Explain unavailable actions and preserve access to process groups when the window inventory is unavailable.
- Identify the Memory Rescue window by its installed desktop entry in GNOME X11 and Wayland.
- Add a per-user Cairo renderer option and create the GTK window when opened or required for recovery. Release the window when it is hidden.

## 0.1.10

- Use the desktop user's GTK Quit action so the application can show its save prompt. Leave the application running and report a failure when native Quit is unavailable.

## 0.1.9

- Refine the application and tray icons with a consistent, centered recovery arrow.
- Show developer credit, version and project link together in the About dialog.

## 0.1.8

- Add a Memory Rescue application icon and an About dialog with version, developer credit, and project link.
- Recover tray availability notices after watcher registration and retry failed registration safely.
- Add native ARM64 Debian package builds alongside AMD64 in the release workflow.


## 0.1.7 — tray menu fix

- Refresh tray menu labels when the menu opens, including on GNOME hosts that miss the initial property fetch.

## 0.1.6 — language support

- Add English and Brazilian Portuguese interface translations with a per-user language choice.
- Follow the session language by default and apply language changes immediately.
- Document how to add translations.

## 0.1.5 — interface improvements

- Reorganize the home screen around monitoring and recovery, with a separate settings screen and plain-language status.
- Show compact application-scope rows, put tool-paused applications first, and make scope and swap details expandable.
- Mark the selected page clearly, highlight important messages in a labeled panel, and disable non-recovery controls while mandatory recovery is active.
- Move diagnostics, log export and guarded uninstall to Settings. Keep controller and desktop-integration warnings visible.
- Keep observation as the default and preserve existing recovery and intervention safeguards. KDE and other non-GNOME desktops remain unvalidated.

## 0.1.4 — workspace recovery

- Add GNOME Shell workspace handling for mandatory recovery and retain ordinary window behavior otherwise.
- Track extension settings by user, restore settings changed by Memory Rescue, and block removal when restoration cannot be verified.
- Shorten the README and move operational and development details into linked guides.
- Add isolated GNOME window, settings and package lifecycle tests.
- Verify restoration and purge with two real GNOME user sessions in an Ubuntu 24.04 VM.

## 0.1.3 — recovery progress and persistent preferences

- Show required RAM headroom, remaining shortfall, individual blockers and a controller-driven ten-second recovery countdown.
- Separate configured mode from effective mode; Quit suspends intervention without overwriting saved preferences.
- Restore saved settings on reopening/login, retain same-boot suspension through controller restarts, and report unsaved/saved changes.
- Sort actual application rows by RAM, collapse unsupported groups, and replace silent truncation with explicit loading.
- Add recovery, restart, failed-write, multi-user and GTK concurrency/focus regressions.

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
