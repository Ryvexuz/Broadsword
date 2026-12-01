//! Binary PPM (P6). RGB only. The alpha plane stays in the buffer.

use crate::dab::Buffer;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum PpmError {
    Bad,
}

pub fn write_ppm(buf: &Buffer) -> Vec<u8> {
    let mut out = format!("P6\n{} {}\n255\n", buf.width, buf.height).into_bytes();
    for y in 0..buf.height {
        for x in 0..buf.width {
            let i = (y * buf.width + x) as usize * 4;
            out.extend_from_slice(&buf.rgba[i..i + 3]);
        }
    }
    out
}

pub fn read_ppm(bytes: &[u8]) -> Result<Buffer, PpmError> {
    let text = std::str::from_utf8(&bytes[..bytes.len().min(64)]).map_err(|_| PpmError::Bad)?;
    if !text.starts_with("P6\n") {
        return Err(PpmError::Bad);
    }
    let header_end = find_header_end(bytes).ok_or(PpmError::Bad)?;
    let header = std::str::from_utf8(&bytes[..header_end]).map_err(|_| PpmError::Bad)?;
    let mut lines = header.lines();
    let _ = lines.next();
    let size = lines.next().ok_or(PpmError::Bad)?;
    let mut parts = size.split_whitespace();
    let w: u32 = parts.next().ok_or(PpmError::Bad)?.parse().map_err(|_| PpmError::Bad)?;
    let h: u32 = parts.next().ok_or(PpmError::Bad)?.parse().map_err(|_| PpmError::Bad)?;
    if lines.next() != Some("255") {
        return Err(PpmError::Bad);
    }
    let body = &bytes[header_end + 1..];
    let n = (w as usize) * (h as usize) * 3;
    if body.len() != n {
        return Err(PpmError::Bad);
    }
    let mut buf = Buffer::new(w, h).map_err(|_| PpmError::Bad)?;
    for i in 0..(w as usize * h as usize) {
        buf.rgba[i * 4] = body[i * 3];
        buf.rgba[i * 4 + 1] = body[i * 3 + 1];
        buf.rgba[i * 4 + 2] = body[i * 3 + 2];
        buf.rgba[i * 4 + 3] = if body[i * 3] | body[i * 3 + 1] | body[i * 3 + 2] == 0 {
            0
        } else {
            255
        };
    }
    Ok(buf)
}

fn find_header_end(bytes: &[u8]) -> Option<usize> {
    let mut lines = 0;
    for (i, b) in bytes.iter().enumerate() {
        if *b == b'\n' {
            lines += 1;
            if lines == 3 {
                return Some(i);
            }
        }
    }
    None
}
