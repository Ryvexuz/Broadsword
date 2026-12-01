//! Small gray grids. This is not the raster engine. Pixels are finite `f32`.
//! A 3 by 3 box samples past the border by clamping the coordinate.

use crate::kind::{KindRegistry, NodeError, NodeKind, NodeMem, ParamDesc, PortDesc};
use crate::value::{ImageBuf, Value, ValueType};

enum Op {
    Solid,
    Gradient,
    Invert,
    Add,
    Mul,
    Threshold,
    Blur,
    Blend,
}

struct Grid {
    name: &'static str,
    op: Op,
}

pub fn register(reg: &mut KindRegistry) {
    for kind in [
        Grid { name: "solid", op: Op::Solid },
        Grid { name: "gradient", op: Op::Gradient },
        Grid { name: "invert", op: Op::Invert },
        Grid { name: "add", op: Op::Add },
        Grid { name: "mul", op: Op::Mul },
        Grid { name: "threshold", op: Op::Threshold },
        Grid { name: "blur", op: Op::Blur },
        Grid { name: "blend", op: Op::Blend },
    ] {
        reg.register(Box::new(kind)).expect("grid kind");
    }
}

fn img_port(name: &str) -> PortDesc {
    PortDesc {
        name: name.into(),
        ty: ValueType::Image,
    }
}

fn int_param(name: &str, default: i64) -> ParamDesc {
    ParamDesc {
        name: name.into(),
        ty: ValueType::Int,
        default: Value::Int(default),
    }
}

fn f_param(name: &str, default: f64) -> ParamDesc {
    ParamDesc {
        name: name.into(),
        ty: ValueType::F64,
        default: Value::F64(default),
    }
}

impl NodeKind for Grid {
    fn type_name(&self) -> &str {
        self.name
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        match self.op {
            Op::Solid | Op::Gradient => Vec::new(),
            Op::Add | Op::Mul | Op::Blend => vec![img_port("a"), img_port("b")],
            _ => vec![img_port("a")],
        }
    }
    fn outputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        vec![img_port("out")]
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        match self.op {
            Op::Solid => vec![int_param("w", 8), int_param("h", 8), f_param("value", 0.0)],
            Op::Gradient => vec![
                int_param("w", 8),
                int_param("h", 8),
                f_param("left", 0.0),
                f_param("right", 1.0),
            ],
            Op::Threshold => vec![f_param("t", 0.5)],
            Op::Blend => vec![f_param("factor", 0.5)],
            _ => Vec::new(),
        }
    }
    fn eval(
        &self,
        _: &KindRegistry,
        _: &mut NodeMem,
        _: u32,
        params: &[Value],
        inputs: &[Value],
        _: u32,
    ) -> Result<Vec<Value>, NodeError> {
        let image = match self.op {
            Op::Solid => {
                let w = int_at(params, 0)?;
                let h = int_at(params, 1)?;
                let v = f_at(params, 2)? as f32;
                ImageBuf::solid(w as u32, h as u32, v).map_err(|_| NodeError::BadParam("size".into()))?
            }
            Op::Gradient => {
                let w = int_at(params, 0)? as u32;
                let h = int_at(params, 1)? as u32;
                let left = f_at(params, 2)? as f32;
                let right = f_at(params, 3)? as f32;
                let mut img = ImageBuf::solid(w, h, 0.0).map_err(|_| NodeError::BadParam("size".into()))?;
                let denom = (w.saturating_sub(1).max(1)) as f32;
                for y in 0..h {
                    for x in 0..w {
                        let t = x as f32 / denom;
                        img.pixels[(y * w + x) as usize] = left + (right - left) * t;
                    }
                }
                require_finite(&img)?;
                img
            }
            Op::Invert => map_one(inputs, |v| 1.0 - v)?,
            Op::Add => map_two(inputs, |a, b| a + b)?,
            Op::Mul => map_two(inputs, |a, b| a * b)?,
            Op::Threshold => {
                let t = f_at(params, 0)? as f32;
                map_one(inputs, |v| if v >= t { 1.0 } else { 0.0 })?
            }
            Op::Blur => blur3(img_at(inputs, 0)?)?,
            Op::Blend => {
                let f = f_at(params, 0)?;
                if !(0.0..=1.0).contains(&f) {
                    return Err(NodeError::BadParam("factor".into()));
                }
                let f = f as f32;
                map_two(inputs, |a, b| a + (b - a) * f)?
            }
        };
        require_finite(&image)?;
        Ok(vec![Value::Image(image)])
    }
}

fn int_at(params: &[Value], i: usize) -> Result<i64, NodeError> {
    params
        .get(i)
        .and_then(Value::as_int)
        .ok_or_else(|| NodeError::BadParam(format!("{i}")))
}

fn f_at(params: &[Value], i: usize) -> Result<f64, NodeError> {
    match params.get(i) {
        Some(Value::F64(v)) if v.is_finite() => Ok(*v),
        Some(Value::F64(_)) => Err(NodeError::NonFinite),
        _ => Err(NodeError::BadParam(format!("{i}"))),
    }
}

fn img_at(inputs: &[Value], i: usize) -> Result<ImageBuf, NodeError> {
    match inputs.get(i) {
        Some(Value::Image(img)) => {
            require_finite(img)?;
            Ok(img.clone())
        }
        _ => Err(NodeError::MissingInput(format!("{i}"))),
    }
}

fn require_finite(img: &ImageBuf) -> Result<(), NodeError> {
    if img.pixels.iter().all(|p| p.is_finite()) {
        Ok(())
    } else {
        Err(NodeError::NonFinite)
    }
}

fn same_size(a: &ImageBuf, b: &ImageBuf) -> Result<(), NodeError> {
    if a.width == b.width && a.height == b.height {
        Ok(())
    } else {
        Err(NodeError::SizeMismatch {
            expected: (a.width, a.height),
            got: (b.width, b.height),
        })
    }
}

fn map_one(inputs: &[Value], f: impl Fn(f32) -> f32) -> Result<ImageBuf, NodeError> {
    let mut img = img_at(inputs, 0)?;
    for p in &mut img.pixels {
        *p = f(*p);
    }
    Ok(img)
}

fn map_two(inputs: &[Value], f: impl Fn(f32, f32) -> f32) -> Result<ImageBuf, NodeError> {
    let mut a = img_at(inputs, 0)?;
    let b = img_at(inputs, 1)?;
    same_size(&a, &b)?;
    for (p, q) in a.pixels.iter_mut().zip(b.pixels.iter()) {
        *p = f(*p, *q);
    }
    Ok(a)
}

fn blur3(img: ImageBuf) -> Result<ImageBuf, NodeError> {
    let mut out = img.clone();
    for y in 0..img.height as i32 {
        for x in 0..img.width as i32 {
            let mut sum = 0.0f32;
            for dy in -1..=1 {
                for dx in -1..=1 {
                    sum += img.get(x + dx, y + dy);
                }
            }
            out.pixels[(y as u32 * img.width + x as u32) as usize] = sum / 9.0;
        }
    }
    Ok(out)
}
