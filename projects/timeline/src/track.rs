//! Timeline data. Channels hold keys in source time. A clip is the range
//! of the timeline those keys (or a tone, or frames) play through.

use crate::curve::Key;
use crate::time::{Rate, Time};

#[derive(Clone, Debug, PartialEq)]
pub struct Channel {
    pub target: String,
    pub keys: Vec<Key>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Clip {
    pub start: Time,
    pub len: Time,
    pub source: String,
    /// Start point inside the source, in ticks.
    pub source_offset: Time,
    pub source_len: Time,
    /// Fade edges, in samples at the track's rate. Format v1 stores them.
    pub fade_in: i64,
    pub fade_out: i64,
    /// Linear gain. Format v1 has no field and loads as 1. Format v2 stores it.
    pub gain: f64,
    pub name: String,
}

impl Clip {
    pub fn new(start: Time, len: Time, source: impl Into<String>, name: impl Into<String>) -> Self {
        Clip {
            start,
            len,
            source: source.into(),
            source_offset: Time(0),
            source_len: len,
            fade_in: 0,
            fade_out: 0,
            gain: 1.0,
            name: name.into(),
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Track {
    pub id: u32,
    /// `animation`, `audio`, `video`, or a kind string a later mode registers.
    pub kind: String,
    pub name: String,
    pub rate: Rate,
    pub clips: Vec<Clip>,
    pub channels: Vec<Channel>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Timeline {
    pub fps: Rate,
    pub tracks: Vec<Track>,
}

impl Timeline {
    pub fn new(fps: Rate) -> Self {
        Timeline {
            fps,
            tracks: Vec::new(),
        }
    }
}
