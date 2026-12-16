use memory_rescue::{
    daemon::{Shared, State},
    policy::{Mode, Policy},
    store::Saved,
};
use std::{
    collections::{BTreeMap, BTreeSet, VecDeque},
    sync::{mpsc, Mutex},
};
fn fixture(dir: std::path::PathBuf) -> Shared {
    Shared {
        state: Mutex::new(State {
            saved: Saved::default(),
            apps: BTreeMap::new(),
            policies: BTreeMap::new(),
            dismissals: BTreeMap::new(),
            host_policy: Policy::default(),
            last_auto_action: None,
            sample: None,
            active: BTreeSet::from([1000]),
            errors: vec![],
            busy: BTreeSet::new(),
            incidents: BTreeSet::new(),
            last_resume: BTreeMap::new(),
            quit_at: BTreeMap::new(),
            events: VecDeque::new(),
        }),
        io: Mutex::new(()),
        dir,
        tx: mpsc::sync_channel(8).0,
        reclaim: mpsc::sync_channel(1).0,
        native: mpsc::sync_channel(1).0,
        logger: mpsc::sync_channel(1).0,
    }
}
#[test]
fn quit_preserves_preferences_and_suspends_automation_until_activation() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    {
        let mut s = sh.state.lock().unwrap();
        s.saved.users.entry(1000).or_default().mode = Mode::Emergency;
        s.busy.insert("1000:pending".into());
    }
    assert!(sh.prepare_quit(1000).is_err());
    assert_eq!(
        sh.state.lock().unwrap().saved.users[&1000].mode,
        Mode::Emergency
    );
    sh.state.lock().unwrap().busy.clear();
    assert!(sh.prepare_quit(1000).is_ok());
    assert_eq!(
        memory_rescue::store::Store::open(dir.path())
            .unwrap()
            .saved
            .users[&1000]
            .mode,
        Mode::Emergency
    );
    assert!(sh.state.lock().unwrap().saved.suspended.contains(&1000));
    assert_eq!(sh.status(1000)["mode"], "observe");
    assert_eq!(sh.status(1000)["configured_mode"], "emergency");
    assert!(sh.activate_session(1000).is_ok());
    assert_eq!(sh.status(1000)["mode"], "emergency");
    assert!(!sh.state.lock().unwrap().saved.suspended.contains(&1000));
    assert!(sh.prepare_quit(1001).is_err());
    assert!(sh.activate_session(1001).is_err());
}

#[test]
fn quit_cannot_abandon_owned_pauses_but_does_not_stop_other_users() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let app: memory_rescue::platform::Application=serde_json::from_value(serde_json::json!({"id":"1000:1","unit":"app-test.scope","label":"test","uid":1000,"relative":"unused","inode":1,"memory":1,"anon":1,"swap":0,"growth":0,"frozen":true,"owned":true,"eligible":true,"reason":"","members":[]})).unwrap();
    {
        let mut s = sh.state.lock().unwrap();
        s.saved.paused.insert(app.id.clone(), app);
        s.saved.users.entry(1001).or_default().mode = Mode::Emergency;
    }
    assert!(sh.prepare_quit(1000).is_err());
    assert_eq!(sh.state.lock().unwrap().saved.paused.len(), 1);
    assert_eq!(
        sh.state.lock().unwrap().saved.users[&1001].mode,
        Mode::Emergency
    );
}

#[test]
fn failed_configuration_save_leaves_previous_configuration_active() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.configure(1000, Mode::Pause, None).unwrap();
    std::fs::create_dir(dir.path().join("state.new")).unwrap();
    assert!(sh.configure(1000, Mode::Emergency, None).is_err());
    assert_eq!(
        sh.state.lock().unwrap().saved.users[&1000].mode,
        Mode::Pause
    );
    let disk: Saved =
        serde_json::from_slice(&std::fs::read(dir.path().join("state.json")).unwrap()).unwrap();
    assert_eq!(disk.users[&1000].mode, Mode::Pause);
}

