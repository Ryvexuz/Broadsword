# Crates for node 3.7

The only dependency is `brush`, the node 2.2 crate in this repository, by a relative path. Dab positions, pressure, and the stabilizer come from that crate. A second dab scheduler was not written.

OpenSubdiv (Apache-2.0, C++) was not wrapped. This slice has no C toolchain. The one subdivision level is the midpoint rule, checked against averages you can do by hand.

No GPL sculpt library was copied.
