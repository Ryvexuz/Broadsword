//! Versioned text format. Line ends are `\n` only. A reader that supports
//! a version refuses a record it does not know. See `docs/FORMAT.md`.

use std::fmt;

use crate::curve::{Handles, Interp, Key};
use crate::edit::{check_token, validate_clip, EditError};
use crate::time::{Rate, Time, TICKS_PER_SECOND};
use crate::track::{Channel, Clip, Timeline, Track};

pub fn parse_timeline(text: &str) -> Result<Timeline, FormatError> {
    if text
        .chars()
        .any(|c| c == '\r' || (c.is_control() && c != '\n'))
    {
        return Err(FormatError::Control);
    }
    if !text.ends_with('\n') {
        return Err(FormatError::Truncated);
    }
    let lines: Vec<&str> = text.lines().collect();
    let version = header_version(lines.first().copied().unwrap_or(""))?;
    if lines.len() < 3 {
        return Err(FormatError::MissingHeader);
    }
    expect_timebase(lines[1])?;
    let fps = parse_fps(lines[2])?;
    let mut tl = Timeline::new(fps);
    for line in &lines[3..] {
        if line.is_empty() {
            return Err(FormatError::BadRecord);
        }
        let mut parts = line.split(' ');
        let tag = parts.next().ok_or(FormatError::BadRecord)?;
        let rest: Vec<&str> = parts.collect();
        match tag {
            "track" => {
                let track = parse_track(&rest)?;
                if tl.tracks.iter().any(|t| t.id == track.id) {
                    return Err(FormatError::BadRecord);
                }
                tl.tracks.push(track);
            }
            "clip" => parse_clip(&mut tl, version, &rest)?,
            "key" => parse_key(&mut tl, &rest)?,
            _ => return Err(FormatError::UnknownRecord),
        }
    }
    Ok(tl)
}

pub fn write_timeline(tl: &Timeline, version: u32) -> Result<String, FormatError> {
    if version != 1 && version != 2 {
        return Err(FormatError::UnknownVersion);
    }
    if version == 1
        && tl
            .tracks
            .iter()
            .flat_map(|t| &t.clips)
            .any(|c| c.gain != 1.0)
    {
        return Err(FormatError::NeedsVersion2);
    }
    let mut s = String::new();
    s.push_str(&format!("timeline-format {version}\n"));
    s.push_str(&format!("timebase {TICKS_PER_SECOND}\n"));
    s.push_str(&format!("fps {} {}\n", tl.fps.num, tl.fps.den));
    for track in &tl.tracks {
        s.push_str(&format!(
            "track {} {} {} {} {}\n",
            track.id, track.kind, track.name, track.rate.num, track.rate.den
        ));
        for clip in &track.clips {
            s.push_str(&format!(
                "clip {} {} {} {} {} {} {} {} {}",
                track.id,
                clip.start.0,
                clip.len.0,
                clip.source,
                clip.source_offset.0,
                clip.source_len.0,
                clip.fade_in,
                clip.fade_out,
                clip.name
            ));
            if version >= 2 {
                s.push(' ');
                s.push_str(&format_f64(clip.gain)?);
            }
            s.push('\n');
        }
        for (ci, ch) in track.channels.iter().enumerate() {
            for key in &ch.keys {
                s.push_str(&format!(
                    "key {} {ci} {} {} {} {} {}\n",
                    track.id,
                    ch.target,
                    key.time.0,
                    format_f64(key.value)?,
                    key.interp.name(),
                    format_handles(key)?
                ));
            }
        }
    }
    Ok(s)
}

/// Parse v1 text and write v2 with gain 1 on every clip.
pub fn migrate_v1_to_v2(text: &str) -> Result<String, FormatError> {
    let version = header_version(text.lines().next().unwrap_or(""))?;
    if version != 1 {
        return Err(FormatError::UnknownVersion);
    }
    let tl = parse_timeline(text)?;
    write_timeline(&tl, 2)
}

fn header_version(line: &str) -> Result<u32, FormatError> {
    let mut p = line.split(' ');
    if p.next() != Some("timeline-format") {
        return Err(FormatError::MissingHeader);
    }
    let v = p.next().ok_or(FormatError::MissingHeader)?;
    if p.next().is_some() {
        return Err(FormatError::BadColumn);
    }
    let version: u32 = v.parse().map_err(|_| FormatError::UnknownVersion)?;
    if version != 1 && version != 2 {
        return Err(FormatError::UnknownVersion);
    }
    Ok(version)
}

fn expect_timebase(line: &str) -> Result<(), FormatError> {
    let mut p = line.split(' ');
    if p.next() != Some("timebase") {
        return Err(FormatError::BadRecord);
    }
    let n = p.next().ok_or(FormatError::BadColumn)?;
    if p.next().is_some() {
        return Err(FormatError::BadColumn);
    }
    let n: i64 = n.parse().map_err(|_| FormatError::BadNumber)?;
    if n != TICKS_PER_SECOND {
        return Err(FormatError::BadTimebase);
    }
    Ok(())
}

