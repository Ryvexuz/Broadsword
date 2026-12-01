use nodegraph::{register_image, register_math, Editor, Evaluator, KindRegistry, Value};

struct Lcg(u64);

impl Lcg {
    fn next(&mut self) -> u64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        self.0
    }
    fn below(&mut self, n: usize) -> usize {
        if n == 0 {
            0
        } else {
            (self.next() as usize) % n
        }
    }
}

#[test]
fn one_editor_two_kinds() {
    let mut math_reg = KindRegistry::new();
    register_math(&mut math_reg);
    let mut ed = Editor::new(math_reg);
    let a = ed.add_node("const", 0.0, 0.0).unwrap();
    let b = ed.add_node("const", 1.0, 0.0).unwrap();
    ed.set_param(a, "value", Value::F64(2.0)).unwrap();
    ed.set_param(b, "value", Value::F64(5.0)).unwrap();
    let add = ed.add_node("add", 2.0, 0.0).unwrap();
    ed.connect(a, "out", add, "a").unwrap();
    ed.connect(b, "out", add, "b").unwrap();
    match ed.evaluate(add, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 7.0),
        other => panic!("{other:?}"),
    }
    let mut grid_reg = KindRegistry::new();
    register_image(&mut grid_reg);
    let mut ed = Editor::new(grid_reg);
    let solid = ed.add_node("solid", 0.0, 0.0).unwrap();
    ed.set_param(solid, "value", Value::F64(0.25)).unwrap();
    let inv = ed.add_node("invert", 3.0, 0.0).unwrap();
    ed.connect(solid, "out", inv, "a").unwrap();
    match ed.evaluate(inv, "out").unwrap() {
        Value::Image(img) => assert!(img.pixels.iter().all(|p| *p == 0.75)),
        other => panic!("{other:?}"),
    }
}

#[test]
fn undo_all_returns_to_start_1000_edits() {
    for (seed, register) in [(1u64, register_math as fn(&mut KindRegistry)), (2, register_image)] {
        let mut reg = KindRegistry::new();
        register(&mut reg);
        let mut ed = Editor::new(reg);
        let start_text = nodegraph::write_graph(&ed.graph).unwrap();
        let start = ed.graph.clone();
        let mut rng = Lcg(seed);
        let mut done = 0;
        let mut guard = 0;
        while done < 1000 {
            guard += 1;
            assert!(guard < 100_000, "seed {seed}");
            let ids = ed.graph.node_ids();
            let ok = match rng.below(5) {
                0 => {
                    let name = if seed == 1 { "const" } else { "solid" };
                    ed.add_node(name, rng.below(30) as f32, rng.below(10) as f32)
                        .is_ok()
                }
                1 if !ids.is_empty() => {
                    let id = ids[rng.below(ids.len())];
                    ed.set_param(id, "value", Value::F64((rng.below(9) as f64) + 1.0))
                        .is_ok()
                }
                2 => ed.move_node(ids.first().copied().unwrap_or(1), 1.0, 1.0).is_ok(),
                3 if ids.len() >= 2 && seed == 1 => {
                    let a = ids[rng.below(ids.len())];
                    let b = ids[rng.below(ids.len())];
                    ed.connect(a, "out", b, "a").is_ok()
                }
                4 if !ids.is_empty() => ed.remove_node(ids[rng.below(ids.len())]).is_ok(),
                _ => false,
            };
            if ok {
                done += 1;
            }
        }
        let end = ed.graph.clone();
        let end_text = nodegraph::write_graph(&ed.graph).unwrap();
        while ed.undo().is_ok() {}
        assert_eq!(ed.graph, start, "seed {seed}");
        assert_eq!(nodegraph::write_graph(&ed.graph).unwrap(), start_text);
        while ed.redo().is_ok() {}
        assert_eq!(ed.graph, end, "seed {seed}");
        assert_eq!(nodegraph::write_graph(&ed.graph).unwrap(), end_text);
    }
}

#[test]
fn undo_redo_keep_cache_correct() {
    let mut reg = KindRegistry::new();
    register_math(&mut reg);
    let mut ed = Editor::new(reg);
    let a = ed.add_node("const", 0.0, 0.0).unwrap();
    let b = ed.add_node("inc", 1.0, 0.0).unwrap();
    ed.set_param(a, "value", Value::F64(3.0)).unwrap();
    ed.connect(a, "out", b, "a").unwrap();
    ed.evaluate(b, "out").unwrap();
    ed.set_param(a, "value", Value::F64(8.0)).unwrap();
    ed.undo().unwrap();
    let before = ed.eval_mut().calls;
    match ed.evaluate(b, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 4.0),
        other => panic!("{other:?}"),
    }
    assert!(ed.eval_mut().calls - before <= 2);
    let mut fresh_g = ed.graph.clone();
    let _ = fresh_g.take_dirty_roots();
    let mut fresh = Evaluator::new();
    let reg = KindRegistry::new();
    let mut reg = reg;
    register_math(&mut reg);
    match fresh.evaluate(&mut fresh_g, &reg, b, "out").unwrap() {
        Value::F64(v) => assert_eq!(v, 4.0),
        other => panic!("{other:?}"),
    }
}
