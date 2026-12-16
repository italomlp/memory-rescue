# Acceptance roadmap

The implementation exists; the following acceptance work remains open. Never deliberately exhaust the daily-use desktop.

- [ ] Run on an actual Ubuntu 24.04 VM; validate install, capabilities, UI and removal.
- [ ] Test constrained VM pressure: rapid allocation, absent/full swap, ineffective reclaim and delayed freezing.
- [ ] Exercise automatic pause and both emergency termination attempts against disposable applications; verify scope isolation and incident reset.
- [ ] Exercise frontend/controller crashes during pressure, restart reconciliation and independent failed-controller recovery.
- [ ] Verify GNOME X11, simultaneous graphical sessions, logout and reboot activation.
- [ ] Test native GTK Quit, its failure reporting, and explicit Force Quit across application families.
- [ ] Run representative concurrent workloads, recording host/scope PSI, memory, swap, responsiveness and throughput.
- [ ] Repeat uninstall during recovery, after crashes and partial installation; compare owned artifacts.

Personal trial sequence: observation first, automatic pausing after grouping is verified, emergency termination only after recovery is trusted. Record dates, environment, outcomes and limitations in validation.md. Any agent-local termination must be recorded separately from global OOM events.

Non-GNOME desktops and broader Linux distribution packaging are future compatibility work. Application-specific priorities are deferred to a possible later version.

For native package candidates and the decision on AppImage, Flatpak and Snap, see [distribution](distribution.md). Security review, private vulnerability reporting and mitigation priorities are tracked in the [security assessment](security.md).
