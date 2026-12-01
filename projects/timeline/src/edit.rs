//! Edits return their exact inverse. [`UndoStack`] drops the redo side when
//! a new edit lands after an undo. This is a local copy of the command
//! pattern so the timeline crate does not link the foundation undo type.

use std::fmt;

use crate::curve::{Curve, CurveError, Key};
use crate::time::{Rate, Time, TimeError};
use crate::track::{Channel, Clip, Timeline, Track};

#[derive(Clone, Debug)]
pub enum Edit {
    AddTrack {
        kind: String,
        name: String,
        rate: Rate,
    },
    InsertTrack {
        index: usize,
        track: Track,
    },
    RemoveTrack {
        index: usize,
    },
    InsertClip {
        track: usize,
        index: usize,
        clip: Clip,
    },
    RemoveClip {
        track: usize,
        index: usize,
    },
    SetClip {
        track: usize,
        index: usize,
        clip: Clip,
    },
    InsertChannel {
        track: usize,
        index: usize,
        channel: Channel,
    },
    RemoveChannel {
        track: usize,
        index: usize,
    },
    InsertKey {
        track: usize,
        channel: usize,
        index: usize,
        key: Key,
    },
    RemoveKey {
        track: usize,
        channel: usize,
        index: usize,
    },
    SetKey {
        track: usize,
        channel: usize,
        index: usize,
        key: Key,
    },
    Split {
        track: usize,
        index: usize,
        at: Time,
    },
    Join {
        track: usize,
        index: usize,
    },
    Compound(Vec<Edit>),
}

