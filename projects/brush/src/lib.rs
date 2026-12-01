//! Headless brush engine (roadmap node 2.2).
//!
//! Pen samples become dabs. Dabs stamp into an RGBA buffer or a 256-pixel
//! tile store. Nothing here opens a window or reads a tablet.
//!
//! Limits: `docs/LIMITS.md`. MyPaint is GPL and is not used.

#![forbid(unsafe_code)]

mod dab;
mod lag;
mod ppm;
mod pressure;
mod replay;
mod smudge;
mod stabilizer;
mod tiles;

pub use dab::{stamp_dab, stamp_ellipse, Buffer, Dab, ImageError};
pub use lag::{compare, percentile};
pub use ppm::{read_ppm, write_ppm, PpmError};
pub use pressure::{map_pressure, MAX_SIZE, MIN_SIZE};
pub use replay::{dabs_from_samples, read_samples, BrushSettings, Sample};
pub use smudge::{channel_sum, smudge_stroke, Load};
pub use stabilizer::Stabilizer;
pub use tiles::{stamp_tiled, TileStore, TILE};
