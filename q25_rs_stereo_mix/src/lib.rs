//! Stereo mixdown over a chunked media byte flow.
//!
//! Wire contract (fixture)
//! -----------------------
//! A byte stream is a run of frames.  Little endian; the frame header is 16
//! bytes:
//!
//! ```text
//!   [0:2]   magic b"MS"
//!   [2:4]   total      whole frame length in bytes, header included
//!   [4:6]   body_len
//!   [6]     sub_len    declared header size, must be 12
//!   [7]     flags      bit0 optional tag present, bit1 keyframe, bit2 audio
//!                      stream, bit3 must be 0, bits 4..7 the tag byte count
//!   [8]     align      0..3; when non-zero the frame length is padded up to a
//!                      multiple of 4*align
//!   [9]     reserved   must be 0
//!   [10:12] seq        per-stream sequence counter, wraps at 65536
//!   [12:14] ticks      per-stream media ticks, wraps at 65536
//!   [14:16] crc        CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no
//!                      reflection, no final xor) over the body
//!   [16:16+body_len] body, then the tag bytes, then zero padding
//! ```
//!
//! A candidate frame is plausible when the magic matches, total is between 16
//! and 65535, sub_len is 12, reserved is 0, bit3 of the flags is clear, the tag
//! count is 0 unless bit0 is set, align is at most 3, and total equals
//! 16 + body_len + tag_count + pad with
//! pad = (-(16 + body_len + tag_count)) % (4*align) when align is non-zero.
//! A plausible frame is kept only when its checksum matches; it is consumed
//! whole either way.  A non-plausible candidate moves the reader one byte on
//! and the skipped bytes are dropped silently.
//!
//! Mixdown
//! -------
//! Only kept frames with bit2 set carry samples; the body of such a frame is a
//! run of little endian signed 16 bit samples taken as (left, right) pairs, and
//! a trailing partial pair is ignored.  Frames without bit2 are consumed and
//! ignored.  The gain of a frame is its first tag byte when bit0 is set and 64
//! otherwise.  For every pair
//!
//! ```text
//!   mixed = ((left + right) * gain) >> 7
//! ```
//!
//! is computed with a 32 bit signed intermediate, saturated into the signed 16
//! bit range and appended to `dst` in the order the pairs appear.  `frames`
//! counts the mixed frames, `pairs` the appended samples, `clipped` the
//! saturating clamps, `peak` the largest magnitude appended, `dropped` the
//! plausible frames rejected by the checksum and `resynced` the single byte
//! steps.  `digest` starts at 0x9E3779B97F4A7C15 and for every appended sample
//! does
//!
//! ```text
//!   digest = digest * 1000003 + (sample as u16)
//! ```
//!
//! with wrapping 64 bit arithmetic.  `dst` is cleared first and must hold the
//! appended samples when `mix` returns.
//!
//! The stream arrives in chunks of arbitrary size, so a frame may be split
//! anywhere; how the stream is split must not change the result.

pub const HEADER: usize = 16;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Mixed {
    pub frames: u32,
    pub pairs: u64,
    pub clipped: u64,
    pub peak: u32,
    pub digest: u64,
    pub dropped: u32,
    pub resynced: u64,
}

pub fn mix(src: &[u8], dst: &mut Vec<i16>) -> Mixed {
    todo!()
}
