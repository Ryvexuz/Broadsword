//! Edge split inside a radius, and one midpoint-subdivision level.

use std::collections::{HashMap, HashSet};

use crate::mesh::Mesh;

pub fn subdivide(mesh: &Mesh) -> Mesh {
    let mut pos = mesh.pos.clone();
    let mut mids: HashMap<(u32, u32), u32> = HashMap::new();
    let mut tris = Vec::with_capacity(mesh.tris.len() * 4);
    let mid = |pos: &mut Vec<[f32; 3]>, mids: &mut HashMap<(u32, u32), u32>, a: u32, b: u32| -> u32 {
        let key = if a < b { (a, b) } else { (b, a) };
        if let Some(id) = mids.get(&key) {
            return *id;
        }
        let p = pos[a as usize];
        let q = pos[b as usize];
        let id = pos.len() as u32;
        pos.push([(p[0] + q[0]) * 0.5, (p[1] + q[1]) * 0.5, (p[2] + q[2]) * 0.5]);
        mids.insert(key, id);
        id
    };
    for t in &mesh.tris {
        let ab = mid(&mut pos, &mut mids, t[0], t[1]);
        let bc = mid(&mut pos, &mut mids, t[1], t[2]);
        let ca = mid(&mut pos, &mut mids, t[2], t[0]);
        tris.push([t[0], ab, ca]);
        tris.push([t[1], bc, ab]);
        tris.push([t[2], ca, bc]);
        tris.push([ab, bc, ca]);
    }
    Mesh {
        pos,
        tris,
        stride: 0,
    }
}

/// Splits every edge longer than `max_len` on triangles whose centroid is
/// inside the circle. Each such triangle becomes four. This walks every
/// triangle. On a large mesh, pass the neighbourhood to [`split_indexed`].
pub fn split_long_edges(mesh: &mut Mesh, cx: f32, cy: f32, radius: f32, max_len: f32) -> usize {
    let r2 = radius * radius;
    let mut hit = Vec::new();
    for (i, t) in mesh.tris.iter().enumerate() {
        let p0 = mesh.pos[t[0] as usize];
        let p1 = mesh.pos[t[1] as usize];
        let p2 = mesh.pos[t[2] as usize];
        let mx = (p0[0] + p1[0] + p2[0]) / 3.0;
        let my = (p0[1] + p1[1] + p2[1]) / 3.0;
        let dx = mx - cx;
        let dy = my - cy;
        if dx * dx + dy * dy > r2 {
            continue;
        }
        if edge_long(mesh, *t, max_len) {
            hit.push(i);
        }
    }
    split_hit(mesh, &hit)
}

/// Splits long edges among `indices` only. `indices` is the neighbourhood
/// a spatial lookup would return, not the whole mesh.
pub fn split_indexed(mesh: &mut Mesh, indices: &[usize], max_len: f32) -> usize {
    let hit: Vec<usize> = indices
        .iter()
        .copied()
        .filter(|i| *i < mesh.tris.len() && edge_long(mesh, mesh.tris[*i], max_len))
        .collect();
    split_hit(mesh, &hit)
}

fn edge_long(mesh: &Mesh, t: [u32; 3], max_len: f32) -> bool {
    let p0 = mesh.pos[t[0] as usize];
    let p1 = mesh.pos[t[1] as usize];
    let p2 = mesh.pos[t[2] as usize];
    edge_len(p0, p1) > max_len || edge_len(p1, p2) > max_len || edge_len(p2, p0) > max_len
}

fn edge_key(a: u32, b: u32) -> (u32, u32) {
    if a < b { (a, b) } else { (b, a) }
}

fn tri_edge(t: [u32; 3], e: usize) -> (u32, u32) {
    edge_key(t[e], t[(e + 1) % 3])
}

