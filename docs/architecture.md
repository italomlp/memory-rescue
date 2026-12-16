# Architecture and detection

## Frontend lifetime and renderer

The per-user frontend and tray remain resident and continue polling the controller while no GTK window exists. It creates the GTK window on an explicit open request or when mandatory recovery requires presentation. The user's renderer preference is stored separately from intervention policy: `auto` is the default and `cairo` selects the lightweight Cairo renderer. `memory-rescue renderer [auto|cairo]` reads or updates that preference. Renderer changes apply after the frontend restarts, for example with `systemctl --user restart memory-rescue-ui.service`.

## Detection defaults

250 ms host samples; 1 s application scans. Intervene at sustained available RAM below max(512 MiB,5%) for 2 s; or below10% with >5% full PSI over1s; or below10% with exhaustion estimated within5s. Emergency requires headroom below max(256 MiB,2%) plus >10% full PSI or estimated exhaustion within1s. Rank by resident anonymous memory, then recent growth. Automatic terminations are limited to two attempts per incident, across all opted-in sessions, at least one second apart; failed attempts conservatively consume the allowance. Allowance resets only after60s of stable recovery.

Close/recovery requires headroom >max(1 GiB,10%), full PSI<1%, for10s. Thresholds can be changed with `memory-rescue thresholds '{"low_fraction":0.06}'`; unspecified fields receive defaults. Invalid combinations are rejected. Modes/settings persist per user in root-owned state.

## Application Quit

The controller dispatches normal Quit through a short-lived helper that runs as the verified scope's user, with the account's primary group and no supplementary groups. The service sandbox exposes `/run/user` through a read-only bind mount so the helper can reach the session bus under normal Unix permissions. It verifies the running scope and addresses GTK Quit to the unique D-Bus owner whose process belongs to that scope. The application decides whether to prompt, save, or remain open. An unavailable or timed-out native call is reported as an action failure and does not trigger a signal fallback.

## Application and process lists

The GNOME extension supplies a bounded, read-only snapshot of ordinary windows on the session bus. It reports desktop metadata and ephemeral window and process identities. It does not collect window titles, process arguments or environments. The frontend matches the observed PID and start time with the live process and the controller's snapshot. A recognized application's row can offer scope controls only if all observed windows resolve to one group and no other observed application shares the group. Ambiguous windows remain visible, and the underlying groups keep their own rows and memory accounting.

The window snapshot expires independently of the controller connection. A missing, stale or incomplete snapshot leaves the process groups accessible. The controller keeps the same action API and independently checks ownership, credentials, scope identity and recovery state before acting on a scope. An isolated-looking service or an individual PID from a window does not become an action target.

## Implementation and validation boundaries

Tests cover decision policy, ownership/path validation, pinned control-file access, state corruption/symlink handling, dialog action/close rules and GTK rendering/lifecycle on Xvfb. Isolated package-root tests exercise install/remove without changing host services. Real scope integration uses only dedicated harmless test processes. No host-wide memory exhaustion test is permitted.

Ubuntu 24.04 runtime and a full pressured GNOME/Wayland workload need separate VM/desktop acceptance testing before wider distribution. See `docs/validation.md` in the source project for actual results; do not treat unit tests as proof of responsiveness under every workload.

See [decision record](decisions.md) and [validation](validation.md).
