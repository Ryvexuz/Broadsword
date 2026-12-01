//! Headless timeline framework (roadmap node 1.8, first slice).
//!
//! Three layers, and a mode never has to link another mode:
//! data (`Time`, tracks, clips, keys, curves, edits, the text format),
//! drivers (synthetic animation, tone audio, index frames), and one
//! `TimelineView` that owns the playhead and turns plain pointer input
//! into a draw list.
//!
//! What this slice does not do is listed in `docs/LIMITS.md`.
//! No unsafe code: the C ABI from the node plan is not in this slice.

#![forbid(unsafe_code)]

mod anim;
mod audio;
mod clock;
mod curve;
mod driver;
mod edit;
mod export;
mod format;
mod time;
mod track;
mod video;
mod view;

pub use anim::sample_animation;
pub use audio::{render_audio, AudioError};
pub use clock::sync_audio_playhead;
pub use curve::{Curve, CurveError, Handles, Interp, Key};
pub use driver::{DriverError, TrackDriver};
pub use edit::{insert_key_edit, perform, Edit, EditError, UndoStack};
pub use export::{
    decode_ppm, decode_wav_f32, encode_image_ppm, encode_ppm, encode_wav_f32, encode_wav_s16,
    f64_to_s16, ExportError, Image,
};
pub use format::{migrate_v1_to_v2, parse_timeline, write_timeline, FormatError};
pub use time::{allowed_rates, Rate, Time, TimeError, TICKS_PER_SECOND};
pub use track::{Channel, Clip, Timeline, Track};
pub use video::{frame_at, frame_index_at, Frame};
pub use view::{
    color_rgb, ClipEdge, Hit, TimelineView, ViewInput, CLIP_INSET, KEY_HALF, RULER_H, TEXT_DX,
    TEXT_DY, TRACK_H, TRIM_PX,
};
