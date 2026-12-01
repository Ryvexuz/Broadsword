//! Uncompressed dumps: IEEE-float WAV, 16-bit PCM WAV, and binary PPM.
//! These are not the codecs in node 1.9. PPM is RGB8. WAV here is either
//! format tag 3 (32-bit float) or format tag 1 (16-bit PCM).

use std::fmt;

use crate::video::Frame;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Image {
    pub width: u32,
    pub height: u32,
    pub rgb: Vec<u8>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ExportError {
    Truncated,
    BadMagic,
    BadHeader,
    BadSize,
    Limits,
}

impl fmt::Display for ExportError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ExportError::Truncated => write!(f, "truncated"),
            ExportError::BadMagic => write!(f, "bad magic"),
            ExportError::BadHeader => write!(f, "bad header"),
            ExportError::BadSize => write!(f, "bad size"),
            ExportError::Limits => write!(f, "over the decode limit"),
        }
    }
}

impl std::error::Error for ExportError {}

pub fn encode_wav_f32(samples: &[f32], rate: u32, channels: u16) -> Result<Vec<u8>, ExportError> {
    if channels == 0 || rate == 0 {
        return Err(ExportError::BadHeader);
    }
    encode_wav(3, 32, rate, channels, &f32_bytes(samples))
}

pub fn decode_wav_f32(bytes: &[u8]) -> Result<(u32, u16, Vec<f32>), ExportError> {
    let (tag, bits, rate, channels, data) = decode_wav(bytes)?;
    if tag != 3 || bits != 32 {
        return Err(ExportError::BadHeader);
    }
    if data.len() % 4 != 0 {
        return Err(ExportError::BadSize);
    }
    let mut out = Vec::with_capacity(data.len() / 4);
    for c in data.chunks_exact(4) {
        out.push(f32::from_le_bytes([c[0], c[1], c[2], c[3]]));
    }
    let frame = channels as usize;
    if frame == 0 || out.len() % frame != 0 {
        return Err(ExportError::BadSize);
    }
    Ok((rate, channels, out))
}

pub fn encode_wav_s16(samples: &[i16], rate: u32, channels: u16) -> Result<Vec<u8>, ExportError> {
    if channels == 0 || rate == 0 {
        return Err(ExportError::BadHeader);
    }
    let mut data = Vec::with_capacity(samples.len() * 2);
    for s in samples {
        data.extend_from_slice(&s.to_le_bytes());
    }
    encode_wav(1, 16, rate, channels, &data)
}

/// Clamp to `[-1, 1]`, scale by 32767, round ties to even (Python 3 `round`).
pub fn f64_to_s16(x: f64) -> i16 {
    let y = x.clamp(-1.0, 1.0) * 32767.0;
    y.round_ties_even() as i16
}

fn f32_bytes(samples: &[f32]) -> Vec<u8> {
    let mut data = Vec::with_capacity(samples.len() * 4);
    for s in samples {
        data.extend_from_slice(&s.to_le_bytes());
    }
    data
}

fn encode_wav(
    tag: u16,
    bits: u16,
    rate: u32,
    channels: u16,
    data: &[u8],
) -> Result<Vec<u8>, ExportError> {
    let block = channels as u32 * (bits as u32 / 8);
    if block == 0 || data.len() % block as usize != 0 {
        return Err(ExportError::BadSize);
    }
    let byte_rate = rate * block;
    let mut out = Vec::with_capacity(44 + data.len());
    out.extend_from_slice(b"RIFF");
    let riff_size = (36 + data.len()) as u32;
    out.extend_from_slice(&riff_size.to_le_bytes());
    out.extend_from_slice(b"WAVE");
    out.extend_from_slice(b"fmt ");
    out.extend_from_slice(&16u32.to_le_bytes());
    out.extend_from_slice(&tag.to_le_bytes());
    out.extend_from_slice(&channels.to_le_bytes());
    out.extend_from_slice(&rate.to_le_bytes());
    out.extend_from_slice(&byte_rate.to_le_bytes());
    out.extend_from_slice(&(block as u16).to_le_bytes());
    out.extend_from_slice(&bits.to_le_bytes());
    out.extend_from_slice(b"data");
    out.extend_from_slice(&(data.len() as u32).to_le_bytes());
    out.extend_from_slice(data);
    Ok(out)
}

