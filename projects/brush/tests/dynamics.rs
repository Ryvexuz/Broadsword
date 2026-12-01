use brush::{map_pressure, stamp_ellipse, Buffer, Dab, MAX_SIZE, MIN_SIZE};

#[test]
fn pressure_maps_size_and_opacity() {
    let (s0, o0) = map_pressure(0.0);
    let (s1, o1) = map_pressure(0.5);
    let (s2, o2) = map_pressure(1.0);
    assert_eq!(s0, MIN_SIZE);
    assert_eq!(o0, 0.0);
    assert_eq!(s1, 32.5);
    assert_eq!(o1, 0.5);
    assert_eq!(s2, MAX_SIZE);
    assert_eq!(o2, 1.0);
    let mut prev = (0.0, 0.0);
    for i in 0..=1024 {
        let p = i as f32 / 1024.0;
        let now = map_pressure(p);
        if i > 0 {
            assert!(now.0 >= prev.0);
            assert!(now.1 >= prev.1);
        }
        prev = now;
    }
    assert_eq!(map_pressure(f32::NAN), map_pressure(0.0));
    assert_eq!(map_pressure(f32::INFINITY), map_pressure(0.0));
    assert_eq!(map_pressure(f32::NEG_INFINITY), map_pressure(0.0));
}

#[test]
fn tilt_changes_ellipse_angle() {
    let mut round = Buffer::new(80, 80).unwrap();
    stamp_ellipse(
        &mut round,
        &Dab {
            x: 40.0,
            y: 40.0,
            radius: 20.0,
            opacity: 1.0,
            angle_deg: 0.0,
            tilt_deg: 0.0,
        },
        [255, 255, 255],
    );
    let (rw, rh) = span(&round);
    assert!((rw as i32 - rh as i32).abs() <= 1, "{rw} {rh}");

    let mut ell = Buffer::new(80, 80).unwrap();
    stamp_ellipse(
        &mut ell,
        &Dab {
            x: 40.0,
            y: 40.0,
            radius: 20.0,
            opacity: 1.0,
            angle_deg: 0.0,
            tilt_deg: 60.0,
        },
        [255, 255, 255],
    );
    let angle = major_axis_deg(&ell);
    assert!(angle.abs() < 1.0 || (angle.abs() - 180.0).abs() < 1.0, "{angle}");
    let (ew, eh) = span(&ell);
    assert!(ew > eh, "long axis follows tilt x, {ew} vs {eh}");
}

fn span(buf: &Buffer) -> (u32, u32) {
    let mut minx = buf.width;
    let mut maxx = 0;
    let mut miny = buf.height;
    let mut maxy = 0;
    for y in 0..buf.height {
        for x in 0..buf.width {
            if buf.pixel(x as i32, y as i32).unwrap()[3] > 0 {
                minx = minx.min(x);
                maxx = maxx.max(x);
                miny = miny.min(y);
                maxy = maxy.max(y);
            }
        }
    }
    (maxx - minx + 1, maxy - miny + 1)
}

fn major_axis_deg(buf: &Buffer) -> f64 {
    let mut n = 0.0;
    let mut sx = 0.0;
    let mut sy = 0.0;
    for y in 0..buf.height {
        for x in 0..buf.width {
            if buf.pixel(x as i32, y as i32).unwrap()[3] > 0 {
                n += 1.0;
                sx += x as f64;
                sy += y as f64;
            }
        }
    }
    let mx = sx / n;
    let my = sy / n;
    let mut xx = 0.0;
    let mut yy = 0.0;
    let mut xy = 0.0;
    for y in 0..buf.height {
        for x in 0..buf.width {
            if buf.pixel(x as i32, y as i32).unwrap()[3] > 0 {
                let dx = x as f64 - mx;
                let dy = y as f64 - my;
                xx += dx * dx;
                yy += dy * dy;
                xy += dx * dy;
            }
        }
    }
    0.5 * (2.0 * xy).atan2(xx - yy).to_degrees()
}
