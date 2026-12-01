//! Allocates a 5_000_000 triangle grid and times a local stroke.
//! This is CPU time. It does not present a frame.

use std::time::Instant;

use brush::{dabs_from_samples, BrushSettings, Sample};
use sculpt::{apply_dabs, grid, split_indexed, split_long_edges, Stroke};

fn main() {
    let nx = 2500u32;
    let ny = 1000u32;
    let build = Instant::now();
    let mut mesh = grid(nx, ny).expect("grid");
    let build_ms = build.elapsed().as_secs_f64() * 1000.0;
    let tris = mesh.tris.len();
    assert_eq!(tris, 5_000_000);

    let samples: Vec<Sample> = (0..32)
        .map(|i| Sample {
            x: 100.0 + i as f32 * 0.5,
            y: 100.0,
            pressure: 1.0,
            tilt_x_deg: 0.0,
            tilt_y_deg: 0.0,
            rotation_deg: 0.0,
        })
        .collect();
    let mut dabs = dabs_from_samples(
        &samples,
        &BrushSettings {
            spacing: 0.0,
            stabilizer: 1,
            hardness: 1.0,
        },
    );
    for dab in &mut dabs {
        dab.radius = 2.0;
    }
    let stroke = Instant::now();
    let undo = apply_dabs(
        &mut mesh,
        &dabs,
        Stroke {
            radius: 2.0,
            strength: 0.25,
        },
    );
    let stroke_ms = stroke.elapsed().as_secs_f64() * 1000.0;
    let moved = undo.len();
    let mut near = Vec::new();
    for y in 97..104 {
        for x in 110..123 {
            let i = ((y * nx + x) * 2) as usize;
            near.push(i);
            near.push(i + 1);
        }
    }
    let split = Instant::now();
    let n = split_indexed(&mut mesh, &near, 1.2);
    let split_ms = split.elapsed().as_secs_f64() * 1000.0;
    let scan = Instant::now();
    let scan_n = split_long_edges(&mut mesh, 4000.0, 4000.0, 1.0, 0.1);
    let scan_ms = scan.elapsed().as_secs_f64() * 1000.0;
    let per_dab_us = stroke_ms * 1000.0 / dabs.len() as f64;
    println!(
        "node37 tris={tris} build_ms={build_ms:.3} stroke_ms={stroke_ms:.3} per_dab_us={per_dab_us:.1} moved={moved} split_tris={n} split_ms={split_ms:.3} full_scan_tris={scan_n} full_scan_ms={scan_ms:.3}"
    );
    if stroke_ms < 33.0 && split_ms < 33.0 {
        println!("node37 cpu neighbourhood under 33 ms");
    } else {
        println!("node37 cpu neighbourhood over 33 ms");
        std::process::exit(1);
    }
}
