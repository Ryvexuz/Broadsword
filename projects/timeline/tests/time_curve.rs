use timeline::{
    allowed_rates, Curve, CurveError, Handles, Interp, Key, Rate, Time, TimeError, TICKS_PER_SECOND,
};

#[test]
fn time_conversions_exact_for_all_rates() {
    let span = 600 * TICKS_PER_SECOND;
    for &(num, den) in allowed_rates() {
        let rate = Rate::try_new(num, den).unwrap();
        let per = rate.ticks_per_unit().unwrap();
        assert_eq!(
            TICKS_PER_SECOND as i128 * den as i128 % num as i128,
            0,
            "{num}/{den}"
        );
        let count = span / per;
        for index in 0..=count {
            let t = Time::from_units(index, rate).unwrap();
            assert_eq!(
                t.to_units(rate).unwrap(),
                index,
                "{num}/{den} index {index}"
            );
        }
    }
}

#[test]
fn time_overflow_is_named_error() {
    assert_eq!(
        Time(i64::MAX).checked_add(Time(1)),
        Err(TimeError::Overflow)
    );
    assert_eq!(
        Time(i64::MIN).checked_sub(Time(1)),
        Err(TimeError::Overflow)
    );
    assert_eq!(Time(i64::MAX).checked_mul(2), Err(TimeError::Overflow));
    assert_eq!(Time(i64::MIN).checked_mul(-1), Err(TimeError::Overflow));
    assert_eq!(Time(5).checked_mul(0), Ok(Time(0)));
    let r24 = Rate::try_new(24, 1).unwrap();
    assert_eq!(Time::from_units(i64::MAX, r24), Err(TimeError::Overflow));
    assert_eq!(Rate::try_new(0, 1), Err(TimeError::BadRate));
    assert_eq!(Rate::try_new(1, 0), Err(TimeError::BadRate));
    assert_eq!(Rate::try_new(-24, 1), Err(TimeError::BadRate));
    assert_eq!(Rate::try_new(24, -1), Err(TimeError::BadRate));
    assert_eq!(Rate::try_new(29, 1), Err(TimeError::BadRate));
    assert_eq!(
        Rate::try_new(48_000, 1).unwrap().ticks_per_unit().unwrap(),
        5_292_000
    );
}

#[test]
fn curve_matches_independent_golden() {
    let text = include_str!("fixtures/curve_golden.csv");
    let mut rows = text.lines();
    assert_eq!(rows.next(), Some("pair,i,value"));
    for kind in ["linear", "step", "bezier", "hermite", "linear_neg"] {
        let curve = curve_for(kind);
        for i in 0..=1000 {
            let line = rows.next().unwrap();
            let mut p = line.split(',');
            assert_eq!(p.next(), Some(kind));
            assert_eq!(p.next().unwrap().parse::<i64>().unwrap(), i);
            let expect: f64 = p.next().unwrap().parse().unwrap();
            let time = sample_time(kind, i);
            let got = curve.sample(time);
            assert!(
                (got - expect).abs() <= 1e-9,
                "{kind} i={i} got={got} expect={expect}"
            );
        }
    }
    assert!(rows.next().is_none());
}

#[test]
fn curve_rejects_bad_input() {
    let ok = Key {
        time: Time(0),
        value: 0.0,
        interp: Interp::Linear,
        handles: Handles::None,
    };
    let mut nan = ok.clone();
    nan.value = f64::NAN;
    assert_eq!(
        Curve::try_from_keys(vec![nan]).unwrap_err(),
        CurveError::NonFinite
    );
    let mut inf = ok.clone();
    inf.value = f64::INFINITY;
    assert_eq!(
        Curve::try_from_keys(vec![inf]).unwrap_err(),
        CurveError::NonFinite
    );
    let dup = Key {
        time: Time(0),
        value: 1.0,
        interp: Interp::Linear,
        handles: Handles::None,
    };
    assert_eq!(
        Curve::try_from_keys(vec![ok.clone(), dup]).unwrap_err(),
        CurveError::DuplicateTime
    );
    let later = Key {
        time: Time(10),
        value: 1.0,
        interp: Interp::Linear,
        handles: Handles::None,
    };
    let earlier = Key {
        time: Time(0),
        value: 0.0,
        interp: Interp::Step,
        handles: Handles::None,
    };
    assert_eq!(
        Curve::try_from_keys(vec![later.clone(), earlier]).unwrap_err(),
        CurveError::OutOfOrder
    );
    let bad_x = Key {
        time: Time(0),
        value: 0.0,
        interp: Interp::Bezier,
        handles: Handles::Bezier {
            x1: -0.1,
            y1: 0.0,
            x2: 0.5,
            y2: 1.0,
        },
    };
    let end = Key {
        time: Time(10),
        value: 1.0,
        interp: Interp::Linear,
        handles: Handles::None,
    };
    assert_eq!(
        Curve::try_from_keys(vec![bad_x, end.clone()]).unwrap_err(),
        CurveError::BadHandles
    );
    let bad_x2 = Key {
        time: Time(0),
        value: 0.0,
        interp: Interp::Bezier,
        handles: Handles::Bezier {
            x1: 0.2,
            y1: 0.0,
            x2: 1.1,
            y2: 1.0,
        },
    };
    assert_eq!(
        Curve::try_from_keys(vec![bad_x2, end]).unwrap_err(),
        CurveError::BadHandles
    );
    assert_eq!(Curve::try_from_keys(vec![]).unwrap_err(), CurveError::Empty);

    let curve = curve_for("linear");
    assert_eq!(curve.sample(Time(-50)), 0.0);
    assert_eq!(curve.sample(Time(TICKS_PER_SECOND + 50)), 10.0);
}

fn sample_time(kind: &str, i: i64) -> Time {
    if kind == "linear_neg" {
        Time(i * ((TICKS_PER_SECOND / 2) / 1000))
    } else {
        Time(i * (TICKS_PER_SECOND / 1000))
    }
}

fn curve_for(kind: &str) -> Curve {
    let end = if kind == "linear_neg" {
        TICKS_PER_SECOND / 2
    } else {
        TICKS_PER_SECOND
    };
    let (v0, v1, interp, left, right) = match kind {
        "linear" => (0.0, 10.0, Interp::Linear, Handles::None, Handles::None),
        "linear_neg" => (-2.0, 4.0, Interp::Linear, Handles::None, Handles::None),
        "step" => (3.0, 9.0, Interp::Step, Handles::None, Handles::None),
        "bezier" => (
            0.0,
            1.0,
            Interp::Bezier,
            Handles::Bezier {
                x1: 0.25,
                y1: 0.1,
                x2: 0.75,
                y2: 1.2,
            },
            Handles::None,
        ),
        "hermite" => (
            0.0,
            1.0,
            Interp::Hermite,
            Handles::Hermite {
                in_tangent: 0.0,
                out_tangent: 4.0,
            },
            Handles::Hermite {
                in_tangent: -2.0,
                out_tangent: 0.0,
            },
        ),
        _ => unreachable!(),
    };
    let right_interp = if matches!(right, Handles::None) {
        Interp::Linear
    } else {
        Interp::Hermite
    };
    let left_interp = interp;
    Curve::try_from_keys(vec![
        Key {
            time: Time(0),
            value: v0,
            interp: left_interp,
            handles: left,
        },
        Key {
            time: Time(end),
            value: v1,
            interp: right_interp,
            handles: right,
        },
    ])
    .unwrap()
}
