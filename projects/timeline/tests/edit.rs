use timeline::{
    insert_key_edit, Channel, Clip, Curve, Edit, EditError, Handles, Interp, Key, Rate, Time,
    Timeline, UndoStack, TICKS_PER_SECOND,
};

struct Xor(u64);

impl Xor {
    fn next(&mut self) -> u64 {
        let mut x = self.0;
        x ^= x << 13;
        x ^= x >> 7;
        x ^= x << 17;
        self.0 = x;
        x
    }
    fn below(&mut self, n: u64) -> u64 {
        self.next() % n
    }
}

fn rate(kind: &str) -> Rate {
    if kind == "audio" {
        Rate::try_new(48_000, 1).unwrap()
    } else {
        Rate::try_new(30, 1).unwrap()
    }
}

#[test]
fn keyframe_edits_keep_order_property() {
    for seed in 1..=5 {
        let mut tl = Timeline::new(Rate::try_new(30, 1).unwrap());
        let mut stack = UndoStack::new();
        stack
            .perform(
                &mut tl,
                Edit::AddTrack {
                    kind: "animation".into(),
                    name: "body".into(),
                    rate: rate("animation"),
                },
            )
            .unwrap();
        stack
            .perform(
                &mut tl,
                Edit::InsertChannel {
                    track: 0,
                    index: 0,
                    channel: Channel {
                        target: "car/body/position_y".into(),
                        keys: vec![Key {
                            time: Time(0),
                            value: 0.0,
                            interp: Interp::Linear,
                            handles: Handles::None,
                        }],
                    },
                },
            )
            .unwrap();
        let mut rng = Xor(seed);
        for _ in 0..2000 {
            let before = tl.clone();
            let edit = key_op(&mut rng, &tl);
            match stack.perform(&mut tl, edit) {
                Ok(()) => assert!(
                    strictly_increasing(&tl.tracks[0].channels[0].keys),
                    "seed {seed}"
                ),
                Err(_) => assert_eq!(tl, before, "seed {seed}"),
            }
        }
    }
}

fn key_op(rng: &mut Xor, tl: &Timeline) -> Edit {
    let keys = &tl.tracks[0].channels[0].keys;
    match rng.below(3) {
        0 => {
            let time = Time(1 + rng.below(1_000_000) as i64);
            insert_key_edit(
                tl,
                0,
                0,
                Key {
                    time,
                    value: rng.below(100) as f64,
                    interp: Interp::Linear,
                    handles: Handles::None,
                },
            )
            .unwrap_or(Edit::InsertKey {
                track: 0,
                channel: 0,
                index: 0,
                key: Key {
                    time,
                    value: 0.0,
                    interp: Interp::Linear,
                    handles: Handles::None,
                },
            })
        }
        1 if keys.len() > 1 => {
            let index = rng.below(keys.len() as u64) as usize;
            let mut key = keys[index].clone();
            key.value = rng.below(50) as f64;
            let span = if index == 0 {
                1 + rng.below(keys[1].time.0 as u64) as i64
            } else if index + 1 == keys.len() {
                keys[index - 1].time.0 + 1 + rng.below(10_000) as i64
            } else {
                let lo = keys[index - 1].time.0 + 1;
                let hi = keys[index + 1].time.0;
                if hi <= lo {
                    keys[index].time.0
                } else {
                    lo + rng.below((hi - lo) as u64) as i64
                }
            };
            // Half the moves step outside the neighbours on purpose.
            key.time = if rng.below(2) == 0 {
                Time(span)
            } else {
                Time(rng.below(2_000_000) as i64)
            };
            Edit::SetKey {
                track: 0,
                channel: 0,
                index,
                key,
            }
        }
        _ if keys.len() > 1 => Edit::RemoveKey {
            track: 0,
            channel: 0,
            index: rng.below(keys.len() as u64) as usize,
        },
        _ => Edit::RemoveKey {
            track: 0,
            channel: 0,
            index: 99,
        },
    }
}

fn strictly_increasing(keys: &[Key]) -> bool {
    keys.windows(2).all(|w| w[0].time < w[1].time)
}