fn parse_fps(line: &str) -> Result<Rate, FormatError> {
    let mut p = line.split(' ');
    if p.next() != Some("fps") {
        return Err(FormatError::BadRecord);
    }
    let num = parse_i64(p.next().ok_or(FormatError::BadColumn)?)?;
    let den = parse_i64(p.next().ok_or(FormatError::BadColumn)?)?;
    if p.next().is_some() {
        return Err(FormatError::BadColumn);
    }
    Rate::try_new(num, den).map_err(|_| FormatError::BadRate)
}

fn parse_track(rest: &[&str]) -> Result<Track, FormatError> {
    if rest.len() != 5 {
        return Err(FormatError::BadColumn);
    }
    let id = parse_u32(rest[0])?;
    let kind = token(rest[1])?;
    let name = token(rest[2])?;
    let rate = Rate::try_new(parse_i64(rest[3])?, parse_i64(rest[4])?)
        .map_err(|_| FormatError::BadRate)?;
    Ok(Track {
        id,
        kind,
        name,
        rate,
        clips: Vec::new(),
        channels: Vec::new(),
    })
}

fn parse_clip(tl: &mut Timeline, version: u32, rest: &[&str]) -> Result<(), FormatError> {
    let (fields, gain) = if version == 1 {
        if rest.len() != 9 {
            return Err(FormatError::BadColumn);
        }
        (rest, 1.0)
    } else {
        if rest.len() != 10 {
            return Err(FormatError::BadColumn);
        }
        (&rest[..9], parse_f64(rest[9])?)
    };
    let id = parse_u32(fields[0])?;
    let track = tl
        .tracks
        .iter_mut()
        .find(|t| t.id == id)
        .ok_or(FormatError::MissingTrack)?;
    let clip = Clip {
        start: Time(parse_i64(fields[1])?),
        len: Time(parse_i64(fields[2])?),
        source: token(fields[3])?,
        source_offset: Time(parse_i64(fields[4])?),
        source_len: Time(parse_i64(fields[5])?),
        fade_in: parse_i64(fields[6])?,
        fade_out: parse_i64(fields[7])?,
        gain,
        name: token(fields[8])?,
    };
    validate_clip(&clip).map_err(FormatError::from)?;
    if overlaps(&track.clips, &clip) {
        return Err(FormatError::Overlap);
    }
    track.clips.push(clip);
    Ok(())
}

fn parse_key(tl: &mut Timeline, rest: &[&str]) -> Result<(), FormatError> {
    if rest.len() != 7 {
        return Err(FormatError::BadColumn);
    }
    let id = parse_u32(rest[0])?;
    let channel = parse_u32(rest[1])? as usize;
    let target = token(rest[2])?;
    if target.contains('\\') {
        return Err(FormatError::BadName);
    }
    let key = Key {
        time: Time(parse_i64(rest[3])?),
        value: parse_f64(rest[4])?,
        interp: Interp::parse(rest[5]).ok_or(FormatError::BadInterp)?,
        handles: parse_handles(rest[6])?,
    };
    if !key.value.is_finite() {
        return Err(FormatError::NonFinite);
    }
    let track = tl
        .tracks
        .iter_mut()
        .find(|t| t.id == id)
        .ok_or(FormatError::MissingTrack)?;
    if channel > track.channels.len() {
        return Err(FormatError::BadRecord);
    }
    if channel == track.channels.len() {
        track.channels.push(Channel {
            target: target.clone(),
            keys: Vec::new(),
        });
    }
    let ch = &mut track.channels[channel];
    if ch.target != target {
        return Err(FormatError::InconsistentChannel);
    }
    if ch.keys.last().is_some_and(|k| k.time >= key.time) {
        return Err(FormatError::OutOfOrder);
    }
    // Shape check (handles match interp, x in range) via a one-key curve.
    crate::curve::Curve::try_from_keys(vec![key.clone()]).map_err(|_| FormatError::BadHandles)?;
    ch.keys.push(key);
    Ok(())
}

fn overlaps(clips: &[Clip], clip: &Clip) -> bool {
    let a1 = clip.start.0;
    let a2 = clip.start.0 + clip.len.0;
    clips.iter().any(|o| {
        let b1 = o.start.0;
        let b2 = o.start.0 + o.len.0;
        a1 < b2 && b1 < a2
    })
}

fn parse_handles(s: &str) -> Result<Handles, FormatError> {
    if s == "-" {
        return Ok(Handles::None);
    }
    if let Some(rest) = s.strip_prefix("bezier:") {
        let n = split_floats(rest, 4)?;
        return Ok(Handles::Bezier {
            x1: n[0],
            y1: n[1],
            x2: n[2],
            y2: n[3],
        });
    }
    if let Some(rest) = s.strip_prefix("hermite:") {
        let n = split_floats(rest, 2)?;
        return Ok(Handles::Hermite {
            in_tangent: n[0],
            out_tangent: n[1],
        });
    }
    Err(FormatError::BadHandles)
}

