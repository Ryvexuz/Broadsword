use timeline::{migrate_v1_to_v2, parse_timeline, write_timeline, FormatError, TICKS_PER_SECOND};

fn prefix() -> String {
    format!("timeline-format 1\ntimebase {TICKS_PER_SECOND}\nfps 30 1\n")
}

#[test]
fn format_v1_fixture_round_trip_byte_identical() {
    let text = include_str!("fixtures/timeline_v1.tl");
    assert!(text.ends_with('\n'));
    assert!(!text.contains('\r'));
    let tl = parse_timeline(text).unwrap();
    assert_eq!(tl.tracks.len(), 3);
    assert_eq!(tl.tracks[0].kind, "animation");
    assert_eq!(tl.tracks[1].kind, "audio");
    assert_eq!(tl.tracks[2].kind, "video");
    assert_eq!(tl.tracks[0].channels.len(), 3);
    assert_eq!(tl.tracks[0].channels[0].target, "car/body/position_y");
    assert_eq!(tl.tracks[0].channels[0].keys[1].value, 2.0);
    assert_eq!(tl.tracks[0].channels[2].keys[0].value, 1.0);
    assert!((tl.tracks[1].clips[0].gain - 1.0).abs() < 1e-12);
    assert_eq!(write_timeline(&tl, 1).unwrap(), text);
}

#[test]
fn format_old_version_loads_after_schema_change() {
    let v1 = include_str!("fixtures/timeline_v1.tl");
    let loaded = parse_timeline(v1).unwrap();
    assert!(loaded
        .tracks
        .iter()
        .flat_map(|t| &t.clips)
        .all(|c| c.gain == 1.0));
    let v2 = migrate_v1_to_v2(v1).unwrap();
    assert!(v2.starts_with("timeline-format 2\n"));
    let migrated = parse_timeline(&v2).unwrap();
    assert_eq!(migrated.tracks.len(), loaded.tracks.len());
    assert!(migrated
        .tracks
        .iter()
        .flat_map(|t| &t.clips)
        .all(|c| c.gain == 1.0));
    assert_eq!(write_timeline(&migrated, 2).unwrap(), v2);
    let mut changed = migrated.clone();
    changed.tracks[1].clips[0].gain = 0.5;
    assert_eq!(
        write_timeline(&changed, 1).unwrap_err(),
        FormatError::NeedsVersion2
    );
    let text = write_timeline(&changed, 2).unwrap();
    let again = parse_timeline(&text).unwrap();
    assert_eq!(again.tracks[1].clips[0].gain, 0.5);
}

#[test]
fn format_rejects_bad_input() {
    assert_eq!(
        parse_timeline("track 1 animation body 30 1\n").unwrap_err(),
        FormatError::MissingHeader
    );
    assert_eq!(
        parse_timeline("timeline-format 99\n").unwrap_err(),
        FormatError::UnknownVersion
    );
    let mut cut = prefix();
    cut.pop();
    assert_eq!(parse_timeline(&cut).unwrap_err(), FormatError::Truncated);
    let bad_cols = format!("{}track 1 animation\n", prefix());
    assert_eq!(
        parse_timeline(&bad_cols).unwrap_err(),
        FormatError::BadColumn
    );
    let nan = format!(
        "{}track 1 animation body 30 1\nkey 1 0 car/body/position_y 0 nan linear -\n",
        prefix()
    );
    assert_eq!(parse_timeline(&nan).unwrap_err(), FormatError::NonFinite);
    let cr = format!("{}track 1 animation bod\ry 30 1\n", prefix());
    assert_eq!(parse_timeline(&cr).unwrap_err(), FormatError::Control);
    let slash = format!(
        "{}track 1 animation body 30 1\nkey 1 0 car\\wheel 0 0 linear -\n",
        prefix()
    );
    assert_eq!(parse_timeline(&slash).unwrap_err(), FormatError::BadName);
    let missing = format!("{}clip 9 0 10 anim 0 10 0 0 orphan\n", prefix());
    assert_eq!(
        parse_timeline(&missing).unwrap_err(),
        FormatError::MissingTrack
    );
    let mid = format!("{}track 1 animation body 30 1", prefix());
    assert_eq!(parse_timeline(&mid).unwrap_err(), FormatError::Truncated);
    assert!(parse_timeline("timeline-format 1\n").is_err());
}
