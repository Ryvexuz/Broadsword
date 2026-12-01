use brush::{
    compare, dabs_from_samples, read_samples, stamp_dab, write_ppm, BrushSettings, Buffer,
};

#[test]
fn stroke_replay_matches_golden() {
    let text = include_str!("fixtures/stroke_v1.csv");
    let samples = read_samples(text).unwrap();
    let settings = BrushSettings {
        spacing: 0.0,
        stabilizer: 1,
        hardness: 1.0,
    };
    let dabs = dabs_from_samples(&samples, &settings);
    assert_eq!(dabs.len(), 3);
    let mut buf = Buffer::new(64, 32).unwrap();
    for dab in &dabs {
        stamp_dab(&mut buf, dab, [255, 0, 0]);
    }
    assert_eq!(write_ppm(&buf), include_bytes!("golden/stroke_v1.ppm"));
    assert_eq!(buf.pixel(8, 16).unwrap()[0], 255);
}

#[test]
fn lag_compare_median_and_scale() {
    let brush = [10.0, 12.0, 11.0, 9.0, 13.0];
    let krita = [14.0, 15.0, 16.0, 12.0, 18.0];
    assert!(compare(&brush, &krita, 1.0).is_ok());
    assert_eq!(compare(&brush, &krita, 2.0), Err("median"));
}
