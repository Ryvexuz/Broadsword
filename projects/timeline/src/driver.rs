//! The driver boundary. This slice's three built-in drivers are functions
//! in `anim`, `audio` and `video`. A later mode can read the same track
//! data. The trait is the shape those modes would implement; nothing here
//! proves it is the right shape for MIDI or B-frames (`docs/LIMITS.md`).

use std::fmt;

use crate::track::Track;
use crate::Time;

pub trait TrackDriver {
    fn kind(&self) -> &str;
    fn label(&self, track: &Track, at: Time) -> Result<String, DriverError>;
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DriverError {
    Empty,
    BadSource,
    BadTime,
}

impl fmt::Display for DriverError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            DriverError::Empty => write!(f, "nothing to sample"),
            DriverError::BadSource => write!(f, "bad source"),
            DriverError::BadTime => write!(f, "bad time"),
        }
    }
}

impl std::error::Error for DriverError {}
