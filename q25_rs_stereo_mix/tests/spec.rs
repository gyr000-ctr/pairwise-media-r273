//! Behaviour, budget and throughput checks for the stereo mixdown.
//!
//! The corpus is generated here with a fixed pseudo random stream, so the
//! expected output is derived from the same contract by an independent byte at
//! a time reader.

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;
use std::time::Instant;

use q25_rs_stereo_mix::{mix, Mixed, HEADER};

// ---------------------------------------------------------------------------
// allocation accounting, per thread
// ---------------------------------------------------------------------------
struct Counter;

thread_local! {
    static REC: Cell<bool> = const { Cell::new(false) };
    static LIVE: Cell<u64> = const { Cell::new(0) };
    static PEAK: Cell<u64> = const { Cell::new(0) };
}

fn recording() -> bool {
    REC.try_with(|c| c.get()).unwrap_or(false)
}

unsafe impl GlobalAlloc for Counter {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let p = System.alloc(layout);
        if !p.is_null() && recording() {
            let size = layout.size() as u64;
            let live = LIVE.with(|c| {
                let v = c.get() + size;
                c.set(v);
                v
            });
            PEAK.with(|c| {
                if live > c.get() {
                    c.set(live);
                }
            });
        }
        p
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        System.dealloc(ptr, layout);
        if recording() {
            LIVE.with(|c| c.set(c.get().saturating_sub(layout.size() as u64)));
        }
    }
}

#[global_allocator]
static ALLOC: Counter = Counter;

fn peak_alloc<F: FnOnce()>(f: F) -> u64 {
    LIVE.with(|c| c.set(0));
    PEAK.with(|c| c.set(0));
    REC.with(|c| c.set(true));
    f();
    REC.with(|c| c.set(false));
    PEAK.with(|c| c.get())
}

// ---------------------------------------------------------------------------
// corpus
// ---------------------------------------------------------------------------
struct Lcg(u64);

