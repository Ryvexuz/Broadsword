//! Smudge moves paint. The sum of the canvas channels plus the paint held
//! in the brush is unchanged. A result that would not fit in a byte is an error.

use crate::dab::{Buffer, ImageError};

#[derive(Clone, Debug, Default)]
pub struct Load {
    pub sum: [i64; 4],
}

pub fn smudge_stroke(buf: &mut Buffer, dabs: &[(f32, f32, i32)], load: &mut Load) -> Result<(), ImageError> {
    for (x, y, radius) in dabs {
        smudge_one(buf, *x, *y, *radius, load)?;
    }
    Ok(())
}

fn smudge_one(buf: &mut Buffer, cx: f32, cy: f32, radius: i32, load: &mut Load) -> Result<(), ImageError> {
    if radius <= 0 {
        return Ok(());
    }
    let mut idx = Vec::new();
    let r2 = radius.checked_mul(radius).ok_or(ImageError::Range)?;
    let x0 = (cx.floor() as i32 - radius).max(0);
    let y0 = (cy.floor() as i32 - radius).max(0);
    let x1 = (cx.floor() as i32 + radius).min(buf.width as i32 - 1);
    let y1 = (cy.floor() as i32 + radius).min(buf.height as i32 - 1);
    let ox = cx.floor() as i32;
    let oy = cy.floor() as i32;
    for y in y0..=y1 {
        for x in x0..=x1 {
            let dx = x - ox;
            let dy = y - oy;
            if dx * dx + dy * dy <= r2 {
                idx.push((y as u32 * buf.width + x as u32) as usize);
            }
        }
    }
    if idx.is_empty() {
        return Ok(());
    }
    let n = idx.len() as i64;
    let mut pix = [0i64; 4];
    for i in &idx {
        for c in 0..4 {
            pix[c] += buf.rgba[i * 4 + c] as i64;
        }
    }
    for c in 0..4 {
        let total = pix[c] + load.sum[c];
        let to_canvas = total / 2;
        load.sum[c] = total - to_canvas;
        let base = to_canvas / n;
        let rem = (to_canvas % n).abs();
        if base < 0 || base > 255 {
            return Err(ImageError::Range);
        }
        for (k, i) in idx.iter().enumerate() {
            let v = base + i64::from((k as i64) < rem);
            if !(0..=255).contains(&v) {
                return Err(ImageError::Range);
            }
            buf.rgba[i * 4 + c] = v as u8;
        }
    }
    Ok(())
}

pub fn channel_sum(buf: &Buffer) -> i64 {
    buf.rgba.iter().map(|b| *b as i64).sum()
}
