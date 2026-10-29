use memory_rescue::{
    policy::{Sample, Thresholds},
    recovery::{Dismissal, RecoveryInput},
};
fn sample(at: f64, available: u64) -> Sample {
    Sample {
        at,
        total: 16 << 30,
        available,
        full_us: 0,
    }
}
#[test]
fn dismissal_counts_only_after_all_blockers_clear_and_resets_independently() {
    let mut d = Dismissal::default();
    let t = Thresholds::default();
    let update = |d: &mut Dismissal, at, paused, pending, available, psi| {
        d.observe(RecoveryInput {
            required: true,
            sample: Some(&sample(at, available)),
            now: at,
            thresholds: &t,
            full_fraction: psi,
            pressure_ready: true,
            paused,
            pending,
        })
    };
    let r = update(&mut d, 0., 2, 1, 500 << 20, 0.02);
    assert_eq!(
        r.additional_available_bytes,
        Some(((16_u64 << 30) as f64 * 0.1) as u64 + 1 - (500 << 20))
    );
    assert!(r.blockers.contains(&"paused"));
    assert!(r.blockers.contains(&"pending"));
    assert!(r.blockers.contains(&"headroom"));
    assert!(r.blockers.contains(&"stalls"));
    assert!(!r.can_hide);
    assert!(!update(&mut d, 20., 1, 0, 4 << 30, 0.).can_hide);
    assert_eq!(
        update(&mut d, 21., 0, 0, 4 << 30, 0.).stable_remaining_seconds,
        Some(10.)
    );
    for at in 22..25 {
        update(&mut d, at as f64, 0, 0, 4 << 30, 0.);
    }
    assert_eq!(
        update(&mut d, 25., 0, 0, 4 << 30, 0.).stable_remaining_seconds,
        Some(6.)
    );
    assert!(!update(&mut d, 26., 0, 1, 4 << 30, 0.).can_hide);
    assert_eq!(
        update(&mut d, 27., 0, 0, 4 << 30, 0.).stable_remaining_seconds,
        Some(10.)
    );
    for at in 28..37 {
        update(&mut d, at as f64, 0, 0, 4 << 30, 0.);
    }
    assert!(update(&mut d, 37., 0, 0, 4 << 30, 0.).can_hide);
    assert!(!update(&mut d, 38., 0, 0, 4 << 30, 0.01).can_hide);
}
#[test]
fn missing_stale_and_unready_samples_never_show_a_ready_countdown() {
    let mut d = Dismissal::default();
    let t = Thresholds::default();
    let s = sample(0., 8 << 30);
    for (sample, now, ready) in [
        (None, 0., true),
        (Some(&s), 2., true),
        (Some(&s), 0., false),
    ] {
        let r = d.observe(RecoveryInput {
            required: true,
            sample,
            now,
            thresholds: &t,
            full_fraction: 0.,
            pressure_ready: ready,
            paused: 0,
            pending: 0,
        });
        assert!(!r.can_hide);
        assert_eq!(r.stable_remaining_seconds, None);
        assert!(r.blockers.contains(&"measurement"));
    }
}
#[test]
fn an_unobserved_sampling_gap_cannot_count_as_stable_time() {
    let mut d = Dismissal::default();
    let t = Thresholds::default();
    for at in [0., 1., 2.] {
        d.observe(RecoveryInput {
            required: true,
            sample: Some(&sample(at, 4 << 30)),
            now: at,
            thresholds: &t,
            full_fraction: 0.,
            pressure_ready: true,
            paused: 0,
            pending: 0,
        });
    }
    let r = d.observe(RecoveryInput {
        required: true,
        sample: Some(&sample(20., 4 << 30)),
        now: 20.,
        thresholds: &t,
        full_fraction: 0.,
        pressure_ready: true,
        paused: 0,
        pending: 0,
    });
    assert!(!r.can_hide);
    assert_eq!(r.stable_remaining_seconds, Some(10.));
}
