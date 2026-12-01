use std::fs;
use std::path::PathBuf;

use timeline::{
    frame_at, frame_index_at, render_audio, sample_animation, sync_audio_playhead, Channel, Clip,
    Handles, Interp, Key, Rate, Time, Track, TICKS_PER_SECOND,
};

fn fixture(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("tests/fixtures")
        .join(name)
}

fn r(num: i64, den: i64) -> Rate {
    Rate::try_new(num, den).unwrap()
}

#[test]
fn anim_track_matches_independent_golden() {
    let track = anim_track();
    let text = fs::read_to_string(fixture("anim_golden.csv")).unwrap();
    let mut lines = text.lines();
    assert_eq!(lines.next(), Some("frame,target,value"));
    let per = TICKS_PER_SECOND / 30;
    for frame in 0..150 {
        let got = sample_animation(&track, Time(frame * per)).unwrap();
        assert_eq!(got.len(), 3);
        for (target, value) in &got {
            let line = lines.next().unwrap();
            let mut p = line.split(',');
            assert_eq!(p.next().unwrap().parse::<i64>().unwrap(), frame);
            assert_eq!(p.next(), Some(target.as_str()));
            let expect: f64 = p.next().unwrap().parse().unwrap();
            assert!(
                (value - expect).abs() <= 1e-9,
                "frame {frame} {target} {value} vs {expect}"
            );
        }
    }
    let at0 = sample_animation(&track, Time(0)).unwrap();
    assert_eq!(at0[0].1, 0.0);
    assert_eq!(sample_animation(&track, Time(59 * per)).unwrap()[1].1, 0.0);
    assert_eq!(sample_animation(&track, Time(60 * per)).unwrap()[1].1, 10.0);
}

fn anim_track() -> Track {
    let five = Time(5 * TICKS_PER_SECOND);
    let two = Time(2 * TICKS_PER_SECOND);
    let mut clip = Clip::new(Time(0), five, "anim", "body");
    clip.source_len = five;
    Track {
        id: 1,
        kind: "animation".into(),
        name: "body".into(),
        rate: r(30, 1),
        clips: vec![clip],
        channels: vec![
            Channel {
                target: "car/body/position_y".into(),
                keys: vec![
                    Key {
                        time: Time(0),
                        value: 0.0,
                        interp: Interp::Linear,
                        handles: Handles::None,
                    },
                    Key {
                        time: five,
                        value: 2.0,
                        interp: Interp::Linear,
                        handles: Handles::None,
                    },
                ],
            },
            Channel {
                target: "car/wheel_fl/rotation_y".into(),
                keys: vec![
                    Key {
                        time: Time(0),
                        value: 0.0,
                        interp: Interp::Step,
                        handles: Handles::None,
                    },
                    Key {
                        time: two,
                        value: 10.0,
                        interp: Interp::Step,
                        handles: Handles::None,
                    },
                    Key {
                        time: five,
                        value: 40.0,
                        interp: Interp::Step,
                        handles: Handles::None,
                    },
                ],
            },
            Channel {
                target: "car/body/scale_x".into(),
                keys: vec![
                    Key {
                        time: Time(0),
                        value: 1.0,
                        interp: Interp::Hermite,
                        handles: Handles::Hermite {
                            in_tangent: 0.0,
                            out_tangent: 0.5,
                        },
                    },
                    Key {
                        time: five,
                        value: 3.0,
                        interp: Interp::Hermite,
                        handles: Handles::Hermite {
                            in_tangent: 0.0,
                            out_tangent: 0.0,
                        },
                    },
                ],
            },
        ],
    }
}

