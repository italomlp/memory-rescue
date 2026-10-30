use memory_rescue::{policy::Mode, store::Store};
#[test]
fn extension_record_survives_restart_and_reboot() {
    use memory_rescue::store::ExtensionRecord;
    let d = tempfile::tempdir().unwrap();
    let mut store = Store::open(d.path()).unwrap();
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
        owner_pid: 0,
        owner_start: 0,
        inflight: false,
        abort_allowed: false,
    };
    store.saved.extension_records.insert(1000, record.clone());
    store.saved.boot = "previous-boot".into();
    store.save().unwrap();
    assert_eq!(
        Store::open(d.path())
            .unwrap()
            .saved
            .extension_records
            .get(&1000),
        Some(&record)
    );
}
#[test]
fn persists_enabled_mode_but_does_not_discard_corrupt_recovery_state() {
    let d = tempfile::tempdir().unwrap();
    {
        let mut s = Store::open(d.path()).unwrap();
        s.saved.users.entry(1000).or_default().mode = Mode::Pause;
        s.save().unwrap();
    }
    let s = Store::open(d.path()).unwrap();
    assert_eq!(s.saved.users[&1000].mode, Mode::Pause);
    std::fs::write(d.path().join("state.json"), "broken").unwrap();
    assert!(Store::open(d.path()).is_err());
}
#[test]
fn state_symlink_cannot_overwrite_an_external_file() {
    let d = tempfile::tempdir().unwrap();
    let x = d.path().join("outside");
    std::fs::write(&x, "safe").unwrap();
    std::os::unix::fs::symlink(&x, d.path().join("state.new")).unwrap();
    assert!(Store::open(d.path()).is_err());
    assert_eq!(std::fs::read_to_string(&x).unwrap(), "safe");
}

#[test]
fn same_boot_retains_suspension_and_reboot_retains_preferences_only() {
    let d = tempfile::tempdir().unwrap();
    let mut store = Store::open(d.path()).unwrap();
    store.saved.users.entry(1000).or_default().mode = Mode::Emergency;
    store
        .saved
        .users
        .get_mut(&1000)
        .unwrap()
        .thresholds
        .recover_fraction = 0.15;
    store.saved.suspended.insert(1000);
    store.save().unwrap();
    let mut restarted = Store::open(d.path()).unwrap();
    assert!(restarted.saved.suspended.contains(&1000));
    restarted.saved.boot = "previous-boot".into();
    restarted.save().unwrap();
    let rebooted = Store::open(d.path()).unwrap();
    assert!(!rebooted.saved.suspended.contains(&1000));
    assert_eq!(rebooted.saved.users[&1000].mode, Mode::Emergency);
    assert_eq!(
        rebooted.saved.users[&1000].thresholds.recover_fraction,
        0.15
    );
}

#[test]
fn legacy_state_without_suspension_migrates_without_changing_preferences() {
    let d = tempfile::tempdir().unwrap();
    let mut store = Store::open(d.path()).unwrap();
    store.saved.users.entry(1000).or_default().mode = Mode::Emergency;
    let mut value = serde_json::to_value(&store.saved).unwrap();
    value.as_object_mut().unwrap().remove("suspended");
    std::fs::write(
        d.path().join("state.json"),
        serde_json::to_vec(&value).unwrap(),
    )
    .unwrap();
    let loaded = Store::open(d.path()).unwrap();
    assert_eq!(loaded.saved.users[&1000].mode, Mode::Emergency);
    assert!(loaded.saved.suspended.is_empty());
}
