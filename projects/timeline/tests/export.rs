use std::fs;
use std::path::PathBuf;
use timeline::{
    decode_ppm, decode_wav_f32, encode_ppm, encode_wav_f32, encode_wav_s16, f64_to_s16,
    render_audio, Clip, ExportError, Frame, Rate, Time, Timeline, Track, TICKS_PER_SECOND,
};

fn fixture(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("tests/fixtures")
        .join(name)
}

#[test]
fn wav_f32_round_trip_bit_exact() {
    let samples = [0.0f32, -0.0, 1.0, -1.0, 0.25, f32::from_bits(0x7fc0_0001)];
    assert!(samples[1].is_sign_negative());
    let mono: Vec<f32> = samples.to_vec();
    let bytes = encode_wav_f32(&mono, 44_100, 1).unwrap();
    let (rate, channels, back) = decode_wav_f32(&bytes).unwrap();
    assert_eq!(rate, 44_100);
    assert_eq!(channels, 1);
    for (a, b) in mono.iter().zip(back) {
        assert_eq!(a.to_bits(), b.to_bits());
    }
    assert_eq!(
        decode_wav_f32(&[0, 1, 2]).unwrap_err(),
        ExportError::Truncated
    );
    assert_eq!(
        decode_wav_f32(&[0u8; 44]).unwrap_err(),
        ExportError::BadMagic
    );
    let mut big = bytes.clone();
    big[4] = 0xff;
    big[5] = 0xff;
    big[6] = 0xff;
    big[7] = 0x7f;
    assert_eq!(decode_wav_f32(&big).unwrap_err(), ExportError::BadSize);
    assert!(encode_wav_f32(&mono, 0, 1).is_err());
    assert!(encode_wav_f32(&mono, 48_000, 0).is_err());
}

#[test]
fn wav_s16_matches_python_wave_golden() {
    let mut samples = Vec::new();
    for k in 0..8 {
        let x = (std::f64::consts::TAU * 440.0 * k as f64 / 48_000.0).sin();
        samples.push(f64_to_s16(x));
    }
    let bytes = encode_wav_s16(&samples, 48_000, 1).unwrap();
    assert_eq!(bytes, fs::read(fixture("golden_s16_mono_8.wav")).unwrap());
}

#[test]
fn ppm_frame_round_trip_keeps_index() {
    for n in [0u32, 1, 255, 65_535, 1_000_000] {
        let frame = Frame::encode(n);
        let image = decode_ppm(&encode_ppm(&frame)).unwrap();
        assert_eq!(image.width, 2);
        assert_eq!(image.height, 1);
        let mut rgb = [0u8; 6];
        rgb.copy_from_slice(&image.rgb);
        assert_eq!(
            Frame {
                width: 2,
                height: 1,
                rgb
            }
            .index(),
            n
        );
    }
    assert_eq!(
        decode_ppm(b"P5\n1 1\n255\n").unwrap_err(),
        ExportError::BadMagic
    );
    assert_eq!(
        decode_ppm(b"P6\n0 1\n255\n").unwrap_err(),
        ExportError::BadSize
    );
    assert_eq!(
        decode_ppm(b"P6\n2 1\n255\n").unwrap_err(),
        ExportError::Truncated
    );
}

#[test]
fn timeline_audio_exports_wav_matching_render() {
    let per = 5_292_000;
    let mut clip = Clip::new(Time(0), Time(per * 64), "tone:1000:0.5", "tone");
    clip.source_len = clip.len;
    let tl = Timeline {
        fps: Rate::try_new(30, 1).unwrap(),
        tracks: vec![Track {
            id: 1,
            kind: "audio".into(),
            name: "engine".into(),
            rate: Rate::try_new(48_000, 1).unwrap(),
            clips: vec![clip],
            channels: vec![],
        }],
    };
    let mut samples = vec![0.0f32; 64];
    render_audio(&tl, 0, &mut samples).unwrap();
    assert_ne!(samples[1], 0.0);
    let bytes = encode_wav_f32(&samples, 48_000, 1).unwrap();
    let (_rate, _ch, back) = decode_wav_f32(&bytes).unwrap();
    for (a, b) in samples.iter().zip(back) {
        assert_eq!(a.to_bits(), b.to_bits());
    }
    let _ = TICKS_PER_SECOND;
}