#[test]
fn clip_split_join_round_trip() {
    let tl = one_clip(Time(0), Time(1_000), Time(0));
    let original = tl.clone();
    let err = Edit::Split {
        track: 0,
        index: 0,
        at: Time(0),
    }
    .apply(&mut tl.clone());
    assert_eq!(err.unwrap_err(), EditError::SplitEdge);
    let err = Edit::Split {
        track: 0,
        index: 0,
        at: Time(1_000),
    }
    .apply(&mut tl.clone());
    assert_eq!(err.unwrap_err(), EditError::SplitEdge);
    assert_eq!(tl, original);

    let mut rng = Xor(9);
    for _ in 0..200 {
        let mut tl = one_clip(
            Time(rng.below(500) as i64),
            Time(20 + rng.below(500) as i64),
            Time(rng.below(100) as i64),
        );
        let original = tl.tracks[0].clips[0].clone();
        let at = Time(original.start.0 + 1 + rng.below((original.len.0 - 1) as u64) as i64);
        let inverse = Edit::Split {
            track: 0,
            index: 0,
            at,
        }
        .apply(&mut tl)
        .unwrap();
        let left = &tl.tracks[0].clips[0];
        let right = &tl.tracks[0].clips[1];
        assert_eq!(right.source_offset.0, left.source_offset.0 + left.len.0);
        assert_eq!(right.start, at);
        inverse.apply(&mut tl).unwrap();
        assert_eq!(tl.tracks[0].clips[0], original);

        let inverse = Edit::Split {
            track: 0,
            index: 0,
            at,
        }
        .apply(&mut tl)
        .unwrap();
        let _ = inverse;
        let back = Edit::Join { track: 0, index: 0 }.apply(&mut tl).unwrap();
        assert_eq!(tl.tracks[0].clips.len(), 1);
        assert_eq!(tl.tracks[0].clips[0], original);
        back.apply(&mut tl).unwrap();
        assert_eq!(tl.tracks[0].clips.len(), 2);
    }
}

#[test]
fn clip_edits_reject_overlap_and_bad_ranges() {
    let mut tl = one_clip(Time(0), Time(TICKS_PER_SECOND), Time(0));
    let before = tl.clone();
    let mut bad = tl.tracks[0].clips[0].clone();
    bad.len = Time(0);
    assert_eq!(
        Edit::SetClip {
            track: 0,
            index: 0,
            clip: bad
        }
        .apply(&mut tl)
        .unwrap_err(),
        EditError::BadRange
    );
    assert_eq!(tl, before);
    let mut bad = tl.tracks[0].clips[0].clone();
    bad.len = Time(-5);
    assert!(Edit::SetClip {
        track: 0,
        index: 0,
        clip: bad
    }
    .apply(&mut tl)
    .is_err());
    assert_eq!(tl, before);
    let mut bad = tl.tracks[0].clips[0].clone();
    bad.source_len = Time(10);
    bad.len = Time(20);
    bad.source_offset = Time(0);
    assert_eq!(
        Edit::SetClip {
            track: 0,
            index: 0,
            clip: bad
        }
        .apply(&mut tl)
        .unwrap_err(),
        EditError::SourceRange
    );
    assert_eq!(tl, before);
    let mut overlap = Clip::new(
        Time(TICKS_PER_SECOND / 2),
        Time(TICKS_PER_SECOND),
        "anim",
        "other",
    );
    overlap.source_len = Time(TICKS_PER_SECOND * 5);
    assert_eq!(
        Edit::InsertClip {
            track: 0,
            index: 1,
            clip: overlap
        }
        .apply(&mut tl)
        .unwrap_err(),
        EditError::Overlap
    );
    assert_eq!(tl, before);
    let mut beside = Clip::new(
        Time(TICKS_PER_SECOND),
        Time(TICKS_PER_SECOND),
        "anim",
        "other",
    );
    beside.source_len = Time(TICKS_PER_SECOND * 5);
    Edit::InsertClip {
        track: 0,
        index: 1,
        clip: beside,
    }
    .apply(&mut tl)
    .unwrap();
    assert_eq!(tl.tracks[0].clips.len(), 2);
}

#[test]
fn random_edits_then_full_undo_10000() {
    for seed in 1..=5 {
        let (start, end, mut tl, mut stack) = random_session(seed, 10_000);
        while stack.undo_len() > 0 {
            stack.undo(&mut tl).unwrap();
        }
        assert_eq!(tl, start, "seed {seed}");
        let _ = end;
    }
}

#[test]
fn redo_after_full_undo_returns_end_state() {
    for seed in 1..=5 {
        let (start, end, mut tl, mut stack) = random_session(seed, 10_000);
        let undos = stack.undo_len();
        while stack.undo_len() > 0 {
            stack.undo(&mut tl).unwrap();
        }
        assert_eq!(tl, start, "seed {seed}");
        for _ in 0..undos {
            stack.redo(&mut tl).unwrap();
        }
        assert_eq!(tl, end, "seed {seed}");
        assert_eq!(stack.redo_len(), 0);
        stack.undo(&mut tl).unwrap();
        stack
            .perform(
                &mut tl,
                Edit::AddTrack {
                    kind: "video".into(),
                    name: "extra".into(),
                    rate: rate("video"),
                },
            )
            .unwrap();
        assert_eq!(stack.redo_len(), 0, "a new edit clears redo, seed {seed}");
    }
}

fn random_session(seed: u64, n: usize) -> (Timeline, Timeline, Timeline, UndoStack) {
    let start = Timeline::new(Rate::try_new(30, 1).unwrap());
    let mut tl = start.clone();
    let mut stack = UndoStack::new();
    let mut rng = Xor(seed);
    for _ in 0..n {
        let before = tl.clone();
        let undo_before = stack.undo_len();
        let edit = propose(&mut rng, &tl);
        match stack.perform(&mut tl, edit) {
            Ok(()) => assert_eq!(stack.undo_len(), undo_before + 1),
            Err(_) => {
                assert_eq!(tl, before);
                assert_eq!(stack.undo_len(), undo_before);
            }
        }
        for track in &tl.tracks {
            for ch in &track.channels {
                assert!(strictly_increasing(&ch.keys) || ch.keys.is_empty());
                let _ = Curve::try_from_keys(ch.keys.clone());
            }
        }
    }
    let end = tl.clone();
    (start, end, tl, stack)
}

