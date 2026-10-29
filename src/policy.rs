use serde::{Deserialize, Serialize};
use std::collections::{BTreeSet, VecDeque};
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum Severity {
    #[default]
    Normal,
    Pressure,
    Emergency,
}
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum Mode {
    #[default]
    Observe,
    Pause,
    Emergency,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Sample {
    pub at: f64,
    pub total: u64,
    pub available: u64,
    pub full_us: u64,
}
#[derive(Clone, Debug)]
pub struct Candidate {
    pub id: String,
    pub anon: u64,
    pub growth: i64,
    pub frozen: bool,
    pub owned: bool,
    pub eligible: bool,
}
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(tag = "action", content = "target", rename_all = "snake_case")]
pub enum Decision {
    Suggest(String),
    Pause(String),
    Kill(String),
    None,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Thresholds {
    pub low_fraction: f64,
    pub low_floor: u64,
    pub pressure_fraction: f64,
    pub pressure_psi: f64,
    pub emergency_fraction: f64,
    pub emergency_floor: u64,
    pub emergency_psi: f64,
    pub recover_fraction: f64,
    pub recover_floor: u64,
}
impl Default for Thresholds {
    fn default() -> Self {
        Self {
            low_fraction: 0.05,
            low_floor: 512 << 20,
            pressure_fraction: 0.10,
            pressure_psi: 0.05,
            emergency_fraction: 0.02,
            emergency_floor: 256 << 20,
            emergency_psi: 0.10,
            recover_fraction: 0.10,
            recover_floor: 1 << 30,
        }
    }
}
impl Thresholds {
    pub fn validate(&self) -> Result<(), String> {
        let fs = [
            self.low_fraction,
            self.pressure_fraction,
            self.pressure_psi,
            self.emergency_fraction,
            self.emergency_psi,
            self.recover_fraction,
        ];
        if fs.iter().any(|x| !x.is_finite() || *x <= 0. || *x >= 0.5)
            || self.emergency_fraction >= self.low_fraction
            || self.low_fraction > self.pressure_fraction
            || self.recover_fraction < self.pressure_fraction
            || self.emergency_floor > self.low_floor
            || self.recover_floor < self.low_floor
            || self.recover_floor > 8 << 30
        {
            return Err("Invalid or inconsistent memory thresholds".into());
        }
        Ok(())
    }
}
#[derive(Default)]
pub struct Policy {
    pub thresholds: Thresholds,
    history: VecDeque<Sample>,
    low_since: Option<f64>,
    stable_since: Option<f64>,
    last_action: Option<f64>,
    kills: u8,
    attempted: BTreeSet<String>,
    pub full_fraction: f64,
    pub growth_bps: f64,
    pub runway: Option<f64>,
    pub current: Severity,
}
impl Policy {
    pub fn severity(&mut self, s: Sample) -> Severity {
        if let Some(last) = self.history.back() {
            if s.at <= last.at || s.full_us < last.full_us {
                self.history.clear();
                self.low_since = None;
                self.stable_since = None;
            }
        }
        self.history.push_back(s.clone());
        while self.history.len() > 2 && self.history[1].at <= s.at - 1. {
            self.history.pop_front();
        }
        let first = self.history.front().unwrap();
        let dt = s.at - first.at;
        let ready = dt >= 0.99;
        self.full_fraction = if ready {
            (s.full_us - first.full_us) as f64 / (dt * 1e6)
        } else {
            0.
        };
        self.growth_bps = if ready {
            (first.available as f64 - s.available as f64) / dt
        } else {
            0.
        };
        self.runway = if self.growth_bps > 0. {
            Some(s.available as f64 / self.growth_bps)
        } else {
            None
        };
        let t = &self.thresholds;
        let low = s.available < (t.low_floor.max((s.total as f64 * t.low_fraction) as u64));
        if low {
            self.low_since.get_or_insert(s.at);
        } else {
            self.low_since = None;
        }
        let pressure_head = (s.available as f64) < (s.total as f64 * t.pressure_fraction);
        let emergency_head = s.available
            < t.emergency_floor
                .max((s.total as f64 * t.emergency_fraction) as u64);
        let emergency = emergency_head
            && (self.full_fraction > t.emergency_psi || self.runway.is_some_and(|r| r <= 1.));
        let pressure = self.low_since.is_some_and(|at| s.at - at >= 2.)
            || (pressure_head
                && (self.full_fraction > t.pressure_psi || self.runway.is_some_and(|r| r <= 5.)));
        let stable = ready
            && s.available
                > t.recover_floor
                    .max((s.total as f64 * t.recover_fraction) as u64)
            && self.full_fraction < 0.01;
        if stable {
            let since = *self.stable_since.get_or_insert(s.at);
            if s.at - since >= 60. {
                self.kills = 0;
                self.attempted.clear();
            }
        } else {
            self.stable_since = None;
        }
        self.current = if emergency {
            Severity::Emergency
        } else if pressure {
            Severity::Pressure
        } else {
            Severity::Normal
        };
        self.current
    }
    pub fn decide(
        &mut self,
        at: f64,
        severity: Severity,
        mode: Mode,
        apps: &[Candidate],
    ) -> Decision {
        if severity == Severity::Normal {
            return Decision::None;
        }
        let mut eligible: Vec<_> = apps
            .iter()
            .filter(|a| a.eligible && (!a.frozen || a.owned))
            .collect();
        eligible.sort_by(|a, b| {
            b.anon
                .cmp(&a.anon)
                .then(b.growth.cmp(&a.growth))
                .then(a.id.cmp(&b.id))
        });
        if mode == Mode::Observe {
            return eligible
                .first()
                .map(|a| Decision::Suggest(a.id.clone()))
                .unwrap_or(Decision::None);
        }
        if self.last_action.is_some_and(|t| at - t < 1.) {
            return Decision::None;
        }
        if severity == Severity::Emergency && mode == Mode::Emergency {
            if self.kills >= 2 {
                return Decision::None;
            }
            if let Some(a) = eligible.iter().find(|a| !self.attempted.contains(&a.id)) {
                self.kills += 1;
                self.attempted.insert(a.id.clone());
                self.last_action = Some(at);
                return Decision::Kill(a.id.clone());
            }
        } else if let Some(a) = eligible.iter().find(|a| !a.frozen) {
            self.last_action = Some(at);
            return Decision::Pause(a.id.clone());
        }
        Decision::None
    }
    pub fn pressure_ready(&self) -> bool {
        self.history
            .front()
            .zip(self.history.back())
            .is_some_and(|(a, b)| b.at - a.at >= 0.99)
    }
    pub fn can_close(&self, at: f64, paused: usize) -> bool {
        paused == 0 && self.stable_since.is_some_and(|t| at - t >= 10.)
    }
    pub fn invalidate_recovery(&mut self) {
        self.stable_since = None;
    }
    pub fn recovering(&self) -> bool {
        self.stable_since.is_some()
    }
    pub fn kills(&self) -> u8 {
        self.kills
    }
    pub fn restore_kill_budget(&mut self, kills: u8, attempted: BTreeSet<String>) {
        self.kills = kills.min(2);
        self.attempted = attempted;
    }
    pub fn attempted(&self) -> BTreeSet<String> {
        self.attempted.clone()
    }
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct HostBudget {
    pub kills: u8,
    pub attempted: BTreeSet<String>,
    pub last_kill: Option<f64>,
    stable_since: Option<f64>,
}
impl HostBudget {
    pub fn can_attempt(&self, at: f64, id: &str) -> bool {
        self.kills < 2
            && !self.attempted.contains(id)
            && self.last_kill.is_none_or(|t| at - t >= 1.)
    }
    pub fn reserve(&mut self, at: f64, id: &str) -> bool {
        if !self.can_attempt(at, id) {
            return false;
        }
        self.kills += 1;
        self.attempted.insert(id.into());
        self.last_kill = Some(at);
        true
    }
    pub fn observe(&mut self, at: f64, stable: bool) {
        if stable {
            let start = *self.stable_since.get_or_insert(at);
            if at - start >= 60. {
                self.kills = 0;
                self.attempted.clear();
            }
        } else {
            self.stable_since = None;
        }
    }
}
pub fn automatic_allowed(
    action: &str,
    mode: Mode,
    severity: Severity,
    sample_age: f64,
    active: bool,
    uninstalling: bool,
) -> bool {
    if !active || uninstalling || !(0.0..=1.0).contains(&sample_age) {
        return false;
    }
    match action {
        "pause" => mode != Mode::Observe && severity != Severity::Normal,
        "force-quit" => mode == Mode::Emergency && severity == Severity::Emergency,
        _ => false,
    }
}
