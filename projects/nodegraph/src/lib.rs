//! Headless node graph (roadmap node 1.7).
//!
//! Four layers: data (`Graph`, `Value`, the text format), evaluation
//! (lazy, cached, dirty), kinds (math and a small grid kind), and an
//! editor model (commands, undo, a character-grid view). The editor
//! files do not name a kind.
//!
//! What this slice does not do is in `docs/LIMITS.md`.

#[forbid(unsafe_code)]
pub mod editor;
#[forbid(unsafe_code)]
pub mod eval;
#[forbid(unsafe_code)]
pub mod format;
#[forbid(unsafe_code)]
pub mod graph;
#[forbid(unsafe_code)]
pub mod history;
#[forbid(unsafe_code)]
pub mod kind;
#[forbid(unsafe_code)]
pub mod kinds;
#[forbid(unsafe_code)]
pub mod subgraph;
#[forbid(unsafe_code)]
pub mod value;
#[forbid(unsafe_code)]
pub mod view;

pub mod capi;

pub use capi::ABI_VERSION;

pub use editor::Editor;
pub use eval::{EvalError, EvalStats, Evaluator};
pub use format::{parse_graph, write_graph, FormatError};
pub use graph::{Export, Graph, GraphError, NodeId};
pub use history::{Command, History, HISTORY_CAP};
pub use kind::{KindRegistry, NodeError, NodeKind, NodeMem, ParamDesc, PortDesc};
pub use kinds::{register_builtin, register_image, register_math};
pub use subgraph::{
    check_rel_path, invalidate_asset, load_asset, save_asset, Reload, SubgraphError, MAX_ASSET_DEPTH,
};
pub use value::{ImageBuf, Value, ValueType};
pub use view::render_grid;