#[test]
fn pending_actions_are_user_scoped_and_restored_suspend_is_effective() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.configure(1000, Mode::Emergency, None).unwrap();
    sh.state.lock().unwrap().busy.insert("1001:other".into());
    assert!(sh.prepare_quit(1000).is_ok());
    let mut restored = sh.state.lock().unwrap().saved.clone();
    restored.boot = memory_rescue::platform::boot_id();
    memory_rescue::store::Store {
        dir: dir.path().into(),
        saved: restored,
    }
    .save()
    .unwrap();
    let next = fixture(dir.path().into());
    next.state.lock().unwrap().saved = memory_rescue::store::Store::open(dir.path()).unwrap().saved;
    assert_eq!(next.status(1000)["mode"], "observe");
    assert_eq!(next.status(1000)["pending"], serde_json::json!([]));
    next.activate_session(1000).unwrap();
    assert_eq!(next.status(1000)["mode"], "emergency");
}
#[test]
fn scheduling_uses_effective_mode_and_suspended_users_cannot_create_kill_tasks() {
    use memory_rescue::policy::{Candidate, Decision, Severity};
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let mut s = sh.state.lock().unwrap();
    s.saved.users.entry(1000).or_default().mode = Mode::Emergency;
    s.saved.suspended.insert(1000);
    let apps = vec![Candidate {
        id: "1000:1".into(),
        anon: 100,
        growth: 0,
        frozen: false,
        owned: false,
        eligible: true,
    }];
    assert_eq!(
        s.intervention_decision(1000, 1., Severity::Emergency, &apps),
        Decision::Suggest("1000:1".into())
    );
    s.saved.users.entry(1001).or_default().mode = Mode::Emergency;
    let other = [Candidate {
        id: "1001:1".into(),
        ..apps[0].clone()
    }];
    assert_eq!(
        s.intervention_decision(1001, 1., Severity::Emergency, &other),
        Decision::Kill("1001:1".into())
    );
}
#[test]
fn a_short_queued_action_invalidates_a_previously_healthy_countdown() {
    use memory_rescue::{daemon::Task, policy::Sample};
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let app:memory_rescue::platform::Application=serde_json::from_value(serde_json::json!({"id":"1000:1","unit":"app-test.scope","label":"test","uid":1000,"relative":"unused","inode":1,"memory":1,"anon":1,"swap":0,"growth":0,"frozen":false,"owned":false,"eligible":true,"reason":"","members":[]})).unwrap();
    let sample = |at| Sample {
        at,
        total: 16 << 30,
        available: 4 << 30,
        full_us: 0,
    };
    {
        let mut s = sh.state.lock().unwrap();
        s.incidents.insert(1000);
        for at in 0..=11 {
            s.policies
                .entry(1000)
                .or_default()
                .severity(sample(at as f64));
            s.sample = Some(sample(at as f64));
            s.recovery_summary(1000, at as f64);
        }
        assert!(s.recovery_summary(1000, 11.).can_hide);
    }
    let (tx, _rx) = std::sync::mpsc::sync_channel(8);
    let mut sh = sh;
    sh.tx = tx;
    sh.enqueue(Task {
        app,
        action: "quit".into(),
        automatic: false,
        override_guard: false,
    })
    .unwrap();
    let mut s = sh.state.lock().unwrap();
    s.busy.clear();
    assert!(!s.recovery_summary(1000, 11.).can_hide);
}

#[test]
fn recovered_pause_records_keep_the_incident_until_a_fresh_dismissal_window() {
    use memory_rescue::policy::Sample;
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let app:memory_rescue::platform::Application=serde_json::from_value(serde_json::json!({"id":"1000:1","unit":"app-test.scope","label":"test","uid":1000,"relative":"unused","inode":1,"memory":1,"anon":1,"swap":0,"growth":0,"frozen":true,"owned":true,"eligible":true,"reason":"","members":[]})).unwrap();
    let sample = |at| Sample {
        at,
        total: 16 << 30,
        available: 4 << 30,
        full_us: 0,
    };
    let mut s = sh.state.lock().unwrap();
    s.saved.paused.insert(app.id.clone(), app);
    for at in 0..=12 {
        s.policies
            .entry(1000)
            .or_default()
            .severity(sample(at as f64));
        s.sample = Some(sample(at as f64));
        assert!(!s.recovery_summary(1000, at as f64).can_hide);
    }
    s.saved.paused.clear();
    assert!(!s.recovery_summary(1000, 12.).can_hide);
    for at in 13..=22 {
        s.policies
            .get_mut(&1000)
            .unwrap()
            .severity(sample(at as f64));
        s.sample = Some(sample(at as f64));
        s.recovery_summary(1000, at as f64);
    }
    assert!(s.recovery_summary(1000, 22.).can_hide);
}

#[test]
fn failed_activation_save_does_not_remove_suspension() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.configure(1000, Mode::Emergency, None).unwrap();
    sh.prepare_quit(1000).unwrap();
    std::fs::create_dir(dir.path().join("state.new")).unwrap();
    assert!(sh.activate_session(1000).is_err());
    assert!(sh.state.lock().unwrap().saved.suspended.contains(&1000));
    assert_eq!(sh.status(1000)["configured_mode"], "emergency");
    assert_eq!(sh.status(1000)["mode"], "observe");
}

