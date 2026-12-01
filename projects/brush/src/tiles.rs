//! 256-pixel tiles. A dab writes each tile it touches, and a flat view of
//! those tiles matches a stamp into one buffer.

use std::collections::BTreeMap;

use crate::dab::{stamp_dab, Buffer, Dab};

pub const TILE: i32 = 256;

pub struct TileStore {
    pub width: u32,
    pub height: u32,
    tiles: BTreeMap<(i32, i32), Vec<u8>>,
}

impl TileStore {
    pub fn new(width: u32, height: u32) -> Self {
        Self {
            width,
            height,
            tiles: BTreeMap::new(),
        }
    }

    pub fn stamp(&mut self, dab: &Dab, rgb: [u8; 3]) {
        let r = dab.radius.ceil() as i32 + 1;
        let x0 = ((dab.x as i32 - r) / TILE).max(0);
        let y0 = ((dab.y as i32 - r) / TILE).max(0);
        let x1 = (dab.x as i32 + r) / TILE;
        let y1 = (dab.y as i32 + r) / TILE;
        for ty in y0..=y1 {
            for tx in x0..=x1 {
                let tile = self.tiles.entry((tx, ty)).or_insert_with(|| vec![0; (TILE * TILE * 4) as usize]);
                let mut local = Buffer {
                    width: TILE as u32,
                    height: TILE as u32,
                    rgba: std::mem::take(tile),
                };
                let mut moved = dab.clone();
                moved.x -= (tx * TILE) as f32;
                moved.y -= (ty * TILE) as f32;
                stamp_dab(&mut local, &moved, rgb);
                *tile = local.rgba;
            }
        }
    }

    pub fn flatten(&self) -> Buffer {
        let mut buf = Buffer::new(self.width, self.height).expect("size");
        for ((tx, ty), tile) in &self.tiles {
            for y in 0..TILE {
                for x in 0..TILE {
                    let gx = tx * TILE + x;
                    let gy = ty * TILE + y;
                    if gx < 0 || gy < 0 || gx >= self.width as i32 || gy >= self.height as i32 {
                        continue;
                    }
                    let s = (y * TILE + x) as usize * 4;
                    let d = (gy as u32 * self.width + gx as u32) as usize * 4;
                    buf.rgba[d..d + 4].copy_from_slice(&tile[s..s + 4]);
                }
            }
        }
        buf
    }
}

pub fn stamp_tiled(width: u32, height: u32, dab: &Dab, rgb: [u8; 3]) -> Buffer {
    let mut store = TileStore::new(width, height);
    store.stamp(dab, rgb);
    store.flatten()
}
