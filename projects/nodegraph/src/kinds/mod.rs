//! Built-in kinds. A later mode adds a kind. It does not edit the evaluator.
//!
//! Math and the grid family are separate registries that share the same
//! editor. A type name such as `add` means a different computation in each.

mod image;
mod math;

use crate::kind::{FaultKind, InputKind, KindRegistry, LabelKind};
use crate::subgraph::InstanceKind;

fn register_core(reg: &mut KindRegistry) {
    reg.register(Box::new(LabelKind)).expect("label");
    reg.register(Box::new(InputKind)).expect("input");
    reg.register(Box::new(InstanceKind)).expect("instance");
    reg.register(Box::new(FaultKind)).expect("fault");
}

pub fn register_math(reg: &mut KindRegistry) {
    register_core(reg);
    math::register(reg);
}

pub fn register_image(reg: &mut KindRegistry) {
    register_core(reg);
    image::register(reg);
}

pub fn register_builtin(reg: &mut KindRegistry) {
    register_math(reg);
}
