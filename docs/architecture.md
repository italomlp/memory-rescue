# Architecture and detection

## Detection defaults

250 ms host samples; 1 s application scans. Intervene at sustained available RAM below max(512 MiB,5%) for 2 s; or below10% with >5% full PSI over1s; or below10% with exhaustion estimated within5s. Emergency requires headroom below max(256 MiB,2%) plus >10% full PSI or estimated exhaustion within1s. Rank by resident anonymous memory, then recent growth. Automatic terminations are limited to two attempts per incident, across all opted-in sessions, at least one second apart; failed attempts conservatively consume the allowance. Allowance resets only after60s of stable recovery.

Close/recovery requires headroom >max(1 GiB,10%), full PSI<1%, for10s. Thresholds can be changed with `memory-rescue thresholds '{"low_fraction":0.06}'`; unspecified fields receive defaults. Invalid combinations are rejected. Modes/settings persist per user in root-owned state.

## Application Quit

The controller dispatches normal Quit through a short-lived helper that runs as the verified scope's user, with the account's primary group and no supplementary groups. The service sandbox exposes `/run/user` through a read-only bind mount so the helper can reach the session bus under normal Unix permissions. It verifies the running scope and addresses GTK Quit to the unique D-Bus owner whose process belongs to that scope. The application decides whether to prompt, save, or remain open. An unavailable or timed-out native call is reported as an action failure and does not trigger a signal fallback.

## Implementation and validation boundaries

Tests cover decision policy, ownership/path validation, pinned control-file access, state corruption/symlink handling, dialog action/close rules and GTK rendering/lifecycle on Xvfb. Isolated package-root tests exercise install/remove without changing host services. Real scope integration uses only dedicated harmless test processes. No host-wide memory exhaustion test is permitted.

Ubuntu 24.04 runtime and a full pressured GNOME/Wayland workload need separate VM/desktop acceptance testing before wider distribution. See `docs/validation.md` in the source project for actual results; do not treat unit tests as proof of responsiveness under every workload.

See [decision record](decisions.md) and [validation](validation.md).
