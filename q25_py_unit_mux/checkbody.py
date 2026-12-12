# -*- coding: utf-8 -*-
"""Straightforward materialising packet reader; timing denominator only."""
import time

PKT = 256
EXT_MAX = 24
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


def naive(stream):
    n = len(stream)
    pos = 0
    good = []
    bad = 0
    resync = 0
    while pos + PKT <= n:
        if stream[pos] != 0x5A:
            pos += 1
            resync += 1
            continue
        b = stream[pos:pos + PKT]
        ext = b[3]
        plen = b[4] | (b[5] << 8)
        if ((b[1] & 0x78) or (b[2] & 0xF0) or ext > EXT_MAX
                or plen != 248 - ext):
            bad += 1
            pos += PKT
            continue
        if _crc16(b[1:254]) != (b[254] | (b[255] << 8)):
            bad += 1
            pos += PKT
            continue
        good.append(b)
        pos += PKT
    ok = len(good)
    done = aborted = 0
    h = INIT
    cc = {}
    unit = {}
    for b in good:
        sid = b[1] & 0x07
        prev = cc.get(sid)
        cc[sid] = b[2] & 0x0F
        if prev is not None and (b[2] & 0x0F) != ((prev + 1) & 0x0F):
            bad += 1
            if unit.pop(sid, None) is not None:
                aborted += 1
            continue
        payload = b[6 + b[3]:254]
        if b[1] & 0x80:
            if len(payload) < 6 or payload[0:2] != b"MU":
                bad += 1
                if unit.pop(sid, None) is not None:
                    aborted += 1
                continue
            kind = payload[2]
            hl = payload[3]
            total = payload[4] | (payload[5] << 8)
            if total < hl:
                bad += 1
                if unit.pop(sid, None) is not None:
                    aborted += 1
                continue
            if unit.pop(sid, None) is not None:
                aborted += 1
            if total == 0:
                done += 1
                h = (h * 1000003 + ((kind << 32) | (hl << 24) | total)) & M64
                continue
            unit[sid] = [kind, hl, total, 0]
            data = payload[6:]
        else:
            data = payload
        st = unit.get(sid)
        if st is None or not data:
            continue
        need = st[2] - st[3]
        if need <= 0:
            continue
        if len(data) >= need:
            st[3] = st[2]
            unit.pop(sid, None)
            done += 1
            h = (h * 1000003
                 + ((st[0] << 32) | (st[1] << 24) | (st[2] & 0xFFFF))) & M64
        else:
            st[3] += len(data)
    return (ok, bad, resync, done, aborted, h)
