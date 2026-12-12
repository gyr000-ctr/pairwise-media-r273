# -*- coding: utf-8 -*-
"""Straightforward materialising merge reader; timing denominator only."""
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


def _bodies(stream):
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
        if not (flags & 4):
            out.append(body)
        pos += total
    return out


def naive(stream):
    video = 0
    pairs = []
    for body in _bodies(stream):
        video += 1
        prev = None
        for k in range(0, len(body) - 1, 2):
            v = int.from_bytes(body[k:k + 2], "little", signed=True)
            if prev is None:
                prev = v
                continue
            if prev <= v:
                pairs.append((prev, v, 0))
            else:
                pairs.append((v, prev, 1))
            prev = v
    count = drops = sum_lo = widest = 0
    for lo, hi, drop in pairs:
        count += 1
        drops += drop
        sum_lo += lo & 0xFFFF
        span = hi - lo
        if span > widest:
            widest = span
    h = INIT
    for lo, hi, _drop in pairs:
        h = (h * 1000003 + (((hi & 0xFFFF) << 16) | (lo & 0xFFFF))) & M64
    return (video, count, drops, sum_lo, widest, h)
