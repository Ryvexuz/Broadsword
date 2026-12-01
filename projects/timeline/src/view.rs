//! Headless timeline widget: layout, hit testing, scrubbing, a draw list.
//! Painting the list is not this crate's job. `rasterize` fills rectangles
//! and axis-aligned lines so a test can see three tracks and a playhead
//! without a window. Text items stay in the draw list and are not painted.

use crate::anim::sample_animation;
use crate::audio::render_audio;
use crate::edit::{Edit, EditError, UndoStack};
use crate::time::{Time, TICKS_PER_SECOND};
use crate::track::Timeline;
use crate::video::{frame_at, Frame};
use crate::TimeError;

pub const RULER_H: i32 = 24;
pub const TRACK_H: i32 = 40;
pub const CLIP_INSET: i32 = 4;
pub const KEY_HALF: i32 = 3;
pub const TRIM_PX: i32 = 4;
pub const TEXT_DX: i32 = 4;
pub const TEXT_DY: i32 = 16;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Hit {
    Ruler,
    Empty,
    Clip {
        track: usize,
        index: usize,
        edge: ClipEdge,
    },
    Keyframe {
        track: usize,
        channel: usize,
        index: usize,
    },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ClipEdge {
    Body,
    Left,
    Right,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ViewInput {
    PointerDown { x: i32, y: i32 },
    PointerMove { x: i32, y: i32 },
    PointerUp { x: i32, y: i32 },
    ScrubTo { time: Time },
}

#[derive(Clone, Debug)]
enum Drag {
    None,
    Scrub,
    Clip {
        track: usize,
        index: usize,
        origin: Time,
        from_x: i32,
        at_x: i32,
    },
}

#[derive(Clone, Debug)]
pub struct TimelineView {
    pub timeline: Timeline,
    pub playhead: Time,
    pub undo: UndoStack,
    /// Whole pixels per second. 1 and 96,000 are the span the hit test covers.
    pub zoom_px_per_sec: i64,
    pub scroll: Time,
    pub width: i32,
    pub height: i32,
    drag: Drag,
}

impl TimelineView {
    pub fn new(timeline: Timeline, zoom_px_per_sec: i64, width: i32, height: i32) -> Self {
        TimelineView {
            timeline,
            playhead: Time(0),
            undo: UndoStack::new(),
            zoom_px_per_sec,
            scroll: Time(0),
            width,
            height,
            drag: Drag::None,
        }
    }

    pub fn time_to_x(&self, t: Time) -> i32 {
        let dt = t.0 as i128 - self.scroll.0 as i128;
        let x = div_round(dt * self.zoom_px_per_sec as i128, TICKS_PER_SECOND as i128);
        x.clamp(i32::MIN as i128, i32::MAX as i128) as i32
    }

    pub fn x_to_time(&self, x: i32) -> Time {
        let dt = div_round(
            x as i128 * TICKS_PER_SECOND as i128,
            self.zoom_px_per_sec as i128,
        );
        let ticks = (self.scroll.0 as i128 + dt).clamp(i64::MIN as i128, i64::MAX as i128);
        Time(ticks as i64)
    }

    pub fn hit_test(&self, x: i32, y: i32) -> Hit {
        if x < 0 || y < 0 || x >= self.width || y >= self.height {
            return Hit::Empty;
        }
        if y < RULER_H {
            return Hit::Ruler;
        }
        let track = ((y - RULER_H) / TRACK_H) as usize;
        if track >= self.timeline.tracks.len() {
            return Hit::Empty;
        }
        let track_y = RULER_H + track as i32 * TRACK_H;
        if let Some(hit) = self.hit_key(track, x, y) {
            let on_trim = self.key_on_trim(track, x);
            if !on_trim {
                return hit;
            }
        }
        if let Some((index, edge)) = self.hit_clip(track, x, y, track_y) {
            return Hit::Clip { track, index, edge };
        }
        Hit::Empty
    }

    pub fn handle(&mut self, input: ViewInput) -> Result<(), EditError> {
        match input {
            ViewInput::ScrubTo { time } => {
                self.playhead = time;
                Ok(())
            }
            ViewInput::PointerDown { x, y } => {
                match self.hit_test(x, y) {
                    Hit::Ruler => {
                        self.playhead = self.x_to_time(x);
                        self.drag = Drag::Scrub;
                    }
                    Hit::Clip {
                        track,
                        index,
                        edge: ClipEdge::Body,
                    } => {
                        let origin = self.clip_start(track, index);
                        self.drag = Drag::Clip {
                            track,
                            index,
                            origin,
                            from_x: x,
                            at_x: x,
                        };
                    }
                    _ => self.drag = Drag::None,
                }
                Ok(())
            }
            ViewInput::PointerMove { x, y: _ } => {
                let scrub = match &mut self.drag {
                    Drag::Scrub => true,
                    Drag::Clip { at_x, .. } => {
                        *at_x = x;
                        false
                    }
                    Drag::None => false,
                };
                if scrub {
                    self.playhead = self.x_to_time(x);
                }
                Ok(())
            }
            ViewInput::PointerUp { x, y: _ } => {
                let drag = std::mem::replace(&mut self.drag, Drag::None);
                if let Drag::Clip {
                    track,
                    index,
                    origin,
                    from_x,
                    ..
                } = drag
                {
                    let delta = self.dx_to_dt(x - from_x);
                    let new_start = origin.checked_add(delta).map_err(|_| EditError::Overflow)?;
                    if new_start != origin {
                        let mut clip = self.timeline.tracks[track].clips[index].clone();
                        clip.start = new_start;
                        self.undo
                            .perform(&mut self.timeline, Edit::SetClip { track, index, clip })?;
                    }
                }
                Ok(())
            }
        }
    }

    pub fn animation_at_playhead(&self) -> Vec<(String, f64)> {
        self.timeline
            .tracks
            .iter()
            .filter(|t| t.kind == "animation")
            .find_map(|t| sample_animation(t, self.playhead).ok())
            .unwrap_or_default()
    }

    pub fn audio_block(
        &self,
        start_sample: i64,
        n: usize,
    ) -> Result<Vec<f32>, crate::audio::AudioError> {
        let mut out = vec![0.0; n];
        render_audio(&self.timeline, start_sample, &mut out)?;
        Ok(out)
    }

    pub fn video_frame(&self) -> Result<Option<Frame>, TimeError> {
        let tl = &self.timeline;
        for t in tl.tracks.iter().filter(|t| t.kind == "video") {
            if let Some(frame) = frame_at(t, self.playhead)? {
                return Ok(Some(frame));
            }
        }
        Ok(None)
    }

    /// Draw list, back to front: one background rect per track, then each
    /// track's clips, labels and keyframes, then the ruler, then the
    /// playhead line. Coordinates are integer pixels. Text is not painted
    /// by [`Self::rasterize`].
    pub fn draw_list(&self) -> String {
        let tl = self.shown_timeline();
        let mut s = String::new();
        for (i, _) in tl.tracks.iter().enumerate() {
            let y = RULER_H + i as i32 * TRACK_H;
            push_rect(&mut s, 0, y, self.width, TRACK_H, 1);
        }
        for (ti, track) in tl.tracks.iter().enumerate() {
            let track_y = RULER_H + ti as i32 * TRACK_H;
            let color = match track.kind.as_str() {
                "animation" => 2,
                "audio" => 3,
                "video" => 4,
                _ => 7,
            };
            for clip in &track.clips {
                let x = self.time_to_x(clip.start);
                let w = self.time_to_x(Time(clip.start.0 + clip.len.0)) - x;
                push_rect(
                    &mut s,
                    x,
                    track_y + CLIP_INSET,
                    w,
                    TRACK_H - 2 * CLIP_INSET,
                    color,
                );
                push_text(&mut s, x + TEXT_DX, track_y + TEXT_DY, 7, &clip.name);
            }
            if track.kind == "animation" {
                self.push_keys(&mut s, &tl, ti, track_y);
            }
        }
        push_rect(&mut s, 0, 0, self.width, RULER_H, 0);
        let px = self.time_to_x(self.playhead);
        s.push_str(&format!("line {px} 0 {px} {} 5\n", self.height));
        s
    }

    pub fn rasterize(&self) -> crate::export::Image {
        let w = self.width.max(0) as u32;
        let h = self.height.max(0) as u32;
        let mut rgb = vec![0u8; (w as usize) * (h as usize) * 3];
        for item in self.draw_items() {
            match item {
                Draw::Rect { x, y, w, h, color } => {
                    fill(&mut rgb, self.width, self.height, x, y, w, h, color)
                }
                Draw::Line { x, y0, y1, color } => {
                    let top = y0.min(y1);
                    let bot = y0.max(y1);
                    fill(
                        &mut rgb,
                        self.width,
                        self.height,
                        x,
                        top,
                        1,
                        bot - top,
                        color,
                    );
                }
            }
        }
        crate::export::Image {
            width: w,
            height: h,
            rgb,
        }
    }

    fn draw_items(&self) -> Vec<Draw> {
        let text = self.draw_list();
        let mut items = Vec::new();
        for line in text.lines() {
            let p: Vec<&str> = line.split(' ').collect();
            if p.first() == Some(&"rect") && p.len() == 6 {
                items.push(Draw::Rect {
                    x: p[1].parse().unwrap_or(0),
                    y: p[2].parse().unwrap_or(0),
                    w: p[3].parse().unwrap_or(0),
                    h: p[4].parse().unwrap_or(0),
                    color: p[5].parse().unwrap_or(0),
                });
            } else if p.first() == Some(&"line") && p.len() == 6 {
                items.push(Draw::Line {
                    x: p[1].parse().unwrap_or(0),
                    y0: p[2].parse().unwrap_or(0),
                    y1: p[4].parse().unwrap_or(0),
                    color: p[5].parse().unwrap_or(0),
                });
            }
        }
        items
    }

    fn push_keys(&self, s: &mut String, tl: &Timeline, ti: usize, track_y: i32) {
        let track = &tl.tracks[ti];
        for ch in &track.channels {
            for key in &ch.keys {
                for clip in &track.clips {
                    let shown = clip.start.0 + key.time.0 - clip.source_offset.0;
                    let end = clip.start.0 + clip.len.0;
                    if shown < clip.start.0 || shown >= end {
                        continue;
                    }
                    let cx = self.time_to_x(Time(shown));
                    let cy = track_y + TRACK_H / 2;
                    push_rect(
                        s,
                        cx - KEY_HALF,
                        cy - KEY_HALF,
                        KEY_HALF * 2,
                        KEY_HALF * 2,
                        6,
                    );
                }
            }
        }
    }

    fn hit_key(&self, track: usize, x: i32, y: i32) -> Option<Hit> {
        let tl = self.shown_timeline();
        let tr = tl.tracks.get(track)?;
        if tr.kind != "animation" {
            return None;
        }
        let track_y = RULER_H + track as i32 * TRACK_H;
        let cy = track_y + TRACK_H / 2;
        for (ci, ch) in tr.channels.iter().enumerate() {
            for (ki, key) in ch.keys.iter().enumerate() {
                for clip in &tr.clips {
                    let shown = clip.start.0 + key.time.0 - clip.source_offset.0;
                    let end = clip.start.0 + clip.len.0;
                    if shown < clip.start.0 || shown >= end {
                        continue;
                    }
                    let cx = self.time_to_x(Time(shown));
                    if x >= cx - KEY_HALF
                        && x < cx + KEY_HALF
                        && y >= cy - KEY_HALF
                        && y < cy + KEY_HALF
                    {
                        return Some(Hit::Keyframe {
                            track,
                            channel: ci,
                            index: ki,
                        });
                    }
                }
            }
        }
        None
    }

    fn key_on_trim(&self, track: usize, x: i32) -> bool {
        let tl = self.shown_timeline();
        let Some(tr) = tl.tracks.get(track) else {
            return false;
        };
        for clip in &tr.clips {
            let x0 = self.time_to_x(clip.start);
            let x1 = self.time_to_x(Time(clip.start.0 + clip.len.0));
            if x >= x0 && x < x0 + TRIM_PX {
                return true;
            }
            if x >= x1 - TRIM_PX && x < x1 {
                return true;
            }
        }
        false
    }

    fn hit_clip(&self, track: usize, x: i32, y: i32, track_y: i32) -> Option<(usize, ClipEdge)> {
        let tl = self.shown_timeline();
        let tr = tl.tracks.get(track)?;
        let top = track_y + CLIP_INSET;
        let bot = top + TRACK_H - 2 * CLIP_INSET;
        if y < top || y >= bot {
            return None;
        }
        for (index, clip) in tr.clips.iter().enumerate() {
            let x0 = self.time_to_x(clip.start);
            let x1 = self.time_to_x(Time(clip.start.0 + clip.len.0));
            if x < x0 || x >= x1 {
                continue;
            }
            let edge = if x1 - x0 <= TRIM_PX * 2 {
                if x < x0 + (x1 - x0) / 2 {
                    ClipEdge::Left
                } else {
                    ClipEdge::Right
                }
            } else if x < x0 + TRIM_PX {
                ClipEdge::Left
            } else if x >= x1 - TRIM_PX {
                ClipEdge::Right
            } else {
                ClipEdge::Body
            };
            return Some((index, edge));
        }
        None
    }

    fn clip_start(&self, track: usize, index: usize) -> Time {
        self.timeline.tracks[track].clips[index].start
    }

    fn dx_to_dt(&self, dx: i32) -> Time {
        let dt = div_round(
            dx as i128 * TICKS_PER_SECOND as i128,
            self.zoom_px_per_sec as i128,
        );
        Time(dt as i64)
    }

    /// Draw-list copy with the in-progress clip drag applied. The stored
    /// timeline changes only on pointer up, as one edit.
    fn shown_timeline(&self) -> Timeline {
        let Drag::Clip {
            track,
            index,
            origin,
            from_x,
            at_x,
        } = &self.drag
        else {
            return self.timeline.clone();
        };
        let mut tl = self.timeline.clone();
        let delta = self.dx_to_dt(at_x - from_x);
        if let Some(clip) = tl
            .tracks
            .get_mut(*track)
            .and_then(|t| t.clips.get_mut(*index))
        {
            clip.start = Time(origin.0.saturating_add(delta.0));
        }
        tl
    }
}

enum Draw {
    Rect {
        x: i32,
        y: i32,
        w: i32,
        h: i32,
        color: u8,
    },
    Line {
        x: i32,
        y0: i32,
        y1: i32,
        color: u8,
    },
}

fn push_rect(s: &mut String, x: i32, y: i32, w: i32, h: i32, color: u8) {
    s.push_str(&format!("rect {x} {y} {w} {h} {color}\n"));
}

fn push_text(s: &mut String, x: i32, y: i32, color: u8, label: &str) {
    s.push_str(&format!("text {x} {y} {color} {label}\n"));
}

fn div_round(n: i128, d: i128) -> i128 {
    if d <= 0 {
        return 0;
    }
    if n >= 0 {
        (n + d / 2) / d
    } else {
        (n - d / 2) / d
    }
}

fn fill(rgb: &mut [u8], width: i32, height: i32, x: i32, y: i32, w: i32, h: i32, color: u8) {
    let [r, g, b] = color_rgb(color);
    for row in y..(y + h) {
        if row < 0 || row >= height {
            continue;
        }
        for col in x..(x + w) {
            if col < 0 || col >= width {
                continue;
            }
            let i = ((row as usize) * (width as usize) + col as usize) * 3;
            if i + 2 < rgb.len() {
                rgb[i] = r;
                rgb[i + 1] = g;
                rgb[i + 2] = b;
            }
        }
    }
}

pub fn color_rgb(id: u8) -> [u8; 3] {
    match id {
        0 => [40, 40, 40],
        1 => [28, 28, 32],
        2 => [70, 130, 180],
        3 => [80, 160, 90],
        4 => [180, 120, 60],
        5 => [240, 80, 80],
        6 => [240, 220, 80],
        _ => [220, 220, 220],
    }
}
