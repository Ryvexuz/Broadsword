//! Synthetic tone clips.
//!
//! A clip source `tone:<hz>:<amplitude>` plays
//! `amplitude * sin(2π * hz * k / sample_rate)` where `k` is the source
//! sample index. Phase is computed from `k`, never carried between blocks,
//! so the block size does not change a single bit.
//!
//! Clip edges use [`Time::round_half_down_units`]: the clip covers samples
//! `s` with `start_index <= s < end_index`. An exact half stays at the
//! lower index. See the module docs in `docs/FORMAT.md`.

use std::fmt;

use crate::time::Rate;
use crate::track::{Clip, Timeline};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum AudioError {
    BadSource,
    BadRate,
    BadTime,
}

impl fmt::Display for AudioError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            AudioError::BadSource => write!(f, "bad audio source"),
            AudioError::BadRate => write!(f, "bad audio rate"),
            AudioError::BadTime => write!(f, "bad audio time"),
        }
    }
}

impl std::error::Error for AudioError {}

pub fn parse_tone(source: &str) -> Result<(f64, f64), AudioError> {
    let rest = source.strip_prefix("tone:").ok_or(AudioError::BadSource)?;
    let (hz, amp) = rest.split_once(':').ok_or(AudioError::BadSource)?;
    let hz: f64 = hz.parse().map_err(|_| AudioError::BadSource)?;
    let amp: f64 = amp.parse().map_err(|_| AudioError::BadSource)?;
    if !hz.is_finite() || hz < 0.0 || !amp.is_finite() {
        return Err(AudioError::BadSource);
    }
    Ok((hz, amp))
}

/// Mix every audio track into `out`, starting at absolute sample `start`.
/// Samples outside clips are `0.0`. Overlapping tracks sum. One track never
/// has overlapping clips (edits refuse them).
pub fn render_audio(tl: &Timeline, start: i64, out: &mut [f32]) -> Result<(), AudioError> {
    for s in out.iter_mut() {
        *s = 0.0;
    }
    for track in tl.tracks.iter().filter(|t| t.kind == "audio") {
        for clip in &track.clips {
            add_clip(track.rate, clip, start, out)?;
        }
    }
    Ok(())
}

fn add_clip(rate: Rate, clip: &Clip, start: i64, out: &mut [f32]) -> Result<(), AudioError> {
    let (hz, amp) = parse_tone(&clip.source)?;
    let (clip_start, clip_end) = clip_samples(clip, rate)?;
    let src_off = clip
        .source_offset
        .round_half_down_units(rate)
        .map_err(|_| AudioError::BadTime)?;
    let src_end = clip
        .source_len
        .round_half_down_units(rate)
        .map_err(|_| AudioError::BadTime)?;
    let len = clip_end - clip_start;
    let hz_rate = rate.hz();
    for (i, sample) in out.iter_mut().enumerate() {
        let s = start + i as i64;
        if s < clip_start || s >= clip_end {
            continue;
        }
        let inside = s - clip_start;
        let k = inside + src_off;
        if k < 0 || k >= src_end {
            continue;
        }
        let tone = amp * (std::f64::consts::TAU * hz * k as f64 / hz_rate).sin();
        let g = fade_gain(inside, len, clip.fade_in, clip.fade_out) * clip.gain;
        *sample += (tone * g) as f32;
    }
    Ok(())
}

fn clip_samples(clip: &Clip, rate: Rate) -> Result<(i64, i64), AudioError> {
    let start = clip
        .start
        .round_half_down_units(rate)
        .map_err(|_| AudioError::BadTime)?;
    let end_time = clip
        .start
        .checked_add(clip.len)
        .map_err(|_| AudioError::BadTime)?;
    let end = end_time
        .round_half_down_units(rate)
        .map_err(|_| AudioError::BadTime)?;
    Ok((start, end))
}

/// Linear fade. Index `0` of a non-zero fade-in is gain `0`. The last
/// sample of a fade-out of length `F` (`inside == len - 1`) has gain `1/F`.
pub fn fade_gain(inside: i64, len: i64, fade_in: i64, fade_out: i64) -> f64 {
    let mut g = 1.0;
    if fade_in > 0 && inside < fade_in {
        g *= inside as f64 / fade_in as f64;
    }
    if fade_out > 0 && inside >= len - fade_out {
        let remain = len - inside;
        g *= remain as f64 / fade_out as f64;
    }
    g
}
