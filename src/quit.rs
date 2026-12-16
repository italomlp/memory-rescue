use crate::{
    integration,
    platform::{self, Application},
};
use anyhow::{bail, Context, Result};
use std::{
    collections::BTreeMap,
    fs::File,
    io::{self, Seek},
    os::{fd::FromRawFd, unix::process::CommandExt},
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};

pub(crate) fn request(app: &Application) -> Result<()> {
    if app.uid == 0 {
        bail!("Native Quit requires a non-root graphical user");
    }
    let uid = app.uid;
    let (_, _, gid) = integration::account_details(uid)?;
    // An anonymous file keeps scope membership out of process arguments and avoids
    // blocking on a pipe if the user-side helper stops reading.
    let fd = unsafe { libc::memfd_create(c"memory-rescue-quit".as_ptr(), libc::MFD_CLOEXEC) };
    if fd < 0 {
        return Err(io::Error::last_os_error().into());
    }
    let mut input = unsafe { File::from_raw_fd(fd) };
    serde_json::to_writer(&mut input, app)?;
    input.rewind()?;
    let mut command = Command::new(std::env::current_exe()?);
    command
        .arg("--native-quit-helper")
        .current_dir("/")
        .env_clear()
        .stdin(input)
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    // Only async-signal-safe credential operations run between fork and exec.
    unsafe {
        command.pre_exec(move || {
            if libc::setgroups(0, std::ptr::null()) != 0
                || libc::setresgid(gid, gid, gid) != 0
                || libc::setresuid(uid, uid, uid) != 0
            {
                return Err(io::Error::last_os_error());
            }
            Ok(())
        });
    }
    let mut child = command
        .spawn()
        .context("Could not start the session Quit helper")?;
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        if let Some(status) = child.try_wait()? {
            if status.success() {
                return Ok(());
            }
            bail!("Native Quit unavailable; close the application from its window");
        }
        if Instant::now() >= deadline {
            let _ = child.kill();
            let _ = child.wait();
            bail!("Native Quit timed out; check the application window before retrying");
        }
        thread::sleep(Duration::from_millis(25));
    }
}

pub fn run_helper() -> Result<()> {
    let uid = unsafe { libc::getuid() };
    if uid == 0 || unsafe { libc::geteuid() } != uid {
        bail!("Quit helper requires an unprivileged graphical user");
    }
    let app: Application = serde_json::from_reader(io::stdin().lock())?;
    if uid != app.uid {
        bail!("Quit helper does not own the requested scope");
    }
    checked_running_target(&app)?;
    let address = format!("unix:path=/run/user/{uid}/bus");
    let conn = zbus::blocking::connection::Builder::address(address.as_str())?.build()?;
    let dbus = zbus::blocking::fdo::DBusProxy::new(&conn)?;
    for name in dbus.list_names()? {
        if name.as_str().starts_with(':') {
            continue;
        }
        let Ok(owner) = dbus.get_name_owner(name.clone().into()) else {
            continue;
        };
        let Ok(pid) = dbus.get_connection_unix_process_id(owner.clone().into()) else {
            continue;
        };
        if !app.members.iter().any(|p| p.pid == pid) {
            continue;
        }
        let path = format!("/{}", name.as_str().replace('.', "/"));
        let Ok(proxy) =
            zbus::blocking::Proxy::new(&conn, owner.as_str(), path.as_str(), "org.gtk.Actions")
        else {
            continue;
        };
        if proxy.call_method("Describe", &("quit",)).is_err() {
            continue;
        }
        checked_running_target(&app)?;
        let parameters: Vec<zbus::zvariant::Value<'_>> = vec![];
        let platform_data: BTreeMap<&str, zbus::zvariant::Value<'_>> = BTreeMap::new();
        // Once sent, a failed reply does not tell us whether the app acted.
        proxy.call_method("Activate", &("quit", parameters, platform_data))?;
        return Ok(());
    }
    bail!("No matching application exported GTK Quit")
}

fn checked_running_target(app: &Application) -> Result<()> {
    let dir = platform::open_target(app)?;
    if dir.read("cgroup.freeze")?.trim() == "1" {
        bail!("Paused applications must be resumed before native Quit");
    }
    Ok(())
}
