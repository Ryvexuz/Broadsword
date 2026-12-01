# Crates for node 3.6

The only dependency is `nodegraph`, the crate from node 1.7 in this repository, by a relative path. That is the graph this node is supposed to run on. It is not a crates.io download.

No mesh boolean library is linked. A GPL or LGPL geometry kernel (CGAL is GPL or commercial) was not adopted. The building is a stack of boxes with integer coordinates, which does not need one.

`nodegraph`'s own dev-dependencies (petgraph and its pins) are not built into this crate's library.
