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

pub fn grid(nx: u32, ny: u32) -> Mesh {
    let stride = nx + 1;
    let mut pos = Vec::with_capacity((stride * (ny + 1)) as usize);
    for y in 0..=ny {
        for x in 0..=nx {
            pos.push([x as f32, y as f32, 0.0]);
        }
    }
    let mut tris = Vec::with_capacity((nx * ny * 2) as usize);
    for y in 0..ny {
        for x in 0..nx {
            let i = y * stride + x;
            tris.push([i, i + 1, i + stride]);
            tris.push([i + 1, i + stride + 1, i + stride]);
        }
    }
    Mesh {
        pos,
        tris,
        stride,
    }
}

pub fn apply_dabs(mesh: &mut Mesh, dabs: &[Dab], stroke: Stroke) -> Undo {
    let mut seen = HashMap::<u32, [f32; 3]>::new();
    let r = stroke.radius;
    let r2 = r * r;
    for dab in dabs {
        let x0 = (dab.x - r).floor().max(0.0) as u32;
        let y0 = (dab.y - r).floor().max(0.0) as u32;
        let x1 = (dab.x + r).ceil() as u32;
        let y1 = (dab.y + r).ceil() as u32;
        for y in y0..=y1 {
            for x in x0..=x1 {
                if let Some(i) = vert_at(mesh, x, y) {
                    let p = mesh.pos[i as usize];
                    let dx = p[0] - dab.x;
                    let dy = p[1] - dab.y;
                    let d2 = dx * dx + dy * dy;
                    if d2 <= r2 {
                        seen.entry(i).or_insert(p);
                        let fall = 1.0 - d2.sqrt() / r;
                        mesh.pos[i as usize][2] += fall * dab.opacity * stroke.strength;
                    }
                }
            }
        }
    }
    Undo {
        verts: seen.into_iter().collect(),
    }
}

fn vert_at(mesh: &Mesh, x: u32, y: u32) -> Option<u32> {
    if mesh.stride == 0 || x >= mesh.stride {
        return None;
    }
    let i = y * mesh.stride + x;
    if (i as usize) < mesh.pos.len() {
        Some(i)
    } else {
        None
    }
}
