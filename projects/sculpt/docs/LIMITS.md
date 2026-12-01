# What this slice is, and what it is not

Node 3.7's done-when line is: a 5 million polygon sculpt stays interactive. This crate allocates that mesh and times a CPU stroke on the vertices inside the dab. It does not present a frame, read a tablet, or run a GPU. The done-when line is not met. Status stays in progress.

## Validated on this machine

`cargo test --offline --manifest-path projects/sculpt/Cargo.toml` on Linux, Rust 1.83: 7 tests, 0 failed.

- 21 samples at x = 0, 2, ..., 40 through the brush stabilizer (window 16) put the last dab at x = 25, not 40. A radius 0.6 stroke raises z at vertex 25 and leaves vertex 40 at 0.
- Undo writes the previous positions back. A 4 by 4 grid matches the clone taken before the stroke.
- Midpoint subdivision of triangle (0,0,0), (2,0,0), (0,2,0) produces (1,0,0), (1,1,0), and (0,1,0), and 4 triangles.
- Splitting that triangle's long edges yields the same midpoint and 4 triangles. A circle far from the triangle splits nothing.
- `grid(3, 2)` has 12 triangles and stride 4. `grid(70_000, 70_000)` is an error: the vertex count does not fit in `u32`.
- A stroke radius of 0 on a vertex writes a finite z, not a NaN. A dab at 1e20 does not move the 2 by 2 grid.
- Splitting triangle 0 of a 2 by 2 grid also splits the neighbour that shared edge (1, 3). The old edge is gone. A later stroke still moves vertex 0, by scanning positions once the grid stride is no longer valid.

`sculpt_bench` in release, two runs, 2,500 by 1,000 quads = 5,000,000 triangles:

```
node37 tris=5000000 build_ms=32.546 stroke_ms=0.017 per_dab_us=0.5 moved=90 split_tris=182 split_ms=0.255 full_scan_tris=0 full_scan_ms=11.911
node37 tris=5000000 build_ms=46.107 stroke_ms=0.021 per_dab_us=0.7 moved=90 split_tris=182 split_ms=0.278 full_scan_tris=0 full_scan_ms=12.046
```

Both neighbourhood strokes were under 33 ms (0.017 ms and 0.021 ms, 90 vertices, 32 dabs). The neighbourhood split of 182 triangles was 0.255 ms and 0.278 ms. Walking every triangle to discover that a far circle hits nothing took 11.911 ms and 12.046 ms. That walk is not the stroke path. Building the mesh took 32.5 ms and 46.1 ms. These are two release runs on this Linux machine, not a quiet board, and not Windows.

## Not validated

- No window, no GPU timestamp, no presented frame, no tablet. A 33 ms CPU neighbourhood is not a 5 million polygon viewport.
- The full-mesh walk is about 12 ms before it edits anything. A stroke that scanned every triangle would not be the neighbourhood number above.
- Collapse is not implemented. Split and one midpoint level are.
- The sculpt radius is in mesh units. The brush dab's pixel radius is not reused as that radius. The positions and the stabilizer are the brush engine's.
- OpenSubdiv is Apache-2.0 and was not wrapped. There is no C toolchain step in this slice.
- Sanitizers were not run. There is no `unsafe`.
