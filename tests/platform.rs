use memory_rescue::platform::*;
#[test]
fn parses_memory_and_full_psi_without_assuming_field_order() {
    let s = parse_sample(
        "SwapTotal: 20 kB\nMemAvailable: 42 kB\nMemTotal: 100 kB\n",
        "some avg10=2 total=999\nfull avg10=0 total=123\n",
        1.,
    )
    .unwrap();
    assert_eq!(s.available, 43008);
    assert_eq!(s.total, 102400);
    assert_eq!(s.full_us, 123);
}
#[test]
fn missing_memory_fields_are_errors_not_zero() {
    assert!(parse_sample("MemTotal: 20 kB\n", "full total=1", 0.).is_err());
}
#[test]
fn rejects_path_traversal_and_aggregate_groups() {
    assert!(!valid_scope_relative("../app-x.scope", 1000));
    assert!(!valid_scope_relative(
        "user.slice/user-1000.slice/user@1000.service/app.slice",
        1000
    ));
    assert!(!valid_scope_relative(
        "user.slice/user-1001.slice/user@1001.service/app.slice/app-x.scope",
        1000
    ));
    assert!(valid_scope_relative(
        "user.slice/user-1000.slice/user@1000.service/app.slice/app-x.scope",
        1000
    ));
}
#[test]
fn excludes_user_manager_scope_structurally() {
    assert!(!valid_scope_relative(
        "user.slice/user-1000.slice/user@1000.service/init.scope",
        1000
    ));
}
#[test]
fn inode_change_invalidates_target() {
    let d = tempfile::tempdir().unwrap();
    let p = d.path().join("group");
    std::fs::create_dir(&p).unwrap();
    let old = directory_identity(&p).unwrap();
    std::fs::rename(&p, d.path().join("old")).unwrap();
    std::fs::create_dir(&p).unwrap();
    assert_ne!(old, directory_identity(&p).unwrap());
}
#[test]
fn pinned_directory_does_not_follow_control_file_symlinks() {
    let d = tempfile::tempdir().unwrap();
    let outside = d.path().join("outside");
    std::fs::write(&outside, "unchanged").unwrap();
    let group = d.path().join("group");
    std::fs::create_dir(&group).unwrap();
    std::os::unix::fs::symlink(&outside, group.join("cgroup.freeze")).unwrap();
    let dir = ControlDir::open(&group).unwrap();
    assert!(dir.write("cgroup.freeze", "1").is_err());
    assert_eq!(std::fs::read_to_string(outside).unwrap(), "unchanged");
}
#[test]
fn pending_freeze_blocks_removal_before_frozen_event() {
    let d = tempfile::tempdir().unwrap();
    std::fs::write(d.path().join("cgroup.freeze"), "1\n").unwrap();
    std::fs::write(d.path().join("cgroup.events"), "frozen 0\n").unwrap();
    let dir = ControlDir::open(d.path()).unwrap();
    assert!(pause_requested(&dir).unwrap());
}
