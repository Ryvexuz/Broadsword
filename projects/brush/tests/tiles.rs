use brush::{stamp_dab, stamp_tiled, Buffer, Dab};

#[test]
fn stamp_into_tiles_matches_flat() {
    let dab = Dab {
        x: 256.0,
        y: 100.0,
        radius: 8.0,
        opacity: 1.0,
        angle_deg: 0.0,
        tilt_deg: 0.0,
    };
    let mut flat = Buffer::new(512, 256).unwrap();
    stamp_dab(&mut flat, &dab, [10, 20, 30]);
    let tiled = stamp_tiled(512, 256, &dab, [10, 20, 30]);
    assert_eq!(flat.rgba, tiled.rgba);
    assert_eq!(tiled.pixel(248, 100).unwrap()[3], 255);
    assert_eq!(tiled.pixel(256, 100).unwrap()[3], 255);
}