impl Edit {
    pub fn apply(self, tl: &mut Timeline) -> Result<Edit, EditError> {
        match self {
            Edit::AddTrack { kind, name, rate } => {
                check_token(&kind)?;
                check_token(&name)?;
                let id = tl
                    .tracks
                    .iter()
                    .map(|t| t.id)
                    .max()
                    .unwrap_or(0)
                    .checked_add(1)
                    .ok_or(EditError::Overflow)?;
                let index = tl.tracks.len();
                tl.tracks.push(Track {
                    id,
                    kind,
                    name,
                    rate,
                    clips: Vec::new(),
                    channels: Vec::new(),
                });
                Ok(Edit::RemoveTrack { index })
            }
            Edit::InsertTrack { index, track } => {
                if index > tl.tracks.len() {
                    return Err(EditError::MissingTrack);
                }
                if tl.tracks.iter().any(|t| t.id == track.id) {
                    return Err(EditError::DuplicateId);
                }
                tl.tracks.insert(index, track);
                Ok(Edit::RemoveTrack { index })
            }
            Edit::RemoveTrack { index } => {
                if index >= tl.tracks.len() {
                    return Err(EditError::MissingTrack);
                }
                let track = tl.tracks.remove(index);
                Ok(Edit::InsertTrack { index, track })
            }
            Edit::InsertClip { track, index, clip } => {
                let tr = track_mut(tl, track)?;
                if index > tr.clips.len() {
                    return Err(EditError::MissingClip);
                }
                validate_clip(&clip)?;
                if overlaps_any(&tr.clips, None, &clip) {
                    return Err(EditError::Overlap);
                }
                tr.clips.insert(index, clip);
                Ok(Edit::RemoveClip { track, index })
            }
            Edit::RemoveClip { track, index } => {
                let tr = track_mut(tl, track)?;
                if index >= tr.clips.len() {
                    return Err(EditError::MissingClip);
                }
                let clip = tr.clips.remove(index);
                Ok(Edit::InsertClip { track, index, clip })
            }
            Edit::SetClip { track, index, clip } => {
                validate_clip(&clip)?;
                let tr = track_mut(tl, track)?;
                if index >= tr.clips.len() {
                    return Err(EditError::MissingClip);
                }
                if overlaps_any(&tr.clips, Some(index), &clip) {
                    return Err(EditError::Overlap);
                }
                let old = std::mem::replace(&mut tr.clips[index], clip);
                Ok(Edit::SetClip {
                    track,
                    index,
                    clip: old,
                })
            }
            Edit::InsertChannel {
                track,
                index,
                channel,
            } => {
                check_token(&channel.target)?;
                let tr = track_mut(tl, track)?;
                if index > tr.channels.len() {
                    return Err(EditError::MissingChannel);
                }
                if !channel.keys.is_empty() {
                    Curve::try_from_keys(channel.keys.clone()).map_err(EditError::Curve)?;
                }
                tr.channels.insert(index, channel);
                Ok(Edit::RemoveChannel { track, index })
            }
            Edit::RemoveChannel { track, index } => {
                let tr = track_mut(tl, track)?;
                if index >= tr.channels.len() {
                    return Err(EditError::MissingChannel);
                }
                let channel = tr.channels.remove(index);
                Ok(Edit::InsertChannel {
                    track,
                    index,
                    channel,
                })
            }
            Edit::InsertKey {
                track,
                channel,
                index,
                key,
            } => {
                check_key_shape(&key)?;
                let tr = track_mut(tl, track)?;
                let ch = tr
                    .channels
                    .get_mut(channel)
                    .ok_or(EditError::MissingChannel)?;
                if index > ch.keys.len() {
                    return Err(EditError::MissingKey);
                }
                if ch.keys.iter().any(|k| k.time == key.time) {
                    return Err(EditError::DuplicateKey);
                }
                let prev_ok = index == 0 || key.time > ch.keys[index - 1].time;
                let next_ok = index == ch.keys.len() || key.time < ch.keys[index].time;
                if !prev_ok || !next_ok {
                    return Err(EditError::OutOfOrder);
                }
                ch.keys.insert(index, key);
                Ok(Edit::RemoveKey {
                    track,
                    channel,
                    index,
                })
            }
            Edit::RemoveKey {
                track,
                channel,
                index,
            } => {
                let tr = track_mut(tl, track)?;
                let ch = tr
                    .channels
                    .get_mut(channel)
                    .ok_or(EditError::MissingChannel)?;
                if index >= ch.keys.len() {
                    return Err(EditError::MissingKey);
                }
                let key = ch.keys.remove(index);
                Ok(Edit::InsertKey {
                    track,
                    channel,
                    index,
                    key,
                })
            }
            Edit::SetKey {
                track,
                channel,
                index,
                key,
            } => {
                check_key_shape(&key)?;
                let tr = track_mut(tl, track)?;
                let ch = tr
                    .channels
                    .get_mut(channel)
                    .ok_or(EditError::MissingChannel)?;
                if index >= ch.keys.len() {
                    return Err(EditError::MissingKey);
                }
                if ch
                    .keys
                    .iter()
                    .enumerate()
                    .any(|(i, k)| i != index && k.time == key.time)
                {
                    return Err(EditError::DuplicateKey);
                }
                if key.time == ch.keys[index].time {
                    let old = std::mem::replace(&mut ch.keys[index], key);
                    return Ok(Edit::SetKey {
                        track,
                        channel,
                        index,
                        key: old,
                    });
                }
                // A move that crosses another key changes the index. Refuse it so
                // the inverse is the same slot. The property test still allows a
                // move into the open interval around the key.
                let prev_ok = index == 0 || key.time > ch.keys[index - 1].time;
                let next_ok = index + 1 == ch.keys.len() || key.time < ch.keys[index + 1].time;
                if !prev_ok || !next_ok {
                    return Err(EditError::OutOfOrder);
                }
                let old = std::mem::replace(&mut ch.keys[index], key);
                Ok(Edit::SetKey {
                    track,
                    channel,
                    index,
                    key: old,
                })
            }
            Edit::Split { track, index, at } => {
                let original = {
                    let tr = track_mut(tl, track)?;
                    tr.clips.get(index).cloned().ok_or(EditError::MissingClip)?
                };
                let (left, right) = split_clip(&original, at)?;
                {
                    let tr = track_mut(tl, track)?;
                    tr.clips[index] = left;
                    tr.clips.insert(index + 1, right);
                }
                Ok(Edit::Compound(vec![
                    Edit::RemoveClip {
                        track,
                        index: index + 1,
                    },
                    Edit::SetClip {
                        track,
                        index,
                        clip: original,
                    },
                ]))
            }
            Edit::Join { track, index } => {
                let (left, right) = {
                    let tr = track_mut(tl, track)?;
                    if index + 1 >= tr.clips.len() {
                        return Err(EditError::MissingClip);
                    }
                    (tr.clips[index].clone(), tr.clips[index + 1].clone())
                };
                let merged = join_clips(&left, &right)?;
                {
                    let tr = track_mut(tl, track)?;
                    tr.clips[index] = merged;
                    tr.clips.remove(index + 1);
                }
                Ok(Edit::Compound(vec![
                    Edit::SetClip {
                        track,
                        index,
                        clip: left,
                    },
                    Edit::InsertClip {
                        track,
                        index: index + 1,
                        clip: right,
                    },
                ]))
            }
            Edit::Compound(edits) => {
                let mut inverses = Vec::with_capacity(edits.len());
                for edit in edits {
                    match edit.apply(tl) {
                        Ok(inv) => inverses.push(inv),
                        Err(err) => {
                            for inv in inverses.into_iter().rev() {
                                inv.apply(tl).expect("compound rollback inverse applies");
                            }
                            return Err(err);
                        }
                    }
                }
                inverses.reverse();
                Ok(Edit::Compound(inverses))
            }
        }
    }
}

