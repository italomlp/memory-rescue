use crate::policy::Sample;
use anyhow::{anyhow, bail, Context, Result};
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeMap,
    ffi::CString,
    fs::{self, File, OpenOptions},
    io::{Read, Write},
    os::{
        fd::{AsRawFd, FromRawFd},
        unix::fs::{MetadataExt, OpenOptionsExt},
    },
    path::{Component, Path},
};
const CG: &str = "/sys/fs/cgroup";
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct PidRef {
    pub pid: u32,
    pub start: u64,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Application {
    pub id: String,
    pub unit: String,
    pub label: String,
    pub uid: u32,
    pub relative: String,
    pub inode: u64,
    pub memory: u64,
    pub anon: u64,
    pub swap: u64,
    pub growth: i64,
    pub frozen: bool,
    pub owned: bool,
    pub eligible: bool,
    pub reason: String,
    pub members: Vec<PidRef>,
}
pub fn parse_sample(mem: &str, psi: &str, at: f64) -> Result<Sample> {
    let fields: BTreeMap<_, _> = mem.lines().filter_map(|l| l.split_once(':')).collect();
    let number = |name: &str| -> Result<u64> {
        fields
            .get(name)
            .context("missing memory field")?
            .split_whitespace()
            .next()
            .context("empty memory field")?
            .parse::<u64>()?
            .checked_mul(1024)
            .context("memory overflow")
    };
    let full = psi
        .lines()
        .find(|l| l.starts_with("full "))
        .context("missing memory PSI full counter")?
        .split_whitespace()
        .find_map(|x| x.strip_prefix("total="))
        .context("missing PSI total")?
        .parse()?;
    Ok(Sample {
        at,
        total: number("MemTotal")?,
        available: number("MemAvailable")?,
        full_us: full,
    })
}
pub fn sample(at: f64) -> Result<Sample> {
    parse_sample(
        &fs::read_to_string("/proc/meminfo")?,
        &fs::read_to_string("/proc/pressure/memory")?,
        at,
    )
}
pub fn valid_scope_relative(rel: &str, uid: u32) -> bool {
    let prefix = format!("user.slice/user-{uid}.slice/user@{uid}.service/");
    if !rel.starts_with(&prefix)
        || Path::new(rel)
            .components()
            .any(|c| !matches!(c, Component::Normal(_)))
    {
        return false;
    }
    let rest = &rel[prefix.len()..];
    let parts: Vec<_> = rest.split('/').collect();
    if !parts.contains(&"app.slice")
        || parts.is_empty()
        || parts[..parts.len() - 1]
            .iter()
            .any(|s| !s.ends_with(".slice"))
    {
        return false;
    }
    let leaf = parts.last().unwrap();
    leaf.ends_with(".scope") && *leaf != "init.scope" && leaf.len() < 256
}
pub fn directory_identity(path: &Path) -> Result<u64> {
    let m = fs::symlink_metadata(path)?;
    if !m.is_dir() || m.file_type().is_symlink() {
        bail!("not a directory")
    };
    Ok(m.ino())
}
pub struct ControlDir {
    dir: File,
}
impl ControlDir {
    pub fn open(path: &Path) -> Result<Self> {
        let dir = OpenOptions::new()
            .read(true)
            .custom_flags(libc::O_DIRECTORY | libc::O_NOFOLLOW | libc::O_CLOEXEC)
            .open(path)?;
        Ok(Self { dir })
    }
    pub fn inode(&self) -> Result<u64> {
        Ok(self.dir.metadata()?.ino())
    }
    fn file(&self, name: &str, write: bool) -> Result<File> {
        if ![
            "cgroup.freeze",
            "cgroup.events",
            "cgroup.procs",
            "cgroup.kill",
            "memory.reclaim",
        ]
        .contains(&name)
        {
            bail!("unapproved cgroup operation")
        }
        let c = CString::new(name)?;
        let fd = unsafe {
            libc::openat(
                self.dir.as_raw_fd(),
                c.as_ptr(),
                (if write {
                    libc::O_WRONLY
                } else {
                    libc::O_RDONLY
                }) | libc::O_NOFOLLOW
                    | libc::O_CLOEXEC,
            )
        };
        if fd < 0 {
            return Err(std::io::Error::last_os_error().into());
        }
        Ok(unsafe { File::from_raw_fd(fd) })
    }
    pub fn read(&self, name: &str) -> Result<String> {
        let mut s = String::new();
        self.file(name, false)?
            .take(1 << 20)
            .read_to_string(&mut s)?;
        Ok(s)
    }
    pub fn write(&self, name: &str, value: &str) -> Result<()> {
        self.file(name, true)?.write_all(value.as_bytes())?;
        Ok(())
    }
}
pub fn process_identity(pid: u32) -> Result<PidRef> {
    let stat = fs::read_to_string(format!("/proc/{pid}/stat"))?;
    let tail = stat.rsplit_once(')').context("invalid process stat")?.1;
    let start = tail
        .split_whitespace()
        .nth(19)
        .context("missing process start")?
        .parse()?;
    Ok(PidRef { pid, start })
}
fn same_uid(pid: u32, uid: u32) -> bool {
    fs::read_to_string(format!("/proc/{pid}/status"))
        .ok()
        .and_then(|s| {
            s.lines().find(|l| l.starts_with("Uid:")).map(|l| {
                l.split_whitespace()
                    .skip(1)
                    .all(|x| x.parse::<u32>() == Ok(uid))
            })
        })
        .unwrap_or(false)
}
fn members(path: &Path, depth: usize, out: &mut Vec<PidRef>) -> Result<()> {
    if depth > 16 || out.len() > 32768 {
        bail!("application membership exceeds inspection bound")
    }
    for line in fs::read_to_string(path.join("cgroup.procs"))?.lines() {
        let pid: u32 = line.parse()?;
        if let Ok(p) = process_identity(pid) {
            out.push(p)
        }
    }
    for e in fs::read_dir(path)? {
        let e = e?;
        if e.file_type()?.is_dir() {
            members(&e.path(), depth + 1, out)?
        }
    }
    Ok(())
}
fn value(path: &Path, name: &str) -> u64 {
    fs::read_to_string(path.join(name))
        .ok()
        .and_then(|s| s.trim().parse().ok())
        .unwrap_or(0)
}
pub fn frozen(path: &Path) -> bool {
    fs::read_to_string(path.join("cgroup.events"))
        .unwrap_or_default()
        .lines()
        .any(|l| l == "frozen 1")
}
pub fn discover(uid: u32) -> Result<Vec<Application>> {
    let base = Path::new(CG).join(format!("user.slice/user-{uid}.slice/user@{uid}.service"));
    if !base.exists() {
        return Ok(vec![]);
    }
    let mut apps = vec![];
    scan(&base, uid, 0, &mut apps)?;
    apps.sort_by_key(|a| std::cmp::Reverse(a.memory));
    Ok(apps)
}
fn scan(path: &Path, uid: u32, depth: usize, out: &mut Vec<Application>) -> Result<()> {
    if depth > 16 || out.len() > 4096 {
        bail!("scope discovery exceeds inspection bound")
    }
    for e in fs::read_dir(path)? {
        let e = e?;
        if !e.file_type()?.is_dir() {
            continue;
        }
        let p = e.path();
        let name = e.file_name().to_string_lossy().to_string();
        if name.ends_with(".scope") || name.ends_with(".service") {
            let rel = p.strip_prefix(CG)?.to_string_lossy().to_string();
            let inode = directory_identity(&p)?;
            let mut procs = vec![];
            let membership = members(&p, 0, &mut procs);
            let isolated = valid_scope_relative(&rel, uid);
            let own = !procs.is_empty() && procs.iter().all(|r| same_uid(r.pid, uid));
            let eligible = isolated && own && membership.is_ok();
            let stats = fs::read_to_string(p.join("memory.stat")).unwrap_or_default();
            let anon = stats
                .lines()
                .find_map(|l| l.strip_prefix("anon ").and_then(|v| v.parse().ok()))
                .unwrap_or(0);
            let label = procs
                .iter()
                .filter_map(|r| fs::read_to_string(format!("/proc/{}/comm", r.pid)).ok())
                .map(|s| s.trim().to_string())
                .find(|s| !["systemd-run", "sh", "env"].contains(&s.as_str()))
                .unwrap_or_else(|| name.clone());
            out.push(Application {
                id: format!("{uid}:{inode}"),
                unit: name,
                label,
                uid,
                relative: rel,
                inode,
                memory: value(&p, "memory.current"),
                anon,
                swap: value(&p, "memory.swap.current"),
                growth: 0,
                frozen: frozen(&p),
                owned: false,
                eligible,
                reason: if !isolated {
                    "Shared service/session group; not an isolated application scope".into()
                } else if !own {
                    "Empty or mixed-credential scope".into()
                } else if membership.is_err() {
                    "Membership could not be fully inspected".into()
                } else {
                    String::new()
                },
                members: procs,
            });
        } else {
            scan(&p, uid, depth + 1, out)?
        }
    }
    Ok(())
}
pub fn open_target(a: &Application) -> Result<ControlDir> {
    open_checked(a, false)
}
pub fn open_owned_target(a: &Application) -> Result<ControlDir> {
    open_checked(a, true)
}
fn open_checked(a: &Application, owned: bool) -> Result<ControlDir> {
    if !a.eligible || !valid_scope_relative(&a.relative, a.uid) {
        bail!("target is not an isolated application scope")
    }
    let path = Path::new(CG).join(&a.relative);
    let dir = ControlDir::open(&path)?;
    if dir.inode()? != a.inode {
        bail!("application scope identity changed")
    }
    let mut current = vec![];
    members(&path, 0, &mut current)?;
    if current.is_empty()
        || current.iter().any(|p| !same_uid(p.pid, a.uid))
        || !membership_matches(&current, &a.members, owned)
    {
        bail!("application lifetime or credentials changed")
    }
    // Pin the directory before operating; a replaced path cannot redirect a control-file write.
    if directory_identity(&path)? != a.inode {
        bail!("scope changed during inspection")
    }
    Ok(dir)
}
pub fn signal_member(p: &PidRef, uid: u32, signal: i32) -> Result<()> {
    let fd = unsafe { libc::syscall(libc::SYS_pidfd_open, p.pid, 0) } as i32;
    if fd < 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    let file = unsafe { File::from_raw_fd(fd) };
    if process_identity(p.pid)? != *p || !same_uid(p.pid, uid) {
        bail!("process identity changed")
    }
    let r = unsafe {
        libc::syscall(
            libc::SYS_pidfd_send_signal,
            file.as_raw_fd(),
            signal,
            std::ptr::null::<libc::siginfo_t>(),
            0,
        )
    };
    if r < 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    Ok(())
}
pub fn boot_id() -> String {
    fs::read_to_string("/proc/sys/kernel/random/boot_id")
        .unwrap_or_default()
        .trim()
        .into()
}
pub fn uptime() -> f64 {
    fs::read_to_string("/proc/uptime")
        .ok()
        .and_then(|s| s.split_whitespace().next()?.parse().ok())
        .unwrap_or(0.)
}
pub fn capabilities() -> Vec<String> {
    let mut errors = vec![];
    let os = fs::read_to_string("/etc/os-release").unwrap_or_default();
    let ubuntu = os.lines().any(|l| l == "ID=ubuntu");
    let version = os
        .lines()
        .find_map(|l| l.strip_prefix("VERSION_ID="))
        .unwrap_or("")
        .trim_matches('"')
        .parse::<f64>()
        .unwrap_or(0.);
    if !ubuntu || version < 24.04 {
        errors.push("MVP supports Ubuntu 24.04 or later".into())
    }
    for p in ["/sys/fs/cgroup/cgroup.controllers", "/proc/pressure/memory"] {
        if !Path::new(p).exists() {
            errors.push(format!("Required interface missing: {p}"))
        }
    }
    errors
}
pub fn active_graphical(uid: u32) -> bool {
    let output = std::process::Command::new("/usr/bin/loginctl")
        .args(["list-sessions", "--no-legend", "--no-pager"])
        .output();
    let Ok(output) = output else { return false };
    for line in String::from_utf8_lossy(&output.stdout).lines() {
        let f: Vec<_> = line.split_whitespace().collect();
        if f.len() < 2 || f[1].parse::<u32>() != Ok(uid) {
            continue;
        }
        let Ok(o) = std::process::Command::new("/usr/bin/loginctl")
            .args([
                "show-session",
                f[0],
                "-p",
                "Active",
                "-p",
                "Remote",
                "-p",
                "Type",
            ])
            .output()
        else {
            continue;
        };
        let s = String::from_utf8_lossy(&o.stdout);
        if s.lines().any(|l| l == "Active=yes")
            && s.lines().any(|l| l == "Remote=no")
            && s.lines().any(|l| l == "Type=wayland" || l == "Type=x11")
        {
            return true;
        }
    }
    false
}
pub fn user_ids() -> Vec<u32> {
    fs::read_dir("/sys/fs/cgroup/user.slice")
        .into_iter()
        .flatten()
        .filter_map(|e| {
            let s = e.ok()?.file_name().to_string_lossy().to_string();
            s.strip_prefix("user-")?
                .strip_suffix(".slice")?
                .parse()
                .ok()
        })
        .collect()
}
pub fn removal_check(records: &[Application]) -> Result<()> {
    for a in records {
        if !valid_scope_relative(&a.relative, a.uid) {
            bail!("Invalid recovery identity; refusing unsafe removal")
        }
        let path = Path::new(CG).join(&a.relative);
        match ControlDir::open(&path) {
            Ok(dir) => {
                if dir.inode()? == a.inode && pause_requested(&dir)? {
                    return Err(anyhow!(
                        "Paused application {} remains; use memory-rescue recover before removal",
                        a.unit
                    ));
                }
            }
            Err(e) => {
                if path.exists() {
                    return Err(e);
                }
            }
        }
    }
    Ok(())
}
pub fn pause_requested(dir: &ControlDir) -> Result<bool> {
    Ok(dir.read("cgroup.freeze")?.trim() == "1"
        || dir.read("cgroup.events")?.lines().any(|l| l == "frozen 1"))
}
pub fn identity_gone(result: std::io::Result<u64>, inode: u64) -> bool {
    match result {
        Ok(now) => now != inode,
        Err(e) => e.kind() == std::io::ErrorKind::NotFound,
    }
}
pub fn membership_matches(current: &[PidRef], saved: &[PidRef], owned: bool) -> bool {
    !current.is_empty() && (owned || current.iter().any(|p| saved.contains(p)))
}
