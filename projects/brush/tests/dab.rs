use brush::{stamp_dab, write_ppm, Buffer, Dab};

#[test]
fn dab_stamp_matches_reference_profile() {
    let buf = reference_dab();
    assert_eq!(buf.pixel(32, 32).unwrap(), [255, 255, 255, 255]);
    assert_eq!(buf.pixel(0, 0).unwrap()[3], 0);
    assert_eq!(buf.pixel(63, 32).unwrap()[3], 255);
    let ppm = write_ppm(&buf);
    assert_eq!(ppm, include_bytes!("golden/round_dab_64.ppm"));
}

pub fn reference_dab() -> Buffer {
    let mut buf = Buffer::new(64, 64).unwrap();
    stamp_dab(
        &mut buf,
        &Dab {
            x: 32.0,
            y: 32.0,
            radius: 32.0,
            opacity: 1.0,
            angle_deg: 0.0,
            tilt_deg: 0.0,
        },
        [255, 255, 255],
    );
    buf
}