/// The [`Edit::InsertKey`] that places `key` so times stay strictly increasing.
/// Applying it is the caller's job (usually [`UndoStack::perform`]).
pub fn insert_key_edit(
    tl: &Timeline,
    track: usize,
    channel: usize,
    key: Key,
) -> Result<Edit, EditError> {
    check_key_shape(&key)?;
    let ch = tl
        .tracks
        .get(track)
        .ok_or(EditError::MissingTrack)?
        .channels
        .get(channel)
        .ok_or(EditError::MissingChannel)?;
    if ch.keys.iter().any(|k| k.time == key.time) {
        return Err(EditError::DuplicateKey);
    }
    let index = ch
        .keys
        .iter()
        .position(|k| k.time > key.time)
        .unwrap_or(ch.keys.len());
    Ok(Edit::InsertKey {
        track,
        channel,
        index,
        key,
    })
}

fn split_clip(clip: &Clip, at: Time) -> Result<(Clip, Clip), EditError> {
    let end = clip.start.checked_add(clip.len).map_err(EditError::from)?;
    if at.0 <= clip.start.0 || at.0 >= end.0 {
        return Err(EditError::SplitEdge);
    }
    let left_len = Time(at.0 - clip.start.0);
    let mut left = clip.clone();
    left.len = left_len;
    let mut right = clip.clone();
    right.start = at;
    right.len = Time(end.0 - at.0);
    right.source_offset = clip
        .source_offset
        .checked_add(left_len)
        .map_err(EditError::from)?;
    validate_clip(&left)?;
    validate_clip(&right)?;
    Ok((left, right))
}

fn join_clips(left: &Clip, right: &Clip) -> Result<Clip, EditError> {
    let left_end = left.start.checked_add(left.len).map_err(EditError::from)?;
    if right.start != left_end
        || left.source != right.source
        || left.name != right.name
        || left.gain != right.gain
        || left.fade_in != right.fade_in
        || left.fade_out != right.fade_out
        || left.source_len != right.source_len
    {
        return Err(EditError::JoinMismatch);
    }
    let off = left
        .source_offset
        .checked_add(left.len)
        .map_err(EditError::from)?;
    if right.source_offset != off {
        return Err(EditError::JoinMismatch);
    }
    let mut merged = left.clone();
    merged.len = left.len.checked_add(right.len).map_err(EditError::from)?;
    validate_clip(&merged)?;
    Ok(merged)
}

pub fn validate_clip(clip: &Clip) -> Result<(), EditError> {
    if clip.len.0 <= 0
        || clip.source_offset.0 < 0
        || clip.source_len.0 < 0
        || clip.fade_in < 0
        || clip.fade_out < 0
    {
        return Err(EditError::BadRange);
    }
    if !clip.gain.is_finite() {
        return Err(EditError::BadValue);
    }
    let end = clip.start.checked_add(clip.len).map_err(EditError::from)?;
    let _ = end;
    let src_end = clip
        .source_offset
        .checked_add(clip.len)
        .map_err(EditError::from)?;
    if src_end.0 > clip.source_len.0 {
        return Err(EditError::SourceRange);
    }
    check_token(&clip.source)?;
    check_token(&clip.name)?;
    Ok(())
}

