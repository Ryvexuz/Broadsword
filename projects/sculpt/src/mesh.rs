//! Grid mesh and a stroke that touches one neighbourhood.

use std::collections::HashMap;

use brush::Dab;

#[derive(Clone, Debug)]
pub struct Mesh {
    pub pos: Vec<[f32; 3]>,
    pub tris: Vec<[u32; 3]>,
    /// Columns of vertex indices for a grid. Zero after a topology edit.
    pub stride: u32,
}

pub struct Stroke {
    pub radius: f32,
    pub strength: f32,
}

#[derive(Clone, Debug)]
pub struct Undo {
    verts: Vec<(u32, [f32; 3])>,
}

impl Undo {
    pub fn len(&self) -> usize {
        self.verts.len()
    }

    pub fn apply(&self, mesh: &mut Mesh) {
        for (i, p) in &self.verts {
            mesh.pos[*i as usize] = *p;
        }
    }
}

pub fn grid(nx: u32, ny: u32) -> Result<Mesh, &'static str> {
    let stride = nx.checked_add(1).ok_or("size")?;
    let rows = ny.checked_add(1).ok_or("size")?;
    let nverts = stride.checked_mul(rows).ok_or("size")?;
    let ntris = nx.checked_mul(ny).and_then(|n| n.checked_mul(2)).ok_or("size")?;
    let mut pos = Vec::with_capacity(nverts as usize);
    for y in 0..=ny {
        for x in 0..=nx {
            pos.push([x as f32, y as f32, 0.0]);
        }
    }
    let mut tris = Vec::with_capacity(ntris as usize);
    for y in 0..ny {
        let row = y.checked_mul(stride).ok_or("size")?;
        for x in 0..nx {
            let i = row + x;
            tris.push([i, i + 1, i + stride]);
            tris.push([i + 1, i + stride + 1, i + stride]);
        }
    }
    Ok(Mesh { pos, tris, stride })
}

pub fn apply_dabs(mesh: &mut Mesh, dabs: &[Dab], stroke: Stroke) -> Undo {
    let mut seen = HashMap::<u32, [f32; 3]>::new();
    let r = stroke.radius;
    if r.is_finite() && r >= 0.0 {
        let r2 = r * r;
        for dab in dabs {
            if !dab.x.is_finite() || !dab.y.is_finite() {
                continue;
            }
            if mesh.stride == 0 {
                let n = mesh.pos.len();
                for i in 0..n {
                    let p = mesh.pos[i];
                    raise(&mut seen, mesh, i as u32, p, dab, r, r2, stroke.strength);
                }
            } else {
                let x0 = (dab.x - r).floor().max(0.0) as u32;
                let y0 = (dab.y - r).floor().max(0.0) as u32;
                let x1 = (dab.x + r).ceil().max(0.0) as u32;
                let y1 = (dab.y + r).ceil().max(0.0) as u32;
                for y in y0..=y1 {
                    for x in x0..=x1 {
                        if let Some(i) = vert_at(mesh, x, y) {
                            let p = mesh.pos[i as usize];
                            raise(&mut seen, mesh, i, p, dab, r, r2, stroke.strength);
                        }
                    }
                }
            }
        }
    }
    Undo {
        verts: seen.into_iter().collect(),
    }
}

fn raise(seen: &mut HashMap<u32, [f32; 3]>, mesh: &mut Mesh, i: u32, p: [f32; 3], dab: &Dab, r: f32, r2: f32, strength: f32) {
    let dx = p[0] - dab.x;
    let dy = p[1] - dab.y;
    let d2 = dx * dx + dy * dy;
    if !d2.is_finite() || d2 > r2 {
        return;
    }
    // A zero radius is the vertex under the dab. Dividing by that radius is NaN.
    let fall = if r == 0.0 { 1.0 } else { 1.0 - d2.sqrt() / r };
    if !fall.is_finite() {
        return;
    }
    seen.entry(i).or_insert(p);
    mesh.pos[i as usize][2] += fall * dab.opacity * strength;
}

fn vert_at(mesh: &Mesh, x: u32, y: u32) -> Option<u32> {
    if mesh.stride == 0 || x >= mesh.stride {
        return None;
    }
    let i = y.checked_mul(mesh.stride)?.checked_add(x)?;
    if (i as usize) < mesh.pos.len() {
        Some(i)
    } else {
        None
    }
}
