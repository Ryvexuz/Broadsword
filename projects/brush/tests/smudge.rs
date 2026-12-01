use brush::{channel_sum, smudge_stroke, Buffer, Load};

#[test]
fn smudge_conserves_paint_mass() {
    let mut buf = Buffer::new(32, 32).unwrap();
    for y in 8..16 {
        for x in 8..16 {
            let i = (y * 32 + x) as usize * 4;
            buf.rgba[i] = 200;
            buf.rgba[i + 3] = 255;
        }
    }
    let before = channel_sum(&buf);
    let mut load = Load::default();
    smudge_stroke(
        &mut buf,
        &[(12.0, 12.0, 6), (20.0, 12.0, 6), (12.0, 12.0, 6)],
        &mut load,
    )
    .unwrap();
    let after = channel_sum(&buf) + load.sum.iter().sum::<i64>();
    assert_eq!(before, after);
    let pixels = 32 * 32;
    assert!(after.abs_diff(before) as usize <= pixels);
}