#[test]
fn removal_refuses_unrestored_extension_records() {
    use memory_rescue::store::{ExtensionRecord, Store};
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    sh.state.lock().unwrap().saved.extension_records.insert(
        1000,
        ExtensionRecord {
            uid: 1000,
            username: "person".into(),
            home: "/home/person".into(),
            config_home: "/home/person/.config".into(),
            profile: "user".into(),
            enabled: false,
            disabled: true,
            changed_enabled: true,
            changed_disabled: true,
            db_dir_dev: 1,
            db_dir_ino: 2,
            owner_pid: 0,
            owner_start: 0,
            inflight: false,
            abort_allowed: false,
        },
    );
    let error = sh.prepare_removal().unwrap_err().to_string();
    assert!(error.contains("1000"), "{error}");
    let stored = Store::open(dir.path()).unwrap();
    assert!(stored.saved.uninstalling);
    assert!(stored.saved.extension_records.contains_key(&1000));
}

#[test]
fn extension_intent_serializes_removal_and_preserves_original_membership() {
    use memory_rescue::store::{ExtensionRecord, Store};
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let process = memory_rescue::platform::process_identity(std::process::id()).unwrap();
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    let record = ExtensionRecord {
        uid: 1000,
        username: "person".into(),
        home: "/home/person".into(),
        config_home: "/home/person/.config".into(),
        profile: "user".into(),
        enabled: false,
        disabled: true,
        changed_enabled: true,
        changed_disabled: true,
        db_dir_dev: 1,
        db_dir_ino: 2,
        owner_pid: process.pid,
        owner_start: process.start,
        inflight: true,
        abort_allowed: true,
    };
    sh.begin_extension(record.clone()).unwrap();
    assert!(sh.begin_extension(record.clone()).is_err());
    assert!(sh.prepare_removal().is_err());
    assert!(sh.resolve_extension(1000, false, true).is_err());
    assert!(sh
        .finish_extension(1000, process.pid + 1, process.start)
        .is_err());
    sh.finish_extension(1000, process.pid, process.start)
        .unwrap();
    assert!(sh.resolve_extension(1000, true, false).is_err());
    sh.resolve_extension(1000, false, true).unwrap();
    assert!(Store::open(dir.path())
        .unwrap()
        .saved
        .extension_records
        .is_empty());
}

#[test]
fn extension_crash_recovery_reclaims_only_dead_owner() {
    use memory_rescue::store::ExtensionRecord;
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let process = memory_rescue::platform::process_identity(std::process::id()).unwrap();
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    let record = ExtensionRecord {
        uid: 1000,
        username: "person".into(),
        home: "/home/person".into(),
        config_home: "/home/person/.config".into(),
        profile: "user".into(),
        enabled: false,
        disabled: true,
        changed_enabled: true,
        changed_disabled: true,
        db_dir_dev: 1,
        db_dir_ino: 2,
        owner_pid: process.pid,
        owner_start: process.start,
        inflight: true,
        abort_allowed: true,
    };
    sh.begin_extension(record).unwrap();
    assert!(sh.prepare_removal().is_err());
    assert!(sh
        .recover_extension(1000, process.pid + 1, process.start)
        .is_err());
    sh.state
        .lock()
        .unwrap()
        .saved
        .extension_records
        .get_mut(&1000)
        .unwrap()
        .owner_start = 0;
    sh.recover_extension(1000, process.pid, process.start)
        .unwrap();
    sh.finish_extension(1000, process.pid, process.start)
        .unwrap();
    sh.resolve_extension(1000, false, true).unwrap();
}

#[test]
fn upgrade_retains_extension_record_and_waits_for_inflight_operation() {
    use memory_rescue::store::ExtensionRecord;
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    sh.state.lock().unwrap().saved.extension_records.insert(
        1000,
        ExtensionRecord {
            uid: 1000,
            username: "person".into(),
            home: "/home/person".into(),
            config_home: "/home/person/.config".into(),
            profile: "user".into(),
            enabled: false,
            disabled: true,
            changed_enabled: true,
            changed_disabled: true,
            db_dir_dev: 1,
            db_dir_ino: 2,
            owner_pid: 0,
            owner_start: 0,
            inflight: true,
            abort_allowed: true,
        },
    );
    assert!(sh.prepare_upgrade().is_err());
    sh.state
        .lock()
        .unwrap()
        .saved
        .extension_records
        .get_mut(&1000)
        .unwrap()
        .inflight = false;
    assert!(sh.prepare_upgrade().is_ok());
    assert!(sh
        .state
        .lock()
        .unwrap()
        .saved
        .extension_records
        .contains_key(&1000));
}

