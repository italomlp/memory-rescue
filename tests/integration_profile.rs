use memory_rescue::integration::default_profile_matches;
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
    assert!(memory_rescue::integration::verify_processes(uid, pid, pid).is_err());
}