#[test]
fn audio_clip_boundaries_sample_accurate() {
    let rate = r(48_000, 1);
    let per = rate.ticks_per_unit().unwrap();
    assert_eq!(per, 5_292_000);
    let mut clip = Clip::new(
        Time(TICKS_PER_SECOND / 4),
        Time(TICKS_PER_SECOND),
        "tone:1000:0.5",
        "tone",
    );
    clip.source_len = Time(TICKS_PER_SECOND);
    let track = audio_track(vec![clip]);
    let mut head = vec![0.0; 20];
    render_audio_track(&track, 11_990, &mut head);
    assert_eq!(head[9], 0.0, "sample 11999 is silence");
    assert_eq!(head[10], tone(1000.0, 0.5, 0));
    assert_eq!(head[11], tone(1000.0, 0.5, 1));
    assert_ne!(head[11], 0.0);
    let mut tail = vec![0.0; 20];
    render_audio_track(&track, 59_990, &mut tail);
    assert_eq!(tail[9], tone(1000.0, 0.5, 47_999));
    assert_eq!(tail[10], 0.0, "sample 60000 is past the clip");

    let half = per / 2;
    let mut on_half = Clip::new(Time(10 * per + half), Time(per * 8), "tone:1000:1", "half");
    on_half.source_len = Time(per * 8);
    let mut just_over = on_half.clone();
    just_over.start = Time(10 * per + half + 1);
    let mut buf = vec![0.0; 16];
    render_audio_track(&audio_track(vec![on_half]), 8, &mut buf);
    assert_eq!(
        buf[2], 0.0,
        "sample 10 is the rounded-down start; sample 8 is silence"
    );
    assert_eq!(
        buf[3],
        tone(1000.0, 1.0, 1),
        "exact half stays down, so sample 11 is tone 1"
    );
    let mut buf = vec![0.0; 16];
    render_audio_track(&audio_track(vec![just_over]), 8, &mut buf);
    assert_eq!(
        buf[3],
        tone(1000.0, 1.0, 0),
        "just past a half rounds up to sample 11"
    );
    assert_eq!(buf[4], tone(1000.0, 1.0, 1));
}

#[test]
fn audio_block_size_independent() {
    let track = golden_mix();
    let mut whole = vec![0.0; 48_000];
    render_audio_track(&track, 0, &mut whole);
    for block in [1usize, 64, 480, 1000, 4096] {
        let mut got = vec![0.0; 48_000];
        let mut at = 0i64;
        while (at as usize) < got.len() {
            let n = block.min(got.len() - at as usize);
            let mut tmp = vec![0.0; n];
            render_audio_track(&track, at, &mut tmp);
            got[at as usize..at as usize + n].copy_from_slice(&tmp);
            at += n as i64;
        }
        for (i, (a, b)) in whole.iter().zip(&got).enumerate() {
            assert_eq!(a.to_bits(), b.to_bits(), "block {block} sample {i}");
        }
    }
}

#[test]
fn audio_matches_independent_golden() {
    let mut got = vec![0.0; 48_000];
    render_audio_track(&golden_mix(), 0, &mut got);
    let bytes = fs::read(fixture("audio_golden.bin")).unwrap();
    assert_eq!(bytes.len(), 48_000 * 4);
    for (i, chunk) in bytes.chunks_exact(4).enumerate() {
        let expect = f32::from_le_bytes(chunk.try_into().unwrap());
        let diff = (got[i] - expect).abs();
        assert!(diff <= 1e-6, "sample {i} diff {diff}");
    }
}

fn tone(freq: f64, amp: f64, k: i64) -> f32 {
    (amp * (std::f64::consts::TAU * freq * k as f64 / 48_000.0).sin()) as f32
}

fn audio_track(clips: Vec<Clip>) -> Track {
    Track {
        id: 1,
        kind: "audio".into(),
        name: "engine".into(),
        rate: r(48_000, 1),
        clips,
        channels: vec![],
    }
}

fn render_audio_track(track: &Track, start: i64, out: &mut [f32]) {
    let tl = timeline::Timeline {
        fps: r(30, 1),
        tracks: vec![track.clone()],
    };
    render_audio(&tl, start, out).unwrap();
}

fn golden_mix() -> Track {
    let per = 5_292_000i64;
    let mut a = Clip::new(Time(0), Time(48_000 * per), "tone:1000:0.5", "a");
    a.source_len = a.len;
    a.fade_in = 128;
    a.fade_out = 256;
    let mut b = Clip::new(Time(12_000 * per), Time(28_000 * per), "tone:440:0.25", "b");
    b.source_len = b.len;
    b.fade_in = 64;
    b.fade_out = 64;
    let mut track = audio_track(vec![a]);
    track.clips.push(b);
    // Two clips on one track must not overlap. 0..48000 and 12000..40000 overlap,
    // so they live on two tracks inside render. Build that in render_audio_track
    // by splitting below.
    track
}