fn propose(rng: &mut Xor, tl: &Timeline) -> Edit {
    if tl.tracks.is_empty() || (tl.tracks.len() < 3 && rng.below(4) == 0) {
        let kind = ["animation", "audio", "video"][rng.below(3) as usize];
        return Edit::AddTrack {
            kind: kind.into(),
            name: format!("t{}", rng.below(50)),
            rate: rate(kind),
        };
    }
    let ti = rng.below(tl.tracks.len() as u64) as usize;
    match rng.below(8) {
        0 => add_clip(rng, tl, ti),
        1 => move_or_bad_clip(rng, tl, ti),
        2 => split_at(rng, tl, ti),
        3 => Edit::Join {
            track: ti,
            index: rng.below(3) as usize,
        },
        4 => Edit::RemoveClip {
            track: ti,
            index: rng.below(4) as usize,
        },
        5 => key_edit(rng, tl, ti),
        6 if tl.tracks.len() > 1 => Edit::RemoveTrack { index: ti },
        _ => Edit::AddTrack {
            kind: "animation".into(),
            name: format!("n{}", rng.below(20)),
            rate: rate("animation"),
        },
    }
}

fn add_clip(rng: &mut Xor, tl: &Timeline, ti: usize) -> Edit {
    let end = tl.tracks[ti]
        .clips
        .iter()
        .map(|c| c.start.0 + c.len.0)
        .max()
        .unwrap_or(0);
    let mut clip = Clip::new(
        Time(end),
        Time(TICKS_PER_SECOND / 10),
        source_for(&tl.tracks[ti].kind),
        "clip",
    );
    clip.source_len = Time(TICKS_PER_SECOND * 30);
    if rng.below(5) == 0 {
        clip.len = Time(0);
    }
    Edit::InsertClip {
        track: ti,
        index: tl.tracks[ti].clips.len(),
        clip,
    }
}

fn move_or_bad_clip(rng: &mut Xor, tl: &Timeline, ti: usize) -> Edit {
    if tl.tracks[ti].clips.is_empty() {
        return add_clip(rng, tl, ti);
    }
    let index = rng.below(tl.tracks[ti].clips.len() as u64) as usize;
    let mut clip = tl.tracks[ti].clips[index].clone();
    clip.start = Time(rng.below(5) as i64 * TICKS_PER_SECOND / 10);
    if rng.below(6) == 0 {
        clip.source_offset = Time(TICKS_PER_SECOND * 100);
    }
    Edit::SetClip {
        track: ti,
        index,
        clip,
    }
}

fn split_at(rng: &mut Xor, tl: &Timeline, ti: usize) -> Edit {
    if tl.tracks[ti].clips.is_empty() {
        return Edit::Split {
            track: ti,
            index: 0,
            at: Time(0),
        };
    }
    let index = rng.below(tl.tracks[ti].clips.len() as u64) as usize;
    let clip = &tl.tracks[ti].clips[index];
    let at = if rng.below(6) == 0 {
        clip.start
    } else {
        Time(clip.start.0 + rng.below((clip.len.0.max(1)) as u64) as i64)
    };
    Edit::Split {
        track: ti,
        index,
        at,
    }
}

fn key_edit(rng: &mut Xor, tl: &Timeline, ti: usize) -> Edit {
    if tl.tracks[ti].channels.is_empty() {
        return Edit::InsertChannel {
            track: ti,
            index: 0,
            channel: Channel {
                target: "car/body/position_y".into(),
                keys: vec![Key {
                    time: Time(rng.below(1000) as i64),
                    value: 1.0,
                    interp: Interp::Linear,
                    handles: Handles::None,
                }],
            },
        };
    }
    let time = Time(rng.below(5_000) as i64);
    insert_key_edit(
        tl,
        ti,
        0,
        Key {
            time,
            value: 2.0,
            interp: Interp::Step,
            handles: Handles::None,
        },
    )
    .unwrap_or(Edit::RemoveKey {
        track: ti,
        channel: 0,
        index: 0,
    })
}

fn source_for(kind: &str) -> &'static str {
    match kind {
        "audio" => "tone:440:0.5",
        "video" => "index",
        _ => "anim",
    }
}

fn one_clip(start: Time, len: Time, offset: Time) -> Timeline {
    let mut tl = Timeline::new(Rate::try_new(30, 1).unwrap());
    let mut clip = Clip::new(start, len, "anim", "body");
    clip.source_offset = offset;
    clip.source_len = Time(offset.0 + len.0 + 10_000);
    tl.tracks.push(timeline::Track {
        id: 1,
        kind: "animation".into(),
        name: "body".into(),
        rate: rate("animation"),
        clips: vec![clip],
        channels: vec![],
    });
    tl
}