#[test]
fn removal_ignores_records_with_no_changed_memberships() {
    use memory_rescue::store::ExtensionRecord;
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    sh.state.lock().unwrap().saved.extension_records.insert(
        1000,
        ExtensionRecord {
            uid: 1000,
            username: "person".into(),
            home: "/home/person".into(),
            config_home: "/home/person/.config".into(),
            profile: "user".into(),
            enabled: true,
            disabled: false,
            changed_enabled: false,
            changed_disabled: false,
            db_dir_dev: 1,
            db_dir_ino: 2,
            owner_pid: 0,
            owner_start: 0,
            inflight: false,
            abort_allowed: false,
        },
    );
    assert!(sh.prepare_removal().is_ok());
    assert!(sh.state.lock().unwrap().saved.extension_records.is_empty());
}

#[test]
fn only_a_new_unmodified_extension_intent_can_be_aborted() {
    use memory_rescue::store::ExtensionRecord;
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    let process = memory_rescue::platform::process_identity(std::process::id()).unwrap();
    let record = ExtensionRecord {
        uid: 1000,
        username: "person".into(),
        home: "/home/person".into(),
        config_home: "/home/person/.config".into(),
        profile: "user".into(),
        enabled: false,
        disabled: false,
        changed_enabled: true,
        changed_disabled: false,
        db_dir_dev: 1,
        db_dir_ino: 2,
        owner_pid: process.pid,
        owner_start: process.start,
        inflight: true,
        abort_allowed: true,
    };
    sh.begin_extension(record.clone()).unwrap();
    sh.abort_extension(1000, process.pid, process.start)
        .unwrap();
    assert!(sh.state.lock().unwrap().saved.extension_records.is_empty());
    sh.begin_extension(record.clone()).unwrap();
    sh.finish_extension(1000, process.pid, process.start)
        .unwrap();
    sh.begin_extension(record).unwrap();
    assert!(sh
        .abort_extension(1000, process.pid, process.start)
        .is_err());
    assert!(sh
        .state
        .lock()
        .unwrap()
        .saved
        .extension_records
        .contains_key(&1000));
}

#[test]
fn extension_records_are_user_scoped_and_failed_saves_do_not_apply() {
    use memory_rescue::store::ExtensionRecord;
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    let process = memory_rescue::platform::process_identity(std::process::id()).unwrap();
    let record = ExtensionRecord {
        uid: 1000,
        username: "person".into(),
        home: "/home/person".into(),
        config_home: "/home/person/.config".into(),
        profile: "user".into(),
        enabled: false,
        disabled: false,
        changed_enabled: true,
        changed_disabled: false,
        db_dir_dev: 1,
        db_dir_ino: 2,
        owner_pid: process.pid,
        owner_start: process.start,
        inflight: true,
        abort_allowed: true,
    };
    let external = dir.path().join("external");
    std::fs::write(&external, "keep").unwrap();
    std::os::unix::fs::symlink(&external, dir.path().join("state.new")).unwrap();
    assert!(sh.begin_extension(record.clone()).is_err());
    assert!(sh.state.lock().unwrap().saved.extension_records.is_empty());
    assert_eq!(std::fs::read_to_string(&external).unwrap(), "keep");
    std::fs::remove_file(dir.path().join("state.new")).unwrap();
    sh.begin_extension(record).unwrap();
    sh.finish_extension(1000, process.pid, process.start)
        .unwrap();
    assert!(sh.prepare_removal().is_err());
    assert!(sh.resolve_extension(1001, false, false).is_err());
    assert!(sh
        .state
        .lock()
        .unwrap()
        .saved
        .extension_records
        .contains_key(&1000));
}

