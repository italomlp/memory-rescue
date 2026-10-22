use memory_rescue::{policy::Mode, store::Store};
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
