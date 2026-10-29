# Memory Rescue 0.1.3 — Ubuntu trial

A small Rust memory-pressure controller with a resident GTK4 recovery dialog. All eligible applications follow the same memory-based ranking; no browser/agent priorities or name-based protection lists are built in. Existing AI/Vivaldi/ZRAM settings are not changed.

**Experimental software. Start in observation mode. Automatic actions can interrupt applications; emergency termination loses unsaved work. This is not a guarantee against every system freeze.**

## Build and install

Target: Ubuntu 24.04+, systemd 255+, cgroups v2, PSI, GTK 4.14+, local graphical session. GNOME is the first tested desktop. Capability failures disable intervention. Foreign/shared scopes remain visible but unmanageable.

Rust/Cargo are managed by **mise** (`mise trust && mise install`). Native runtime dependencies are apt-managed: Python3/PyGObject, GTK4, systemd, D-Bus and polkit. GCC is required to link; Xvfb/xauth are used only for virtual-display tests. The GTK frontend uses Ubuntu's Python bindings; the pressure controller is native Rust.

```sh
mise trust
mise install
mise exec -- cargo test --locked
/usr/bin/python3 -m unittest discover -s tests -p 'test_*.py'
./scripts/build-deb.sh
sudo apt install ./dist/memory-rescue_0.1.3_amd64.deb
memory-rescue show
```

Installation starts the controller **in observation mode** and the hidden resident frontend. Open “Memory Rescue” from the application menu to inspect status. It does not pause or terminate automatically until you enable those settings. Manual controls are available for isolated scopes.

The package enables the system controller at boot. An XDG autostart entry starts the user UI service in graphical sessions. Controller and frontend services have bounded memory limits; controller memory protection is allocated through its own system slice. Frontend MemoryLow is best-effort and depends on ancestor protections. No broad user-session protection overrides are installed. The compositor is not reserved by this software, so sudden exhaustion/driver stalls can still prevent rendering.

## Tray, closing and quitting

Closing the window leaves the controller and resident frontend running. The tray indicator shows the current mode, paused-app count and controller disconnection. Its menu offers **Open Memory Rescue** and **Quit Memory Rescue**.

Quit suspends automatic intervention for your user and exits the frontend. It refuses to exit if paused applications or your pending actions need attention. Your saved mode and thresholds stay unchanged: reopening or the next graphical login restores them. A controller restart during the same boot retains the suspension. Other users and the shared controller are unaffected. The service does not restart after a normal quit; uninstall remains a separate operation.

Settings show **Unsaved changes** until Apply succeeds, then **Saved for future sessions**. The window distinguishes saved mode, active mode and suspension. Enabling a new intervention mode still requires administrator authorization; session activation can only restore previously authorized preferences. Existing observation settings are preserved during migration; previous choices are not inferred from logs.

