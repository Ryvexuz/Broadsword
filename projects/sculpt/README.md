# sculpt

Headless sculpt for roadmap node 3.7. A stroke moves vertices inside a dab. Dab positions come from the brush crate. Long edges in a neighbourhood split into four triangles. One subdivision level uses edge midpoints.

```
cargo test --locked --manifest-path projects/sculpt/Cargo.toml
cargo run --release --manifest-path projects/sculpt/Cargo.toml --bin sculpt_bench
```

The bench builds 5,000,000 triangles. It times the CPU stroke. It does not open a window. Limits: `docs/LIMITS.md`.
