# Validation record

## 0.2.1 README screenshots — December 16, 2026

Installed the released `0.2.1` AMD64 package (SHA-256 verified) on the Ubuntu 24.04.5 LTS Incus desktop VM (GNOME 46 Wayland, `1280×800`, English UI) and captured four screenshots stored under `docs/images/` (repository-only, excluded from `.deb` packaging): home monitoring with open GNOME applications (`Text Editor`, `Document Viewer`, `Files`, `Terminal`, `Memory Rescue`), mandatory recovery under controlled pressure (`low_floor=1850 MiB`, `recover_floor=2050 MiB`, two bounded app scopes plus a temporary 750 MiB pressure helper), settings, and the `0.2.1` About dialog. Desktop settings, thresholds, and files were restored afterward with zero owned pauses and zero pending actions remaining.

## Pre-publication security hardening — December 16, 2026

Built the AMD64 Debian package from `bugfix/pre-publication-security-hardening`, verified its SHA-256 before and after transfer to the Ubuntu 24.04.5 Incus desktop VM, and installed it with `dpkg -i`. Both `memory-rescue-controller.service` and `memory-rescue-ui.service` started cleanly with zero controller journal errors. `systemctl show` and `systemd-analyze security` confirmed the added unit restrictions (`PrivateDevices`, `ProtectClock`, `ProtectHostname`, `LockPersonality`, `MemoryDenyWriteExecute`, `RestrictRealtime`, `RestrictNamespaces`, `RestrictSUIDSGID`, `SystemCallArchitectures=native`; overall exposure `4.1 OK`). `pkaction` confirmed all three separated Polkit actions (`configure`, `uninstall`, and `pkexec.uninstall`) registered with `allow_active=auth_admin`, and unauthorized `SetMode` and `PrepareUninstall` calls were denied.

In the VM's active graphical session, `ExportEvents` succeeded once, rejected an immediate repeat with the per-UID cooldown, and succeeded again after 1.1 seconds. A disposable `app.slice` scope exporting `org.gtk.Actions` `quit` passed pause, override resume, and end-to-end native GTK Quit delivery through the hardened `128 MiB` `RLIMIT_AS` helper. `GetStatus` exposed the scope's `quit_at` entry only to its owning UID (empty for `nobody` and `root`) and pruned it once the scope exited and the debounce window elapsed.

In a follow-up controlled run on the same VM with temporary custom thresholds and disposable bounded allocations (keeping over 1 GiB of RAM free throughout), `mode=pause` automatically froze a 250 MiB disposable scope when pressure sustained below `low_floor` and allowed non-override `resume` once the temporary pressure workload stopped. With `mode=emergency` and two disposable scopes (300 MiB and 64 MiB), a rapid bounded allocation triggering `runway <= 1s` caused the controller to automatically force-quit only the larger scope (`kills_this_incident=1`, exit status 137), leaving the smaller scope running and honoring the two-kill host budget. Original state was restored at the end with zero owned pauses and zero pending actions. This controlled run used temporary thresholds and disposable scopes; default-threshold real-workload acceptance and interactive graphical Polkit prompt entry remain outside this check.

## 0.2.0 lightweight frontend — development validation

The AMD64 development package ran on Ubuntu 24.04.5 in the Incus desktop VM. Saving `memory-rescue renderer cairo` and restarting `memory-rescue-ui.service` applied the Cairo renderer; the open interface measured 31.5 MiB PSS. The resident frontend started without creating a GTK window, opened on `memory-rescue show`, destroyed its window on Hide without stopping `memory-rescue-ui.service`, and automatically reopened the recovery window when a disposable application scope was paused. Resume cleared the pause and ownership with zero owned pauses or pending actions remaining. On a local AMD GPU Ubuntu Wayland desktop, the open interface measured 47.1 MiB PSS (88.2 MiB RSS, no GPU/Mesa/Vulkan driver loaded) with Cairo versus 62.4 MiB PSS (144.7 MiB RSS) with Automatic, and ~38.6 MiB PSS while hidden. Local GTK smoke, window-layout, and Python unit suites passed.

## 0.2.0 application inventory — development validation

