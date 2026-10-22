use memory_rescue::{platform::*, policy::*};
#[test]
fn queued_kill_is_cancelled_after_observe_recovery_logout_or_stale_sample() {
    assert!(!automatic_allowed(
        "force-quit",
        Mode::Observe,
        Severity::Emergency,
        0.,
        true,
        false
    ));
    assert!(!automatic_allowed(
        "force-quit",
        Mode::Emergency,
        Severity::Normal,
        0.,
        true,
        false
    ));
    assert!(!automatic_allowed(
        "force-quit",
        Mode::Emergency,
        Severity::Emergency,
        0.,
        false,
        false
    ));
    assert!(!automatic_allowed(
        "force-quit",
        Mode::Emergency,
        Severity::Emergency,
        2.,
        true,
        false
    ));
    assert!(automatic_allowed(
        "force-quit",
        Mode::Emergency,
        Severity::Emergency,
        0.,
        true,
        false
    ));
}
#[test]
fn session_and_unknown_custom_slices_are_not_application_boundaries() {
    assert!(!valid_scope_relative(
        "user.slice/user-1000.slice/user@1000.service/session.slice/session.scope",
        1000
    ));
    assert!(!valid_scope_relative(
        "user.slice/user-1000.slice/user@1000.service/custom.slice/shared.scope",
        1000
    ));
    assert!(valid_scope_relative(
        "user.slice/user-1000.slice/user@1000.service/app.slice/app-ai.slice/worker.scope",
        1000
    ));
}
#[test]
fn inspection_errors_do_not_forget_pause_ownership() {
    assert!(!identity_gone(
        Err(std::io::Error::from(std::io::ErrorKind::PermissionDenied)),
        10
    ));
    assert!(!identity_gone(
        Err(std::io::Error::from(std::io::ErrorKind::Other)),
        10
    ));
    assert!(identity_gone(
        Err(std::io::Error::from(std::io::ErrorKind::NotFound)),
        10
    ));
    assert!(identity_gone(Ok(11), 10));
}
#[test]
fn host_budget_is_shared_across_sessions_and_restores_after_restart() {
    let mut budget = HostBudget::default();
    assert!(budget.reserve(0., "1000:1"));
    assert!(!budget.reserve(0., "1001:2"));
    assert!(budget.reserve(1., "1001:2"));
    let json = serde_json::to_string(&budget).unwrap();
    let mut restored: HostBudget = serde_json::from_str(&json).unwrap();
    assert!(!restored.reserve(2., "1002:3"));
    restored.observe(3., true);
    restored.observe(62., true);
    assert!(!restored.reserve(62., "1002:3"));
    restored.observe(63., true);
    assert!(restored.reserve(63., "1002:3"));
}
#[test]
fn owned_recovery_tolerates_parent_exit_but_normal_targeting_does_not() {
    let before = [PidRef { pid: 100, start: 1 }];
    let now = [PidRef { pid: 101, start: 2 }];
    assert!(!membership_matches(&now, &before, false));
    assert!(membership_matches(&now, &before, true));
    assert!(!membership_matches(&[], &before, true));
}
