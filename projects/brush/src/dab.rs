//! Round and elliptical stamps. A hardness of 1 is a hard edge decided by
//! integer distance, so the bytes do not depend on libm.

#[derive(Clone, Debug)]
pub struct Dab {
    pub x: f32,
    pub y: f32,
    pub radius: f32,
    pub opacity: f32,
    pub angle_deg: f32,
    pub tilt_deg: f32,
}

#[derive(Clone, Debug)]
pub struct Buffer {
    pub width: u32,
    pub height: u32,
    pub rgba: Vec<u8>,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ImageError {
    Size,
    Range,
}

impl Buffer {
    pub fn new(width: u32, height: u32) -> Result<Self, ImageError> {
        let n = (width as usize)
            .checked_mul(height as usize)
            .and_then(|n| n.checked_mul(4))
            .ok_or(ImageError::Size)?;
        if width == 0 || height == 0 || n > 64 * 1024 * 1024 {
            return Err(ImageError::Size);
        }
        Ok(Self {
            width,
            height,
            rgba: vec![0; n],
        })
    }

    pub fn pixel(&self, x: i32, y: i32) -> Option<[u8; 4]> {
        if x < 0 || y < 0 || x >= self.width as i32 || y >= self.height as i32 {
            return None;
        }
        let i = (y as u32 * self.width + x as u32) as usize * 4;
        Some([
            self.rgba[i],
            self.rgba[i + 1],
            self.rgba[i + 2],
            self.rgba[i + 3],
        ])
    }
}

pub fn stamp_dab(buf: &mut Buffer, dab: &Dab, rgb: [u8; 3]) {
    stamp_ellipse(buf, dab, rgb);
}

pub fn stamp_ellipse(buf: &mut Buffer, dab: &Dab, rgb: [u8; 3]) {
    if dab.radius <= 0.0 || dab.opacity <= 0.0 {
        return;
    }
    let tilt = dab.tilt_deg.abs().clamp(0.0, 89.0);
    let minor_scale = (tilt.to_radians().cos()).clamp(0.05, 1.0);
    let rad = dab.angle_deg.to_radians();
    let (s, c) = rad.sin_cos();
    let r = dab.radius.ceil() as i32 + 1;
    let cx = dab.x;
    let cy = dab.y;
    let alpha = (dab.opacity.clamp(0.0, 1.0) * 255.0).round() as u8;
    let x0 = (cx as i32 - r).max(0);
    let y0 = (cy as i32 - r).max(0);
    let x1 = (cx as i32 + r).min(buf.width as i32 - 1);
    let y1 = (cy as i32 + r).min(buf.height as i32 - 1);
    for y in y0..=y1 {
        for x in x0..=x1 {
            let dx = x as f32 + 0.5 - cx;
            let dy = y as f32 + 0.5 - cy;
            let lx = dx * c + dy * s;
            let ly = -dx * s + dy * c;
            let nx = lx / dab.radius;
            let ny = ly / (dab.radius * minor_scale);
            let inside = if dab.tilt_deg == 0.0 && dab.angle_deg == 0.0 {
                let ix = x as i32 - cx.floor() as i32;
                let iy = y as i32 - cy.floor() as i32;
                let rr = dab.radius.round() as i32;
                ix * ix + iy * iy <= rr * rr
            } else {
                nx * nx + ny * ny <= 1.0
            };
            if !inside {
                continue;
            }
            let i = (y as u32 * buf.width + x as u32) as usize * 4;
            buf.rgba[i] = rgb[0];
            buf.rgba[i + 1] = rgb[1];
            buf.rgba[i + 2] = rgb[2];
            buf.rgba[i + 3] = alpha;
        }
    }
}