The indicator uses StatusNotifierItem/DBusMenu and requires a desktop tray host (provided by Ubuntu's AppIndicator extension). If unavailable, the frontend reports that it is still running and can be reopened from the application menu. No extra GTK3 bindings or indicator helper process are installed.

## Personal trial

1. Observe for a few days. Check suggestions, memory pressure, scope identities and unsupported groups.
2. Enable **Automatically pause applications**, leaving emergency force-quit off.
3. After validating application grouping and recovery, enable **Allow emergency force-quit** if desired.

Each enablement requires administrator authorization; emergency handling itself does not wait for authentication. Every eligible application can be selected, including a meeting browser. Your independent systemd settings can still influence the kernel/oomd's own decisions.

Application discovery uses user-manager cgroup scopes inside the standard `app.slice` hierarchy. Unknown custom slices and `session.slice` are not eligible. Shared services, session infrastructure, empty/mixed-credential groups and groups frozen by something else are ineligible. Terminals and multiprocess apps can span scopes; one row means one isolated scope, not a guarantee that every process with the same application name is in it. Root/foreign processes in delegated Docker scopes make those scopes ineligible. The tool does not move running processes or change launchers.

## Recovery controls

The dialog shows charged group memory (including cache/kernel charges), swap, eligibility and ownership of pauses. Pause requests are confirmed by cgroup state; pausing does not itself release memory. Reclaim runs in bounded batches on a separate worker and may fail or recover less than requested. Swap/ZRAM are detected but never configured.

Resume uses conservative headroom assuming the group's swapped pages might return, then observes at least one second before another resume. Estimates exclude new allocations. The recovery panel shows available RAM, required headroom, additional available memory needed, unresolved pauses/actions, and each remaining blocker. Required amounts round upward. **Hide window** becomes available after all owned pauses and your pending actions resolve and fresh measurements show headroom above the configured target with full PSI below 1% for ten consecutive seconds. A visible countdown/progress bar explains the wait. New actions, stale samples or renewed pressure reset it; this timer is independent of the sixty-second emergency-budget reset.

Applications are sorted by current charged RAM, largest first, with live row reordering. Groups without actions live in a collapsed **Other processes** section with reasons. Show-more controls load additional rows; owned pauses and keyboard-focused rows are never hidden by pagination. On Wayland, compositor policies can prevent automatic focus; the application-menu entry remains available. This does not impose a desktop-wide modal lock.

Graceful Quit tries a matching application's exported GTK quit action, then SIGTERM. Force Quit appears after eight seconds for running applications, or immediately for tool-paused ones. Graceful closure is not guaranteed to save work.

```sh
memory-rescue status
memory-rescue mode observe           # pause or emergency to enable automation
memory-rescue action UID:INODE pause
memory-rescue action UID:INODE resume
memory-rescue action UID:INODE quit
memory-rescue action UID:INODE force-quit
memory-rescue action UID:INODE resume --override  # explicit headroom override
memory-rescue export-logs > /tmp/memory-rescue-events.jsonl
```

If the GUI or normal client is unavailable, `memory-rescue recover` lists current state. Independent recovery with a failed controller:

```sh
sudo memory-rescue-controller --recover UID:INODE resume
# Or explicitly terminate that recorded group:
sudo memory-rescue-controller --recover UID:INODE force-quit
```

Only recorded tool-owned pauses can be recovered this way. A live controller handles the operation itself; a stopped controller uses its recovery state. No automatic mass-thaw is performed after crashes.

## Detection defaults

250 ms host samples; 1 s application scans. Intervene at sustained available RAM below max(512 MiB,5%) for 2 s; or below10% with >5% full PSI over1s; or below10% with exhaustion estimated within5s. Emergency requires headroom below max(256 MiB,2%) plus >10% full PSI or estimated exhaustion within1s. Rank by resident anonymous memory, then recent growth. Automatic terminations are limited to two attempts per incident, across all opted-in sessions, at least one second apart; failed attempts conservatively consume the allowance. Allowance resets only after60s of stable recovery.

Close/recovery requires headroom >max(1 GiB,10%), full PSI<1%, for10s. Thresholds can be changed with `memory-rescue thresholds '{"low_fraction":0.06}'`; unspecified fields receive defaults. Invalid combinations are rejected. Modes/settings persist per user in root-owned state.

## Complete uninstall

Use **Uninstall Completely** in the dialog or:

```sh
memory-rescue uninstall
# Equivalent package operation:
sudo apt purge memory-rescue
```

Uninstall disables new intervention, then refuses to proceed if an owned pause or pending action remains. Resume or quit those apps and retry. To abandon an uninstall attempt and restore the configured mode, use `memory-rescue cancel-uninstall`.

The package removes its services, startup entry, authorization policy, executables and manifest, and deletes its root-owned settings/state/bounded logs. It stops running UI services before removing files. The uninstall transaction runs in an independent transient system service so stopping the UI cannot kill the package manager. Ordinary system journal/package-manager history and user-exported logs remain; existing memory configuration, shared libraries and build tools are untouched. No per-user application configuration is created. Unexpected files in the owned state directory stop cleanup for inspection, rather than deleting unknown content.

## Implementation and validation boundaries

Tests cover decision policy, ownership/path validation, pinned control-file access, state corruption/symlink handling, dialog action/close rules and GTK rendering/lifecycle on Xvfb. Isolated package-root tests exercise install/remove without changing host services. Real scope integration uses only dedicated harmless test processes. No host-wide memory exhaustion test is permitted.

Ubuntu 24.04 runtime and a full pressured GNOME/Wayland workload need separate VM/desktop acceptance testing before wider distribution. See `docs/validation.md` in the source project for actual results; do not treat unit tests as proof of responsiveness under every workload.

## Project records

- [Progress and stage status](docs/progress.md)
- [Architecture and decisions](docs/decisions.md)
- [Validation evidence and limitations](docs/validation.md)
- [Acceptance roadmap](docs/roadmap.md)
- [Changelog](CHANGELOG.md)

Raw host logs, runtime state and build artifacts are excluded from version control.

## Releases

Push a matching `vX.Y.Z` tag to run the automated Ubuntu 24.04 checks and publish a private GitHub prerelease containing the amd64 Debian package, source archive and SHA256SUMS. Normal branch/PR runs test and package without publishing. See [release instructions](docs/releases.md). Recovery-window fixtures are developer tests only and are not installed.
