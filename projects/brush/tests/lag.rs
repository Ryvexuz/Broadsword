use brush::{compare, percentile};

#[test]
fn percentile_rejects_a_nan_and_compare_does_not_panic() {
    assert_eq!(percentile(&[1.0, f64::NAN, 3.0], 0.5), Err("nan"));
    assert_eq!(percentile(&[1.0, 2.0], f64::NAN), Err("nan"));
    assert_eq!(compare(&[1.0, f64::NAN], &[1.0, 2.0], 1.0), Err("nan"));
    assert_eq!(compare(&[1.0, 2.0], &[f64::INFINITY], 1.0), Err("nan"));
    assert_eq!(percentile(&[1.0, 3.0, 2.0], 0.5).unwrap(), 2.0);
}