#[test]
fn video_frame_selection_exact_all_rates() {
    // Hand anchors, not derived from the library. 30 fps frame 5 starts at
    // 5/30 s. A 24 fps frame is 1/24 s, and (5/30) / (1/24) = 4 exactly, so
    // the boundary belongs to source frame 4. Frame 4 starts at 4/30 s,
    // which is 3.2 source frames, so the frame that contains it is 3.
    let anchor = video_track(r(24, 1), Time(0), 600);
    assert_eq!(
        frame_index_at(&anchor, Time(5 * TICKS_PER_SECOND / 30)).unwrap(),
        Some(4)
    );
    assert_eq!(
        frame_index_at(&anchor, Time(4 * TICKS_PER_SECOND / 30)).unwrap(),
        Some(3)
    );
    assert_eq!(frame_index_at(&anchor, Time(0)).unwrap(), Some(0));

    let cases = [
        (30, 1, 24, 1, 0i64),
        (25, 1, 60, 1, 0),
        (60, 1, 30_000, 1001, 1),
        (24, 1, 25, 1, 0),
    ];
    for (tl_n, tl_d, src_n, src_d, trim_frames) in cases {
        let src = r(src_n, src_d);
        let src_per = src.ticks_per_unit().unwrap();
        let offset = Time(trim_frames * src_per);
        let track = video_track(src, offset, 600);
        let tl_per = r(tl_n, tl_d).ticks_per_unit().unwrap();
        let clip_len = 600 * TICKS_PER_SECOND;
        let frames = clip_len / tl_per;
        for frame in 0..frames {
            let tick = Time(frame * tl_per);
            let expect = expect_index(frame, tl_per, src_per, offset.0, clip_len);
            let got = frame_at(&track, tick).unwrap().map(|frame| frame.index());
            assert_eq!(
                got, expect,
                "tl {tl_n}/{tl_d} src {src_n}/{src_d} frame {frame}"
            );
        }
        let past = Time(frames * tl_per);
        assert_eq!(frame_index_at(&track, past).unwrap(), None);
    }
}

fn expect_index(frame: i64, tl_per: i64, src_per: i64, offset: i64, clip_len: i64) -> Option<u32> {
    let start = frame * tl_per;
    if start < 0 || start >= clip_len {
        return None;
    }
    let src = offset + start;
    if src < 0 || src >= offset + clip_len {
        return None;
    }
    Some((src / src_per) as u32)
}

fn video_track(rate: Rate, offset: Time, seconds: i64) -> Track {
    let len = Time(seconds * TICKS_PER_SECOND);
    let mut clip = Clip::new(Time(0), len, "index", "shot");
    clip.source_offset = offset;
    clip.source_len = Time(offset.0 + len.0);
    Track {
        id: 1,
        kind: "video".into(),
        name: "camera".into(),
        rate,
        clips: vec![clip],
        channels: vec![],
    }
}

#[test]
fn playhead_audio_master_no_drift_one_hour() {
    let audio = r(48_000, 1);
    let video_rate = r(30, 1);
    let frame_ticks = video_rate.ticks_per_unit().unwrap();
    let mut samples = 0i64;
    // One frame past the hour, so the tick at exactly 3600 seconds is still
    // inside the clip. That tick is the start of frame 108000.
    let len = Time(3600 * TICKS_PER_SECOND + video_rate.ticks_per_unit().unwrap());
    let mut clip = Clip::new(Time(0), len, "index", "shot");
    clip.source_len = len;
    let track = Track {
        id: 1,
        kind: "video".into(),
        name: "camera".into(),
        rate: video_rate,
        clips: vec![clip],
        channels: vec![],
    };
    for _ in 0..360_000 {
        samples += 480;
        let playhead = sync_audio_playhead(samples, audio).unwrap();
        let clock = Time::from_units(samples, audio).unwrap();
        assert_eq!(playhead.0 - clock.0, 0);
        let expect = (playhead.0 / frame_ticks) as u32;
        assert_eq!(frame_index_at(&track, playhead).unwrap(), Some(expect));
    }
    let end = sync_audio_playhead(samples, audio).unwrap();
    assert_eq!(samples, 3_600 * 48_000);
    assert_eq!(end.0, 3_600 * TICKS_PER_SECOND);
}
