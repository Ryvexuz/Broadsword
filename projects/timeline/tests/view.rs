use timeline::{
    color_rgb, Channel, Clip, Handles, Hit, Interp, Key, Rate, Time, Timeline, TimelineView, Track,
    ViewInput, CLIP_INSET, KEY_HALF, RULER_H, TICKS_PER_SECOND, TRACK_H, TRIM_PX,
};

fn demo() -> TimelineView {
    let two = Time(2 * TICKS_PER_SECOND);
    let mut body = Clip::new(Time(0), two, "anim", "body");
    body.source_len = two;
    let mut engine = Clip::new(Time(0), two, "tone:440:0.5", "engine");
    engine.source_len = two;
    let mut shot = Clip::new(Time(0), two, "index", "shot");
    shot.source_len = two;
    let key_at = Time(3 * TICKS_PER_SECOND / 2);
    let tl = Timeline {
        fps: Rate::try_new(30, 1).unwrap(),
        tracks: vec![
            Track {
                id: 1,
                kind: "animation".into(),
                name: "body".into(),
                rate: Rate::try_new(30, 1).unwrap(),
                clips: vec![body],
                channels: vec![Channel {
                    target: "car/body/position_y".into(),
                    keys: vec![Key {
                        time: key_at,
                        value: 1.0,
                        interp: Interp::Linear,
                        handles: Handles::None,
                    }],
                }],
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
                rate: Rate::try_new(24, 1).unwrap(),
                clips: vec![shot],
                channels: vec![],
            },
        ],
    };
    TimelineView::new(tl, 100, 320, 160)
}

#[test]
fn view_hit_test_round_trip() {
    for &zoom in &[1i64, 100, 96_000] {
        for &hours in &[0i64, 10] {
            let scroll = Time(hours * 3600 * TICKS_PER_SECOND);
            let mut view =
                TimelineView::new(Timeline::new(Rate::try_new(30, 1).unwrap()), zoom, 400, 120);
            view.scroll = scroll;
            let per = TICKS_PER_SECOND / zoom;
            assert_eq!(view.time_to_x(scroll), 0, "zoom {zoom} hours {hours}");
            assert_eq!(view.x_to_time(0), scroll);
            let t = Time(scroll.0 + per);
            assert_eq!(view.time_to_x(t), 1);
            let back = view.x_to_time(1);
            assert!((back.0 - t.0).abs() <= per, "zoom {zoom}");
            let far = Time(scroll.0 + per * 10);
            assert_eq!(view.time_to_x(far), 10);
            assert_eq!(view.x_to_time(10).0 - far.0, 0);
        }
    }

    let view = demo();
    assert_eq!(view.hit_test(10, 10), Hit::Ruler);
    assert_eq!(
        view.hit_test(2, 44),
        Hit::Clip {
            track: 0,
            index: 0,
            edge: timeline::ClipEdge::Left
        }
    );
    assert_eq!(
        view.hit_test(100, 44),
        Hit::Clip {
            track: 0,
            index: 0,
            edge: timeline::ClipEdge::Body
        }
    );
    assert_eq!(
        view.hit_test(198, 44),
        Hit::Clip {
            track: 0,
            index: 0,
            edge: timeline::ClipEdge::Right
        }
    );
    assert_eq!(
        view.hit_test(150, 44),
        Hit::Keyframe {
            track: 0,
            channel: 0,
            index: 0
        }
    );
    assert_eq!(view.hit_test(300, 44), Hit::Empty);
    assert_eq!(view.hit_test(-1, 10), Hit::Empty);
    let _ = (RULER_H, TRACK_H, CLIP_INSET, KEY_HALF, TRIM_PX);
}

#[test]
fn view_drawlist_matches_golden() {
    let start = demo();
    assert_eq!(start.draw_list(), include_str!("fixtures/draw_start.txt"));
    let mut mid = demo();
    mid.handle(ViewInput::ScrubTo {
        time: Time(TICKS_PER_SECOND),
    })
    .unwrap();
    assert_eq!(mid.draw_list(), include_str!("fixtures/draw_mid.txt"));
    let mut drag = demo();
    drag.handle(ViewInput::ScrubTo {
        time: Time(TICKS_PER_SECOND),
    })
    .unwrap();
    drag.handle(ViewInput::PointerDown { x: 100, y: 44 })
        .unwrap();
    drag.handle(ViewInput::PointerMove { x: 150, y: 44 })
        .unwrap();
    assert_eq!(drag.draw_list(), include_str!("fixtures/draw_drag.txt"));
}

#[test]
fn raster_shows_three_tracks_and_playhead() {
    let mut view = demo();
    view.handle(ViewInput::ScrubTo {
        time: Time(TICKS_PER_SECOND),
    })
    .unwrap();
    let image = view.rasterize();
    assert_eq!(image.width, 320);
    assert_eq!(image.height, 160);
    assert_eq!(pixel(&image, 100, 2), color_rgb(5), "playhead");
    assert_eq!(pixel(&image, 80, 44), color_rgb(2), "animation clip");
    assert_eq!(pixel(&image, 80, 84), color_rgb(3), "audio clip");
    assert_eq!(pixel(&image, 80, 120), color_rgb(4), "video clip");
    let ppm = timeline::encode_image_ppm(&image);
    let back = timeline::decode_ppm(&ppm).unwrap();
    assert_eq!(back, image);
}

fn pixel(image: &timeline::Image, x: i32, y: i32) -> [u8; 3] {
    let i = ((y as usize) * (image.width as usize) + x as usize) * 3;
    [image.rgb[i], image.rgb[i + 1], image.rgb[i + 2]]
}
