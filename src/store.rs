use crate::{
    platform::{self, Application},
    policy::{HostBudget, Mode, Thresholds},
};
use anyhow::{bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs::{self, OpenOptions},
    io::Write,
    os::unix::fs::{OpenOptionsExt, PermissionsExt},
    path::{Path, PathBuf},
};
#[derive(Clone, Debug, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct UserConfig {
    pub mode: Mode,
    pub thresholds: Thresholds,
    pub kills: u8,
    pub attempted: BTreeSet<String>,
}
/// Original Shell membership for one authenticated user/profile. Retained
/// through reboot and upgrade until that user has restored and verified it.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct ExtensionRecord {
    pub uid: u32,
    pub username: String,
    pub home: String,
    pub config_home: String,
    pub profile: String,
    pub enabled: bool,
    pub disabled: bool,
    #[serde(default)]
    pub changed_enabled: bool,
    #[serde(default)]
    pub changed_disabled: bool,
    #[serde(default)]
    pub db_dir_dev: u64,
    #[serde(default)]
    pub db_dir_ino: u64,
    #[serde(default)]
    pub owner_pid: u32,
    #[serde(default)]
    pub owner_start: u64,
    #[serde(default)]
    pub inflight: bool,
    #[serde(default)]
    pub abort_allowed: bool,
}
#[derive(Clone, Debug, Serialize, Deserialize, Default)]
#[serde(default)]
pub struct Saved {
    pub boot: String,
    pub users: BTreeMap<u32, UserConfig>,
    pub suspended: BTreeSet<u32>,
    pub paused: BTreeMap<String, Application>,
    pub uninstalling: bool,
    pub upgrading: bool,
    pub host_budget: HostBudget,
    pub extension_records: BTreeMap<u32, ExtensionRecord>,
}
pub struct Store {
    pub dir: PathBuf,
    pub saved: Saved,
}
impl Store {
    pub fn open(dir: &Path) -> Result<Self> {
        if fs::symlink_metadata(dir).is_ok_and(|m| m.file_type().is_symlink()) {
            bail!("state directory cannot be a symlink")
        }
        fs::create_dir_all(dir)?;
        fs::set_permissions(dir, fs::Permissions::from_mode(0o700))?;
        let path = dir.join("state.json");
        let mut saved = if path.exists() {
            let m = fs::symlink_metadata(&path)?;
            if !m.is_file() || m.len() > 4 << 20 {
                bail!("invalid state file")
            };
            serde_json::from_slice::<Saved>(&fs::read(&path)?)
                .context("refusing to discard invalid recovery state")?
        } else {
            Saved::default()
        };
        let boot = platform::boot_id();
        if saved.boot != boot {
            saved.boot = boot;
            saved.paused.clear();
            saved.suspended.clear();
            saved.host_budget = HostBudget::default();
            saved.uninstalling = false;
            saved.upgrading = false;
            for cfg in saved.users.values_mut() {
                cfg.kills = 0;
                cfg.attempted.clear();
            }
        }
        let store = Self {
            dir: dir.into(),
            saved,
        };
        store.save()?;
        Ok(store)
    }
    pub fn save(&self) -> Result<()> {
        let bytes = serde_json::to_vec_pretty(&self.saved)?;
        let temp = self.dir.join("state.new");
        let mut file = OpenOptions::new()
            .create(true)
            .truncate(true)
            .write(true)
            .mode(0o600)
            .custom_flags(libc::O_NOFOLLOW | libc::O_CLOEXEC)
            .open(&temp)?;
        file.write_all(&bytes)?;
        file.sync_all()?;
        fs::rename(temp, self.dir.join("state.json"))?;
        std::fs::File::open(&self.dir)?.sync_all()?;
        Ok(())
    }
    pub fn event(&self, uid: u32, action: &str, target: &str, detail: &str) {
        let path = self.dir.join("events.jsonl");
        if fs::symlink_metadata(&path).is_ok_and(|m| m.len() > 1 << 20) {
            let _ = fs::rename(&path, self.dir.join("events.previous.jsonl"));
        }
        let value = serde_json::json!({"uptime":platform::uptime(),"uid":uid,"action":action,"target":target,"detail":detail.chars().take(500).collect::<String>()});
        if let Ok(mut f) = OpenOptions::new()
            .create(true)
            .append(true)
            .mode(0o600)
            .custom_flags(libc::O_NOFOLLOW)
            .open(path)
        {
            let _ = writeln!(f, "{value}");
        }
    }
}
