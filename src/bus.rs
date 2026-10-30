use crate::{
    daemon::Shared,
    platform,
    policy::{Mode, Thresholds},
};
use std::{
    collections::BTreeMap,
    sync::{Arc, OnceLock},
};
use zbus::{blocking::Connection, fdo, message::Header};
pub const NAME: &str = "io.github.memoryrescue.Controller";
pub const PATH: &str = "/io/github/memoryrescue/Controller";
pub static CONNECTION: OnceLock<Connection> = OnceLock::new();
pub struct Api {
    pub shared: Arc<Shared>,
}
fn denied(e: impl std::fmt::Display) -> fdo::Error {
    fdo::Error::AccessDenied(e.to_string())
}
fn caller(header: &Header<'_>) -> fdo::Result<u32> {
    let sender = header
        .sender()
        .ok_or_else(|| denied("Missing authenticated sender"))?;
    let conn = CONNECTION
        .get()
        .ok_or_else(|| fdo::Error::Failed("Controller is starting".into()))?;
    let dbus = zbus::blocking::fdo::DBusProxy::new(conn).map_err(denied)?;
    dbus.get_connection_unix_user(sender.clone().into())
        .map_err(denied)
}
fn caller_process(header: &Header<'_>) -> fdo::Result<(u32, crate::platform::PidRef)> {
    let uid = caller(header)?;
    if !platform::active_graphical(uid) {
        return Err(denied("An active local graphical session is required"));
    }
    let sender = header
        .sender()
        .ok_or_else(|| denied("Missing authenticated sender"))?;
    let conn = CONNECTION
        .get()
        .ok_or_else(|| denied("Controller is starting"))?;
    let dbus = zbus::blocking::fdo::DBusProxy::new(conn).map_err(denied)?;
    let pid = dbus
        .get_connection_unix_process_id(sender.clone().into())
        .map_err(denied)?;
    Ok((uid, platform::process_identity(pid).map_err(denied)?))
}
fn authorize(header: &Header<'_>) -> fdo::Result<u32> {
    let uid = caller(header)?;
    if uid == 0 {
        return Ok(uid);
    };
    if !platform::active_graphical(uid) {
        return Err(denied("An active local graphical session is required"));
    };
    let sender = header.sender().unwrap();
    let conn = CONNECTION.get().unwrap();
    let authority = zbus::blocking::Proxy::new(
        conn,
        "org.freedesktop.PolicyKit1",
        "/org/freedesktop/PolicyKit1/Authority",
        "org.freedesktop.PolicyKit1.Authority",
    )
    .map_err(denied)?;
    let subject = (
        "system-bus-name",
        BTreeMap::from([("name", zbus::zvariant::Value::from(sender.as_str()))]),
    );
    let details: BTreeMap<&str, &str> = BTreeMap::new();
    let result: (bool, bool, BTreeMap<String, String>) = authority
        .call(
            "CheckAuthorization",
            &(
                subject,
                "io.github.memoryrescue.configure",
                details,
                1u32,
                "",
            ),
        )
        .map_err(denied)?;
    if !result.0 {
        return Err(denied("Administrator authorization was not granted"));
    }
    Ok(uid)
}
#[zbus::interface(name = "io.github.memoryrescue.Controller1")]
impl Api {
    fn begin_extension_setup(
        &self,
        shell_pid: u32,
        dconf_pid: u32,
        database: (u64, u64),
        enabled: bool,
        disabled: bool,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header)?;
        let (db_dir_dev, db_dir_ino) = database;
        if db_dir_dev == 0 || db_dir_ino == 0 {
            return Err(denied("Invalid dconf directory identity"));
        }
        let (username, home) =
            crate::integration::verify_processes(uid, process.pid, shell_pid, dconf_pid)
                .map_err(denied)?;
        let record = crate::store::ExtensionRecord {
            uid,
            username,
            config_home: format!("{home}/.config"),
            home,
            profile: "user".into(),
            enabled,
            disabled,
            changed_enabled: !enabled,
            changed_disabled: disabled,
            db_dir_dev,
            db_dir_ino,
            owner_pid: process.pid,
            owner_start: process.start,
            inflight: true,
            abort_allowed: true,
        };
        self.shared.begin_extension(record).map_err(denied)
    }
    fn finish_extension_setup(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header)?;
        self.shared
            .finish_extension(uid, process.pid, process.start)
            .map_err(denied)
    }
    fn abort_extension_setup(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header)?;
        self.shared
            .abort_extension(uid, process.pid, process.start)
            .map_err(denied)
    }
    fn recover_extension_setup(
        &self,
        shell_pid: u32,
        dconf_pid: u32,
        database: (u64, u64),
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header)?;
        let (db_dir_dev, db_dir_ino) = database;
        let (name, home) =
            crate::integration::verify_processes(uid, process.pid, shell_pid, dconf_pid)
                .map_err(denied)?;
        let saved = self
            .shared
            .state
            .lock()
            .unwrap()
            .saved
            .extension_records
            .get(&uid)
            .cloned()
            .ok_or_else(|| denied("No extension setup record"))?;
        if saved.username != name
            || saved.home != home
            || saved.profile != "user"
            || saved.config_home != format!("{home}/.config")
            || saved.db_dir_dev != db_dir_dev
            || saved.db_dir_ino != db_dir_ino
        {
            return Err(denied(
                "Recorded extension profile does not match this session",
            ));
        }
        self.shared
            .recover_extension(uid, process.pid, process.start)
            .map_err(denied)
    }
    fn resolve_extension_setup(
        &self,
        enabled: bool,
        disabled: bool,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let (uid, _) = caller_process(&header)?;
        self.shared
            .resolve_extension(uid, enabled, disabled)
            .map_err(denied)
    }
    fn get_status(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<String> {
        let uid = caller(&header)?;
        Ok(self.shared.status(uid).to_string())
    }
    fn set_mode(&self, mode: &str, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = authorize(&header)?;
        let mode = match mode {
            "observe" => Mode::Observe,
            "pause" => Mode::Pause,
            "emergency" => Mode::Emergency,
            _ => {
                return Err(fdo::Error::InvalidArgs(
                    "Expected observe, pause, or emergency".into(),
                ))
            }
        };
        self.shared.configure(uid, mode, None).map_err(denied)
    }
    fn set_thresholds(
        &self,
        settings: &str,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let uid = authorize(&header)?;
        if settings.len() > 4096 {
            return Err(fdo::Error::InvalidArgs("Settings too large".into()));
        };
        let thresholds: Thresholds = serde_json::from_str(settings).map_err(denied)?;
        thresholds.validate().map_err(denied)?;
        let mode = self
            .shared
            .state
            .lock()
            .unwrap()
            .saved
            .users
            .get(&uid)
            .cloned()
            .unwrap_or_default()
            .mode;
        self.shared
            .configure(uid, mode, Some(thresholds))
            .map_err(denied)
    }
    fn action(
        &self,
        target: &str,
        action: &str,
        override_guard: bool,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let uid = caller(&header)?;
        if target.len() > 100 {
            return Err(denied("Invalid target identity"));
        };
        self.shared
            .request(uid, target, action, override_guard)
            .map_err(denied)
    }
    fn dismiss(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = caller(&header)?;
        self.shared.dismiss(uid).map_err(denied)
    }
    fn activate_session(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = caller(&header)?;
        if !platform::active_graphical(uid) {
            return Err(denied("An active local graphical session is required"));
        }
        self.shared.activate_session(uid).map_err(denied)
    }
    fn prepare_quit(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = caller(&header)?;
        self.shared.prepare_quit(uid).map_err(denied)
    }
    fn prepare_uninstall(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        authorize(&header)?;
        self.shared.prepare_removal().map_err(denied)
    }
    fn prepare_upgrade(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        authorize(&header)?;
        self.shared.prepare_upgrade().map_err(denied)
    }
    fn cancel_uninstall(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        authorize(&header)?;
        {
            let mut state = self.shared.state.lock().unwrap();
            state.saved.uninstalling = false;
            state.saved.upgrading = false;
        }
        self.shared.persist().map_err(denied)
    }
    fn recover_owned(
        &self,
        target: &str,
        action: &str,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        if caller(&header)? != 0 {
            return Err(denied("Independent recovery requires root"));
        }
        if !["resume", "force-quit"].contains(&action) {
            return Err(denied("Recovery supports resume or force-quit only"));
        }
        let a = self
            .shared
            .state
            .lock()
            .unwrap()
            .saved
            .paused
            .get(target)
            .cloned()
            .ok_or_else(|| denied("No owned pause for this target"))?;
        self.shared
            .enqueue(crate::daemon::Task {
                app: a,
                action: action.into(),
                automatic: false,
                override_guard: true,
            })
            .map_err(denied)
    }
    fn export_events(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<String> {
        let uid = caller(&header)?;
        let mut lines = vec![];
        for name in ["events.previous.jsonl", "events.jsonl"] {
            if let Ok(text) = std::fs::read_to_string(self.shared.dir.join(name)) {
                for l in text.lines() {
                    if serde_json::from_str::<serde_json::Value>(l).is_ok_and(|v| v["uid"] == uid) {
                        lines.push(l.to_string())
                    }
                }
            }
        }
        Ok(lines.join("\n"))
    }
}