The AMD64 development package ran on Ubuntu 24.04.5 in the Incus desktop VM. In GNOME 46 Wayland and X11 sessions, the GTK list showed Text Editor, Files and Terminal by desktop name. Text Editor had a verified dedicated scope. Files and Terminal mapped to services and offered no scope actions. After pausing the disposable Text Editor scope, disabling the Shell extension returned the GTK frontend to its process-group view and kept Resume visible. Resume thawed the scope and cleared ownership. The tests ended with zero owned pauses and pending actions. The VM returned to its original 0.1.10 installation and Wayland login.

Private GNOME Shell 50.1 tests passed with native Wayland and XWayland GTK clients. The inventory returned live process identities, did not use window titles as labels, and disappeared when the extension was disabled. These isolated GNOME 50 tests did not run the controller. Frontend tests cover unmatched windows, shared and multiple scopes, stale process identities, incomplete snapshots, action blockers and owned recovery entries. This evidence does not establish complete application coverage or validate actions on individual processes or services.

## 0.2.0 memory-pressure screenshots

The 4 GiB Incus VM ran the installed AMD64 development package in GNOME 46 X11. Before adding pressure, the GTK list showed Text Editor and Document Viewer with actions in separate eligible scopes. Files and Terminal appeared in the list without actions. The expanded Files row showed the shared D-Bus service as its reason.

The two graphical scopes included bounded memory helpers of 416 MiB and 352 MiB. A separate guest system service with a runtime limit allocated up to 943 MiB. With temporary low and recovery floors of 1,152 and 1,344 MiB, the controller reported pressure and automatically paused both verified scopes. The capture showed about 750 MiB available, two paused applications, and recovery controls. The controller reported no automatic termination. After capture, the helpers were stopped and the original thresholds, pause mode and Wayland session were restored. The VM kept the development build with zero owned pauses and pending actions. This demonstration used custom thresholds and does not establish behavior at the defaults.

## 0.2.0 Memory Rescue window identity

Reinstalled the corrected AMD64 development package on the Incus VM. GNOME 46 in both Wayland and X11 associated the resident frontend's window with `io.github.memoryrescue.desktop` and reported the Memory Rescue display name. The matching `memory-rescue-ui.service` row remained ineligible. The X11 capture was taken after the named row appeared in GTK. At the end of the test the corrected package remained installed and the VM returned to Wayland.

## Installed 0.1.10 AMD64 Quit regression — December 16, 2026

Built the 0.1.10 AMD64 Debian package and verified its SHA-256 before and after transfer to the Ubuntu 24.04.5 Incus VM. The package upgraded the installed 0.1.9 with `dpkg -i`, started the packaged controller unit, and reported 0.1.10 over the system bus. The regression used the installed binary and unit without a service override.

In GNOME 46 X11 and Wayland, Quit opened the GNOME Text Editor save dialog for a disposable unsaved edit. Cancel preserved the edit in the buffer, and a second Quit followed by Save wrote the edit and closed the application. A separate eligible scope without GTK Quit stayed running and returned an action failure in both sessions. The VM remained on 0.1.10 and returned to its original Wayland session.

## Native Quit fix — December 16, 2026

In the Ubuntu 24.04.5 Incus VM, the demo user's session bus rejected a direct connection from root and accepted the same operation as the demo user. The corrected controller ran under the updated systemd service in both GNOME 46 X11 and Wayland. In each session, AT-SPI confirmed an unsaved marker in the GNOME Text Editor buffer. Memory Rescue's Quit opened the application's Cancel, Discard and Save dialog. Cancel kept the edit in the live buffer. A second Quit followed by Save wrote the edit and closed the application. A separate scope without an exported GTK Quit stayed running and produced an action-failed event, with no remaining pauses or pending actions. No memory pressure was induced. The VM's installed controller and original Wayland configuration were restored after the tests.

The initial results below are dated 2026-10-21. Later version-specific results appear in the follow-up sections; they do not imply that every acceptance scenario has passed.

Environment: Ubuntu 26.04.1, kernel 7.0.0-38-generic, systemd259, GNOME/Wayland, Ryzen7 5800X, 32GB installed RAM. Rust1.99.1 installed through mise; Python/GTK bindings provided by Ubuntu. Xvfb was installed through apt for virtual-display tests. The initial apt Rust request was dismissed; no apt Rust toolchain was installed.