#[test]
fn extension_setup_rejects_a_replaced_database_directory() {
    use memory_rescue::store::ExtensionRecord;
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    sh.state.lock().unwrap().saved.boot = memory_rescue::platform::boot_id();
    let process = memory_rescue::platform::process_identity(std::process::id()).unwrap();
    let mut record = ExtensionRecord {
        uid: 1000,
        username: "person".into(),
        home: "/home/person".into(),
        config_home: "/home/person/.config".into(),
        profile: "user".into(),
        enabled: false,
        disabled: false,
        changed_enabled: true,
        changed_disabled: false,
        db_dir_dev: 1,
        db_dir_ino: 2,
        owner_pid: process.pid,
        owner_start: process.start,
        inflight: true,
        abort_allowed: true,
    };
    sh.begin_extension(record.clone()).unwrap();
    sh.finish_extension(1000, process.pid, process.start)
        .unwrap();
    record.db_dir_ino = 3;
    assert!(sh.begin_extension(record).is_err());
    assert_eq!(
        sh.state.lock().unwrap().saved.extension_records[&1000].db_dir_ino,
        2
    );
}

#[test]
fn status_exposes_translatable_diagnostics_without_changing_legacy_messages() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let app: memory_rescue::platform::Application = serde_json::from_value(serde_json::json!({"id":"1000:1","unit":"app-test.scope","label":"test","uid":1000,"relative":"unused","inode":1,"memory":1,"anon":1,"swap":0,"growth":0,"frozen":false,"owned":false,"eligible":false,"reason":"Empty or mixed-credential scope","members":[]})).unwrap();
    {
        let mut s = sh.state.lock().unwrap();
        s.apps.insert(1000, vec![app]);
        s.errors = vec![
            "MVP supports Ubuntu 24.04 or later".into(),
            "Required interface missing: /proc/pressure/memory".into(),
            "External error".into(),
        ];
    }
    let status = sh.status(1000);
    assert_eq!(
        status["applications"][0]["reason"],
        "Empty or mixed-credential scope"
    );
    assert_eq!(
        status["applications"][0]["reason_code"],
        "empty_or_mixed_credentials"
    );
    assert_eq!(status["capability_errors"][2], "External error");
    assert_eq!(
        status["capability_diagnostics"][0]["code"],
        "unsupported_os"
    );
    assert_eq!(
        status["capability_diagnostics"][1]["params"]["path"],
        "/proc/pressure/memory"
    );
    assert!(status["capability_diagnostics"][2]["code"].is_null());
}

#[test]
fn status_filters_quit_at_by_user_and_prunes_stale_entries() {
    let dir = tempfile::tempdir().unwrap();
    let sh = fixture(dir.path().into());
    let live_app: memory_rescue::platform::Application =
        serde_json::from_value(serde_json::json!({
            "id": "1000:1",
            "unit": "app-live.scope",
            "label": "live",
            "uid": 1000,
            "relative": "unused",
            "inode": 1,
            "memory": 1,
            "anon": 1,
            "swap": 0,
            "growth": 0,
            "frozen": false,
            "owned": false,
            "eligible": true,
            "reason": "",
            "members": []
        }))
        .unwrap();
    {
        let mut s = sh.state.lock().unwrap();
        s.apps.insert(1000, vec![live_app]);
        s.quit_at.insert("1000:1".into(), 10.0);
        s.quit_at.insert("1000:2".into(), 10.0);
        s.quit_at.insert("1000:3".into(), 25.0);
        s.quit_at.insert("1001:9".into(), 12.0);
    }
    let user_status = sh.status(1000);
    let user_quit = user_status["quit_at"].as_object().unwrap();
    assert!(user_quit.contains_key("1000:1"));
    assert!(user_quit.contains_key("1000:2"));
    assert!(!user_quit.contains_key("1001:9"));

    let other_status = sh.status(1001);
    let other_quit = other_status["quit_at"].as_object().unwrap();
    assert!(other_quit.contains_key("1001:9"));
    assert!(!other_quit.contains_key("1000:1"));

    {
        let mut s = sh.state.lock().unwrap();
        s.prune_quit_at(30.0);
        assert!(s.quit_at.contains_key("1000:1"));
        assert!(!s.quit_at.contains_key("1000:2"));
        assert!(s.quit_at.contains_key("1000:3"));
        assert!(!s.quit_at.contains_key("1001:9"));
    }
}

#[test]
fn native_quit_matching_requires_both_pid_and_start_time() {
    use memory_rescue::{platform::PidRef, quit::matches_member};
    let members = [PidRef {
        pid: 4242,
        start: 9001,
    }];
    assert!(matches_member(
        &members,
        &PidRef {
            pid: 4242,
            start: 9001,
        }
    ));
    assert!(!matches_member(
        &members,
        &PidRef {
            pid: 4242,
            start: 9002,
        }
    ));
    assert!(!matches_member(
        &members,
        &PidRef {
            pid: 4243,
            start: 9001,
        }
    ));
}
