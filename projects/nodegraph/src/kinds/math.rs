//! Scalar kinds. Divide by zero is an error, never an infinity.

use crate::kind::{KindRegistry, NodeError, NodeKind, NodeMem, ParamDesc, PortDesc};
use crate::value::{Value, ValueType};

enum Op {
    Const,
    Add,
    Sub,
    Mul,
    Div,
    Neg,
    Min,
    Max,
    Clamp,
    Inc,
}

struct Math {
    name: &'static str,
    op: Op,
}

pub fn register(reg: &mut KindRegistry) {
    for kind in [
        Math { name: "const", op: Op::Const },
        Math { name: "add", op: Op::Add },
        Math { name: "sub", op: Op::Sub },
        Math { name: "mul", op: Op::Mul },
        Math { name: "div", op: Op::Div },
        Math { name: "neg", op: Op::Neg },
        Math { name: "min", op: Op::Min },
        Math { name: "max", op: Op::Max },
        Math { name: "clamp", op: Op::Clamp },
        Math { name: "inc", op: Op::Inc },
    ] {
        reg.register(Box::new(kind)).expect("math kind");
    }
}

fn f64_port(name: &str) -> PortDesc {
    PortDesc {
        name: name.into(),
        ty: ValueType::F64,
    }
}

impl NodeKind for Math {
    fn type_name(&self) -> &str {
        self.name
    }
    fn inputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        match self.op {
            Op::Const | Op::Inc => {
                if matches!(self.op, Op::Const) {
                    Vec::new()
                } else {
                    vec![f64_port("a")]
                }
            }
            Op::Neg => vec![f64_port("a")],
            Op::Clamp => vec![f64_port("x"), f64_port("lo"), f64_port("hi")],
            _ => vec![f64_port("a"), f64_port("b")],
        }
    }
    fn outputs(&self, _: &KindRegistry, _: &[Value]) -> Vec<PortDesc> {
        vec![f64_port("out")]
    }
    fn param_defs(&self) -> Vec<ParamDesc> {
        match self.op {
            Op::Const => vec![ParamDesc {
                name: "value".into(),
                ty: ValueType::F64,
                default: Value::F64(0.0),
            }],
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
        let num = |i: usize| -> Result<f64, NodeError> {
            match inputs.get(i) {
                Some(Value::F64(v)) if v.is_finite() => Ok(*v),
                Some(Value::F64(_)) => Err(NodeError::NonFinite),
                _ => Err(NodeError::MissingInput(format!("{i}"))),
            }
        };
        let out = match self.op {
            Op::Const => match params.first() {
                Some(Value::F64(v)) if v.is_finite() => *v,
                Some(Value::F64(_)) => return Err(NodeError::NonFinite),
                _ => return Err(NodeError::BadParam("value".into())),
            },
            Op::Add => num(0)? + num(1)?,
            Op::Sub => num(0)? - num(1)?,
            Op::Mul => num(0)? * num(1)?,
            Op::Div => {
                let b = num(1)?;
                if b == 0.0 {
                    return Err(NodeError::DivideByZero);
                }
                num(0)? / b
            }
            Op::Neg => -num(0)?,
            Op::Min => num(0)?.min(num(1)?),
            Op::Max => num(0)?.max(num(1)?),
            Op::Clamp => num(0)?.clamp(num(1)?, num(2)?),
            Op::Inc => num(0)? + 1.0,
        };
        if !out.is_finite() {
            return Err(NodeError::NonFinite);
        }
        Ok(vec![Value::F64(out)])
    }
}
