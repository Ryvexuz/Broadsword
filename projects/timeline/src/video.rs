//! Synthetic frames. Frame `n` is a 2×1 RGB image whose first four bytes
//! are `n` little-endian. There is no codec.
//!
//! The source frame at a timeline tick is the frame whose half-open
//! interval contains that tick. A tick that lands on a boundary belongs
//! to the later frame, which is integer division of the source position
//! by the source frame length.

use crate::time::{Time, TimeError};
use crate::track::Track;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Frame {
    pub width: u16,
    pub height: u16,
    pub rgb: [u8; 6],
}

impl Frame {
    pub fn encode(index: u32) -> Self {
        let b = index.to_le_bytes();
        Frame {
            width: 2,
            height: 1,
            rgb: [b[0], b[1], b[2], b[3], 0, 0],
        }
    }

    pub fn index(self) -> u32 {
        u32::from_le_bytes([self.rgb[0], self.rgb[1], self.rgb[2], self.rgb[3]])
    }
}

/// Source frame under `time`, if a video clip on `track` covers that tick.
pub fn frame_at(track: &Track, time: Time) -> Result<Option<Frame>, TimeError> {
    frame_index_at(track, time).map(|i| i.map(Frame::encode))
}

pub fn frame_index_at(track: &Track, time: Time) -> Result<Option<u32>, TimeError> {
    let per = track.rate.ticks_per_unit()?;
    for clip in &track.clips {
        let end = clip.start.checked_add(clip.len)?;
        if time < clip.start || time >= end {
            continue;
        }
        let src = clip
            .source_offset
            .checked_add(Time(time.0 - clip.start.0))?;
        if src.0 < 0 || src.0 >= clip.source_len.0 {
            return Ok(None);
        }
        let idx = src.0 / per;
        if idx < 0 {
            return Ok(None);
        }
        return Ok(Some(idx as u32));
    }
    Ok(None)
}
