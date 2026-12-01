use timeline::{
    Channel, Clip, Handles, Interp, Key, Rate, Time, Timeline, TimelineView, Track, UndoStack,
    ViewInput, TICKS_PER_SECOND,
};

#[test]
fn one_widget_drives_three_track_kinds() {
    let mut view = session();
    view.handle(ViewInput::PointerDown { x: 100, y: 10 })
        .unwrap();
    view.handle(ViewInput::PointerUp { x: 100, y: 10 }).unwrap();
    assert_eq!(view.playhead, Time(TICKS_PER_SECOND));

    for i in 0..1000 {
        let ticks = i * TICKS_PER_SECOND / 200;
        view.handle(ViewInput::ScrubTo { time: Time(ticks) })
            .unwrap();
        let anim = view.animation_at_playhead();
        assert_eq!(anim.len(), 3, "step {i}");
        let seconds = ticks as f64 / TICKS_PER_SECOND as f64;
        let linear = 2.0 * seconds / 5.0;
        assert!((anim[0].1 - linear).abs() <= 1e-9, "step {i}");
        assert_eq!(anim[0].0, "car/body/position_y");

        let sample = ticks * 48_000 / TICKS_PER_SECOND;
        let block = view.audio_block(sample, 8).unwrap();
        for (j, value) in block.iter().enumerate() {
            let k = sample + j as i64;
            let expect =
                (0.5 * (std::f64::consts::TAU * 1000.0 * k as f64 / 48_000.0).sin()) as f32;
            assert_eq!(*value, expect, "step {i} sample {k}");
        }

        let frame = view.video_frame().unwrap().unwrap();
        let expect = (ticks / (TICKS_PER_SECOND / 30)) as u32;
        assert_eq!(frame.index(), expect, "step {i}");
    }

    let before_anim = view.animation_at_playhead();
    let before_audio = view.audio_block(0, 32).unwrap();
    let before_video = view.video_frame().unwrap();
    view.playhead = Time(TICKS_PER_SECOND);
    view.handle(ViewInput::PointerDown { x: 80, y: 44 })
        .unwrap();
    view.handle(ViewInput::PointerMove { x: 130, y: 44 })
        .unwrap();
    view.handle(ViewInput::PointerUp { x: 130, y: 44 }).unwrap();
    assert_eq!(view.undo.undo_len(), 1);
    let after = view.animation_at_playhead();
    assert!(
        (after[0].1 - before_anim[0].1).abs() > 1e-6,
        "dragging the animation clip changes the sample"
    );
    UndoStack::undo(&mut view.undo, &mut view.timeline).unwrap();
    assert_eq!(view.undo.undo_len(), 0);
    view.playhead = Time(ticks_at(999));
    assert_eq!(view.animation_at_playhead(), before_anim);
    assert_eq!(view.audio_block(0, 32).unwrap(), before_audio);
    assert_eq!(view.video_frame().unwrap(), before_video);
}

fn ticks_at(i: i64) -> i64 {
    i * TICKS_PER_SECOND / 200
}

fn session() -> TimelineView {
    let five = Time(5 * TICKS_PER_SECOND);
    let mut body = Clip::new(Time(0), five, "anim", "body");
    body.source_len = five;
    let mut engine = Clip::new(Time(0), five, "tone:1000:0.5", "engine");
    engine.source_len = five;
    let mut shot = Clip::new(Time(0), five, "index", "shot");
    shot.source_len = five;
    let tl = Timeline {
        fps: Rate::try_new(30, 1).unwrap(),
        tracks: vec![
            Track {
                id: 1,
                kind: "animation".into(),
                name: "body".into(),
                rate: Rate::try_new(30, 1).unwrap(),
                clips: vec![body],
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
                                time: Time(2 * TICKS_PER_SECOND),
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
            },
            Track {
                id: 2,
                kind: "audio".into(),
                name: "engine".into(),
                rate: Rate::try_new(48_000, 1).unwrap(),
                clips: vec![engine],
                channels: vec![],
            },
            Track {
                id: 3,
                kind: "video".into(),
                name: "shot".into(),
                rate: Rate::try_new(30, 1).unwrap(),
                clips: vec![shot],
                channels: vec![],
            },
        ],
    };
    TimelineView::new(tl, 100, 800, 200)
}
