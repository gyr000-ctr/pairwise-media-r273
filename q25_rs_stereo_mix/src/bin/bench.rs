//! Throughput and residency of the stereo mixdown.

use std::time::Instant;

use q25_rs_stereo_mix::{mix, HEADER};

struct Lcg(u64);

impl Lcg {
    fn next(&mut self) -> u64 {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        self.0 ^ (self.0 >> 33)
    }

    fn below(&mut self, n: u32) -> u32 {
        ((self.next() >> 33) as u32) % n
    }
}

fn crc16(data: &[u8]) -> u16 {
    let mut c: u16 = 0xFFFF;
    for &b in data {
        c ^= (b as u16) << 8;
        for _ in 0..8 {
            c = if c & 0x8000 != 0 {
                (c << 1) ^ 0x1021
            } else {
                c << 1
            };
        }
    }
    c
}

fn corpus(frames: usize) -> Vec<u8> {
    let mut lcg = Lcg(0x5151_3A3A);
    let mut out = Vec::new();
    let mut ticks = 0u16;
    for i in 0..frames {
        let pairs = 40 + lcg.below(240) as usize;
        let mut body = Vec::with_capacity(pairs * 4);
        for _ in 0..pairs {
            let left = (lcg.below(60000) as i32 - 30000) as i16;
            let right = (lcg.below(60000) as i32 - 30000) as i16;
            body.extend_from_slice(&left.to_le_bytes());
            body.extend_from_slice(&right.to_le_bytes());
        }
        let tag: [u8; 1] = [(48 + lcg.below(40)) as u8];
        let mut flags = 0x04u8;
        if i % 5 != 0 {
            flags |= 0x01;
        }
        let align = (i % 4) as u8;
        let tag_slice: &[u8] = if flags & 1 != 0 { &tag } else { b"" };
        let pad = if align == 0 {
            0
        } else {
            let m = 4 * align as usize;
            (m - (HEADER + body.len() + tag_slice.len()) % m) % m
        };
        let total = HEADER + body.len() + tag_slice.len() + pad;
        out.push(b'M');
        out.push(b'S');
        out.extend_from_slice(&(total as u16).to_le_bytes());
        out.extend_from_slice(&(body.len() as u16).to_le_bytes());
        out.push(12);
        out.push((flags & 0x0F) | ((tag_slice.len() as u8) << 4));
        out.push(align);
        out.push(0);
        out.extend_from_slice(&(i as u16).to_le_bytes());
        out.extend_from_slice(&ticks.to_le_bytes());
        out.extend_from_slice(&crc16(&body).to_le_bytes());
        out.extend_from_slice(&body);
        out.extend_from_slice(tag_slice);
        for _ in 0..pad {
            out.push(0);
        }
        ticks = ticks.wrapping_add(33);
    }
    out
}

fn main() {
    let src = corpus(9000);
    let mut dst: Vec<i16> = Vec::with_capacity(src.len() / 4 + 64);
    let t0 = Instant::now();
    let stats = mix(&src, &mut dst);
    let dt = t0.elapsed().as_secs_f64();
    assert_eq!(stats.pairs as usize, dst.len());
    println!(
        "bytes={} seconds={:.4} GB/s={:.2} frames={} pairs={} clipped={} peak={} digest={} dropped={} resynced={}",
        src.len(),
        dt,
        src.len() as f64 / dt / 1e9,
        stats.frames,
        stats.pairs,
        stats.clipped,
        stats.peak,
        stats.digest,
        stats.dropped,
        stats.resynced
    );
}
