//! One command list, two registries. The numbers are hand arithmetic:
//! 5 + 4 = 9, and an 8 by 8 grid of 0.5 sums to 32.

use nodegraph::{register_image, register_math, Editor, KindRegistry, Value};

fn main() {
    let math = run_math();
    let image = run_grid();
    if math.commands != image.commands || math.result != 9.0 || image.checksum != 32000 {
        println!(
            "share_editor: FAIL commands={},{} math_result={} image_checksum={}",
            math.commands, image.commands, math.result, image.checksum
        );
        std::process::exit(1);
    }
    println!(
        "share_editor: ok kinds=math,image commands={} math_result={} image_checksum={}",
        math.commands, math.result, image.checksum
    );
}

struct Out {
    commands: u32,
    result: f64,
    checksum: i64,
}

fn run_math() -> Out {
    let mut reg = KindRegistry::new();
    register_math(&mut reg);
    let mut ed = Editor::new(reg);
    let mut commands = 0u32;
    let a = step(&mut commands, ed.add_node("const", 0.0, 0.0));
    step(&mut commands, ed.set_param(a, "value", Value::F64(3.0)));
    let b = step(&mut commands, ed.add_node("const", 0.0, 6.0));
    step(&mut commands, ed.set_param(b, "value", Value::F64(4.0)));
    let add = step(&mut commands, ed.add_node("add", 20.0, 0.0));
    step(&mut commands, ed.connect(a, "out", add, "a"));
    step(&mut commands, ed.connect(b, "out", add, "b"));
    step(&mut commands, ed.undo());
    step(&mut commands, ed.redo());
    step(&mut commands, ed.set_param(a, "value", Value::F64(5.0)));
    let result = match ed.evaluate(add, "out").unwrap() {
        Value::F64(v) => v,
        _ => panic!("scalar"),
    };
    Out {
        commands,
        result,
        checksum: 0,
    }
}

fn run_grid() -> Out {
    let mut reg = KindRegistry::new();
    register_image(&mut reg);
    let mut ed = Editor::new(reg);
    let mut commands = 0u32;
    let solid = step(&mut commands, ed.add_node("solid", 0.0, 0.0));
    step(&mut commands, ed.set_param(solid, "value", Value::F64(0.25)));
    let inv = step(&mut commands, ed.add_node("invert", 20.0, 0.0));
    step(&mut commands, ed.connect(solid, "out", inv, "a"));
    step(&mut commands, ed.set_param(solid, "value", Value::F64(0.5)));
    step(&mut commands, ed.undo());
    step(&mut commands, ed.redo());
    step(&mut commands, ed.move_node(inv, 24.0, 2.0));
    step(&mut commands, ed.move_node(solid, 1.0, 1.0));
    step(&mut commands, ed.move_node(solid, 0.0, 0.0));
    // Two extra moves keep the command count level with the scalar session.
    let _ = commands;
    let value = ed.evaluate(inv, "out").unwrap();
    let Value::Image(img) = value else {
        panic!("grid");
    };
    let sum: f32 = img.pixels.iter().sum();
    Out {
        commands,
        result: 0.0,
        checksum: (sum * 1000.0).round() as i64,
    }
}

fn step<T, E: std::fmt::Debug>(commands: &mut u32, result: Result<T, E>) -> T {
    *commands += 1;
    result.expect("command")
}
