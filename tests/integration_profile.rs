use memory_rescue::integration::default_profile_matches;
#[test]
fn rejects_redirected_or_malformed_system_profiles() {
    use memory_rescue::integration::default_profile_definition as check;
    assert!(check(None).is_ok());
    assert!(check(Some("# default\nuser-db:user\nsystem-db:local\n")).is_ok());
    assert!(check(Some("user-db:other\n")).is_err());
    assert!(check(Some("system-db:local\nuser-db:user\n")).is_err());
    assert!(check(Some("user-db:user\nuser-db:other\n")).is_err());
    assert!(check(Some("user-db:user\nsystem-db:../other\n")).is_err());
}
#[test]
fn accepts_only_default_profile_and_correct_account() {
    assert!(default_profile_matches(
        b"HOME=/home/person\0XDG_CURRENT_DESKTOP=GNOME\0",
        "/home/person"
    )
    .is_ok());
    assert!(default_profile_matches(b"HOME=/home/other\0", "/home/person").is_err());
    assert!(default_profile_matches(
        b"HOME=/home/person\0XDG_CONFIG_HOME=/tmp/other\0",
        "/home/person"
    )
    .is_err());
    assert!(
        default_profile_matches(b"HOME=/home/person\0DCONF_PROFILE=other\0", "/home/person")
            .is_err()
    );
    assert!(default_profile_matches(
        b"HOME=/home/person\0GSETTINGS_BACKEND=memory\0",
        "/home/person"
    )
    .is_err());
    assert!(
        default_profile_matches(b"HOME=/home/person\0HOME=/home/person\0", "/home/person").is_err()
    );
}

#[test]
fn rejects_a_non_shell_process_as_shell() {
    let uid = unsafe { libc::getuid() };
    let pid = std::process::id();
    assert!(memory_rescue::integration::verify_processes(uid, pid, pid, pid).is_err());
}
