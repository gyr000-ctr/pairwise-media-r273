# -*- coding: utf-8 -*-
"""Straightforward materialising ledger reader; timing denominator only."""
import time

HDR = 16
M64 = (1 << 64) - 1
INIT = 0x9E3779B97F4A7C15


def timeit(fn, repeat):
    best = 1e9
    for _ in range(repeat):
        t0 = time.perf_counter()
        fn()
        dt = time.perf_counter() - t0
        if dt < best:
            best = dt
    return best


def _crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def _frames(stream):
    n = len(stream)
    pos = 0
    out = []
    while pos + HDR <= n:
        head = stream[pos:pos + HDR]
        total = head[2] | (head[3] << 8)
        blen = head[4] | (head[5] << 8)
        flags = head[7]
        align = head[8]
        tlen = flags >> 4
        pad = (-(HDR + blen + tlen)) % (4 * align) if align else 0
        ok = (head[0:2] == b"MS" and total >= HDR and head[6] == 12
              and head[9] == 0 and not (flags & 8) and align <= 3
              and ((flags & 1) or not tlen)
              and total == HDR + blen + tlen + pad and pos + total <= n)
        if not ok:
            pos += 1
            continue
        body = stream[pos + HDR:pos + HDR + blen]
        if _crc16(body) != (head[14] | (head[15] << 8)):
            pos += total
            continue
        out.append((head[10] | (head[11] << 8), head[12] | (head[13] << 8),
                    flags))
        pos += total
    return out


def naive(stream):
    audio = video = gaps = lost = span = 0
    h = INIT
    prev = {}
    for seq, ticks, flags in _frames(stream):
        if flags & 4:
            audio += 1
            key = 1
        else:
            video += 1
            key = 0
        p = prev.get(key)
        if p is None:
            delta = 0xFFFF
        else:
            delta = (seq - p[0]) & 0xFFFF
            if delta != 1:
                gaps += 1
                if 2 <= delta <= 100:
                    lost += delta - 1
            span += (ticks - p[1]) & 0xFFFF
        prev[key] = (seq, ticks)
        h = (h * 1000003 + ((seq << 32) | (ticks << 16) | delta)) & M64
    return (audio, video, gaps, lost, span, h)
