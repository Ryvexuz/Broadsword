use brush::{dabs_from_samples, read_samples, stamp_dab, write_ppm, BrushSettings, Buffer};

fn main() {
    let corrupt = std::env::args().any(|a| a == "--corrupt-dab");
    let samples = read_samples(include_str!("../tests/fixtures/stroke_v1.csv")).unwrap();
    let dabs = dabs_from_samples(
        &samples,
        &BrushSettings {
            spacing: 0.0,
            stabilizer: 1,
            hardness: 1.0,
        },
    );
    let mut buf = Buffer::new(64, 32).unwrap();
    for dab in &dabs {
        stamp_dab(&mut buf, dab, [255, 0, 0]);
    }
    if corrupt {
        buf.rgba[0] = buf.rgba[0].wrapping_add(1);
    }
    let ppm = write_ppm(&buf);
    let golden = include_bytes!("../tests/golden/stroke_v1.ppm");
    if ppm.as_slice() == golden.as_slice() {
        println!("stroke_replay: ok frames=1");
    } else {
        println!("stroke_replay: FAIL golden");
        std::process::exit(1);
    }
}
