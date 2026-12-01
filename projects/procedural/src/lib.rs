//! Procedural building asset (roadmap node 3.6).
//!
//! A box, a move, a repeat, and a per-face script run as node-graph kinds.
//! The saved file is a reusable asset: another process can load it and
//! change the exposed parameters. Coordinates are integers.

#![forbid(unsafe_code)]

mod asset;
mod mesh;
mod ops;
mod script;

pub use asset::{load_asset, save_asset, set_exposed, Asset, AssetError, Exposed};
pub use mesh::{decode, each_edge_twice, encode, Mesh};
pub use ops::{build_graph, evaluate_building, register, Building};
pub use script::{eval_material, ScriptError};

pub const MAX_FLOORS: i64 = 16;
pub const MAX_DIM: i64 = 1000;
