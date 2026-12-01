# Crates considered for node 1.7

The evaluator, the typed ports, and the editor model are this crate. No published crate does that combination, so the library itself has an empty `[dependencies]` table.

`petgraph` 0.6.5 is a dev-dependency. The oracle test builds a `DiGraphMap` and walks it with `Bfs`, and that set is the expected dirty set. It does not share `Graph::descendants`. Licence, from the crate's `Cargo.toml`: `MIT OR Apache-2.0`.

Pins forced by the Rust 1.83 toolchain (newer indexmap and hashbrown need Rust 1.85):

| Crate | Version | Licence in its Cargo.toml |
| --- | --- | --- |
| indexmap | 2.2.6 | Apache-2.0 OR MIT |
| hashbrown | 0.14.5, default features off | MIT OR Apache-2.0 |
| equivalent | 1.0.3 | Apache-2.0 OR MIT |
| fixedbitset | 0.4.2 | MIT/Apache-2.0 |

hashbrown's default features pull `ahash` and then `getrandom` 0.4, which needs Rust 1.85. Those features are off, and those crates are not in `Cargo.lock`.

Nothing under LGPL or GPL is linked. A copy of another project's graph editor was not imported.
