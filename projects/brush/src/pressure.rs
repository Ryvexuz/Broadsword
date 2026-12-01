//! Pressure in 0..=1 maps to a size and an opacity. The ends are exact.

pub const MIN_SIZE: f32 = 1.0;
pub const MAX_SIZE: f32 = 64.0;

pub fn map_pressure(pressure: f32) -> (f32, f32) {
    // `clamp` leaves a NaN as a NaN. A non-finite sample is the zero end.
    let p = if pressure.is_finite() { pressure.clamp(0.0, 1.0) } else { 0.0 };
    let size = MIN_SIZE + (MAX_SIZE - MIN_SIZE) * p;
    let opacity = p;
    (size, opacity)
}
