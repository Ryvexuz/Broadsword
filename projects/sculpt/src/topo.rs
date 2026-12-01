//! Edge split inside a radius, and one midpoint-subdivision level.

use std::collections::HashMap;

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

fn split_hit(mesh: &mut Mesh, hit: &[usize]) -> usize {
    if hit.is_empty() {
        return 0;
    }
    let mut mids: HashMap<(u32, u32), u32> = HashMap::new();
    let mut replace: HashMap<usize, [[u32; 3]; 4]> = HashMap::new();
    for i in hit {
        let t = mesh.tris[*i];
        let ab = midpoint(&mut mesh.pos, &mut mids, t[0], t[1]);
        let bc = midpoint(&mut mesh.pos, &mut mids, t[1], t[2]);
        let ca = midpoint(&mut mesh.pos, &mut mids, t[2], t[0]);
        replace.insert(*i, [[t[0], ab, ca], [t[1], bc, ab], [t[2], ca, bc], [ab, bc, ca]]);
    }
    let n = hit.len();
    for (i, kids) in &replace {
        mesh.tris[*i] = kids[0];
        mesh.tris.push(kids[1]);
        mesh.tris.push(kids[2]);
        mesh.tris.push(kids[3]);
    }
    mesh.stride = 0;
    n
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
