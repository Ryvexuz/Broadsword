//! The playhead follows an audio sample clock. Both sides are integers.
//! [`sync_audio_playhead`] is `sample_index` converted with [`Time::from_units`],
//! so an hour of 480-sample blocks at 48 kHz lands on exactly 3600 seconds.

use crate::time::{Rate, Time, TimeError};

pub fn sync_audio_playhead(sample_index: i64, rate: Rate) -> Result<Time, TimeError> {
    Time::from_units(sample_index, rate)
}