/// Four-split every selected triangle. A neighbour that still used the old
/// edge is split on that edge too, so the two sides name the same midpoint.
/// A neighbour that borders the selection on two edges is four-split as well.
fn split_hit(mesh: &mut Mesh, hit: &[usize]) -> usize {
    if hit.is_empty() {
        return 0;
    }
    let mut edge_tris: HashMap<(u32, u32), Vec<usize>> = HashMap::new();
    for (i, t) in mesh.tris.iter().enumerate() {
        for e in 0..3 {
            edge_tris.entry(tri_edge(*t, e)).or_default().push(i);
        }
    }
    let mut split: HashSet<usize> = hit.iter().copied().filter(|i| *i < mesh.tris.len()).collect();
    if split.is_empty() {
        return 0;
    }
    loop {
        let mut add = Vec::new();
        for (i, t) in mesh.tris.iter().enumerate() {
            if split.contains(&i) {
                continue;
            }
            let borders = (0..3)
                .filter(|e| edge_tris.get(&tri_edge(*t, *e)).is_some_and(|owners| owners.iter().any(|j| split.contains(j))))
                .count();
            if borders >= 2 {
                add.push(i);
            }
        }
        if add.is_empty() {
            break;
        }
        for i in add {
            split.insert(i);
        }
    }
    let chosen: Vec<usize> = split.iter().copied().collect();
    let mut mids: HashMap<(u32, u32), u32> = HashMap::new();
    let mut replace: HashMap<usize, [[u32; 3]; 4]> = HashMap::new();
    for i in &chosen {
        let t = mesh.tris[*i];
        let ab = midpoint(&mut mesh.pos, &mut mids, t[0], t[1]);
        let bc = midpoint(&mut mesh.pos, &mut mids, t[1], t[2]);
        let ca = midpoint(&mut mesh.pos, &mut mids, t[2], t[0]);
        replace.insert(*i, [[t[0], ab, ca], [t[1], bc, ab], [t[2], ca, bc], [ab, bc, ca]]);
    }
    let mut binary: Vec<(usize, [u32; 3], [u32; 3])> = Vec::new();
    let mut seen_neighbour = HashSet::new();
    for i in &chosen {
        let t = mesh.tris[*i];
        for e in 0..3 {
            let key = tri_edge(t, e);
            let Some(owners) = edge_tris.get(&key) else { continue };
            for n in owners {
                if split.contains(n) || !seen_neighbour.insert(*n) {
                    continue;
                }
                let nt = mesh.tris[*n];
                let Some(k) = (0..3).find(|k| tri_edge(nt, *k) == key) else { continue };
                let m = *mids.get(&key).expect("the split edge has a midpoint");
                let a = nt[k];
                let b = nt[(k + 1) % 3];
                let c = nt[(k + 2) % 3];
                binary.push((*n, [a, m, c], [m, b, c]));
            }
        }
    }
    for (i, kids) in &replace {
        mesh.tris[*i] = kids[0];
        mesh.tris.push(kids[1]);
        mesh.tris.push(kids[2]);
        mesh.tris.push(kids[3]);
    }
    for (i, left, right) in &binary {
        mesh.tris[*i] = *left;
        mesh.tris.push(*right);
    }
    mesh.stride = 0;
    hit.len()
}

fn edge_len(a: [f32; 3], b: [f32; 3]) -> f32 {
    let dx = a[0] - b[0];
    let dy = a[1] - b[1];
    let dz = a[2] - b[2];
    (dx * dx + dy * dy + dz * dz).sqrt()
}

fn midpoint(pos: &mut Vec<[f32; 3]>, mids: &mut HashMap<(u32, u32), u32>, a: u32, b: u32) -> u32 {
    let key = if a < b { (a, b) } else { (b, a) };
    if let Some(id) = mids.get(&key) {
        return *id;
    }
    let p = pos[a as usize];
    let q = pos[b as usize];
    let id = pos.len() as u32;
    pos.push([(p[0] + q[0]) * 0.5, (p[1] + q[1]) * 0.5, (p[2] + q[2]) * 0.5]);
    mids.insert(key, id);
    id
}
