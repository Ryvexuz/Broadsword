//! Integer timeline time.
//!
//! One second is [`TICKS_PER_SECOND`] ticks (254,016,000,000). That count
//! divides every rate in [`allowed_rates`]: 24, 25, 30, 50, 60, 24000/1001,
//! 30000/1001 and 60000/1001 frames per second, and 44,100 and 48,000
//! samples per second. Any other rate is [`TimeError::BadRate`]. Floating
//! seconds are never stored.

use std::fmt;

/// Ticks in one second. Chosen because it divides the rates this node uses.
pub const TICKS_PER_SECOND: i64 = 254_016_000_000;

/// `(numerator, denominator)` pairs `Rate::try_new` accepts. Order is the
/// order the conversion test walks.
pub fn allowed_rates() -> &'static [(i64, i64)] {
    &[
        (24, 1),
        (25, 1),
        (30, 1),
        (50, 1),
        (60, 1),
        (24_000, 1001),
        (30_000, 1001),
        (60_000, 1001),
        (44_100, 1),
        (48_000, 1),
    ]
}

/// A frame rate or a sample rate, in units per second (`num / den`).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rate {
    pub num: u32,
    pub den: u32,
}

impl Rate {
    /// Accept a whitelist rate. Zero and negative components are
    /// [`TimeError::BadRate`]. `num` and `den` are `i64` so a negative rate
    /// can be named; a `u32` could not hold one.
    pub fn try_new(num: i64, den: i64) -> Result<Self, TimeError> {
        if num <= 0 || den <= 0 || !allowed_rates().contains(&(num, den)) {
            return Err(TimeError::BadRate);
        }
        Ok(Rate {
            num: num as u32,
            den: den as u32,
        })
    }

    /// Ticks in one frame or one sample. Exact for every allowed rate.
    pub fn ticks_per_unit(self) -> Result<i64, TimeError> {
        let ticks = TICKS_PER_SECOND as i128 * self.den as i128;
        let n = self.num as i128;
        if n == 0 || ticks % n != 0 {
            return Err(TimeError::BadRate);
        }
        i64::try_from(ticks / n).map_err(|_| TimeError::Overflow)
    }

    /// Units per second as `f64`. Used for tone phase, not for stored time.
    pub fn hz(self) -> f64 {
        self.num as f64 / self.den as f64
    }
}

/// A moment or a duration, in ticks.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Time(pub i64);

impl Time {
    pub fn checked_add(self, other: Time) -> Result<Time, TimeError> {
        self.0
            .checked_add(other.0)
            .map(Time)
            .ok_or(TimeError::Overflow)
    }

    pub fn checked_sub(self, other: Time) -> Result<Time, TimeError> {
        self.0
            .checked_sub(other.0)
            .map(Time)
            .ok_or(TimeError::Overflow)
    }

    pub fn checked_mul(self, factor: i64) -> Result<Time, TimeError> {
        self.0
            .checked_mul(factor)
            .map(Time)
            .ok_or(TimeError::Overflow)
    }

    /// Tick at the start of frame or sample `index`.
    pub fn from_units(index: i64, rate: Rate) -> Result<Time, TimeError> {
        let per = rate.ticks_per_unit()?;
        index.checked_mul(per).map(Time).ok_or(TimeError::Overflow)
    }

    /// Index whose start tick is `self`. Errors if `self` is not on that grid.
    pub fn to_units(self, rate: Rate) -> Result<i64, TimeError> {
        let per = rate.ticks_per_unit()?;
        if per == 0 || self.0 % per != 0 {
            return Err(TimeError::Inexact);
        }
        Ok(self.0 / per)
    }

    /// Map a tick to a sample or frame index, rounding halves toward -infinity
    /// and rounding anything past a half away from -infinity.
    ///
    /// With `q = floor(ticks / per)` and remainder `r` in `[0, per)`:
    /// if `2r > per` the result is `q + 1`, otherwise `q`. An exact half
    /// (`2r == per`) stays at `q`.
    pub fn round_half_down_units(self, rate: Rate) -> Result<i64, TimeError> {
        let per = rate.ticks_per_unit()? as i128;
        if per <= 0 {
            return Err(TimeError::BadRate);
        }
        let t = self.0 as i128;
        let q = t.div_euclid(per);
        let r = t.rem_euclid(per);
        let q = if r * 2 > per { q + 1 } else { q };
        i64::try_from(q).map_err(|_| TimeError::Overflow)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TimeError {
    Overflow,
    BadRate,
    /// The tick is not an integer number of frames or samples at this rate.
    Inexact,
}

impl fmt::Display for TimeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            TimeError::Overflow => write!(f, "time overflow"),
            TimeError::BadRate => write!(f, "bad rate"),
            TimeError::Inexact => write!(f, "time is not on a rate grid"),
        }
    }
}

impl std::error::Error for TimeError {}
