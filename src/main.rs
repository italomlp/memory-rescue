use anyhow::{bail, Context, Result};
use memory_rescue::{
    bus::{self, Api},
    daemon, platform,
    store::Store,
};
use std::{
    path::{Path, PathBuf},
    time::Duration,
};
fn main() {
    if let Err(e) = run() {
        eprintln!("Memory Rescue: {e:#}");
        std::process::exit(1)
    }
}
fn run() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.len() == 1 && args[0] == "--native-quit-helper" {
        return memory_rescue::quit::run_helper();
    }
    if args.first().map(String::as_str) == Some("--snapshot") {
        let uid = unsafe { libc::getuid() };
        println!(
            "{}",
            serde_json::json!({"capability_errors":platform::capabilities(),"sample":platform::sample(platform::uptime())?,"applications":platform::discover(uid)?,"swap":std::fs::read_to_string("/proc/swaps").unwrap_or_default()})
        );
        return Ok(());
    }
    if args.first().map(String::as_str) == Some("--version") {
        println!("memory-rescue {}", env!("CARGO_PKG_VERSION"));
        return Ok(());
    }
    if args.first().map(String::as_str) == Some("--help") {
        println!("memory-rescue-controller [--snapshot|--version|--prepare-removal|--prepare-upgrade|--uninstall|--recover ID resume|force-quit]\nThe daemon requires root and uses the system bus. --snapshot is read-only.");
        return Ok(());
    }
    if unsafe { libc::geteuid() } != 0 {
        bail!("Controller operations require root; use the memory-rescue client")
    }
    let state_dir = PathBuf::from("/var/lib/memory-rescue");
    if args.first().map(String::as_str) == Some("--clear-uninstall") {
        let mut store = Store::open(&state_dir)?;
        store.saved.uninstalling = false;
        store.saved.upgrading = false;
        store.save()?;
        return Ok(());
    }

    if matches!(
        args.first().map(String::as_str),
        Some("--prepare-removal" | "--prepare-upgrade" | "--uninstall")
    ) {
        prepare(&state_dir, args[0] != "--prepare-upgrade")?;
        if args[0] == "--uninstall" {
            let status = std::process::Command::new("/usr/bin/systemd-run")
                .args([
                    "--quiet",
                    "--collect",
                    "--wait",
                    "--pipe",
                    "--unit=memory-rescue-uninstall",
                    "/usr/bin/dpkg",
                    "--purge",
                    "memory-rescue",
                ])
                .status()?;
            if !status.success() {
                bail!("Package removal did not complete")
            }
        }
        return Ok(());
    }
    if args.first().map(String::as_str) == Some("--recover") {
        if args.len() != 3 || !["resume", "force-quit"].contains(&args[2].as_str()) {
            bail!("Use --recover ID resume|force-quit")
        }
        let conn = zbus::blocking::Connection::system()?;
        let dbus = zbus::blocking::fdo::DBusProxy::new(&conn)?;
        if dbus.name_has_owner(bus::NAME.try_into()?)? {
            let proxy = zbus::blocking::Proxy::new(
                &conn,
                bus::NAME,
                bus::PATH,
                "io.github.memoryrescue.Controller1",
            )?;
            let _: () = proxy.call("RecoverOwned", &(&args[1], &args[2]))?;
            return Ok(());
        }
        let mut store = Store::open(&state_dir)?;
        let a = store
            .saved
            .paused
            .get(&args[1])
            .context("No owned recovery record for that identity")?
            .clone();
        let dir = platform::open_owned_target(&a)?;
        if args[2] == "resume" {
            dir.write("cgroup.freeze", "0")?;
            store.saved.paused.remove(&args[1]);
            store.save()?;
        } else {
            dir.write("cgroup.kill", "1")?;
        }
        return Ok(());
    }
    if !args.is_empty() {
        bail!("Unknown controller option")
    }
    let shared = daemon::start(state_dir)?;
    let _ = bus::CONNECTION.set(zbus::blocking::Connection::system()?);
    let _server = zbus::blocking::connection::Builder::system()?
        .name(bus::NAME)?
        .serve_at(bus::PATH, Api { shared })?
        .build()?;
    loop {
        std::thread::sleep(Duration::from_secs(60));
    }
}
fn prepare(dir: &Path, removing: bool) -> Result<()> {
    // Always quiesce a live controller before examining disk state.
    let conn = zbus::blocking::Connection::system()?;
    let dbus = zbus::blocking::fdo::DBusProxy::new(&conn)?;
    if dbus.name_has_owner(bus::NAME.try_into()?)? {
        let p = zbus::blocking::Proxy::new(
            &conn,
            bus::NAME,
            bus::PATH,
            "io.github.memoryrescue.Controller1",
        )?;
        let _: () = p.call(
            if removing {
                "PrepareUninstall"
            } else {
                "PrepareUpgrade"
            },
            &(),
        )?;
    } else if dir.exists() {
        prepare_offline(dir, removing)?;
    }
    Ok(())
}

fn prepare_offline(dir: &Path, removing: bool) -> Result<()> {
    let mut store = Store::open(dir)?;
    store.saved.uninstalling = true;
    store.saved.upgrading = !removing;
    if removing {
        store
            .saved
            .extension_records
            .retain(|_, r| r.inflight || r.changed_enabled || r.changed_disabled);
    }
    store.save()?;
    platform::removal_check(&store.saved.paused.values().cloned().collect::<Vec<_>>())?;
    if store.saved.extension_records.values().any(|r| r.inflight) {
        bail!("GNOME extension setup is in progress; sign in and retry the package operation")
    }
    if removing && !store.saved.extension_records.is_empty() {
        bail!("GNOME extension settings require restoration for UIDs {:?}; sign in to those accounts and retry removal", store.saved.extension_records.keys().collect::<Vec<_>>())
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use memory_rescue::store::ExtensionRecord;

    #[test]
    fn offline_removal_failure_enables_recovery_for_unrestored_settings() {
        let dir = tempfile::tempdir().unwrap();
        let mut store = Store::open(dir.path()).unwrap();
        store.saved.extension_records.insert(
            1000,
            ExtensionRecord {
                uid: 1000,
                username: "test".into(),
                home: "/home/test".into(),
                config_home: "/home/test/.config".into(),
                profile: "user".into(),
                enabled: false,
                disabled: false,
                changed_enabled: true,
                changed_disabled: false,
                db_dir_dev: 1,
                db_dir_ino: 2,
                owner_pid: 0,
                owner_start: 0,
                inflight: false,
                abort_allowed: false,
            },
        );
        store.save().unwrap();
        assert!(prepare_offline(dir.path(), true).is_err());
        let saved = Store::open(dir.path()).unwrap().saved;
        assert!(
            saved.uninstalling,
            "removal failure must enable settings recovery"
        );
        assert!(!saved.upgrading);
        assert!(saved.extension_records.contains_key(&1000));
    }
}
