//! A moving average. At a constant speed the output trails by half a window
//! minus half a sample. Pen-up returns the last input point.

use std::collections::VecDeque;

pub struct Stabilizer {
    window: usize,
    buf: VecDeque<(f32, f32)>,
}

impl Stabilizer {
    pub fn new(window: usize) -> Self {
        Self {
            window: window.max(1),
            buf: VecDeque::new(),
        }
    }

    pub fn push(&mut self, x: f32, y: f32) -> (f32, f32) {
        self.buf.push_back((x, y));
        if self.buf.len() > self.window {
            self.buf.pop_front();
        }
        let n = self.buf.len() as f32;
        let (sx, sy) = self.buf.iter().fold((0.0, 0.0), |(sx, sy), (x, y)| (sx + x, sy + y));
        (sx / n, sy / n)
    }

    pub fn pen_up(&mut self) -> Option<(f32, f32)> {
        let last = self.buf.back().copied();
        self.buf.clear();
        last
    }
}
