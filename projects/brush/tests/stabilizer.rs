use brush::Stabilizer;

#[test]
fn stabilizer_lag_bounded() {
    // Window 16 at 10 px per sample. Once the window is full the mean of
    // i-15..=i is 10 * (i - 7.5), which is 75 px behind the input.
    let mut s = Stabilizer::new(16);
    for i in 0..500 {
        let (x, y) = s.push(i as f32 * 10.0, 0.0);
        assert_eq!(y, 0.0);
        if i >= 15 {
            let expect = 10.0 * (i as f32 - 7.5);
            assert!((x - expect).abs() < 1e-3, "{i} {x} {expect}");
            let input = i as f32 * 10.0;
            assert!((input - x - 75.0).abs() < 1e-2);
        }
    }
    let end = s.pen_up().unwrap();
    assert!((end.0 - 4990.0).abs() < 1.0);
}
