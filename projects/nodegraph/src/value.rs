//! Values that move through a port. The framework stores them. A kind
//! decides what they mean.

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum ValueType {
    Bool,
    Int,
    F64,
    Text,
    Image,
    Blob(String),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Value {
    Bool(bool),
    Int(i64),
    F64(f64),
    Text(String),
    Image(ImageBuf),
    Blob { type_name: String, bytes: Vec<u8> },
}

#[derive(Clone, Debug, PartialEq)]
pub struct ImageBuf {
    pub width: u32,
    pub height: u32,
    pub pixels: Vec<f32>,
}

impl Value {
    pub fn type_of(&self) -> ValueType {
        match self {
            Value::Bool(_) => ValueType::Bool,
            Value::Int(_) => ValueType::Int,
            Value::F64(_) => ValueType::F64,
            Value::Text(_) => ValueType::Text,
            Value::Image(_) => ValueType::Image,
            Value::Blob { type_name, .. } => ValueType::Blob(type_name.clone()),
        }
    }

    pub fn as_f64(&self) -> Option<f64> {
        match self {
            Value::F64(v) if v.is_finite() => Some(*v),
            _ => None,
        }
    }

    pub fn as_int(&self) -> Option<i64> {
        match self {
            Value::Int(v) => Some(*v),
            _ => None,
        }
    }

    pub fn as_text(&self) -> Option<&str> {
        match self {
            Value::Text(v) => Some(v),
            _ => None,
        }
    }

    pub fn as_image(&self) -> Option<&ImageBuf> {
        match self {
            Value::Image(v) => Some(v),
            _ => None,
        }
    }
}

impl ImageBuf {
    pub fn solid(width: u32, height: u32, value: f32) -> Result<Self, &'static str> {
        if width == 0 || height == 0 || width > 64 || height > 64 {
            return Err("image size");
        }
        if !value.is_finite() {
            return Err("non-finite");
        }
        let n = (width as usize)
            .checked_mul(height as usize)
            .ok_or("image size")?;
        Ok(Self {
            width,
            height,
            pixels: vec![value; n],
        })
    }

    pub fn get(&self, x: i32, y: i32) -> f32 {
        let x = x.clamp(0, self.width as i32 - 1) as u32;
        let y = y.clamp(0, self.height as i32 - 1) as u32;
        self.pixels[(y * self.width + x) as usize]
    }
}

pub fn same_value(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::F64(x), Value::F64(y)) => x.to_bits() == y.to_bits(),
        (Value::Image(x), Value::Image(y)) => {
            x.width == y.width
                && x.height == y.height
                && x.pixels.len() == y.pixels.len()
                && x.pixels
                    .iter()
                    .zip(y.pixels.iter())
                    .all(|(p, q)| p.to_bits() == q.to_bits())
        }
        _ => a == b,
    }
}