## Completed

| Check | Result |
|---|---|
| Rust policy/platform/persistence/regression tests | 26 passed |
| Private D-Bus integration | 1 passed, run separately on an isolated session bus |
| Python UI-model and cleanup tests | 10 passed |
| Clippy, all targets, warnings denied | Passed |
| GTK4 virtual-display self-test | Passed: rows, live updates, paused close guard |
| Debian package install/purge in isolated dpkg root | Passed; missing runtime-dependency warnings expected in empty fixture |
| Real dedicated 16MiB application scope | Confirmed pause, resume, paused force-quit, and ownership cleanup; no existing application targeted |
| Host complete uninstall/reinstall | Passed manifest/state/service/boot-link and infrastructure cgroup checks; final install is observation mode |
| Existing AI/browser/ZRAM configuration checksums | Unchanged |
| Installed controller/frontend | Active; no owned pauses remain |
| Binary glibc symbol requirement | Maximum GLIBC_2.39, compatible with Ubuntu24.04's glibc baseline; not a substitute for VM testing |

A full `cargo test` intentionally ignores the private-bus test. `scripts/test-dbus.sh` runs it explicitly. Sandbox restrictions prevent socket creation and root-owned package fixture extraction; those checks were rerun outside that sandbox with isolated bus/display/package roots.

Observed idle usage during installation: controller roughly3–4MiB, frontend roughly28MiB. These are measurements from this session, not fixed budgets or workload-performance guarantees.

## Review fixes

- Recheck mode, session, fresh pressure and uninstall state before queued automatic actions mutate a target.
- Require the standard application-slice boundary; session services and unknown custom scope layouts are unsupported.
- Recover root-owned, same-boot/inode pauses after member turnover without requiring an original process to survive.
- Retain pause ownership on transient inspection errors.
- Share one persistent two-attempt emergency budget across all opted-in active users.
- Reset recovery observation after resume.
- Explicitly stop the infrastructure slice on removal, and refuse removal if the UI remains populated.

The independent reviewer identified the first five issues; covering regressions and the full suite pass after fixes. No claim is made that this review proves absence of every defect.

## Remaining acceptance work

- Multiple simultaneous graphical users and non-GNOME desktops. Sequential real GNOME Wayland sessions and logged-out-user restoration passed in an Ubuntu 24.04 VM; isolated GNOME 46 X11 tests also passed.
- Deliberate pressure/OOM scenarios in a constrained VM: rapid allocations, full/absent swap, delayed freezing and ineffective reclaim.
- Physical controller/UI crash-and-restart scenarios during actual pressure, logout/reboot activation, and independent recovery with a failed controller.
- Actual GTK-native graceful quit behavior across application families and forced fallback against unresponsive apps.
- Sustained daily-use responsiveness and workload throughput under representative memory pressure.
- Recovery after a forced GNOME 46 X11 Shell crash: an isolated test left windows in orphaned Mutter frames whose ownership could not be verified. See the [0.1.4 implementation record](implementation/2026-10-29-workspaces.md).

Automatic emergency termination was tested through synthetic policy cases; a manual force-quit was verified only against a disposable scope. Do not treat this trial as production-hardened or as a guarantee against all freezes. Install defaults remain observation-only so the user can validate grouping and decisions before enabling automation.

## 0.1.1 follow-up — 2026-10-22

- Rust suite: 28 passed; separate isolated D-Bus test: 1 passed.
- Python model/cleanup suite: 13 passed; the private tray integration test is skipped in the default discovery command and passed separately using scripts/test-tray.sh.
- Private tray bus: verified watcher registration, menu serialization, Open/Preview/Quit dispatch and live title/attention status.
- Clippy all targets with warnings denied passed.
- Virtual-display baseline and recovery-preview self-tests passed. Visually inspected the captured simulated recovery window, including paused rows and disabled Close.
- Isolated Debian 0.1.1 install/purge passed. Virtual-display and PyGObject tests emitted display/portal/deprecation warnings; these were not assertion failures.
- Quit regressions verify persistent observation mode, refusal of pending work/owned pauses, session checks, and preservation of another user's mode.

