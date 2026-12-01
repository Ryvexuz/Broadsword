# nodegraph

Headless node graph for roadmap node 1.7. One `Editor` drives two registries: scalar math, and a small gray-grid family. Evaluation is lazy. A node function runs only when its output is dirty and something asked for a value that depends on it.

Build and test from the Broadsword root:

```
cargo test --locked --manifest-path projects/nodegraph/Cargo.toml
```

`broadsword test nodegraph` is the project command. On a machine whose disk query reports 0 free bytes, that command refuses the job; the cargo line above is the same suite.

Limits are in `docs/LIMITS.md`. The file format is in `docs/FORMAT.md`. Crates and the licences that were not adopted are in `docs/CRATES.md`.

## Layers

1. Data: `Graph`, `Value`, a versioned text format.
2. Evaluation: `Evaluator`, cache, dirty flags, an explicit queue.
3. Kinds: `register_math` and `register_image`. A later mode adds a kind.
4. Editor model: commands, undo, a character grid. Those sources do not name a kind.
