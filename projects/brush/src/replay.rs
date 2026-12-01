//! Samples in, dabs out. The stabilizer runs first, then spacing.

use crate::dab::Dab;
use crate::pressure::map_pressure;
use crate::stabilizer::Stabilizer;

#[derive(Clone, Debug)]
pub struct Sample {
    pub x: f32,
    pub y: f32,
    pub pressure: f32,
    pub tilt_x_deg: f32,
    pub tilt_y_deg: f32,
    pub rotation_deg: f32,
}

#[derive(Clone, Debug)]
pub struct BrushSettings {
    pub spacing: f32,
    pub stabilizer: usize,
    pub hardness: f32,
}

impl Default for BrushSettings {
    fn default() -> Self {
        Self {
            spacing: 0.25,
            stabilizer: 16,
            hardness: 1.0,
        }
    }
}

pub fn dabs_from_samples(samples: &[Sample], settings: &BrushSettings) -> Vec<Dab> {
    let mut stab = Stabilizer::new(settings.stabilizer);
    let mut smoothed = Vec::with_capacity(samples.len());
    for s in samples {
        let (x, y) = stab.push(s.x, s.y);
        smoothed.push(Sample { x, y, ..s.clone() });
    }
    let mut out = Vec::new();
    let mut last: Option<(f32, f32)> = None;
    for s in &smoothed {
        let (size, opacity) = map_pressure(s.pressure);
        let radius = size * 0.5;
        let dist = last
            .map(|(x, y)| ((s.x - x).powi(2) + (s.y - y).powi(2)).sqrt())
            .unwrap_or(f32::MAX);
        let step = settings.spacing * size;
        if last.is_some() && settings.spacing > 0.0 && dist < step {
            continue;
        }
        let tilt = (s.tilt_x_deg * s.tilt_x_deg + s.tilt_y_deg * s.tilt_y_deg).sqrt();
        let angle = s.rotation_deg + s.tilt_y_deg.atan2(s.tilt_x_deg).to_degrees();
        out.push(Dab {
            x: s.x,
            y: s.y,
            radius,
            opacity,
            angle_deg: angle,
            tilt_deg: tilt,
        });
        last = Some((s.x, s.y));
    }
    out
}

pub fn read_samples(text: &str) -> Result<Vec<Sample>, String> {
    if text.chars().any(|c| c == '\r') {
        return Err("cr".into());
    }
    let mut lines = text.lines();
    if lines.next() != Some("schema=1") {
        return Err("schema".into());
    }
    let mut out = Vec::new();
    for line in lines {
        if line.is_empty() {
            return Err("empty".into());
        }
        let mut p = line.split(',');
        let x: f32 = p.next().ok_or("col")?.parse().map_err(|_| "num")?;
        let y: f32 = p.next().ok_or("col")?.parse().map_err(|_| "num")?;
        let pressure: f32 = p.next().ok_or("col")?.parse().map_err(|_| "num")?;
        let tilt_x_deg = p.next().unwrap_or("0").parse().map_err(|_| "num")?;
        let tilt_y_deg = p.next().unwrap_or("0").parse().map_err(|_| "num")?;
        let rotation_deg = p.next().unwrap_or("0").parse().map_err(|_| "num")?;
        if p.next().is_some() || !x.is_finite() || !y.is_finite() || !(0.0..=1.0).contains(&pressure) {
            return Err("value".into());
        }
        out.push(Sample {
            x,
            y,
            pressure,
            tilt_x_deg,
            tilt_y_deg,
            rotation_deg,
        });
    }
    if out.is_empty() {
        return Err("empty".into());
    }
    Ok(out)
}