These checks do not complete the VM pressure, multi-session or sustained workload acceptance listed above.

Installed 0.1.1 on the daily-use host after confirming no owned pauses/pending actions. Verified both services active and desktop StatusNotifierWatcher registration with the expected mode/count and Open/Preview/Quit menu. Opened the simulation via its actual tray D-Bus event. The pre-existing emergency mode was preserved; no real application was paused or killed. Actual interactive Quit/reopen on this desktop remains a user trial step; its controller guards and menu dispatch were verified separately.

## 0.1.2 follow-up — 2026-10-22

Removed the shipped preview feature; its synthetic data and smoke harness now live exclusively under tests/. Verified the package contains only production frontend modules and no demo/preview entry points. Local validation: Rust suite (28 passed), separate private D-Bus integration, Python suite (15 passed, private tray check skipped by default and passed separately), GTK recovery smoke, Clippy, formatting, workflow actionlint, release-version rejection cases and isolated Debian install/purge. Workflow uses Ubuntu 24.04 and publishes only after these checks pass. Further personal workload acceptance is left to the user.

## 0.1.3 follow-up — 2026-10-29

- Rust: 39 passed, plus 1 separate authenticated private-bus integration test.
- Python: 19 passed; the default suite skips its private-bus tray test, which passed separately.
- Offline GTK integration passed: actual live row reordering, RAM grouping, collapsed unsupported groups, owned recovery records, pagination/focus retention, setting drafts/save failures, authoritative countdown, disconnection, stale-response rejection and activation-versus-Quit serialization.
- Cargo formatting and Clippy with all-target warnings denied passed. Isolated Debian install/purge passed. No existing application was paused or terminated.
- Independent review identified scheduler suspension, short-action timer reset and frontend lifecycle races. Each fix has a regression observed failing before the fix and passing afterward. Restored pause incidents survive reconciliation; sampling gaps invalidate recovery.
- Package version is 0.1.3; existing thresholds, emergency budget and system memory settings remain unchanged. Synthetic migration tests preserve configured mode/thresholds, retain same-boot suspension and clear it on simulated reboot.

Persistence testing covers failed writes before commit. The exceptional case of directory-fsync failure after a successful rename remains untested. Deliberate pressure and sustained workload acceptance remain outstanding.

## 0.1.4 follow-up — 2026-11-03

Ubuntu 24.04 CI passed Rust, Python, GTK, D-Bus, GNOME 46 workspace and package checks. In a disposable Ubuntu 24.04.5 VM, two users had real sequential GNOME Wayland sessions and distinct unrelated extension settings. Purge refused while a logged-out user's settings remained unresolved; after each user became active, the original enabled and disabled lists were restored and purge removed the application's files, state and processes. The test also verified recovery after removal was initiated with the controller stopped, and confirmed that the corrected package installs its `gjs` dependency. See the [implementation record](implementation/2026-10-29-workspaces.md) for details and the forced X11 crash limitation.

## 0.1.8 validation status

On a disposable Ubuntu 24.04.5 AMD64 Incus VM with 4 GiB RAM, the locally built package installed successfully; the controller was active, reported 0.1.8 and defaulted to observation, and both icon files and the packaged version were present. A checksum-verified 0.1.7 installation was upgraded to 0.1.8 with observation mode retained, then purged successfully. This headless check did not validate the installed GNOME launcher or tray appearance. Local Rust tests, formatting, Clippy, isolated D-Bus, tray and GTK smoke checks passed. GitHub Actions run 42252527237 passed Rust, frontend, isolated D-Bus, tray, GTK, GNOME integration, Debian package installation and purge checks on native Ubuntu 24.04 AMD64 and ARM64 runners. Independent ARM64 workload acceptance remains pending. No real pressure test was performed for 0.1.8.

## 0.1.9 validation status

Local checks passed for the Rust suite, formatting and Clippy, Python suite, isolated tray and GTK smoke tests. The GTK test checks that version, developer credit and project link appear together in the About window. The icon previews were reviewed before implementation; installed GNOME panel appearance remains to be verified in a desktop session.
