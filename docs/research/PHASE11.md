# Phase 11: the ground everything stands on

Written 2026-12-25. Part of [METHODS.md](METHODS.md). Short on purpose. Licences and dates read on GitHub that day.
"Second hand" means I saw it only in a search summary.

## Verdict

| Node | Judged | The one thing to do |
|---|---|---|
| 0.1 Build, CI | Right (Cargo, not Bazel) | Keep it; cache; faster linker on Linux |
| 0.2 Math | Right to own the types | Use glam inside where a profile asks |
| 0.3 Containers | Right but slow default hashing | `hashbrown` with a fast hash, `smallvec` |
| 0.4 Jobs | **Old method: one locked queue** | One rayon pool for everything |
| 0.5 Files | Right (rkyv), two systems beside each other | Version number and conversion for each kind |
| 0.7 Plugins | Right: separate process and WASM | Real use before more features |
| 0.9 Tracing | Right but unfinished | Send our spans to Tracy |

**Phase 11 is last in the plan; two points should come early:** Tracy (0.9), because all other phases measure, and one thread pool (0.4),
because physics, navigation and studio each bring their own threads and fight for 12 cores.

# 0.1 Build

| Rank | Method | Who uses it | Quality | Work |
|---|---|---|---|---|
| 1 | **Cargo + our runner + GitHub Actions with cache** (ours) | Most Rust projects | Good | S: finish |
| 2 | 1 + [sccache](https://github.com/mozilla/sccache), Apache-2.0, shared by all worktrees | Mozilla | Saves the outside crates when each worktree has its own folder | S: try it, measure |
| 3 | Bazel | Google | Exact and shared, but every crate described twice | L: **no** |

Bazel wins with many languages and hundreds of people. **Linkers:** [mold](https://github.com/rui314/mold) (MIT) or
[wild](https://github.com/davidlattimore/wild) (MIT/Apache, 0.11; no Windows yet) on Linux; `rust-lld` on Windows. Tests:
[nextest](https://github.com/nextest-rs/nextest), MIT/Apache. **Trap:** one shared build folder gave false passes before; sccache avoids
that, as it stores by content. **Test:** seconds for a clean and for a small change, before and after. **Sure:** high.

# 0.2 Math

| Rank | Method | Quality | Work |
|---|---|---|---|
| 1 | **Own types, [glam](https://github.com/bitshifter/glam-rs) (0.34, MIT/Apache) for the hot loops** | glam uses wide registers for Vec4, Mat4, Quat | S |
| 2 | glam everywhere | Same, one library less of our own | M: touches all crates |
| 3 | Lots of values at once with [pulp](https://github.com/sarah-quinones/pulp) (MIT) or [fearless_simd](https://github.com/linebender/fearless_simd) (MIT/Apache) | 4 to 8 times for skinning, particles, sound | S per loop |

The gain is in 3, not in 1 or 2: single vectors gain little, long rows of numbers gain much. We have hand-written wide code only in game sound today.
**Trap:** results may differ in the last digit between processors. Where lockstep or replays need equal bits, use no fused multiply. **Sure:** high.

# 0.3 Containers

Rust's own map **is** Google's design: [hashbrown is a port of SwissTable](https://raw.githubusercontent.com/rust-lang/hashbrown/master/README.md),
the one in Abseil. What is slow is its safe default hash. About 120 of our files use it.

| Rank | Method | Work |
|---|---|---|
| 1 | **`hashbrown` 0.17 with [foldhash](https://github.com/orlp/foldhash) (Zlib) or [rustc-hash](https://github.com/rust-lang/rustc-hash) (MIT/Apache), one alias in foundation**; keep the default where strangers choose the keys (network, files) | S |
| 2 | Sorted lists or slot maps where the key is a small number | S, often the fastest |
| 3 | [smallvec](https://github.com/servo/rust-smallvec) (MIT/Apache) for short lists | S |

**Trap:** order of a hash map differs between runs; anything saved, sent or hashed needs a sorted walk. Look for that when switching. **Sure:** high.

# 0.4 Jobs

**Ours:** a pool with **one queue behind one lock**, plus loops, sums and a task graph. It works for large pieces. With small ones the
lock becomes the limit. Physics and navigation already use rayon beside it.

| Rank | Method | Who uses it | Quality | Work |
|---|---|---|---|---|
| 1 | **[rayon](https://github.com/rayon-rs/rayon) 1.12, one pool for all; our interface stays and calls it** | Most Rust programs, Rapier | Work stealing, sort, scan-like tools | S |
| 2 | Bevy's task pools or [Forte](https://github.com/NthTensor/Forte) (MIT/Apache, 1.0 beta of 2026-11): low cost for tiny tasks | Bevy circle | Better when a frame has many small steps | M, wait for 1.0 |
| 3 | Own work stealing on [crossbeam's](https://github.com/crossbeam-rs/crossbeam) deques, with priorities | Large engines | Full control | L |

**Why 1.** It removes the fight between pools in a day or two. It has no priorities: keep sound on its own thread, and loading in a second small pool.
**Trap:** waiting inside a rayon job may pick up unrelated long work in the middle of a frame. **Sum of floats:** keep our fixed split, so results
do not depend on the number of cores. **Test:** uneven work, 1 µs to 1 ms per piece, against oneTBB; frame time with physics and navigation together.
**Sure:** high.

# 0.5 Files

| Rank | Method | Speed ([open benchmark, 2026-12](https://raw.githubusercontent.com/djkoloski/rust_serialization_benchmark/master/README.md), by rkyv's author) | Old files |
|---|---|---|---|
| 1 | **rkyv 0.8** (ours for assets), MIT | Test "log": writes in 0.23 ms, checks in 0.34 ms, then reads in place | None by itself: we keep a number and convert |
| 2 | FlatBuffers, Apache-2.0 | Writes in 0.70 ms, checks in 1.39 ms, reads in place | Built in: new fields may be added |
| 3 | Own text and binary with migrations (`serial`) (ours for documents) | Slower; not measured beside them | Built in |

**Keep 1 for things we can make again (imports, caches) and 3 for things people make.** Never save a person's work in rkyv only: its layout
follows the Rust type. Always check a file before reading it in place. **Test:** keep one file of each past version in the tests for ever. **Sure:** high.

# 0.7 Plugins and live code

| Rank | Method | Who uses it | Quality | Work |
|---|---|---|---|---|
| 1 | **Three doors: Luau for game logic, WASM for shared plugins, separate process for native tools** (ours) | Roblox; [Zed's extensions](https://zed.dev/docs/extensions/developing-extensions) (WASM); browsers | Safe | have it |
| 2 | Swap a library while running, over a C interface (ours, `plugin`) | Unreal's Live Coding in effect | Fast code, fragile | have it |
| 3 | [subsecond](https://docs.rs/subsecond/latest/subsecond/): patches the running program (MIT/Apache, Dioxus, Bevy) | Dioxus | Nice for one crate; **only the crate with `main`, no changed structures** | S, developers only |

Real "Live Coding" is less urgent for us: Luau, shaders and levels reload already. If WASM becomes slow, [wasmtime](https://github.com/bytecodealliance/wasmtime)
(Apache-2.0) compiles where wasmi interprets. **Sure:** high.

# 0.9 Tracing

| Rank | Method | Quality | Work |
|---|---|---|---|
| 1 | **Our spans, sent to [Tracy](https://github.com/wolfpld/tracy) (BSD-3, 0.15 of 2026-12)** through [tracy-client](https://github.com/nagisa/rust_tracy_client) (MIT/Apache) | Processor, GPU, locks, memory, live, best in its class | S |
| 2 | [puffin](https://github.com/EmbarkStudios/puffin) (MIT/Apache), its window inside egui | Simple, inside Studio | S |
| 3 | Chrome's JSON file (ours) and Perfetto | Afterwards only | have it |

GPU times: wgpu's timestamps, one pair per pass, turned into Tracy's GPU zones. Switch on only when asked: Tracy keeps everything in memory.
**Do this first of all in phase 11**: one day, and each later speed claim becomes easy to check. **Sure:** high.
