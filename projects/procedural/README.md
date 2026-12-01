# procedural

A procedural building for roadmap node 3.6. A box, a move, a repeat, and a per-face script are node-graph kinds from `projects/nodegraph`. The saved file is an asset another process can load and re-parameterise. Coordinates are integers, so the tests compare them exactly.

```
cargo test --locked --manifest-path projects/procedural/Cargo.toml
```

Limits: `docs/LIMITS.md`.
