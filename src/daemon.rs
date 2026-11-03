use crate::{
    platform::{self, Application},
    policy::{automatic_allowed, Candidate, Decision, Mode, Policy, Sample, Severity, Thresholds},
    recovery::{Dismissal, Recovery, RecoveryInput},
    store::{Saved, Store},
};
use anyhow::{bail, Context, Result};
use serde_json::{json, Value};
use std::{
    collections::{BTreeMap, BTreeSet, VecDeque},
    path::PathBuf,
    sync::{
        mpsc::{self, SyncSender},
        Arc, Mutex,
    },
    thread,
    time::Duration,
};
#[derive(Clone)]
pub struct Task {
    pub app: Application,
    pub action: String,
    pub automatic: bool,
    pub override_guard: bool,
}
pub struct State {
    pub saved: Saved,
    pub apps: BTreeMap<u32, Vec<Application>>,
    pub policies: BTreeMap<u32, Policy>,
    pub dismissals: BTreeMap<u32, Dismissal>,
    pub host_policy: Policy,
    pub last_auto_action: Option<f64>,
    pub sample: Option<Sample>,
    pub active: BTreeSet<u32>,
    pub errors: Vec<String>,
    pub busy: BTreeSet<String>,
    pub incidents: BTreeSet<u32>,
    pub last_resume: BTreeMap<u32, f64>,
    pub quit_at: BTreeMap<String, f64>,
    pub events: VecDeque<Value>,
}
pub struct Shared {
    pub state: Mutex<State>,
    pub io: Mutex<()>,
    pub dir: PathBuf,
    pub tx: SyncSender<Task>,
    pub reclaim: SyncSender<Application>,
    pub native: SyncSender<Application>,
    pub logger: SyncSender<(u32, String, String, String)>,
}
impl State {
    pub fn recovery_summary(&mut self, uid: u32, now: f64) -> Recovery {
        let cfg = self.saved.users.get(&uid).cloned().unwrap_or_default();
        let prefix = format!("{uid}:");
        let pending = self
            .busy
            .iter()
            .filter(|id| id.starts_with(&prefix))
            .count();
        let paused = self.saved.paused.values().filter(|a| a.uid == uid).count();
        if paused > 0 {
            self.incidents.insert(uid);
        }
        let required = self.incidents.contains(&uid);
        let sample = self.sample.clone();
        let full = self
            .policies
            .get(&uid)
            .map(|p| p.full_fraction)
            .unwrap_or(0.);
        let ready = self.policies.get(&uid).is_some_and(|p| p.pressure_ready());
        self.dismissals
            .entry(uid)
            .or_default()
            .observe(RecoveryInput {
                required,
                sample: sample.as_ref(),
                now,
                thresholds: &cfg.thresholds,
                full_fraction: full,
                pressure_ready: ready,
                paused,
                pending,
            })
    }
    pub fn intervention_decision(
        &mut self,
        uid: u32,
        now: f64,
        severity: Severity,
        apps: &[Candidate],
    ) -> Decision {
        let mode = effective_mode(self, uid);
        if mode == Mode::Emergency && severity == Severity::Emergency {
            let mut eligible: Vec<_> = apps
                .iter()
                .filter(|a| {
                    a.eligible
                        && (!a.frozen || a.owned)
                        && self.saved.host_budget.can_attempt(now, &a.id)
                })
                .collect();
            eligible.sort_by(|a, b| {
                b.anon
                    .cmp(&a.anon)
                    .then(b.growth.cmp(&a.growth))
                    .then(a.id.cmp(&b.id))
            });
            eligible
                .first()
                .map(|a| Decision::Kill(a.id.clone()))
                .unwrap_or(Decision::None)
        } else {
            self.policies
                .entry(uid)
                .or_default()
                .decide(now, severity, mode, apps)
        }
    }
}
impl Shared {
    /// Persist intent before a session can mutate its extension setting.
    pub fn begin_extension(&self, mut record: crate::store::ExtensionRecord) -> Result<()> {
        let _io = self.io.lock().unwrap();
        let mut state = self.state.lock().unwrap();
        if state.saved.uninstalling {
            bail!("Extension setup is disabled during removal");
        }
        let mut saved = state.saved.clone();
        if let Some(old) = saved.extension_records.get(&record.uid) {
            record.abort_allowed = false;
            if old.username != record.username
                || old.home != record.home
                || old.config_home != record.config_home
                || old.profile != record.profile
                || old.db_dir_dev != record.db_dir_dev
                || old.db_dir_ino != record.db_dir_ino
            {
                bail!("A different settings profile is already recorded for this user");
            }
            if old.inflight
                && platform::process_identity(old.owner_pid)
                    .is_ok_and(|p| p.start == old.owner_start)
            {
                bail!("Another session is changing extension settings");
            }
            record.enabled = old.enabled;
            record.disabled = old.disabled;
            record.changed_enabled = old.changed_enabled;
            record.changed_disabled = old.changed_disabled;
        }
        record.inflight = true;
        saved.extension_records.insert(record.uid, record);
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        state.saved = saved;
        Ok(())
    }
    pub fn finish_extension(&self, uid: u32, pid: u32, start: u64) -> Result<()> {
        let _io = self.io.lock().unwrap();
        let mut state = self.state.lock().unwrap();
        let mut saved = state.saved.clone();
        let record = saved
            .extension_records
            .get_mut(&uid)
            .ok_or_else(|| anyhow::anyhow!("No extension setup record"))?;
        if record.owner_pid != pid || record.owner_start != start || !record.inflight {
            bail!("Extension setup belongs to another process");
        }
        record.inflight = false;
        record.abort_allowed = false;
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        state.saved = saved;
        Ok(())
    }
    /// Abort a new intent only before the caller has made a settings change.
    pub fn abort_extension(&self, uid: u32, pid: u32, start: u64) -> Result<()> {
        let _io = self.io.lock().unwrap();
        let mut state = self.state.lock().unwrap();
        let mut saved = state.saved.clone();
        let record = saved
            .extension_records
            .get(&uid)
            .ok_or_else(|| anyhow::anyhow!("No extension setup record"))?;
        if record.owner_pid != pid
            || record.owner_start != start
            || !record.inflight
            || !record.abort_allowed
        {
            bail!("Extension setup cannot be aborted");
        }
        saved.extension_records.remove(&uid);
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        state.saved = saved;
        Ok(())
    }
    pub fn recover_extension(&self, uid: u32, pid: u32, start: u64) -> Result<()> {
        let _io = self.io.lock().unwrap();
        let mut state = self.state.lock().unwrap();
        if !state.saved.uninstalling || state.saved.upgrading {
            bail!("Extension recovery requires removal mode");
        }
        let mut saved = state.saved.clone();
        let record = saved
            .extension_records
            .get_mut(&uid)
            .ok_or_else(|| anyhow::anyhow!("No extension setup record"))?;
        if record.inflight
            && (record.owner_pid != pid || record.owner_start != start)
            && platform::process_identity(record.owner_pid)
                .is_ok_and(|p| p.start == record.owner_start)
        {
            bail!("Another session is changing extension settings");
        }
        record.owner_pid = pid;
        record.owner_start = start;
        record.inflight = true;
        record.abort_allowed = false;
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        state.saved = saved;
        Ok(())
    }
    pub fn resolve_extension(&self, uid: u32, enabled: bool, disabled: bool) -> Result<()> {
        let _io = self.io.lock().unwrap();
        let mut state = self.state.lock().unwrap();
        if !state.saved.uninstalling || state.saved.upgrading {
            bail!("Extension restoration requires removal mode");
        }
        let mut saved = state.saved.clone();
        let record = saved
            .extension_records
            .get(&uid)
            .ok_or_else(|| anyhow::anyhow!("No extension setup record"))?;
        if record.inflight {
            bail!("Extension setup is still in progress; restart Memory Rescue and retry");
        }
        if (record.changed_enabled && record.enabled != enabled)
            || (record.changed_disabled && record.disabled != disabled)
        {
            bail!("Extension settings do not match their original values");
        }
        saved.extension_records.remove(&uid);
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        state.saved = saved;
        Ok(())
    }
    pub fn persist(&self) -> Result<()> {
        let _io = self.io.lock().unwrap();
        let saved = self.state.lock().unwrap().saved.clone();
        Store {
            dir: self.dir.clone(),
            saved,
        }
        .save()
    }
    pub fn event(&self, uid: u32, action: &str, id: &str, detail: &str) {
        let mut s = self.state.lock().unwrap();
        s.events.push_back(json!({"uid":uid,"at":platform::uptime(),"action":action,"target":id,"detail":detail.chars().take(500).collect::<String>()}));
        while s.events.len() > 40 {
            s.events.pop_front();
        }
        drop(s);
        let _ = self.logger.try_send((
            uid,
            action.into(),
            id.into(),
            detail.chars().take(500).collect(),
        ));
    }
    pub fn enqueue(&self, task: Task) -> Result<()> {
        let mut s = self.state.lock().unwrap();
        if !s.busy.insert(task.app.id.clone()) {
            bail!("An action is already in progress for this scope")
        };
        s.dismissals.entry(task.app.uid).or_default().invalidate();
        if let Err(e) = self.tx.try_send(task.clone()) {
            s.busy.remove(&task.app.id);
            bail!("Action queue is busy: {e}")
        }
        Ok(())
    }
    pub fn status(&self, uid: u32) -> Value {
        let mut s = self.state.lock().unwrap();
        let cfg = s.saved.users.get(&uid).cloned().unwrap_or_default();
        let effective = effective_mode(&s, uid);
        let paused = s.saved.paused.values().filter(|a| a.uid == uid).count();
        let now = platform::uptime();
        let prefix = format!("{uid}:");
        let pending: Vec<_> = s
            .busy
            .iter()
            .filter(|id| id.starts_with(&prefix))
            .cloned()
            .collect();
        let recovery = s.recovery_summary(uid, now);
        let can_close = recovery.can_hide;
        let p = s.policies.get(&uid);
        let mut apps = s.apps.get(&uid).cloned().unwrap_or_default();
        for a in s.saved.paused.values().filter(|a| a.uid == uid) {
            if !apps.iter().any(|b| b.id == a.id) {
                let mut a = a.clone();
                a.owned = true;
                a.reason = "Recovery record awaiting scope reconciliation".into();
                apps.push(a)
            }
        }
        let mut status = json!({"version":env!("CARGO_PKG_VERSION"),"mode":effective,"effective_mode":effective,"configured_mode":cfg.mode,"suspended":s.saved.suspended.contains(&uid),"controller_id":format!("{}:{}",std::process::id(),platform::process_identity(std::process::id()).map(|p|p.start).unwrap_or(0)),"thresholds":cfg.thresholds,"sample":s.sample,"severity":p.map(|p|p.current).unwrap_or_default(),"memory_full_fraction":p.map(|p|p.full_fraction).unwrap_or(0.),"growth_bps":p.map(|p|p.growth_bps).unwrap_or(0.),"runway_seconds":p.and_then(|p|p.runway),"applications":apps,"paused_count":paused,"can_close":can_close,"recovery":recovery,"dialog_required":s.incidents.contains(&uid)||paused>0,"uninstalling":s.saved.uninstalling,"upgrading":s.saved.upgrading,"extension_record":s.saved.extension_records.get(&uid),"active_session":s.active.contains(&uid),"capability_errors":s.errors,"pending":pending,"quit_at":s.quit_at,"kills_this_incident":s.saved.host_budget.kills,"events":s.events.iter().filter(|e|e["uid"]==uid).collect::<Vec<_>>()});
        for app in status["applications"].as_array_mut().unwrap() {
            let code = match app["reason"].as_str().unwrap_or("") {
                "Shared service/session group; not an isolated application scope" => {
                    Some("shared_scope")
                }
                "Empty or mixed-credential scope" => Some("empty_or_mixed_credentials"),
                "Membership could not be fully inspected" => Some("membership_unavailable"),
                "Recovery record awaiting scope reconciliation" => {
                    Some("recovery_awaiting_reconciliation")
                }
                "Frozen outside Memory Rescue" => Some("frozen_externally"),
                _ => None,
            };
            app["reason_code"] = json!(code);
        }
        status["capability_diagnostics"] = json!(s
            .errors
            .iter()
            .map(|error| {
                if error == "MVP supports Ubuntu 24.04 or later" {
                    json!({"code":"unsupported_os", "params":{}})
                } else if let Some(path) = error.strip_prefix("Required interface missing: ") {
                    json!({"code":"missing_interface", "params":{"path":path}})
                } else {
                    json!({"code":null, "params":{}})
                }
            })
            .collect::<Vec<_>>());
        status
    }
    pub fn configure(&self, uid: u32, mode: Mode, thresholds: Option<Thresholds>) -> Result<()> {
        if let Some(t) = &thresholds {
            t.validate().map_err(anyhow::Error::msg)?;
        }
        let io = self.io.lock().unwrap();
        let mut s = self.state.lock().unwrap();
        if mode != Mode::Observe && (!s.errors.is_empty() || !s.active.contains(&uid)) {
            bail!(
                "Intervention requires a supported platform and an active local graphical session"
            )
        }
        if s.saved.uninstalling {
            bail!("Uninstall preparation is active")
        }
        let mut saved = s.saved.clone();
        let cfg = saved.users.entry(uid).or_default();
        cfg.mode = mode;
        if let Some(t) = thresholds {
            cfg.thresholds = t;
        }
        let t = cfg.thresholds.clone();
        saved.suspended.remove(&uid);
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        s.saved = saved;
        if let Some(p) = s.policies.get_mut(&uid) {
            p.thresholds = t;
        }
        s.dismissals.entry(uid).or_default().invalidate();
        drop(s);
        drop(io);
        self.event(uid, "mode", "", &format!("{mode:?}"));
        Ok(())
    }
    pub fn activate_session(&self, uid: u32) -> Result<()> {
        let _io = self.io.lock().unwrap();
        let mut s = self.state.lock().unwrap();
        if !s.active.contains(&uid) {
            bail!("An active local graphical session is required")
        }
        if s.saved.uninstalling {
            bail!("Uninstall preparation is active")
        }
        if !s.saved.suspended.contains(&uid) {
            return Ok(());
        }
        let mut saved = s.saved.clone();
        saved.suspended.remove(&uid);
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        s.saved = saved;
        Ok(())
    }
    pub fn request(&self, uid: u32, id: &str, action: &str, override_guard: bool) -> Result<()> {
        let s = self.state.lock().unwrap();
        if !s.active.contains(&uid) && uid != 0 {
            bail!("An active local graphical session is required")
        };
        if !["pause", "resume", "quit", "force-quit", "reclaim"].contains(&action) {
            bail!("Unknown action")
        };
        if s.saved.uninstalling && !matches!(action, "resume" | "quit" | "force-quit") {
            bail!("New interventions are disabled during uninstall")
        };
        if !s.errors.is_empty() && !matches!(action, "resume" | "force-quit") {
            bail!("Intervention unavailable on this platform")
        };
        let a = s
            .apps
            .get(&uid)
            .and_then(|apps| apps.iter().find(|a| a.id == id))
            .or_else(|| s.saved.paused.get(id).filter(|a| a.uid == uid))
            .context("Unknown application identity")?
            .clone();
        if action == "quit"
            && s.quit_at
                .get(id)
                .is_some_and(|at| platform::uptime() - at < 8.)
        {
            bail!("A graceful quit request is already pending")
        };
        if action == "resume" && !s.saved.paused.contains_key(id) {
            bail!("This tool does not own that pause")
        };
        if action == "force-quit"
            && !a.frozen
            && !s.saved.paused.contains_key(id)
            && !override_guard
            && s.quit_at
                .get(id)
                .is_none_or(|t| platform::uptime() - t < 8.)
        {
            bail!("Request Quit first; Force Quit becomes available after 8 seconds")
        };
        drop(s);
        self.enqueue(Task {
            app: a,
            action: action.into(),
            automatic: false,
            override_guard,
        })
    }
    pub fn dismiss(&self, uid: u32) -> Result<()> {
        let mut s = self.state.lock().unwrap();
        if !s.recovery_summary(uid, platform::uptime()).can_hide {
            bail!("Resolve paused applications and wait for stable memory before hiding")
        }
        s.incidents.remove(&uid);
        s.dismissals.entry(uid).or_default().invalidate();
        Ok(())
    }
    /// Suspend this user's automation without changing their saved preferences.
    pub fn prepare_quit(&self, uid: u32) -> Result<()> {
        let io = self.io.lock().unwrap();
        let mut s = self.state.lock().unwrap();
        if !s.active.contains(&uid) {
            bail!("An active local graphical session is required")
        }
        let mut saved = s.saved.clone();
        saved.suspended.insert(uid);
        Store {
            dir: self.dir.clone(),
            saved: saved.clone(),
        }
        .save()?;
        s.saved = saved;
        let prefix = format!("{uid}:");
        let unresolved = s.saved.paused.values().any(|a| a.uid == uid)
            || s.busy.iter().any(|id| id.starts_with(&prefix));
        drop(s);
        drop(io);
        self.event(
            uid,
            "quit-request",
            "",
            "Automatic intervention suspended; saved configuration retained",
        );
        if unresolved {
            bail!("Resolve paused applications and wait for pending actions before quitting")
        }
        Ok(())
    }
    pub fn prepare_removal(&self) -> Result<()> {
        self.prepare_package_change(true)
    }
    pub fn prepare_upgrade(&self) -> Result<()> {
        self.prepare_package_change(false)
    }
    fn prepare_package_change(&self, removing: bool) -> Result<()> {
        let mut s = self.state.lock().unwrap();
        s.saved.uninstalling = true;
        s.saved.upgrading = !removing;
        if removing {
            s.saved
                .extension_records
                .retain(|_, r| r.inflight || r.changed_enabled || r.changed_disabled);
        }
        let paused: Vec<_> = s.saved.paused.values().cloned().collect();
        let busy = !s.busy.is_empty();
        let pending_extensions: Vec<u32> = s.saved.extension_records.keys().copied().collect();
        let inflight = s.saved.extension_records.values().any(|r| r.inflight);
        drop(s);
        self.persist()?;
        if busy {
            bail!("Actions are still in progress; retry after recovery completes")
        };
        platform::removal_check(&paused)?;
        if inflight {
            bail!("GNOME extension setup is in progress; retry the package operation");
        }
        if removing && !pending_extensions.is_empty() {
            bail!("GNOME extension settings require restoration for UIDs {:?}; sign in to those accounts and retry removal", pending_extensions)
        }
        Ok(())
    }
}
pub fn start(dir: PathBuf) -> Result<Arc<Shared>> {
    let store = Store::open(&dir)?;
    let incidents = store.saved.paused.values().map(|a| a.uid).collect();
    let mut policies = BTreeMap::new();
    for (&uid, c) in &store.saved.users {
        let mut p = Policy::default();
        p.thresholds = c.thresholds.clone();
        p.restore_kill_budget(c.kills, c.attempted.clone());
        policies.insert(uid, p);
    }
    let (tx, rx) = mpsc::sync_channel::<Task>(8);
    let (rtx, rrx) = mpsc::sync_channel::<Application>(1);
    let (ntx, nrx) = mpsc::sync_channel::<Application>(1);
    let (ltx, lrx) = mpsc::sync_channel::<(u32, String, String, String)>(64);
    let shared = Arc::new(Shared {
        state: Mutex::new(State {
            saved: store.saved,
            apps: BTreeMap::new(),
            policies,
            dismissals: BTreeMap::new(),
            host_policy: Policy::default(),
            last_auto_action: None,
            sample: None,
            active: BTreeSet::new(),
            errors: platform::capabilities(),
            busy: BTreeSet::new(),
            incidents,
            last_resume: BTreeMap::new(),
            quit_at: BTreeMap::new(),
            events: VecDeque::new(),
        }),
        io: Mutex::new(()),
        dir,
        tx,
        reclaim: rtx,
        native: ntx,
        logger: ltx,
    });
    let logdir = shared.dir.clone();
    thread::spawn(move || {
        for (uid, action, id, detail) in lrx {
            Store {
                dir: logdir.clone(),
                saved: Saved::default(),
            }
            .event(uid, &action, &id, &detail);
        }
    });
    thread::spawn(move || {
        for app in nrx {
            if !native_quit(&app) {
                for member in &app.members {
                    let _ = platform::signal_member(member, app.uid, libc::SIGTERM);
                }
            }
        }
    });
    let sh = shared.clone();
    thread::spawn(move || {
        for task in rx {
            let uid = task.app.uid;
            let id = task.app.id.clone();
            let action = task.action.clone();
            let result = execute(&sh, &task);
            sh.state.lock().unwrap().busy.remove(&id);
            if let Err(e) = result {
                sh.event(uid, "action-failed", &id, &format!("{action}: {e:#}"));
            } else {
                sh.event(
                    uid,
                    &action,
                    &id,
                    "completed request; state confirmed by subsequent scan",
                );
            }
        }
    });
    let sh = shared.clone();
    thread::spawn(move || {
        for app in rrx {
            let result = (|| -> Result<()> {
                let dir = platform::open_owned_target(&app)?;
                if dir.read("cgroup.freeze")?.trim() != "1" {
                    bail!("reclaim requires a tool-paused group")
                };
                let start = platform::uptime();
                for _ in 0..4 {
                    if platform::uptime() - start >= 1. {
                        break;
                    }
                    match dir.write("memory.reclaim", "67108864") {
                        Ok(()) => (),
                        Err(e) => {
                            if e.downcast_ref::<std::io::Error>()
                                .is_some_and(|e| e.raw_os_error() == Some(libc::EAGAIN))
                            {
                                break;
                            } else {
                                return Err(e);
                            }
                        }
                    }
                }
                Ok(())
            })();
            if let Err(e) = result {
                sh.event(app.uid, "reclaim-result", &app.id, &e.to_string());
            }
        }
    });
    let sh = shared.clone();
    thread::spawn(move || loop {
        let ids = platform::user_ids();
        let mut found = BTreeMap::new();
        let mut active = BTreeSet::new();
        for uid in ids {
            if platform::active_graphical(uid) {
                active.insert(uid);
            }
            if let Ok(apps) = platform::discover(uid) {
                found.insert(uid, apps);
            }
        }
        let mut s = sh.state.lock().unwrap();
        for (&uid, apps) in &mut found {
            for app in apps {
                if let Some(old) = s
                    .apps
                    .get(&uid)
                    .and_then(|v| v.iter().find(|a| a.id == app.id))
                {
                    app.growth = app.anon as i64 - old.anon as i64;
                }
                app.owned = s.saved.paused.contains_key(&app.id);
                if app.frozen && !app.owned {
                    app.eligible = false;
                    app.reason = "Frozen outside Memory Rescue".into();
                }
            }
        }
        s.active = active;
        s.apps = found;
        let stale: Vec<_> = s
            .saved
            .paused
            .iter()
            .filter(|(_, a)| {
                let path = std::path::Path::new("/sys/fs/cgroup").join(&a.relative);
                platform::identity_gone(
                    std::fs::symlink_metadata(&path)
                        .map(|m| std::os::unix::fs::MetadataExt::ino(&m)),
                    a.inode,
                )
            })
            .map(|(k, _)| k.clone())
            .collect();
        let changed = !stale.is_empty();
        for id in stale {
            s.saved.paused.remove(&id);
        }
        drop(s);
        if changed {
            let _ = sh.persist();
        }
        thread::sleep(Duration::from_secs(1));
    });
    let sh = shared.clone();
    thread::spawn(move || {
        let mut last_suggestion = BTreeMap::<u32, (String, f64)>::new();
        loop {
            let now = platform::uptime();
            if let Ok(sample) = platform::sample(now) {
                let mut s = sh.state.lock().unwrap();
                s.sample = Some(sample.clone());
                s.host_policy.severity(sample.clone());
                let stable = s.host_policy.recovering();
                s.saved.host_budget.observe(now, stable);
                let ids: Vec<_> = s.active.iter().copied().collect();
                let mut tasks = vec![];
                let mut suggestions = vec![];
                for uid in ids {
                    let cfg = s.saved.users.get(&uid).cloned().unwrap_or_default();
                    let apps: Vec<Candidate> = s
                        .apps
                        .get(&uid)
                        .into_iter()
                        .flatten()
                        .filter(|a| !s.busy.contains(&a.id))
                        .map(|a| Candidate {
                            id: a.id.clone(),
                            anon: a.anon,
                            growth: a.growth,
                            frozen: a.frozen || s.saved.paused.contains_key(&a.id),
                            owned: a.owned,
                            eligible: a.eligible,
                        })
                        .collect();
                    let p = s.policies.entry(uid).or_default();
                    p.thresholds = cfg.thresholds.clone();
                    let sev = p.severity(sample.clone());
                    s.recovery_summary(uid, now);

                    let d = s.intervention_decision(uid, now, sev, &apps);
                    let is_kill = matches!(d, Decision::Kill(_));
                    match d {
                        Decision::Pause(id) | Decision::Kill(id) => {
                            let action = if is_kill { "force-quit" } else { "pause" };
                            if let Some(a) = s
                                .apps
                                .get(&uid)
                                .and_then(|v| v.iter().find(|a| a.id == id))
                                .cloned()
                            {
                                s.incidents.insert(uid);
                                tasks.push(Task {
                                    app: a,
                                    action: action.into(),
                                    automatic: true,
                                    override_guard: false,
                                });
                            }
                        }
                        Decision::Suggest(id) => {
                            let due = last_suggestion
                                .get(&uid)
                                .is_none_or(|(last, t)| *last != id || now - t >= 30.);
                            if due {
                                last_suggestion.insert(uid, (id.clone(), now));
                                suggestions.push((uid, id));
                            }
                        }
                        Decision::None => {}
                    }
                }
                drop(s);
                tasks.sort_by(|a, b| {
                    b.app
                        .anon
                        .cmp(&a.app.anon)
                        .then(b.app.growth.cmp(&a.app.growth))
                });
                if let Some(task) = tasks.into_iter().next() {
                    let _ = sh.enqueue(task);
                }
                for (uid, id) in suggestions {
                    sh.event(
                        uid,
                        "would-intervene",
                        &id,
                        "Observation only; no action performed",
                    );
                }
            }
            thread::sleep(Duration::from_millis(250));
        }
    });
    Ok(shared)
}
fn effective_mode(s: &State, uid: u32) -> Mode {
    if s.saved.suspended.contains(&uid) || s.saved.uninstalling || !s.errors.is_empty() {
        Mode::Observe
    } else {
        s.saved.users.get(&uid).map(|c| c.mode).unwrap_or_default()
    }
}
fn automatic_guard(s: &State, t: &Task) -> Result<()> {
    if !t.automatic {
        return Ok(());
    }
    let mode = effective_mode(s, t.app.uid);
    let severity = s
        .policies
        .get(&t.app.uid)
        .map(|p| p.current)
        .unwrap_or_default();
    let age = s
        .sample
        .as_ref()
        .map(|v| platform::uptime() - v.at)
        .unwrap_or(f64::INFINITY);
    if !s.errors.is_empty()
        || !automatic_allowed(
            &t.action,
            mode,
            severity,
            age,
            s.active.contains(&t.app.uid),
            s.saved.uninstalling,
        )
    {
        bail!("Queued action cancelled: mode, session, pressure or sample changed")
    }
    Ok(())
}
fn execute(sh: &Shared, t: &Task) -> Result<()> {
    if t.automatic && !platform::active_graphical(t.app.uid) {
        bail!("Graphical session is no longer active")
    }
    {
        let s = sh.state.lock().unwrap();
        automatic_guard(&s, t)?;
        if t.automatic
            && s.last_auto_action
                .is_some_and(|at| platform::uptime() - at < 1.)
        {
            bail!("Waiting to reassess the previous intervention")
        }
    }
    if sh.state.lock().unwrap().saved.uninstalling
        && matches!(t.action.as_str(), "pause" | "reclaim")
    {
        bail!("Uninstall preparation cancelled new intervention")
    }
    let owned = sh
        .state
        .lock()
        .unwrap()
        .saved
        .paused
        .contains_key(&t.app.id);
    let dir = if owned {
        platform::open_owned_target(&t.app)?
    } else {
        platform::open_target(&t.app)?
    };
    match t.action.as_str() {
        "pause" => {
            if dir.read("cgroup.freeze")?.trim() == "1" {
                bail!("Group already has a freeze request")
            };
            {
                let mut s = sh.state.lock().unwrap();
                s.incidents.insert(t.app.uid);
                s.saved.paused.insert(t.app.id.clone(), t.app.clone());
            }
            sh.persist()?;
            let freeze_result = {
                let mut s = sh.state.lock().unwrap();
                automatic_guard(&s, t)
                    .and_then(|_| platform::open_target(&t.app)?.write("cgroup.freeze", "1"))
                    .map(|_| {
                        if t.automatic {
                            s.last_auto_action = Some(platform::uptime());
                        }
                    })
            };
            if let Err(e) = freeze_result {
                sh.state.lock().unwrap().saved.paused.remove(&t.app.id);
                let _ = sh.persist();
                return Err(e);
            }
            let _ = sh.reclaim.try_send(t.app.clone());
        }
        "resume" => {
            let mut s = sh.state.lock().unwrap();
            if !s.saved.paused.contains_key(&t.app.id) {
                bail!("Pause ownership changed")
            };
            if !t.override_guard {
                let sample = s.sample.as_ref().context("No current memory sample")?;
                if platform::uptime() - sample.at > 1. {
                    bail!("Current memory sample is stale")
                }
                let p = s.policies.get(&t.app.uid).context("No pressure history")?;
                let reserve = p
                    .thresholds
                    .recover_floor
                    .max((sample.total as f64 * p.thresholds.recover_fraction) as u64)
                    + t.app.swap;
                if sample.available <= reserve
                    || p.full_fraction >= 0.01
                    || s.last_resume
                        .get(&t.app.uid)
                        .is_some_and(|at| platform::uptime() - at < 1.)
                {
                    bail!("Insufficient stable headroom; quit an application or use the explicit CLI recovery override")
                }
            }
            dir.write("cgroup.freeze", "0")?;
            s.saved.paused.remove(&t.app.id);
            s.last_resume.insert(t.app.uid, platform::uptime());
            if let Some(policy) = s.policies.get_mut(&t.app.uid) {
                policy.invalidate_recovery();
            }
            s.host_policy.invalidate_recovery();
            s.saved.host_budget.observe(platform::uptime(), false);
            drop(s);
            sh.persist()?;
        }
        "force-quit" => {
            if t.automatic {
                {
                    let mut s = sh.state.lock().unwrap();
                    automatic_guard(&s, t)?;
                    if !s.saved.host_budget.reserve(platform::uptime(), &t.app.id) {
                        bail!("Host emergency budget exhausted or reassessment pending")
                    }
                }
                sh.persist()?;
            }
            let mut s = sh.state.lock().unwrap();
            automatic_guard(&s, t)?;
            let current = if owned {
                platform::open_owned_target(&t.app)?
            } else {
                platform::open_target(&t.app)?
            };
            current.write("cgroup.kill", "1")?;
            if t.automatic {
                s.last_auto_action = Some(platform::uptime());
            }
        }
        "quit" => {
            if dir.read("cgroup.freeze")?.trim() == "1" {
                bail!("Paused applications must be resumed before graceful quit")
            };
            if sh.native.try_send(t.app.clone()).is_err() {
                for member in &t.app.members {
                    let _ = platform::signal_member(member, t.app.uid, libc::SIGTERM);
                }
            }
            sh.state
                .lock()
                .unwrap()
                .quit_at
                .insert(t.app.id.clone(), platform::uptime());
        }
        "reclaim" => {
            if !sh
                .state
                .lock()
                .unwrap()
                .saved
                .paused
                .contains_key(&t.app.id)
            {
                bail!("Reclaim is restricted to tool-paused applications")
            };
            sh.reclaim
                .try_send(t.app.clone())
                .context("Reclaim worker is already occupied")?;
        }
        _ => bail!("Unknown operation"),
    }
    Ok(())
}
fn native_quit(a: &Application) -> bool {
    (|| -> Result<bool> {
        let started = platform::uptime();
        let address = format!("unix:path=/run/user/{}/bus", a.uid);
        let conn = zbus::blocking::connection::Builder::address(address.as_str())?.build()?;
        let dbus = zbus::blocking::fdo::DBusProxy::new(&conn)?;
        for name in dbus.list_names()? {
            if platform::uptime() - started > 1. {
                break;
            }
            if name.as_str().starts_with(':') {
                continue;
            }
            let Ok(pid) = dbus.get_connection_unix_process_id(name.clone().into()) else {
                continue;
            };
            if !a
                .members
                .iter()
                .any(|p| p.pid == pid && platform::process_identity(pid).is_ok_and(|now| now == *p))
            {
                continue;
            }
            let path = format!("/{}", name.as_str().replace('.', "/"));
            let Ok(proxy) =
                zbus::blocking::Proxy::new(&conn, name.as_str(), path.as_str(), "org.gtk.Actions")
            else {
                continue;
            };
            if proxy.call_method("Describe", &("quit",)).is_ok() {
                let params: Vec<zbus::zvariant::Value<'_>> = vec![];
                let platform: BTreeMap<String, zbus::zvariant::Value<'_>> = BTreeMap::new();
                if proxy
                    .call_method("Activate", &("quit", params, platform))
                    .is_ok()
                {
                    return Ok(true);
                }
            }
        }
        Ok(false)
    })()
    .unwrap_or(false)
}