fn split_floats(s: &str, n: usize) -> Result<Vec<f64>, FormatError> {
    let parts: Vec<&str> = s.split(',').collect();
    if parts.len() != n {
        return Err(FormatError::BadHandles);
    }
    parts.iter().map(|p| parse_f64(p)).collect()
}

fn format_handles(key: &Key) -> Result<String, FormatError> {
    Ok(match key.handles {
        Handles::None => "-".to_string(),
        Handles::Bezier { x1, y1, x2, y2 } => {
            format!(
                "bezier:{},{},{},{}",
                format_f64(x1)?,
                format_f64(y1)?,
                format_f64(x2)?,
                format_f64(y2)?
            )
        }
        Handles::Hermite {
            in_tangent,
            out_tangent,
        } => {
            format!(
                "hermite:{},{}",
                format_f64(in_tangent)?,
                format_f64(out_tangent)?
            )
        }
    })
}

/// Shortest fixed-point decimal that parses back to the same `f64`.
/// No exponent. `-0.0` is written as `0`.
pub fn format_f64(v: f64) -> Result<String, FormatError> {
    if !v.is_finite() {
        return Err(FormatError::NonFinite);
    }
    if v == 0.0 {
        return Ok("0".to_string());
    }
    for prec in 0..=16 {
        let s = format!("{v:.prec$}");
        let trimmed = trim_zeros(&s);
        if trimmed.parse::<f64>().ok() == Some(v) {
            return Ok(trimmed);
        }
    }
    Err(FormatError::BadNumber)
}

fn trim_zeros(s: &str) -> String {
    if !s.contains('.') {
        return s.to_string();
    }
    let t = s.trim_end_matches('0').trim_end_matches('.');
    if t == "-" || t.is_empty() {
        "0".to_string()
    } else {
        t.to_string()
    }
}

fn token(s: &str) -> Result<String, FormatError> {
    check_token(s).map_err(|_| FormatError::BadName)?;
    if s.contains('\\') {
        return Err(FormatError::BadName);
    }
    Ok(s.to_string())
}

fn parse_i64(s: &str) -> Result<i64, FormatError> {
    if s.contains('.') || s.contains('e') || s.contains('E') {
        return Err(FormatError::BadNumber);
    }
    s.parse().map_err(|_| FormatError::BadNumber)
}

fn parse_u32(s: &str) -> Result<u32, FormatError> {
    s.parse().map_err(|_| FormatError::BadNumber)
}

fn parse_f64(s: &str) -> Result<f64, FormatError> {
    if s.eq_ignore_ascii_case("nan")
        || s.eq_ignore_ascii_case("inf")
        || s.eq_ignore_ascii_case("+inf")
        || s.eq_ignore_ascii_case("-inf")
    {
        return Err(FormatError::NonFinite);
    }
    let v: f64 = s.parse().map_err(|_| FormatError::BadNumber)?;
    if !v.is_finite() {
        return Err(FormatError::NonFinite);
    }
    Ok(v)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FormatError {
    MissingHeader,
    UnknownVersion,
    Truncated,
    BadColumn,
    BadNumber,
    NonFinite,
    BadName,
    MissingTrack,
    BadRate,
    BadTimebase,
    InconsistentChannel,
    UnknownRecord,
    BadRecord,
    BadInterp,
    BadHandles,
    OutOfOrder,
    Overlap,
    Control,
    NeedsVersion2,
    Edit(EditError),
}

impl fmt::Display for FormatError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            FormatError::MissingHeader => write!(f, "missing header"),
            FormatError::UnknownVersion => write!(f, "unknown version"),
            FormatError::Truncated => write!(f, "truncated"),
            FormatError::BadColumn => write!(f, "wrong column count"),
            FormatError::BadNumber => write!(f, "bad number"),
            FormatError::NonFinite => write!(f, "non-finite number"),
            FormatError::BadName => write!(f, "bad name"),
            FormatError::MissingTrack => write!(f, "missing track"),
            FormatError::BadRate => write!(f, "bad rate"),
            FormatError::BadTimebase => write!(f, "bad timebase"),
            FormatError::InconsistentChannel => write!(f, "inconsistent channel"),
            FormatError::UnknownRecord => write!(f, "unknown record"),
            FormatError::BadRecord => write!(f, "bad record"),
            FormatError::BadInterp => write!(f, "bad interpolation"),
            FormatError::BadHandles => write!(f, "bad handles"),
            FormatError::OutOfOrder => write!(f, "keys out of order"),
            FormatError::Overlap => write!(f, "clips overlap"),
            FormatError::Control => write!(f, "control character"),
            FormatError::NeedsVersion2 => write!(f, "gain needs format version 2"),
            FormatError::Edit(e) => write!(f, "{e}"),
        }
    }
}

impl std::error::Error for FormatError {}

impl From<EditError> for FormatError {
    fn from(e: EditError) -> Self {
        match e {
            EditError::BadName => FormatError::BadName,
            EditError::Overlap => FormatError::Overlap,
            EditError::SourceRange | EditError::BadRange => FormatError::BadRecord,
            other => FormatError::Edit(other),
        }
    }
}
