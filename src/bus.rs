use crate::{
    daemon::Shared,
    platform,
    policy::{Mode, Thresholds},
};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::OpenOptions,
    io::Read,
    os::unix::fs::OpenOptionsExt,
    path::Path,
    sync::{Arc, Mutex, OnceLock},
    time::{Duration, Instant},
};
use zbus::{blocking::Connection, fdo, message::Header};
pub const NAME: &str = "io.github.memoryrescue.Controller";
pub const PATH: &str = "/io/github/memoryrescue/Controller";
pub const POLKIT_CONFIGURE: &str = "io.github.memoryrescue.configure";
pub const POLKIT_UNINSTALL: &str = "io.github.memoryrescue.uninstall";
const ACTIVE_CACHE_TTL: Duration = Duration::from_secs(1);
const EXPORT_COOLDOWN: Duration = Duration::from_secs(1);
const MAX_EVENT_FILE_BYTES: u64 = (1 << 20) + 65_536;
const MAX_TRACKED_UIDS: usize = 256;
pub static CONNECTION: OnceLock<Connection> = OnceLock::new();
static ACTIVE_CACHE: OnceLock<Mutex<BTreeMap<u32, (Instant, bool)>>> = OnceLock::new();
static EXPORT_LIMIT: OnceLock<Mutex<BTreeMap<u32, Instant>>> = OnceLock::new();
static AUTH_INFLIGHT: OnceLock<Mutex<BTreeSet<u32>>> = OnceLock::new();
pub struct Api {
    pub shared: Arc<Shared>,
}
struct AuthGuard(u32);
impl Drop for AuthGuard {
    fn drop(&mut self) {
        if let Some(lock) = AUTH_INFLIGHT.get() {
            if let Ok(mut set) = lock.lock() {
                set.remove(&self.0);
            }
        }
    }
}
fn denied(e: impl std::fmt::Display) -> fdo::Error {
    fdo::Error::AccessDenied(e.to_string())
}
fn active_graphical_cached(uid: u32) -> bool {
    let cache = ACTIVE_CACHE.get_or_init(|| Mutex::new(BTreeMap::new()));
    let now = Instant::now();
    {
        let mut map = cache.lock().unwrap();
        if let Some(&(at, active)) = map.get(&uid) {
            if now.saturating_duration_since(at) < ACTIVE_CACHE_TTL {
                return active;
            }
        }
        if map.len() > MAX_TRACKED_UIDS {
            map.retain(|_, (at, _)| now.saturating_duration_since(*at) < ACTIVE_CACHE_TTL);
        }
    }
    let active = platform::active_graphical(uid);
    let mut map = cache.lock().unwrap();
    if map.len() >= MAX_TRACKED_UIDS {
        map.retain(|_, (at, _)| now.saturating_duration_since(*at) < ACTIVE_CACHE_TTL);
    }
    map.insert(uid, (Instant::now(), active));
    active
}
fn check_export_rate(uid: u32) -> fdo::Result<()> {
    let lock = EXPORT_LIMIT.get_or_init(|| Mutex::new(BTreeMap::new()));
    let now = Instant::now();
    let mut map = lock.lock().unwrap();
    if let Some(&last) = map.get(&uid) {
        if now.saturating_duration_since(last) < EXPORT_COOLDOWN {
            return Err(denied("Event export rate limit exceeded; retry shortly"));
        }
    }
    if map.len() >= MAX_TRACKED_UIDS {
        map.retain(|_, at| now.saturating_duration_since(*at) < EXPORT_COOLDOWN);
    }
    map.insert(uid, now);
    Ok(())
}
fn read_bounded_events(path: &Path) -> Option<String> {
    let file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_CLOEXEC)
        .open(path)
        .ok()?;
    let meta = file.metadata().ok()?;
    if !meta.is_file() {
        return None;
    }
    let mut text = String::new();
    file.take(MAX_EVENT_FILE_BYTES)
        .read_to_string(&mut text)
        .ok()?;
    Some(text)
}
async fn caller(header: &Header<'_>) -> fdo::Result<u32> {
    let sender = header
        .sender()
        .ok_or_else(|| denied("Missing authenticated sender"))?;
    let conn = CONNECTION
        .get()
        .ok_or_else(|| fdo::Error::Failed("Controller is starting".into()))?;
    let dbus = zbus::fdo::DBusProxy::new(conn.inner())
        .await
        .map_err(denied)?;
    dbus.get_connection_unix_user(sender.clone().into())
        .await
        .map_err(denied)
}
async fn caller_process(header: &Header<'_>) -> fdo::Result<(u32, crate::platform::PidRef)> {
    let uid = caller(header).await?;
    if !active_graphical_cached(uid) {
        return Err(denied("An active local graphical session is required"));
    }
    let sender = header
        .sender()
        .ok_or_else(|| denied("Missing authenticated sender"))?;
    let conn = CONNECTION
        .get()
        .ok_or_else(|| denied("Controller is starting"))?;
    let dbus = zbus::fdo::DBusProxy::new(conn.inner())
        .await
        .map_err(denied)?;
    let pid = dbus
        .get_connection_unix_process_id(sender.clone().into())
        .await
        .map_err(denied)?;
    Ok((uid, platform::process_identity(pid).map_err(denied)?))
}
async fn authorize(header: &Header<'_>, action_id: &str) -> fdo::Result<u32> {
    let uid = caller(header).await?;
    if uid == 0 {
        return Ok(uid);
    };
    if !active_graphical_cached(uid) {
        return Err(denied("An active local graphical session is required"));
    };
    let inflight = AUTH_INFLIGHT.get_or_init(|| Mutex::new(BTreeSet::new()));
    if !inflight.lock().unwrap().insert(uid) {
        return Err(denied(
            "An administrator authorization request is already pending",
        ));
    }
    let _guard = AuthGuard(uid);
    let sender = header.sender().unwrap();
    let conn = CONNECTION.get().unwrap();
    let authority = zbus::Proxy::new(
        conn.inner(),
        "org.freedesktop.PolicyKit1",
        "/org/freedesktop/PolicyKit1/Authority",
        "org.freedesktop.PolicyKit1.Authority",
    )
    .await
    .map_err(denied)?;
    let subject = (
        "system-bus-name",
        BTreeMap::from([("name", zbus::zvariant::Value::from(sender.as_str()))]),
    );
    let details: BTreeMap<&str, &str> = BTreeMap::new();
    let result: (bool, bool, BTreeMap<String, String>) = authority
        .call(
            "CheckAuthorization",
            &(subject, action_id, details, 1u32, ""),
        )
        .await
        .map_err(denied)?;
    if !result.0 {
        return Err(denied("Administrator authorization was not granted"));
    }
    Ok(uid)
}
#[zbus::interface(name = "io.github.memoryrescue.Controller1")]
impl Api {
    async fn begin_extension_setup(
        &self,
        shell_pid: u32,
        dconf_pid: u32,
        database: (u64, u64),
        enabled: bool,
        disabled: bool,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header).await?;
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
    async fn finish_extension_setup(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header).await?;
        self.shared
            .finish_extension(uid, process.pid, process.start)
            .map_err(denied)
    }
    async fn abort_extension_setup(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header).await?;
        self.shared
            .abort_extension(uid, process.pid, process.start)
            .map_err(denied)
    }
    async fn recover_extension_setup(
        &self,
        shell_pid: u32,
        dconf_pid: u32,
        database: (u64, u64),
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let (uid, process) = caller_process(&header).await?;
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
    async fn resolve_extension_setup(
        &self,
        enabled: bool,
        disabled: bool,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let (uid, _) = caller_process(&header).await?;
        self.shared
            .resolve_extension(uid, enabled, disabled)
            .map_err(denied)
    }
    async fn get_status(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<String> {
        let uid = caller(&header).await?;
        Ok(self.shared.status(uid).to_string())
    }
    async fn set_mode(&self, mode: &str, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = authorize(&header, POLKIT_CONFIGURE).await?;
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
    async fn set_thresholds(
        &self,
        settings: &str,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let uid = authorize(&header, POLKIT_CONFIGURE).await?;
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
    async fn action(
        &self,
        target: &str,
        action: &str,
        override_guard: bool,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        let uid = caller(&header).await?;
        if target.len() > 100 {
            return Err(denied("Invalid target identity"));
        };
        self.shared
            .request(uid, target, action, override_guard)
            .map_err(denied)
    }
    async fn dismiss(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = caller(&header).await?;
        self.shared.dismiss(uid).map_err(denied)
    }
    async fn activate_session(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = caller(&header).await?;
        if !active_graphical_cached(uid) {
            return Err(denied("An active local graphical session is required"));
        }
        self.shared.activate_session(uid).map_err(denied)
    }
    async fn prepare_quit(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        let uid = caller(&header).await?;
        self.shared.prepare_quit(uid).map_err(denied)
    }
    async fn prepare_uninstall(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        authorize(&header, POLKIT_UNINSTALL).await?;
        self.shared.prepare_removal().map_err(denied)
    }
    async fn prepare_upgrade(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        authorize(&header, POLKIT_UNINSTALL).await?;
        self.shared.prepare_upgrade().map_err(denied)
    }
    async fn cancel_uninstall(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<()> {
        authorize(&header, POLKIT_UNINSTALL).await?;
        {
            let mut state = self.shared.state.lock().unwrap();
            state.saved.uninstalling = false;
            state.saved.upgrading = false;
        }
        self.shared.persist().map_err(denied)
    }
    async fn recover_owned(
        &self,
        target: &str,
        action: &str,
        #[zbus(header)] header: Header<'_>,
    ) -> fdo::Result<()> {
        if caller(&header).await? != 0 {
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
    async fn export_events(&self, #[zbus(header)] header: Header<'_>) -> fdo::Result<String> {
        let uid = caller(&header).await?;
        check_export_rate(uid)?;
        let mut lines = vec![];
        for name in ["events.previous.jsonl", "events.jsonl"] {
            if let Some(text) = read_bounded_events(&self.shared.dir.join(name)) {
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
