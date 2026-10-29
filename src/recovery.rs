//! Dismissal recovery is independent of the emergency termination budget.
use crate::policy::{Sample, Thresholds};
use serde::Serialize;

#[derive(Default)]
pub struct Dismissal {
    stable_since: Option<f64>,
    last_sample: Option<f64>,
}
pub struct RecoveryInput<'a> {
    pub required: bool,
    pub sample: Option<&'a Sample>,
    pub now: f64,
    pub thresholds: &'a Thresholds,
    pub full_fraction: f64,
    pub pressure_ready: bool,
    pub paused: usize,
    pub pending: usize,
}
#[derive(Serialize, Debug)]
pub struct Recovery {
    pub available_bytes: Option<u64>,
    pub required_available_bytes: Option<u64>,
    pub additional_available_bytes: Option<u64>,
    pub paused_count: usize,
    pub pending_count: usize,
    pub blockers: Vec<&'static str>,
    pub stable_required_seconds: f64,
    pub stable_for_seconds: f64,
    pub stable_remaining_seconds: Option<f64>,
    pub can_hide: bool,
}
impl Dismissal {
    pub fn invalidate(&mut self) {
        self.stable_since = None;
    }
    pub fn observe(&mut self, i: RecoveryInput<'_>) -> Recovery {
        let valid = i.pressure_ready
            && i.sample
                .is_some_and(|s| i.now >= s.at && i.now - s.at <= 1.);
        if let Some(s) = i.sample {
            if self
                .last_sample
                .is_some_and(|last| s.at < last || s.at - last > 1.)
            {
                self.invalidate();
            }
            self.last_sample = Some(s.at);
        }
        let target = i.sample.map(|s| {
            i.thresholds
                .recover_floor
                .max((s.total as f64 * i.thresholds.recover_fraction) as u64)
                .saturating_add(1)
        });
        let shortfall = i
            .sample
            .zip(target)
            .map(|(s, t)| t.saturating_sub(s.available));
        let mut blockers = vec![];
        if !valid {
            blockers.push("measurement");
        }
        if i.paused > 0 {
            blockers.push("paused");
        }
        if i.pending > 0 {
            blockers.push("pending");
        }
        if i.required && valid {
            if shortfall.is_some_and(|v| v > 0) {
                blockers.push("headroom");
            }
            if !i.full_fraction.is_finite() || i.full_fraction >= 0.01 {
                blockers.push("stalls");
            }
        }
        if !i.required || !blockers.is_empty() {
            self.invalidate();
        }
        let elapsed = if blockers.is_empty() && i.required {
            let at = i.sample.unwrap().at;
            let since = *self.stable_since.get_or_insert(at);
            if at < since {
                self.stable_since = Some(at);
            }
            (at - self.stable_since.unwrap()).clamp(0., 10.)
        } else {
            0.
        };
        let remaining = (blockers.is_empty() && i.required).then_some(10. - elapsed);
        if remaining.is_some_and(|v| v > 0.) {
            blockers.push("stability");
        }
        let can_hide = blockers.is_empty();
        Recovery {
            available_bytes: i.sample.map(|s| s.available),
            required_available_bytes: target,
            additional_available_bytes: shortfall,
            paused_count: i.paused,
            pending_count: i.pending,
            blockers,
            stable_required_seconds: 10.,
            stable_for_seconds: elapsed,
            stable_remaining_seconds: remaining,
            can_hide,
        }
    }
}
