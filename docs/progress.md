# Implementation progress

Last updated: 2026-10-22. Initial repository import records the existing implementation; it does not reconstruct historical commits.

## Current milestone: 0.1.3 personal observer trial

Implemented: observer, system D-Bus controller, GTK4 frontend, recovery CLI, manual pause/reclaim/resume/quit, automatic escalation policy, persisted pause ownership, native Debian packaging and complete uninstall.

The package was installed in observation mode after isolated tests and disposable-scope integration checks. No existing application was paused or terminated for testing. Existing AI/browser/ZRAM settings were left unchanged. Automatic intervention remains an explicit opt-in.

The implementation has received review and regression fixes. This is an experimental personal trial, not completed production acceptance. See [validation](validation.md) for recorded evidence and limitations, [decisions](decisions.md) for rationale, and [roadmap](roadmap.md) for remaining work.

## Delivery stages

| Stage | Implementation | Acceptance status |
|---|---|---|
| A: Observer | Discovery, accounting, PSI, policy, settings, bounded logs | Local checks completed; extended trial pending |
| B: Manual recovery | D-Bus authorization, freeze/reclaim/resume, quit, UI and CLI | Disposable scope verified; broader application checks pending |
| C: Automatic intervention | Escalation, staged resume, persistent emergency budget, restart recovery | Synthetic policy coverage; VM pressure/crash tests pending |
| D: Packaging and cleanup | Debian package, startup, manifest, uninstall guards | Local install/purge/reinstall verified; Ubuntu 24.04 VM pending |

## Repository conventions

Keep implementation and its supporting documentation together. Record material changes and validation evidence in each future commit; update decisions when behavior or scope changes. Do not commit process arguments, environments, raw host logs, exported user logs, runtime state or package/build artifacts. Curated validation records belong in this repository.

## 0.1.1 follow-up

Added a persistent tray indicator and explicit Quit behavior after user review. Closing still hides the window. Quit disables the caller's automation and requires pause/pending-action resolution; it does not shut down other users' controller service. Added a separate, safe recovery simulation so the persistent dialog can be inspected without creating host memory pressure.

## 0.1.2 follow-up

Removed the preview feature following user clarification; it is retained solely as offline test tooling. Added tag-triggered release automation and version-validation checks. Further real workload acceptance is owned by the user; no new desktop pressure testing is planned by this implementation task.

## 0.1.3 follow-up

Implemented the approved recovery/settings/list plan. Recovery displays exact controller blockers and an independent stability countdown. Quit suspends rather than overwrites configured mode. Settings distinguish unsaved edits, saved mode and actual activity. Application rows reorder by RAM, unsupported groups collapse, and pagination preserves paused/focused rows. Independent review identified lifecycle/scheduling/timer races; regressions cover the fixes. Further host memory-pressure/meeting testing remains user-owned.
