//! 500-node dirty evaluation. Shape A is 50 chains of 10. Shape B is 5
//! layers of 100. The descendant count for B is a breadth-first search in
//! this file, not the library's walk.

use std::collections::{BTreeSet, VecDeque};
use std::env;
use std::time::Instant;

use nodegraph::{register_math, EvalError, Evaluator, Graph, KindRegistry, Value};

fn main() {
    let mut args = env::args().skip(1);
    let mut force_full = false;
    let mut time = false;
    let mut max_ms = 50.0f64;
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--force-full" => force_full = true,
            "--time" => time = true,
            "--max-incremental-ms" => {
                max_ms = args.next().unwrap().parse().unwrap();
            }
            other => {
                eprintln!("unknown flag {other}");
                std::process::exit(2);
            }
        }
    }
    let code_a = run_shape_a(force_full, time, max_ms);
    if code_a != 0 {
        std::process::exit(code_a);
    }
    if !time {
        let code_b = run_shape_b(force_full);
        std::process::exit(code_b);
    }
}

fn registry() -> KindRegistry {
    let mut reg = KindRegistry::new();
    register_math(&mut reg);
    reg
}

fn run_shape_a(force_full: bool, time: bool, max_ms: f64) -> i32 {
    let reg = registry();
    let mut graph = Graph::new("graph");
    let mut heads = Vec::new();
    let mut tails = Vec::new();
    for c in 0..50 {
        let head = graph.add_node(&reg, "const", 0.0, c as f32).unwrap();
        graph
            .set_param(&reg, head, "value", Value::F64(c as f64))
            .unwrap();
        let mut prev = head;
        for _ in 0..9 {
            let n = graph.add_node(&reg, "inc", 0.0, 0.0).unwrap();
            graph.connect(&reg, prev, "out", n, "a").unwrap();
            prev = n;
        }
        heads.push(head);
        tails.push(prev);
    }
    let _ = graph.take_dirty_roots();
    let mut eval = Evaluator::new();
    eval.force_full = false;
    for tail in &tails {
        eval.evaluate(&mut graph, &reg, *tail, "out").unwrap();
    }
    let first = eval.calls;
    graph
        .set_param(&reg, heads[7], "value", Value::F64(100.0))
        .unwrap();
    let before = eval.calls;
    if time {
        let full = Instant::now();
        let mut full_eval = Evaluator::new();
        full_eval.force_full = true;
        for tail in &tails {
            full_eval.evaluate(&mut graph, &reg, *tail, "out").unwrap();
        }
        let full_ms = full.elapsed().as_secs_f64() * 1000.0;
        let inc = Instant::now();
        for tail in &tails {
            eval.evaluate(&mut graph, &reg, *tail, "out").unwrap();
        }
        let inc_ms = inc.elapsed().as_secs_f64() * 1000.0;
        if inc_ms > max_ms || (full_ms > 0.0 && inc_ms > full_ms / 2.0) {
            println!("bench500: FAIL time shape=A incremental_ms={inc_ms} full_ms={full_ms}");
            return 1;
        }
        println!("bench500: ok time shape=A incremental_ms={inc_ms} full_ms={full_ms}");
        return 0;
    }
    let mut eval_run = eval;
    eval_run.force_full = force_full;
    for tail in &tails {
        eval_run.evaluate(&mut graph, &reg, *tail, "out").unwrap();
    }
    let after = eval_run.calls - before;
    let value = match eval_run.evaluate(&mut graph, &reg, tails[7], "out") {
        Ok(Value::F64(v)) => v,
        other => {
            println!("bench500: FAIL shape=A value={other:?}");
            return 1;
        }
    };
    let expected = 10u64;
    if force_full {
        if after == expected && value == 109.0 {
            println!("bench500: ok shape=A nodes=500 first={first} after_edit={after} expected={expected}");
            return 0;
        }
        println!("bench500: FAIL shape=A after_edit={after} expected={expected}");
        return 1;
    }
    if first == 500 && after == expected && value == 109.0 {
        println!("bench500: ok shape=A nodes=500 first={first} after_edit={after} expected={expected}");
        0
    } else {
        println!("bench500: FAIL shape=A first={first} after_edit={after} expected={expected} value={value}");
        1
    }
}

fn run_shape_b(force_full: bool) -> i32 {
    let reg = registry();
    let mut graph = Graph::new("graph");
    let mut ids = vec![vec![0u32; 100]; 5];
    for i in 0..100 {
        let id = graph.add_node(&reg, "const", 0.0, 0.0).unwrap();
        graph
            .set_param(&reg, id, "value", Value::F64(i as f64))
            .unwrap();
        ids[0][i] = id;
    }
    for layer in 1..5 {
        for i in 0..100 {
            let id = graph.add_node(&reg, "add", 0.0, 0.0).unwrap();
            let left = ids[layer - 1][i];
            let right = ids[layer - 1][(i + 1) % 100];
            graph.connect(&reg, left, "out", id, "a").unwrap();
            graph.connect(&reg, right, "out", id, "b").unwrap();
            ids[layer][i] = id;
        }
    }
    let edges: Vec<(u32, u32)> = graph
        .edges()
        .iter()
        .map(|e| (e.from_node, e.to_node))
        .collect();
    let expected = descendant_count(&edges, ids[0][0]);
    let _ = graph.take_dirty_roots();
    let mut eval = Evaluator::new();
    for i in 0..100 {
        eval.evaluate(&mut graph, &reg, ids[4][i], "out").unwrap();
    }
    let first = eval.calls;
    graph
        .set_param(&reg, ids[0][0], "value", Value::F64(1000.0))
        .unwrap();
    let before = eval.calls;
    eval.force_full = force_full;
    for i in 0..100 {
        if let Err(err) = eval.evaluate(&mut graph, &reg, ids[4][i], "out") {
            println!("bench500: FAIL shape=B {err}");
            return 1;
        }
    }
    let after = eval.calls - before;
    let want = if force_full { 500 } else { expected };
    if first == 500 && after == want {
        println!("bench500: ok shape=B nodes=500 first={first} after_edit={after} expected={want}");
        0
    } else {
        println!("bench500: FAIL shape=B first={first} after_edit={after} expected={want}");
        let _ = EvalError::Cycle;
        1
    }
}

fn descendant_count(edges: &[(u32, u32)], start: u32) -> u64 {
    let mut seen = BTreeSet::from([start]);
    let mut q = VecDeque::from([start]);
    let mut n = 0u64;
    while let Some(node) = q.pop_front() {
        for (from, to) in edges {
            if *from == node && seen.insert(*to) {
                n += 1;
                q.push_back(*to);
            }
        }
    }
    n + 1
}
