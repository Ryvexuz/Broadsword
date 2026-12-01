//! Nearest-rank median and p90. Used by the Krita comparison, which this
//! crate can score but cannot capture.

pub fn compare(brush: &[f64], krita: &[f64], scale: f64) -> Result<(), &'static str> {
    if brush.is_empty() || krita.is_empty() || !scale.is_finite() || scale <= 0.0 {
        return Err("empty");
    }
    if brush.iter().any(|v| !v.is_finite()) || krita.iter().any(|v| !v.is_finite()) {
        return Err("nan");
    }
    let b: Vec<f64> = brush.iter().map(|v| v * scale).collect();
    let bm = percentile(&b, 0.5)?;
    let bp = percentile(&b, 0.9)?;
    let km = percentile(krita, 0.5)?;
    let kp = percentile(krita, 0.9)?;
    if bm > km {
        return Err("median");
    }
    if bp > kp {
        return Err("p90");
    }
    Ok(())
}

pub fn percentile(values: &[f64], p: f64) -> Result<f64, &'static str> {
    if values.is_empty() || !p.is_finite() || !(0.0..=1.0).contains(&p) || values.iter().any(|v| !v.is_finite()) {
        return Err("nan");
    }
    let mut v = values.to_vec();
    v.sort_by(|a, b| a.total_cmp(b));
    let rank = (p * v.len() as f64).ceil() as usize;
    let i = rank.saturating_sub(1).min(v.len() - 1);
    Ok(v[i])
}
