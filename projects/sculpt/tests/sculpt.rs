use brush::{dabs_from_samples, BrushSettings, Dab, Sample};
use sculpt::{apply_dabs, grid, split_indexed, split_long_edges, subdivide, Mesh, Stroke};

#[test]
fn brush_dabs_move_the_lagged_point_not_the_raw_end() {
    let samples: Vec<Sample> = (0..21)
        .map(|i| Sample {
            x: i as f32 * 2.0,
            y: 0.0,
            pressure: 1.0,
            tilt_x_deg: 0.0,
            tilt_y_deg: 0.0,
            rotation_deg: 0.0,
        })
        .collect();
    let dabs = dabs_from_samples(
        &samples,
        &BrushSettings {
            spacing: 0.0,
            stabilizer: 16,
            hardness: 1.0,
        },
    );
    let last = dabs.last().unwrap();
    assert!((last.x - 25.0).abs() < 1e-3, "{}", last.x);
    assert!(last.x < 40.0 - 1.0);
    let mut mesh = grid(50, 2).unwrap();
    apply_dabs(
        &mut mesh,
        &dabs,
        Stroke {
            radius: 0.6,
            strength: 1.0,
        },
    );
    assert!(mesh.pos[25][2] > 0.5, "{}", mesh.pos[25][2]);
    assert_eq!(mesh.pos[40][2], 0.0);
}

#[test]
fn undo_restores_the_stroke() {
    let mut mesh = grid(4, 4).unwrap();
    let before = mesh.pos.clone();
    let undo = apply_dabs(
        &mut mesh,
        &[Dab {
            x: 1.0,
            y: 1.0,
            radius: 1.0,
            opacity: 1.0,
            angle_deg: 0.0,
            tilt_deg: 0.0,
        }],
        Stroke {
            radius: 1.2,
            strength: 0.5,
        },
    );
    assert!(mesh.pos[1 + 5][2] > 0.0);
    undo.apply(&mut mesh);
    assert_eq!(mesh.pos, before);
}

#[test]
fn subdivision_midpoints_are_averages() {
    let mesh = Mesh {
        pos: vec![[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.0]],
        tris: vec![[0, 1, 2]],
        stride: 0,
    };
    let fine = subdivide(&mesh);
    assert_eq!(fine.tris.len(), 4);
    assert!(fine.pos.iter().any(|p| *p == [1.0, 0.0, 0.0]));
    assert!(fine.pos.iter().any(|p| *p == [1.0, 1.0, 0.0]));
    assert!(fine.pos.iter().any(|p| *p == [0.0, 1.0, 0.0]));
}

#[test]
fn split_long_edge_inserts_the_midpoint() {
    let mut mesh = Mesh {
        pos: vec![[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 2.0, 0.0]],
        tris: vec![[0, 1, 2]],
        stride: 0,
    };
    let n = split_long_edges(&mut mesh, 0.7, 0.7, 2.0, 1.5);
    assert_eq!(n, 1);
    assert_eq!(mesh.tris.len(), 4);
    assert!(mesh.pos.iter().any(|p| *p == [1.0, 0.0, 0.0]));
    let untouched = split_long_edges(&mut mesh, 100.0, 100.0, 1.0, 0.1);
    assert_eq!(untouched, 0);
    assert_eq!(mesh.tris.len(), 4);
}

#[test]
fn grid_has_two_triangles_per_quad() {
    let mesh = grid(3, 2).unwrap();
    assert_eq!(mesh.tris.len(), 12);
    assert_eq!(mesh.pos.len(), 4 * 3);
    assert_eq!(mesh.stride, 4);
    assert!(grid(70_000, 70_000).is_err());
}

#[test]
fn a_zero_radius_on_a_vertex_does_not_write_nan() {
    let mut mesh = grid(2, 2).unwrap();
    apply_dabs(
        &mut mesh,
        &[Dab {
            x: 0.0,
            y: 0.0,
            radius: 1.0,
            opacity: 1.0,
            angle_deg: 0.0,
            tilt_deg: 0.0,
        }],
        Stroke { radius: 0.0, strength: 2.0 },
    );
    assert!(mesh.pos[0][2].is_finite() && mesh.pos[0][2] > 0.0, "{}", mesh.pos[0][2]);
    assert_eq!(mesh.pos[1][2], 0.0);
    let before = mesh.pos.clone();
    apply_dabs(
        &mut mesh,
        &[Dab {
            x: 1.0e20,
            y: 1.0e20,
            radius: 1.0,
            opacity: 1.0,
            angle_deg: 0.0,
            tilt_deg: 0.0,
        }],
        Stroke { radius: 1.0, strength: 1.0 },
    );
    assert_eq!(mesh.pos, before);
}

#[test]
fn splitting_one_triangle_also_splits_the_neighbour_on_that_edge() {
    let mut mesh = grid(2, 2).unwrap();
    let n = split_indexed(&mut mesh, &[0], 0.5);
    assert_eq!(n, 1);
    assert!(mesh.pos.iter().any(|p| (p[0] - 0.5).abs() < 1e-5 && (p[1] - 0.5).abs() < 1e-5));
    let still_has_old_edge = mesh.tris.iter().any(|t| {
        (0..3).any(|k| {
            let a = t[k];
            let b = t[(k + 1) % 3];
            (a == 1 && b == 3) || (a == 3 && b == 1)
        })
    });
    assert!(!still_has_old_edge, "{:?}", mesh.tris);
    let z = mesh.pos[0][2];
    apply_dabs(
        &mut mesh,
        &[Dab {
            x: 0.0,
            y: 0.0,
            radius: 0.4,
            opacity: 1.0,
            angle_deg: 0.0,
            tilt_deg: 0.0,
        }],
        Stroke { radius: 0.4, strength: 1.0 },
    );
    assert!(mesh.pos[0][2] > z, "a stroke after the split still moves the vertex");
}