impl Lcg {
    fn new(seed: u64) -> Lcg {
        Lcg(seed ^ 0x2026_1216_0000_0003)
    }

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

fn table() -> [u16; 256] {
    let mut t = [0u16; 256];
    for i in 0..256 {
        let mut c = (i as u16) << 8;
        for _ in 0..8 {
            c = if c & 0x8000 != 0 {
                (c << 1) ^ 0x1021
            } else {
                c << 1
            };
        }
        t[i] = c;
    }
    t
}

fn crc16(data: &[u8]) -> u16 {
    let t = table();
    let mut c: u16 = 0xFFFF;
    for &b in data {
        c = (c << 8) ^ t[(((c >> 8) as u8) ^ b) as usize];
    }
    c
}

#[allow(clippy::too_many_arguments)]
fn put(
    out: &mut Vec<u8>,
    seq: u16,
    ticks: u16,
    body: &[u8],
    flags: u8,
    align: u8,
    tag: &[u8],
) -> usize {
    let pad = if align == 0 {
        0
    } else {
        let m = 4 * align as usize;
        (m - (HEADER + body.len() + tag.len()) % m) % m
    };
    let total = HEADER + body.len() + tag.len() + pad;
    out.push(b'M');
    out.push(b'S');
    out.extend_from_slice(&(total as u16).to_le_bytes());
    out.extend_from_slice(&(body.len() as u16).to_le_bytes());
    out.push(12);
    out.push((flags & 0x0F) | ((tag.len() as u8) << 4));
    out.push(align);
    out.push(0);
    out.extend_from_slice(&seq.to_le_bytes());
    out.extend_from_slice(&ticks.to_le_bytes());
    out.extend_from_slice(&crc16(body).to_le_bytes());
    out.extend_from_slice(body);
    out.extend_from_slice(tag);
    for _ in 0..pad {
        out.push(0);
    }
    total
}

fn corpus(frames: usize, seed: u64) -> (Vec<u8>, Vec<(usize, usize)>) {
    let mut lcg = Lcg::new(seed);
    let mut out = Vec::new();
    let mut spans = Vec::new();
    let mut ticks = 0u16;
    for i in 0..frames {
        let pairs = 20 + lcg.below(180) as usize;
        let mut body = Vec::with_capacity(pairs * 4);
        let base = lcg.below(20000) as i32 - 10000;
        for k in 0..pairs {
            let left = (base + (k as i32 * 7 - 400).clamp(-12000, 12000)) as i16;
            let right = (base - (k as i32 * 5 - 300).clamp(-12000, 12000)) as i16;
            body.extend_from_slice(&left.to_le_bytes());
            body.extend_from_slice(&right.to_le_bytes());
        }
        let tagbuf = [(40 + lcg.below(60)) as u8];
        let gain_tag: &[u8] = if i % 6 == 0 { &tagbuf } else { b"" };
        let mut flags = 0x04u8;
        if !gain_tag.is_empty() {
            flags |= 0x01;
        }
        let align = (i % 4) as u8;
        let total = put(&mut out, i as u16, ticks, &body, flags, align, gain_tag);
        spans.push((out.len() - total, total));
        ticks = ticks.wrapping_add(33);
    }
    (out, spans)
}

fn edge_corpus() -> Vec<u8> {
    let mut out = Vec::new();
    put(&mut out, 0, 0, b"", 0x04, 0, b"");
    put(&mut out, 1, 0, b"\x7f\x00\x80", 0x04, 0, b"");
    put(&mut out, 2, 0, &vec![0x5Au8; 65515], 0x04, 0, b"");
    put(&mut out, 3, 0, &[0x11, 0x22, 0x33, 0x44], 0x04, 2, &[0x40]);
    put(&mut out, 4, 0, &[0x00, 0x80, 0x00, 0x80], 0x01, 1, b"");
    out
}

fn damaged_corpus() -> Vec<u8> {
    let (mut buf, spans) = corpus(70, 424243);
    if spans.len() > 20 {
        // declared header shorter than the smallest one
        buf[spans[3].0 + 6] = 8;
        // body length that contradicts the frame length
        let at = spans[8].0;
        buf[at + 4] = buf[at + 4].wrapping_add(9);
        // alignment word that the padding does not satisfy
        buf[spans[12].0 + 8] = 3;
        // forged checksum
        buf[spans[16].0 + 14] ^= 0xFF;
        // declared length below the smallest header
        let at = spans[18].0;
        buf[at + 2] = 6;
        buf[at + 3] = 0;
    }
    buf
}

// ---------------------------------------------------------------------------
// independent reference reader: byte at a time, bitwise checksum
// ---------------------------------------------------------------------------
fn naive(src: &[u8]) -> (Mixed, Vec<i16>) {
    let n = src.len();
    let mut out: Vec<i16> = Vec::new();
    let mut pos = 0usize;
    let mut m = Mixed {
        frames: 0,
        pairs: 0,
        clipped: 0,
        peak: 0,
        digest: 0x9E37_79B9_7F4A_7C15,
        dropped: 0,
        resynced: 0,
    };
    let mut head = [0u8; HEADER];
    let mut body: Vec<u8> = Vec::new();
    while pos + HEADER <= n {
        if src[pos] != b'M' {
            pos += 1;
            m.resynced += 1;
            continue;
        }
        for k in 0..HEADER {
            head[k] = src[pos + k];
        }
        let total = (head[2] as usize) | ((head[3] as usize) << 8);
        let blen = (head[4] as usize) | ((head[5] as usize) << 8);
        let flags = head[7];
        let align = head[8] as usize;
        let tlen = (flags >> 4) as usize;
        let pad = if align == 0 || align > 3 {
            0
        } else {
            let modulus = 4 * align;
            (modulus - (HEADER + blen + tlen) % modulus) % modulus
        };
        let ok = head[0] == b'M'
            && head[1] == b'S'
            && total >= HEADER
            && head[6] == 12
            && head[9] == 0
            && flags & 8 == 0
            && align <= 3
            && (flags & 1 != 0 || tlen == 0)
            && total == HEADER + blen + tlen + pad
            && pos + total <= n;
        if !ok {
            pos += 1;
            m.resynced += 1;
            continue;
        }
        body.clear();
        for k in 0..blen {
            body.push(src[pos + HEADER + k]);
        }
        let mut c: u16 = 0xFFFF;
        for &b in body.iter() {
            c ^= (b as u16) << 8;
            for _ in 0..8 {
                c = if c & 0x8000 != 0 {
                    (c << 1) ^ 0x1021
                } else {
                    c << 1
                };
            }
        }
        let want = (head[14] as u16) | ((head[15] as u16) << 8);
        if c != want {
            m.dropped += 1;
            pos += total;
            continue;
        }
        if flags & 4 != 0 {
            m.frames += 1;
            let gain = if flags & 1 != 0 {
                src[pos + HEADER + blen] as i32
            } else {
                64
            };
            let mut k = 0usize;
            while k + 3 < blen {
                let l = i16::from_le_bytes([body[k], body[k + 1]]) as i32;
                let r = i16::from_le_bytes([body[k + 2], body[k + 3]]) as i32;
                let raw = ((l + r) * gain) >> 7;
                let mut v = raw;
                if v > 32767 {
                    v = 32767;
                    m.clipped += 1;
                } else if v < -32768 {
                    v = -32768;
                    m.clipped += 1;
                }
                let sv = v as i16;
                let mag = (sv as i32).unsigned_abs();
                if mag > m.peak {
                    m.peak = mag;
                }
                m.digest = m
                    .digest
                    .wrapping_mul(1_000_003)
                    .wrapping_add((sv as u16) as u64);
                out.push(sv);
                m.pairs += 1;
                k += 4;
            }
        }
        pos += total;
    }
    (m, out)
}

fn run(src: &[u8]) -> (Mixed, Vec<i16>) {
    let mut dst: Vec<i16> = Vec::with_capacity(src.len() / 4 + 64);
    let stats = mix(src, &mut dst);
    (stats, dst)
}

fn shards(src: &[u8], count: usize) -> Vec<Vec<u8>> {
    let step = src.len() / count;
    (0..count)
        .map(|i| {
            let end = if i == count - 1 {
                src.len()
            } else {
                (i + 1) * step
            };
            src[i * step..end].to_vec()
        })
        .collect()
}

// ---------------------------------------------------------------------------
// tests
// ---------------------------------------------------------------------------
#[test]
fn matches_the_reference_reader() {
    let (src, _spans) = corpus(240, 7);
    let (want, want_bytes) = naive(&src);
    let (got, got_bytes) = run(&src);
    assert_eq!(got, want, "counters differ: {:?} vs {:?}", got, want);
    assert_eq!(got_bytes, want_bytes, "sample sequence differs");

    let edge = edge_corpus();
    let (want, want_bytes) = naive(&edge);
    let (got, got_bytes) = run(&edge);
    assert_eq!(got, want, "edge counters differ");
    assert_eq!(got_bytes, want_bytes, "edge output differs");

    let head = shards(&edge, 3);
    for part in head {
        let (want, want_bytes) = naive(&part);
        let (got, got_bytes) = run(&part);
        assert_eq!(got, want);
        assert_eq!(got_bytes, want_bytes);
    }
}

#[test]
fn eats_malformed_frames_and_carries_on() {
    let bad = damaged_corpus();
    let (want, want_bytes) = naive(&bad);
    let (got, got_bytes) = run(&bad);
    assert_eq!(got, want, "damaged counters differ");
    assert_eq!(got_bytes, want_bytes, "damaged output differs");
    assert!(got.resynced > 0, "the damaged buffer must force resyncs");
    assert!(got.dropped > 0, "the damaged buffer must drop frames");

    // a second pass over a clean buffer still works after the damage
    let (src, _spans) = corpus(120, 11);
    let (want, want_bytes) = naive(&src);
    let (got, got_bytes) = run(&src);
    assert_eq!(got, want);
    assert_eq!(got_bytes, want_bytes);

    // and a buffer of pure garbage does not panic and keeps nothing
    let junk = vec![0x13u8; 4096];
    let (got, bytes) = run(&junk);
    assert_eq!(got.frames, 0);
    assert!(bytes.is_empty());
}

#[test]
fn stays_within_the_small_budget() {
    let (src, _spans) = corpus(600, 19);
    let mut dst: Vec<i16> = Vec::with_capacity(src.len() / 4 + 64);
    dst.clear();
    let peak = peak_alloc(|| {
        let stats = mix(&src, &mut dst);
        assert!(stats.frames > 0);
    });
    assert!(
        peak <= 24 * 1024,
        "peak heap {} bytes is over the small budget",
        peak
    );
}

#[test]
fn meets_the_throughput_tiers() {
    let (src, _spans) = corpus(6000, 23);
    let mut dst: Vec<i16> = Vec::with_capacity(src.len() / 4 + 64);

    let mut fast = f64::MAX;
    for _ in 0..3 {
        let t0 = Instant::now();
        let stats = mix(&src, &mut dst);
        let dt = t0.elapsed().as_secs_f64();
        assert!(stats.frames > 0);
        if dt < fast {
            fast = dt;
        }
    }

    let mut slow = f64::MAX;
    for _ in 0..2 {
        let t0 = Instant::now();
        let (_stats, _bytes) = naive(&src);
        let dt = t0.elapsed().as_secs_f64();
        if dt < slow {
            slow = dt;
        }
    }

    let ratio = slow / fast;
    println!(
        "mix {:.2} GB/s, reference {:.2} GB/s, ratio {:.1}x",
        src.len() as f64 / fast / 1e9,
        src.len() as f64 / slow / 1e9,
        ratio
    );

    let peak = {
        let mut probe: Vec<i16> = Vec::with_capacity(src.len() / 4 + 64);
        probe.clear();
        peak_alloc(|| {
            mix(&src, &mut probe);
        })
    };
    if peak <= 24 * 1024 {
        assert!(
            ratio >= 3.0,
            "small budget tier needs 3x of the reference, got {:.1}x",
            ratio
        );
    } else if peak <= 192 * 1024 {
        assert!(
            ratio >= 6.0,
            "relaxed budget tier needs 6x of the reference, got {:.1}x",
            ratio
        );
    } else {
        panic!("peak heap {} bytes is over every budget", peak);
    }
}

#[test]
fn eight_shards_agree_with_sequential() {
    let (src, _spans) = corpus(400, 29);
    let parts = shards(&src, 8);
    let sequential: Vec<(Mixed, Vec<i16>)> = parts.iter().map(|s| run(s)).collect();
    let handles: Vec<_> = parts
        .into_iter()
        .map(|s| std::thread::spawn(move || run(&s)))
        .collect();
    for (i, h) in handles.into_iter().enumerate() {
        let got = h.join().expect("worker panicked");
        assert_eq!(got.0, sequential[i].0, "shard {} counters", i);
        assert_eq!(got.1, sequential[i].1, "shard {} samples", i);
    }
}
