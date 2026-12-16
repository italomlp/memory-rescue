//! Conservative validation for the extension settings profile.
//! Unrecognized profiles are not changed automatically.
use anyhow::{bail, Result};
use std::{collections::BTreeMap, path::Path};

/// The default profile may still be redefined by an administrator. Only the
/// usual user database followed by optional system databases is supported.
pub fn default_profile_definition(contents: Option<&str>) -> Result<()> {
    let Some(contents) = contents else {
        return Ok(());
    };
    if contents.len() > 16 * 1024 {
        bail!("dconf profile is too large");
    }
    let mut entries = contents
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty() && !line.starts_with('#'));
    if entries.next() != Some("user-db:user") {
        bail!("Custom dconf database requires manual setup");
    }
    for entry in entries {
        if !entry.strip_prefix("system-db:").is_some_and(|name| {
            !name.is_empty()
                && name
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"_-".contains(&c))
        }) {
            bail!("Unsupported dconf profile entry");
        }
    }
    Ok(())
}

fn verify_system_profile() -> Result<()> {
    use std::{fs, os::unix::fs::MetadataExt};
    let path = Path::new("/etc/dconf/profile/user");
    match fs::symlink_metadata(path) {
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => default_profile_definition(None),
        Err(e) => Err(e.into()),
        Ok(metadata) => {
            if !metadata.is_file()
                || metadata.uid() != 0
                || metadata.mode() & 0o022 != 0
                || metadata.len() > 16 * 1024
            {
                bail!("Untrusted dconf profile definition");
            }
            default_profile_definition(Some(&fs::read_to_string(path)?))
        }
    }
}

/// Extract only the settings-related environment values. The input is never
/// logged or persisted: process environments can contain private information.
pub fn default_profile_matches(environment: &[u8], expected_home: &str) -> Result<()> {
    if environment.len() > 1024 * 1024 {
        bail!("Session environment too large");
    }
    if !Path::new(expected_home).is_absolute() {
        bail!("Invalid account home");
    }
    let mut values = BTreeMap::new();
    for item in environment.split(|b| *b == 0).filter(|b| !b.is_empty()) {
        let Some(split) = item.iter().position(|b| *b == b'=') else {
            continue;
        };
        let key = &item[..split];
        if ![
            b"HOME".as_slice(),
            b"XDG_CONFIG_HOME",
            b"DCONF_PROFILE",
            b"GSETTINGS_BACKEND",
        ]
        .contains(&key)
        {
            continue;
        }
        let name = std::str::from_utf8(key)?;
        let value = std::str::from_utf8(&item[split + 1..])?;
        if values.insert(name, value).is_some() {
            bail!("Ambiguous session settings environment");
        }
    }
    if values.get("HOME") != Some(&expected_home) {
        bail!("Account home does not match session");
    }
    let config = Path::new(expected_home).join(".config");
    if values
        .get("XDG_CONFIG_HOME")
        .is_some_and(|v| Path::new(v) != config)
    {
        bail!("Custom GNOME settings directory requires manual setup");
    }
    if values.get("DCONF_PROFILE").is_some_and(|v| *v != "user") {
        bail!("Custom dconf profile requires manual setup");
    }
    if values
        .get("GSETTINGS_BACKEND")
        .is_some_and(|v| *v != "dconf")
    {
        bail!("Unsupported GSettings backend");
    }
    Ok(())
}

/// Resolve the account using NSS instead of trusting a client-supplied name.
pub fn account(uid: u32) -> Result<(String, String)> {
    let (name, home, _) = account_details(uid)?;
    Ok((name, home))
}

pub(crate) fn account_details(uid: u32) -> Result<(String, String, u32)> {
    use std::{ffi::CStr, ptr};
    let mut pwd: libc::passwd = unsafe { std::mem::zeroed() };
    let mut result = ptr::null_mut();
    let mut buffer = vec![0u8; 128 * 1024];
    let code = unsafe {
        libc::getpwuid_r(
            uid,
            &mut pwd,
            buffer.as_mut_ptr().cast(),
            buffer.len(),
            &mut result,
        )
    };
    if code != 0 || result.is_null() || pwd.pw_name.is_null() || pwd.pw_dir.is_null() {
        bail!("Unable to verify user account");
    }
    let name = unsafe { CStr::from_ptr(pwd.pw_name) }.to_str()?.to_owned();
    let home = unsafe { CStr::from_ptr(pwd.pw_dir) }.to_str()?.to_owned();
    if name.is_empty() || !Path::new(&home).is_absolute() {
        bail!("Invalid account identity");
    }
    Ok((name, home, pwd.pw_gid))
}

/// Check both the frontend and the actual Shell use the account's default
/// profile. Reject PID replacement, unknown owners, and non-Shell executables.
pub fn verify_processes(
    uid: u32,
    frontend_pid: u32,
    shell_pid: u32,
    dconf_pid: u32,
) -> Result<(String, String)> {
    use std::{fs, io::Read, os::unix::fs::MetadataExt};
    let (name, home) = account(uid)?;
    verify_system_profile()?;
    let expected_shell = fs::canonicalize("/usr/bin/gnome-shell")?;
    let expected_dconf = fs::canonicalize("/usr/libexec/dconf-service")?;
    for (pid, expected_exe) in [
        (frontend_pid, None),
        (shell_pid, Some(&expected_shell)),
        (dconf_pid, Some(&expected_dconf)),
    ] {
        let before = crate::platform::process_identity(pid)?;
        let dir = format!("/proc/{pid}");
        if fs::metadata(&dir)?.uid() != uid {
            bail!("Session process belongs to another user");
        }
        if let Some(exe) = expected_exe {
            if fs::canonicalize(format!("{dir}/exe"))? != *exe {
                bail!("Unexpected session service executable");
            }
        }
        let mut environment = Vec::new();
        fs::File::open(format!("{dir}/environ"))?
            .take(1024 * 1024 + 1)
            .read_to_end(&mut environment)?;
        default_profile_matches(&environment, &home)?;
        if crate::platform::process_identity(pid)? != before {
            bail!("Session process changed during inspection");
        }
    }
    Ok((name, home))
}
