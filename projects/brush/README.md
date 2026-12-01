# brush

Headless brush engine for roadmap node 2.2. Pen samples become dabs. Dabs stamp into an RGBA buffer or into 256-pixel tiles. A moving average stabilizes the path. Smudge moves paint without changing the sum of the canvas and the paint held in the brush.

```
cargo test --locked --manifest-path projects/brush/Cargo.toml
```

Limits: `docs/LIMITS.md`. The sample file is `docs/FORMAT.md`. Licences: `docs/CRATES.md`.
