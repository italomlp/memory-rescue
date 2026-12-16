# Pre-publication security hardening record — 2026-12-16

Branch: `bugfix/pre-publication-security-hardening` (based on `v0.2.0` / `e6f79f0`).

## Findings and Remediations

| ID | Severity | Finding | Remediation | Status |
|---|---|---|---|---|
| SEC-1 | High | `Shared::status()` exposed the host-wide `quit_at` map to every local caller without UID filtering, and entries were never pruned. | Filtered `quit_at` by `{uid}:` in `src/daemon.rs` and added `State::prune_quit_at()` called during the 1s discovery loop; covered by regression test `status_filters_quit_at_by_user_and_prunes_stale_entries`. | Implemented |
| SEC-2 | High | `src/quit.rs` (`run_helper`) matched session D-Bus owners by PID alone without checking process start time (PID reuse risk). | Added `quit::matches_member()` comparing full `PidRef` (`pid` + `start`), re-verified owner identity after `Describe` and before `Activate`, and added regression test `native_quit_matching_requires_both_pid_and_start_time`. | Implemented |
| SEC-3 | High | `--native-quit-helper` ran inside the controller's 192 MiB cgroup talking to an untrusted user session bus without memory/FD bounds, and ignored `child.kill()` errors before unbounded `child.wait()`. | Added async-signal-safe `setrlimit` caps (`RLIMIT_AS=128 MiB`, `RLIMIT_NOFILE=64`, `RLIMIT_CORE=0`, `RLIMIT_FSIZE=0`), `PR_SET_DUMPABLE=0`, well-known name scan cap (256), explicit `child.kill()` error handling, and bounded reap wait (500ms). | Implemented |
| SEC-4 | High | Synchronous D-Bus handlers on `zbus::blocking` could block on interactive Polkit prompts, spawn per-call `loginctl` subprocesses, and serve unthrottled 2 MiB `ExportEvents` reads. | Converted `Controller1` D-Bus handlers in `src/bus.rs` to `async fn` using `conn.inner()`, bounded in-flight Polkit prompts to 1 per UID, added 1s TTL cache for `active_graphical`, and added 1s per-UID rate limit + `O_NOFOLLOW`/size-bounded reads to `ExportEvents`; covered in `tests/dbus.rs`. | Implemented |
| HARD-1 | Medium | Single Polkit action `io.github.memoryrescue.configure` used `auth_admin_keep` for both settings and uninstall/upgrade; `pkexec --uninstall` lacked a dedicated policy. | Split into `io.github.memoryrescue.configure`, `io.github.memoryrescue.uninstall`, and `io.github.memoryrescue.pkexec.uninstall` (pinned to `/usr/bin/memory-rescue-controller --uninstall`), all with `allow_active=auth_admin`; verified by `tests/test_packaging.py`. | Implemented |
| HARD-2 | Medium | Systemd controller unit lacked additional compatible hardening directives. | Added `PrivateDevices`, `ProtectClock`, `ProtectHostname`, `LockPersonality`, `MemoryDenyWriteExecute`, `RestrictRealtime`, `RestrictNamespaces`, `RestrictSUIDSGID`, and `SystemCallArchitectures=native`; verified by `tests/test_packaging.py`. | Implemented |
| HARD-3 | Medium | `packaging/debian/control` used placeholder `noreply@localhost` maintainer email. | Updated to `memory-rescue@users.noreply.github.com`; verified by `tests/test_packaging.py`. | Implemented |
| HARD-4 | Medium | Repository lacked `SECURITY.md` vulnerability reporting instructions and `README.md` omitted `arm64`. | Added `SECURITY.md` (packaged in `/usr/share/doc/memory-rescue/`), updated `docs/security.md` and `README.md`, and ignored `/assets/` in `.gitignore`. | Implemented |

## Verification

- `cargo fmt --check`: passed
- `cargo clippy --locked --all-targets -- -D warnings`: passed
- `cargo test --locked`: 55 passed, 0 failed (1 private-bus test ignored in default run)
- Isolated D-Bus test (`dbus-run-session` / `tests/dbus.rs`): passed (verified async `Controller1` methods, per-UID `ExportEvents` filtering, and export cooldown)
- Python unit suite (`unittest discover -s tests -p 'test_*.py'`): 84 run, 73 passed, 11 skipped (display / private-bus)
- GNOME policy & GSettings tests (`settings-memory.py`, `policy.js`, `restart-policy.js`): passed
- Native Quit helper binary smoke check under `ulimit -v 131072` (128 MiB): passed startup and stdin JSON parsing
- Ubuntu 24.04.5 Incus VM live package validation (`memory-rescue_0.2.0_amd64.deb`, SHA-256 verified):
  - `memory-rescue-controller.service` and `memory-rescue-ui.service` active with zero journal errors; `systemd-analyze security` exposure `4.1 OK`
  - `pkaction` confirmed `configure`, `uninstall`, and `pkexec.uninstall` registered with `allow_active=auth_admin`; unauthenticated `SetMode` and `PrepareUninstall` denied
  - `ExportEvents` per-UID cooldown verified (1st ok, immediate 2nd denied, 3rd after 1.1s ok)
  - Disposable `app.slice` `Gio.Application` scope passed pause, resume, and end-to-end native GTK Quit delivery under the hardened `128 MiB` `RLIMIT_AS` helper
  - Cross-user `quit_at` isolation confirmed (`demo` saw entry; `nobody` and `root` saw `{}`) and post-exit pruning confirmed
  - Controlled automatic intervention checks (temporary custom thresholds, >1 GiB free RAM throughout): `mode=pause` auto-froze a 250 MiB disposable scope and allowed non-override `resume` after pressure relief; `mode=emergency` auto force-quit only the 300 MiB disposable scope (`kills_this_incident=1`, exit status 137) while keeping the 64 MiB scope alive

## Remaining Pre-Publication Items (Manual / Out-of-Code)

- Enable GitHub Private Vulnerability Reporting in repository settings.
- Evaluate release artifact signing / provenance (Sigstore or GPG) and CI dependency auditing (`cargo audit`) for public releases.
