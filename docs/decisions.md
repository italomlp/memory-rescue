# Decision record

These decisions describe the initial Ubuntu MVP. Revisit them explicitly as validation provides evidence.

## 1. Equal application policy

All eligible application scopes use resident anonymous memory ranking, with growth as a tie-breaker. There are no application-name priorities or retention lists. Session infrastructure and the recovery components are excluded structurally because freezing them would undermine recovery; this is not a configurable app preference.

## 2. Ubuntu native architecture

Use a Rust system controller, system D-Bus with caller/session/ownership checks, a resident GTK4 frontend and a native Debian package. The frontend uses Ubuntu Python/PyGObject rather than Rust GTK bindings to reuse system bindings. Use mise for Rust/Cargo and apt for native dependencies. Flatpak/AppImage distribution is deferred because privileged host intervention and clean service lifecycle require host integration.

## 3. Conservative targeting

Intervene only on isolated same-user application scopes under the standard app.slice hierarchy. Do not move arbitrary live processes, target broad slices or infer isolation from names. Unknown/custom/shared layouts are unsupported. Revalidate cgroup identity, ownership and process lifetime before actions; pin control-file access to the verified directory.

## 4. Pause and reclaim are separate

Freezing stops execution but retains resident memory. Confirm the freeze and show the resident UI promptly; perform bounded memory.reclaim work independently. Detect existing swap/ZRAM without changing it. Recovery decisions use measured headroom and PSI; projected memory impact is an estimate.

## 5. Bound automatic escalation

Observation is the install default. Automatic pause and emergency termination require explicit enablement. At most two automatic termination attempts are allowed per host incident, at least one second apart; failed attempts consume allowance conservatively. Reset after 60 seconds of stable recovery. Preserve kernel and systemd OOM protection.

## 6. Recover ownership after failure

Persist pause intent before intervention and reconcile after restart. Do not silently thaw all groups. Supply CLI and independent controller recovery. Recovery restrictions can be explicitly overridden by an administrator.

## 7. Respect desktop boundaries

The dialog prevents normal dismissal while owned pauses remain and checks observed recovery before closing. It cannot impose a compositor-wide modal lock or guarantee focus, especially on Wayland. It must not block logout, reboot or administrator recovery.

## 8. Complete, scoped removal

Uninstall stops new automation but requires owned pauses and pending actions to be resolved. Remove validated application-owned files, services, settings, state and logs; never delete shared dependencies, existing memory settings, user exports or system audit history. Run package removal independently of the frontend so closing it cannot interrupt cleanup. Refuse unexpected cleanup paths rather than broad deletion.

## 9. Visible residency and guarded Quit (0.1.1; Quit behavior superseded by decision 13)

Expose residency through StatusNotifierItem/DBusMenu implemented on the frontend's existing Gio event loop. This avoids mixing GTK3 AppIndicator bindings into GTK4 or introducing a helper process. Require a tray host; report its absence rather than claiming an icon is visible. The original 0.1.1 Quit behavior persisted observation mode and did not restore the prior mode on reopen; decision 13 replaces that behavior. Quit still refuses unresolved pauses or pending actions, and the shared root controller stays running.

## 10. Recovery preview (0.1.1; superseded by decision 11)

Provide a separate simulation with clearly labeled example applications, low headroom, disabled dismissal, simulated actions and a ten-second stability check. It never invokes controller actions. An explicit Exit simulation is always available; this escape hatch belongs only to simulated recovery.

## 11. Preview is test tooling, not a product feature (0.1.2)

User clarified that the preview was only for local inspection. Remove every installed preview/demo entry point and simulation implementation; retain synthetic fixtures and a GTK smoke harness under tests/ only. Normal application code always uses the real controller.

## 12. Automated Ubuntu releases (0.1.2; superseded release trigger)

This historical decision is superseded by the manual release workflow in [releases](releases.md). GitHub Actions uses Ubuntu 24.04 amd64, mise for Rust and apt for native dependencies. Main/PR/manual runs test and package; version-tag runs previously published a prerelease. Validate Cargo/Debian/tag version consistency before publishing. Pin external actions to commits; grant contents write only to the publishing job. Upload the Debian package, tracked-source archive and checksums. Releases stay private with the repository; workload acceptance remains the user's trial responsibility.

## 13. Recovery progress and persistent preferences (0.1.3)

The controller owns an additive structured recovery summary: available/required/additional bytes, blockers, owned-pause and user-pending counts, ten-second elapsed/remaining time and can_hide. Existing can_close is the same decision. Dismissal timing is separate from emergency-budget timing, begins only once pauses/actions resolve and current memory/PSI meet recovery requirements, and resets for stale/missing observations, renewed pressure, new actions or measurement gaps. Hide window preserves tray monitoring.

Quit now persists a boot-scoped suspension, retaining configured mode and thresholds. Status separates configured/effective modes and suspension. ActivateSession authenticates its caller, requires an active local graphical session and restores only that caller's already authorized preference. Same-boot restart retains Quit; frontend activation or authorized Apply clears it. Boot migration clears suspension while retaining preferences. Configuration is published in memory only after its candidate snapshot saves successfully.

The GTK frontend serializes activation, settings application and Quit; discards status responses sampled before a completed Apply; sorts actual retained rows by charged memory; groups unsupported rows under a collapsed expander; and uses explicit incremental loading, always retaining owned and keyboard-focused rows. New tests remain offline; no product preview is added.

## 14. GNOME workspace integration and settings ownership (0.1.4)

Mandatory recovery uses a GNOME Shell extension because Wayland clients cannot make their own windows visible on every workspace. The extension verifies the frontend's bus owner, UID, PID and GTK window identity. A read-only session interface reports recovery and readiness; Shell-owned sticky changes are recorded by the frontend and reconciled after policy replacement.

Before changing extension settings, the controller records the authenticated user's original membership and the identity of the existing default dconf directory. It verifies the frontend, Shell and dconf writer processes, their default profiles, and the system profile definition. Custom, redirected, absent or unverifiable databases fail closed. The session helper uses libdconf to serialize an atomic changeset and addresses it to the verified writer's unique D-Bus name, so a replacement service cannot receive a write intended for an older process. A changed database directory, locked settings or a detected concurrent edit aborts the operation. Because GNOME exposes no conditional update for the extension arrays, an unrelated settings writer can still race the read and write; avoid changing extensions during setup or removal.

Removal restores only memberships Memory Rescue changed, after recovery is resolved. It retains the record and refuses removal if verification fails or the account is offline. Upgrades retain the records. The user can restore the current account from a terminal using `memory-rescue restore-extension` after initiating uninstall. System journal and package-manager history remain outside the package's cleanup scope.

## GNOME recovery window stacking

During mandatory recovery, the verified recovery window and its eligible dialogs are kept above ordinary windows as well as on all workspaces. The extension records its own sticky and above changes independently, preserves pre-existing settings, and restores only its own changes. Unknown controller state leaves window state unchanged; ownership survives policy replacement through the frontend. GNOME controls final stacking, so privileged system surfaces and full-screen applications can still obscure the window.