fn overlaps_any(clips: &[Clip], ignore: Option<usize>, clip: &Clip) -> bool {
    let a1 = clip.start.0;
    let a2 = clip.start.0 + clip.len.0;
    clips.iter().enumerate().any(|(i, other)| {
        if Some(i) == ignore {
            return false;
        }
        let b1 = other.start.0;
        let b2 = other.start.0 + other.len.0;
        a1 < b2 && b1 < a2
    })
}

fn track_mut(tl: &mut Timeline, index: usize) -> Result<&mut Track, EditError> {
    tl.tracks.get_mut(index).ok_or(EditError::MissingTrack)
}

pub fn check_token(s: &str) -> Result<(), EditError> {
    if s.is_empty() {
        return Err(EditError::BadName);
    }
    if s.bytes()
        .any(|b| b < 0x20 || b == 0x7f || b == b' ' || b == b'\\')
    {
        return Err(EditError::BadName);
    }
    Ok(())
}

fn check_key_shape(key: &Key) -> Result<(), EditError> {
    Curve::try_from_keys(vec![key.clone()]).map_err(EditError::Curve)?;
    Ok(())
}

#[derive(Clone, Debug, Default)]
pub struct UndoStack {
    undo: Vec<Edit>,
    redo: Vec<Edit>,
}

impl UndoStack {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn perform(&mut self, tl: &mut Timeline, edit: Edit) -> Result<(), EditError> {
        let inverse = edit.apply(tl)?;
        self.undo.push(inverse);
        self.redo.clear();
        Ok(())
    }

    pub fn undo(&mut self, tl: &mut Timeline) -> Result<(), EditError> {
        let inverse = self.undo.pop().ok_or(EditError::EmptyStack)?;
        let redo = inverse.apply(tl)?;
        self.redo.push(redo);
        Ok(())
    }

    pub fn redo(&mut self, tl: &mut Timeline) -> Result<(), EditError> {
        let edit = self.redo.pop().ok_or(EditError::EmptyStack)?;
        let inverse = edit.apply(tl)?;
        self.undo.push(inverse);
        Ok(())
    }

    pub fn undo_len(&self) -> usize {
        self.undo.len()
    }

    pub fn redo_len(&self) -> usize {
        self.redo.len()
    }
}

/// Apply `edit` and return its inverse, without a stack. Tests that check
/// one split use this.
pub fn perform(tl: &mut Timeline, edit: Edit) -> Result<Edit, EditError> {
    edit.apply(tl)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EditError {
    MissingTrack,
    MissingClip,
    MissingChannel,
    MissingKey,
    Overlap,
    BadRange,
    SourceRange,
    SplitEdge,
    JoinMismatch,
    DuplicateKey,
    DuplicateId,
    OutOfOrder,
    BadName,
    BadValue,
    Overflow,
    EmptyStack,
    Curve(CurveError),
}

impl fmt::Display for EditError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            EditError::MissingTrack => write!(f, "missing track"),
            EditError::MissingClip => write!(f, "missing clip"),
            EditError::MissingChannel => write!(f, "missing channel"),
            EditError::MissingKey => write!(f, "missing key"),
            EditError::Overlap => write!(f, "clips overlap"),
            EditError::BadRange => write!(f, "bad range"),
            EditError::SourceRange => write!(f, "source range"),
            EditError::SplitEdge => write!(f, "split on a clip edge"),
            EditError::JoinMismatch => write!(f, "clips do not join"),
            EditError::DuplicateKey => write!(f, "duplicate key time"),
            EditError::DuplicateId => write!(f, "duplicate track id"),
            EditError::OutOfOrder => write!(f, "key move would reorder"),
            EditError::BadName => write!(f, "bad name"),
            EditError::BadValue => write!(f, "bad value"),
            EditError::Overflow => write!(f, "overflow"),
            EditError::EmptyStack => write!(f, "empty undo stack"),
            EditError::Curve(e) => write!(f, "{e}"),
        }
    }
}

impl std::error::Error for EditError {}

impl From<TimeError> for EditError {
    fn from(e: TimeError) -> Self {
        match e {
            TimeError::Overflow => EditError::Overflow,
            TimeError::BadRate | TimeError::Inexact => EditError::BadRange,
        }
    }
}
