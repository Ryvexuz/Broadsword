# What this slice is, and what it is not

Node 1.7's done-when line is: a 500-node graph re-evaluates only dirty nodes; a subgraph saves as a reusable asset; two graph types (math, image) share one editor. This crate is the headless part of that. `Editor` is one type. `register_math` and `register_image` are the two types. The view is a character grid. Nothing here opens a window.

## Validated on this machine

`cargo test --offline --manifest-path projects/nodegraph/Cargo.toml` on Linux, Rust 1.83: 39 tests, 0 failed.

`cargo run --offline --release --example bench500` printed:

```
bench500: ok shape=A nodes=500 first=500 after_edit=10 expected=10
bench500: ok shape=B nodes=500 first=500 after_edit=15 expected=15
```

Shape A is 50 chains of a constant and nine `inc` nodes. Editing chain 7's constant from 7 to 100 reruns 10 nodes. The chain's own counter and `EvalStats` both say 10. Shape B is 5 layers of 100. The `15` is a breadth-first count in the example, not `Graph::descendants`.

`bench500 --force-full` printed `bench500: FAIL shape=A after_edit=500 expected=10` and exited 1.

`bench500 --release --time --max-incremental-ms 50` printed `bench500: ok time shape=A incremental_ms=0.17433800000000002 full_ms=1.61699`. An earlier release run on the same machine printed `incremental_ms=0.134997 full_ms=1.4290939999999999`. Both are under 50 ms and under half of the full pass. Neither is a quiet-board run, and neither was repeated on Windows.

`share_editor` printed `share_editor: ok kinds=math,image commands=10 math_result=9 image_checksum=32000`. The 9 is 5 + 4. The checksum is an 8 by 8 grid of 0.5, summed, times 1000.

What the tests check:

- A refused connect, cycle, second source, missing port, or removal of a node that is still read leaves the graph equal to the snapshot taken before the call.
- A 500-node graph: first pass 500 calls, edit 10 calls, third pass 0. A chain of 20,000 does not recurse.
- A diamond node runs once. Asking for one output leaves the other branch dirty.
- A panic and a `NodeError` leave that node dirty. After the parameter is fixed, the next pass runs only the dirty nodes. The sibling that did not depend on the fault is not run again.
- 2,000 seeded graphs, 20 edits each. After every edit, every connected output equals a fresh evaluator, and the call count equals the dirty set from `petgraph`'s `Bfs`.
- Math reference values are the arithmetic in the test (3+4, 4-3, 3*4, 4/3, negation, min, max, clamp). Divide by zero is `NodeError::DivideByZero`.
- A uniform 0.25 grid inverts to 0.75. The centre of a 3 by 3 ramp 0,1,2 blurs to 1 (nine samples sum to 9). A size mismatch is `NodeError::SizeMismatch`.
- `tests/fixtures/graph_v1.bsg` and `asset_inc_v1.bsg` parse and write back byte for byte. Unknown schema, NaN, inf, CR, a duplicate id, and an edge to a missing node are errors.
- An instance of an `inc` asset equals the same nodes written out. Two instances do not share a cache. Rewriting the asset file and calling `invalidate_asset` reruns both instances and does not rerun a sibling constant. A cycle between two asset files is `NodeError::Recursion` at load. `..`, a leading slash, a backslash, an empty path, and a drive letter are `NodeError::Asset`. Nesting of 8 evaluates to 4. One more level returns `NodeError::Depth`.
- 1,000 editor commands on each registry, then undo, return to the start file text. Redo returns to the end.
- The math and grid views match the committed grids. Three `*` marks on the math grid, four on the grid view. The constant that was not edited has no `*`.
- `src/editor.rs`, `src/history.rs`, and `src/view.rs` do not contain `math`, `image`, or `Image`.
- The C functions return `-3.0` for negating 3, reject a null and bad UTF-8, reject a freed handle, and turn a panicking node into an error string that contains `fault node`. The header names match the `extern "C"` functions. `NODEGRAPH_ABI_VERSION` is 1.

## Not validated

- No window, no pointer drawn on a screen, no dockable panel. Node 1.5 does not host this editor. Nobody looked at the character grid except the tests.
- The C API connects `out` to `a` and sets a parameter named `value`. It does not save, load, or build a subgraph. It was not compiled as C, and there is no `cdylib`.
- The grid family is a few dozen pixels. It is not node 2.1's tiled document.
- Undo is a local stack of 10,000 commands. It is not node 0.6's `History`.
- A node whose new value equals its old value still reruns. There is no early cutoff.
- The release timing above is one process on this Linux machine. It was not repeated on Windows. Sanitizers were not run. There is `unsafe` only in `src/capi.rs`, for the pointer and length the caller passes.
- `broadsword test nodegraph` was not the command that produced the 39. Use the cargo line if the disk guard reports 0 free bytes.
