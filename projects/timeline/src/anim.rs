//! Animation driver. Channels are sampled in source time:
//! `source_offset + (time - clip.start)`. Targets are path strings. Nothing
//! here writes a scene.

use crate::curve::Curve;
use crate::driver::DriverError;
use crate::track::Track;
use crate::Time;

pub fn sample_animation(track: &Track, time: Time) -> Result<Vec<(String, f64)>, DriverError> {
    let mut out = Vec::new();
    for clip in &track.clips {
        let end = match clip.start.checked_add(clip.len) {
            Ok(end) => end,
            Err(_) => return Err(DriverError::BadTime),
        };
        if time < clip.start || time >= end {
            continue;
        }
        let local = Time(clip.source_offset.0 + (time.0 - clip.start.0));
        for ch in &track.channels {
            if ch.keys.is_empty() {
                return Err(DriverError::Empty);
            }
            let curve =
                Curve::try_from_keys(ch.keys.clone()).map_err(|_| DriverError::BadSource)?;
            out.push((ch.target.clone(), curve.sample(local)));
        }
        return Ok(out);
    }
    Ok(out)
}
