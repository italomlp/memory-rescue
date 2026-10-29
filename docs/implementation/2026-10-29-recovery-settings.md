# Recovery and settings implementation ledger

Approved specification: the user-approved “Memory Rescue: clearer recovery and persistent settings” plan in this chat.

Tasks: (1) controller recovery summary/countdown; (2) durable configured mode and same-boot suspension; (3) UI recovery/settings/list behavior; (4) verification, independent review, documentation and patch prerelease.

Pre-flight: recovery summary is the authority for both can_close and UI; configured_mode is distinct from effective mode; frontend activation restores saved settings but never authorizes a new mode. Existing emergency budget and application ranking remain unchanged.

Ruling: use a feature branch in the existing dedicated project checkout, keeping source and build caches in their established locations. No new checkout or app deployment is necessary to implement the change.

Ruling: persist Quit suspension with the current boot's state, reset it on boot change, and clear it only on explicit same-user frontend activation or an authorized Apply. This prevents a same-boot controller restart from undoing Quit.

Task 1 complete: controller recovery summary and independent dismissal timer; threshold/rounding/blocker/countdown/stale/gap tests pass.
Task 2 complete: transactional settings changes; boot-scoped suspension; authenticated session activation; migration/reboot/failed-save/other-user tests pass.
Task 3 complete: recovery panel, saved/effective/draft settings, real row ordering, collapsed groups and explicit loading; offline GTK integration passes.

Final review identified and fixed: effective mode must govern scheduling as well as execution; accepted actions must synchronously reset the dismissal timer; activation/configuration and Quit must be serialized. Covering regressions were observed failing then passing. Additional fixes protect restored pause incidents and reject pre-Apply status responses after save completion. Focused rows remain visible across pagination boundaries.

Ruling: all lifecycle-changing frontend calls share one worker lock; Quit waits for in-flight settings saves, and it executes after any existing session activation. This prevents a successful Quit from being undone by an earlier request.

Validation limitation: post-rename directory-fsync storage failure remains untested; pre-commit write failures retain previous active configuration. No deliberate host pressure or real application intervention is used for this change.

Task 4 verification: Rust 39 passed + isolated D-Bus 1; Python 19 passed + isolated tray 1; offline GTK integration passed; fmt/Clippy and isolated package install/purge passed. Independent review's three Important findings are fixed; its pagination focus note is also covered. No remaining known Important or Critical review findings. Scope is synthetic/offline verification and patch delivery; no deliberate working-desktop exhaustion.
