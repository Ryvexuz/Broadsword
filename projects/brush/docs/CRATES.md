# Crates considered for node 2.2

`[dependencies]` is empty. Dabs, the pressure map, the moving average, and the smudge sum are a few hundred lines of arithmetic.

MyPaint's brush engine is the usual dab engine to wrap. Its licence is GPL (the library `libmypaint` is ISC for some files and GPL for others; the brush engine used by Krita is GPL). A GPL dependency is not adopted. No MyPaint source was copied.

The `image` crate can write PPM. It is MIT or Apache-2.0, and it was not adopted: a P6 writer is shorter than that crate's dependency tree, and a previous Broadsword session had to pin `image` to keep Rust 1.83.
