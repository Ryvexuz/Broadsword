//! Keyframe curves. Times are ticks. Values are `f64`.
//!
//! Interpolation on the segment that leaves a key uses that key's mode:
//! step holds the left value, linear lerps, Bezier is CSS
//! `cubic-bezier(x1, y1, x2, y2)` solved for x by bisection (64 steps),
//! Hermite is the glTF `CUBICSPLINE` polynomial. Tangents are in value
//! units per second and are multiplied by the segment duration in seconds
//! before the polynomial, which is the glTF scaling rule.
//!
//! A sample before the first key or after the last key clamps to that key.

use std::fmt;

use crate::time::TICKS_PER_SECOND;
use crate::Time;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Interp {
    Step,
    Linear,
    Bezier,
    Hermite,
}

impl Interp {
    pub fn name(self) -> &'static str {
        match self {
            Interp::Step => "step",
            Interp::Linear => "linear",
            Interp::Bezier => "bezier",
            Interp::Hermite => "hermite",
        }
    }

    pub fn parse(s: &str) -> Option<Self> {
        match s {
            "step" => Some(Interp::Step),
            "linear" => Some(Interp::Linear),
            "bezier" => Some(Interp::Bezier),
            "hermite" => Some(Interp::Hermite),
            _ => None,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Handles {
    None,
    /// CSS cubic-bezier control points. `x1` and `x2` must lie in `[0, 1]`.
    Bezier {
        x1: f64,
        y1: f64,
        x2: f64,
        y2: f64,
    },
    /// glTF cubic-spline tangents, value units per second.
    Hermite {
        in_tangent: f64,
        out_tangent: f64,
    },
}

#[derive(Clone, Debug, PartialEq)]
pub struct Key {
    pub time: Time,
    pub value: f64,
    pub interp: Interp,
    pub handles: Handles,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Curve {
    keys: Vec<Key>,
}

impl Curve {
    pub fn try_from_keys(keys: Vec<Key>) -> Result<Self, CurveError> {
        if keys.is_empty() {
            return Err(CurveError::Empty);
        }
        for w in keys.windows(2) {
            if w[1].time <= w[0].time {
                return Err(if w[1].time == w[0].time {
                    CurveError::DuplicateTime
                } else {
                    CurveError::OutOfOrder
                });
            }
        }
        for k in &keys {
            check_key(k)?;
        }
        Ok(Curve { keys })
    }

    pub fn keys(&self) -> &[Key] {
        &self.keys
    }

    pub fn sample(&self, t: Time) -> f64 {
        let keys = &self.keys;
        if t <= keys[0].time {
            return keys[0].value;
        }
        let last = keys.len() - 1;
        if t >= keys[last].time {
            return keys[last].value;
        }
        let mut i = 0;
        while i + 1 < keys.len() && keys[i + 1].time <= t {
            i += 1;
        }
        if keys[i].time == t || i == last {
            return keys[i].value;
        }
        let a = &keys[i];
        let b = &keys[i + 1];
        let span = (b.time.0 - a.time.0) as f64;
        let u = (t.0 - a.time.0) as f64 / span;
        match a.interp {
            Interp::Step => a.value,
            Interp::Linear => a.value + (b.value - a.value) * u,
            Interp::Bezier => {
                let Handles::Bezier { x1, y1, x2, y2 } = a.handles else {
                    return a.value;
                };
                let s = solve_bezier_x(u, x1, x2);
                let y = bezier(s, 0.0, y1, y2, 1.0);
                a.value + (b.value - a.value) * y
            }
            Interp::Hermite => {
                let out_t = match a.handles {
                    Handles::Hermite { out_tangent, .. } => out_tangent,
                    _ => 0.0,
                };
                let in_t = match b.handles {
                    Handles::Hermite { in_tangent, .. } => in_tangent,
                    _ => 0.0,
                };
                let dt = span / TICKS_PER_SECOND as f64;
                hermite(u, a.value, b.value, out_t * dt, in_t * dt)
            }
        }
    }
}

fn check_key(k: &Key) -> Result<(), CurveError> {
    if !k.value.is_finite() {
        return Err(CurveError::NonFinite);
    }
    match (k.interp, k.handles) {
        (Interp::Step | Interp::Linear, Handles::None) => Ok(()),
        (Interp::Bezier, Handles::Bezier { x1, y1, x2, y2 }) => {
            if ![x1, y1, x2, y2].iter().all(|v| v.is_finite()) {
                return Err(CurveError::NonFinite);
            }
            if !(0.0..=1.0).contains(&x1) || !(0.0..=1.0).contains(&x2) {
                return Err(CurveError::BadHandles);
            }
            Ok(())
        }
        (
            Interp::Hermite,
            Handles::Hermite {
                in_tangent,
                out_tangent,
            },
        ) => {
            if in_tangent.is_finite() && out_tangent.is_finite() {
                Ok(())
            } else {
                Err(CurveError::NonFinite)
            }
        }
        _ => Err(CurveError::BadHandles),
    }
}

fn bezier(t: f64, p0: f64, p1: f64, p2: f64, p3: f64) -> f64 {
    let u = 1.0 - t;
    u * u * u * p0 + 3.0 * u * u * t * p1 + 3.0 * u * t * t * p2 + t * t * t * p3
}

/// Solve `bezier_x(s) = x` for `s`. 64 bisections. The golden generator uses
/// the same count. Controls that fold x inside `[0, 1]` are still accepted;
/// bisection assumes one root. See `docs/LIMITS.md`.
fn solve_bezier_x(x: f64, x1: f64, x2: f64) -> f64 {
    if x <= 0.0 {
        return 0.0;
    }
    if x >= 1.0 {
        return 1.0;
    }
    let mut lo = 0.0;
    let mut hi = 1.0;
    for _ in 0..64 {
        let mid = (lo + hi) / 2.0;
        if bezier(mid, 0.0, x1, x2, 1.0) < x {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    (lo + hi) / 2.0
}

fn hermite(u: f64, p0: f64, p1: f64, m0: f64, m1: f64) -> f64 {
    let u2 = u * u;
    let u3 = u2 * u;
    (2.0 * u3 - 3.0 * u2 + 1.0) * p0
        + (u3 - 2.0 * u2 + u) * m0
        + (-2.0 * u3 + 3.0 * u2) * p1
        + (u3 - u2) * m1
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CurveError {
    Empty,
    NonFinite,
    DuplicateTime,
    OutOfOrder,
    BadHandles,
}

impl fmt::Display for CurveError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            CurveError::Empty => write!(f, "curve has no keys"),
            CurveError::NonFinite => write!(f, "non-finite curve value"),
            CurveError::DuplicateTime => write!(f, "two keys at the same time"),
            CurveError::OutOfOrder => write!(f, "keys out of order"),
            CurveError::BadHandles => write!(f, "bad curve handles"),
        }
    }
}

impl std::error::Error for CurveError {}
