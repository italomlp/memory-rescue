use memory_rescue::policy::*;
const G: u64 = 1024 * 1024 * 1024;
fn s(at: f64, avail: u64, full: u64) -> Sample {
    Sample {
        at,
        total: 32 * G,
        available: avail,
        full_us: full,
    }
}
fn app(id: &str, anon: u64, growth: i64) -> Candidate {
    Candidate {
        id: id.into(),
        anon,
        growth,
        frozen: false,
        owned: false,
        eligible: true,
    }
}
#[test]
fn low_headroom_requires_two_seconds() {
    let mut p = Policy::default();
    assert_eq!(p.severity(s(0., G, 0)), Severity::Normal);
    assert_eq!(p.severity(s(1., G, 0)), Severity::Normal);
    assert_eq!(p.severity(s(2., G, 0)), Severity::Pressure);
}
#[test]
fn psi_uses_stall_delta_not_lifetime_counter() {
    let mut p = Policy::default();
    p.severity(s(0., 2 * G, 9000000));
    assert_eq!(p.severity(s(1., 2 * G, 9060000)), Severity::Pressure);
    assert_eq!(p.severity(s(2., 2 * G, 9060000)), Severity::Normal);
}
#[test]
fn low_headroom_without_stalls_is_not_emergency() {
    let mut p = Policy::default();
    p.severity(s(0., G / 4, 0));
    assert_ne!(p.severity(s(1., G / 4, 0)), Severity::Emergency);
}
#[test]
fn severe_stalls_and_low_headroom_are_emergency() {
    let mut p = Policy::default();
    p.severity(s(0., G / 4, 0));
    assert_eq!(p.severity(s(1., G / 4, 200000)), Severity::Emergency);
}
#[test]
fn sustained_growth_predicts_exhaustion() {
    let mut p = Policy::default();
    p.severity(s(0., 3 * G, 0));
    assert_eq!(p.severity(s(1., 2 * G, 0)), Severity::Pressure);
}
#[test]
fn observation_suggests_but_never_pauses_or_kills() {
    let mut p = Policy::default();
    assert_eq!(
        p.decide(0., Severity::Emergency, Mode::Observe, &[app("a", G, 0)]),
        Decision::Suggest("a".into())
    );
}
#[test]
fn ranking_uses_anon_then_growth_without_app_names() {
    let mut p = Policy::default();
    let apps = [
        app("browser", G, 2),
        app("build", G, 3),
        app("editor", G / 2, 100),
    ];
    assert_eq!(
        p.decide(0., Severity::Pressure, Mode::Pause, &apps),
        Decision::Pause("build".into())
    );
}
#[test]
fn unsupported_and_externally_frozen_scopes_are_not_targets() {
    let mut p = Policy::default();
    let mut a = app("a", 2 * G, 0);
    a.eligible = false;
    let mut b = app("b", G, 0);
    b.frozen = true;
    assert_eq!(
        p.decide(0., Severity::Pressure, Mode::Pause, &[a, b]),
        Decision::None
    );
}
#[test]
fn kill_limit_survives_short_recovery() {
    let mut p = Policy::default();
    let apps = [app("a", 3 * G, 0), app("b", 2 * G, 0), app("c", G, 0)];
    assert_eq!(
        p.decide(0., Severity::Emergency, Mode::Emergency, &apps),
        Decision::Kill("a".into())
    );
    assert_eq!(
        p.decide(0.25, Severity::Emergency, Mode::Emergency, &apps),
        Decision::None
    );
    assert_eq!(
        p.decide(1., Severity::Emergency, Mode::Emergency, &apps),
        Decision::Kill("b".into())
    );
    assert_eq!(
        p.decide(2., Severity::Emergency, Mode::Emergency, &apps),
        Decision::None
    );
    p.decide(3., Severity::Normal, Mode::Emergency, &apps);
    assert_eq!(
        p.decide(10., Severity::Emergency, Mode::Emergency, &apps),
        Decision::None
    );
}
#[test]
fn close_requires_ten_seconds_and_no_paused_apps() {
    let mut p = Policy::default();
    p.severity(s(0., 8 * G, 0));
    p.severity(s(1., 8 * G, 0));
    assert!(!p.can_close(5., 0));
    for i in 2..=11 {
        p.severity(s(i as f64, 8 * G, 0));
    }
    assert!(p.can_close(11., 0));
    assert!(!p.can_close(11., 1));
}
#[test]
fn kill_allowance_resets_only_after_stable_sixty_seconds() {
    let mut p = Policy::default();
    let a = [app("a", G, 0)];
    p.decide(0., Severity::Emergency, Mode::Emergency, &a);
    for i in 1..=60 {
        p.severity(s(i as f64, 8 * G, 0));
    }
    assert_eq!(
        p.decide(60., Severity::Emergency, Mode::Emergency, &a),
        Decision::None
    );
    for i in 61..=62 {
        p.severity(s(i as f64, 8 * G, 0));
    }
    assert_eq!(
        p.decide(62., Severity::Emergency, Mode::Emergency, &a),
        Decision::Kill("a".into())
    );
}
#[test]
fn resumption_invalidates_previously_stable_close_window() {
    let mut p = Policy::default();
    for i in 0..=12 {
        p.severity(s(i as f64, 8 * G, 0));
    }
    assert!(p.can_close(12., 0));
    p.invalidate_recovery();
    assert!(!p.can_close(12., 0));
    p.severity(s(13., 8 * G, 0));
    assert!(!p.can_close(22., 0));
    p.severity(s(23., 8 * G, 0));
    assert!(p.can_close(23., 0));
}
