//! Headless sculpt (roadmap node 3.7).
//!
//! A stroke moves only the vertices inside the dab, using dab positions from
//! the brush crate. Dynamic topology splits long edges in that neighbourhood.
//! One subdivision level is midpoint subdivision. There is no window and no
//! tablet. A 5 million triangle grid is allocated by `sculpt_bench`.

#![forbid(unsafe_code)]

mod mesh;
mod topo;

pub use mesh::{apply_dabs, grid, Mesh, Stroke, Undo};
pub use topo::{split_indexed, split_long_edges, subdivide};