fn decode_wav(bytes: &[u8]) -> Result<(u16, u16, u32, u16, &[u8]), ExportError> {
    if bytes.len() < 44 {
        return Err(ExportError::Truncated);
    }
    if &bytes[0..4] != b"RIFF" || &bytes[8..12] != b"WAVE" {
        return Err(ExportError::BadMagic);
    }
    let riff_size = u32::from_le_bytes(bytes[4..8].try_into().unwrap()) as usize;
    if riff_size > bytes.len().saturating_sub(8) {
        return Err(ExportError::BadSize);
    }
    if &bytes[12..16] != b"fmt " {
        return Err(ExportError::BadHeader);
    }
    let fmt_size = u32::from_le_bytes(bytes[16..20].try_into().unwrap());
    if fmt_size < 16 || 20 + fmt_size as usize > bytes.len() {
        return Err(ExportError::Truncated);
    }
    let tag = u16::from_le_bytes(bytes[20..22].try_into().unwrap());
    let channels = u16::from_le_bytes(bytes[22..24].try_into().unwrap());
    let rate = u32::from_le_bytes(bytes[24..28].try_into().unwrap());
    let bits = u16::from_le_bytes(bytes[34..36].try_into().unwrap());
    if channels == 0 || rate == 0 {
        return Err(ExportError::BadHeader);
    }
    let data_at = 20 + fmt_size as usize;
    if data_at + 8 > bytes.len() || &bytes[data_at..data_at + 4] != b"data" {
        return Err(ExportError::BadHeader);
    }
    let data_size =
        u32::from_le_bytes(bytes[data_at + 4..data_at + 8].try_into().unwrap()) as usize;
    let data_off = data_at + 8;
    if data_off + data_size > bytes.len() {
        return Err(ExportError::Truncated);
    }
    let frame = channels as usize * (bits as usize / 8);
    if frame == 0 || data_size % frame != 0 {
        return Err(ExportError::BadSize);
    }
    Ok((
        tag,
        bits,
        rate,
        channels,
        &bytes[data_off..data_off + data_size],
    ))
}

pub fn encode_ppm(frame: &Frame) -> Vec<u8> {
    let mut v = format!("P6\n{} {}\n255\n", frame.width, frame.height).into_bytes();
    v.extend_from_slice(&frame.rgb);
    v
}

pub fn encode_image_ppm(image: &Image) -> Vec<u8> {
    let mut v = format!("P6\n{} {}\n255\n", image.width, image.height).into_bytes();
    v.extend_from_slice(&image.rgb);
    v
}

pub fn decode_ppm(bytes: &[u8]) -> Result<Image, ExportError> {
    if bytes.len() < 8 || &bytes[0..3] != b"P6\n" {
        return Err(ExportError::BadMagic);
    }
    let rest = &bytes[3..];
    let nl = rest
        .iter()
        .position(|b| *b == b'\n')
        .ok_or(ExportError::Truncated)?;
    let dims = std::str::from_utf8(&rest[..nl]).map_err(|_| ExportError::BadHeader)?;
    let mut d = dims.split(' ');
    let w: u32 = d
        .next()
        .ok_or(ExportError::BadHeader)?
        .parse()
        .map_err(|_| ExportError::BadHeader)?;
    let h: u32 = d
        .next()
        .ok_or(ExportError::BadHeader)?
        .parse()
        .map_err(|_| ExportError::BadHeader)?;
    if d.next().is_some() || w == 0 || h == 0 {
        return Err(ExportError::BadSize);
    }
    let after = &rest[nl + 1..];
    let nl2 = after
        .iter()
        .position(|b| *b == b'\n')
        .ok_or(ExportError::Truncated)?;
    if &after[..nl2] != b"255" {
        return Err(ExportError::BadHeader);
    }
    let data = &after[nl2 + 1..];
    let need = (w as usize)
        .checked_mul(h as usize)
        .and_then(|n| n.checked_mul(3))
        .ok_or(ExportError::Limits)?;
    if data.len() < need {
        return Err(ExportError::Truncated);
    }
    if data.len() != need {
        return Err(ExportError::BadSize);
    }
    Ok(Image {
        width: w,
        height: h,
        rgb: data.to_vec(),
    })
}
