"""Seed corpus for q25_py_pairwise_merge.

The wire contract and the six counters are documented in the package stub;
this module only assembles the seeded byte streams.
"""
import binascii
import random
import struct

HDR = 16


def _frame(seq, ticks, body, flags=0, align=0, tag=b"", **bad):
    blen = bad.get("body_len", len(body))
    tl = bad.get("tag_field", len(tag))
    af = bad.get("align_field", align)
    pad = 0 if not align else (-(HDR + len(body) + len(tag))) % (4 * align)
    total = bad.get("total", HDR + len(body) + len(tag) + pad)
    crc = bad.get("crc", binascii.crc_hqx(body, 0xFFFF))
    fl = (flags & 0x0F) | ((tl & 0x0F) << 4)
    head = bytearray(b"MS")
    head += (total & 0xFFFF).to_bytes(2, "little")
    head += (blen & 0xFFFF).to_bytes(2, "little")
    head += bytes((bad.get("sub_len", 12), fl, af & 0xFF,
                   bad.get("reserved", 0)))
    head += (seq & 0xFFFF).to_bytes(2, "little")
    head += (ticks & 0xFFFF).to_bytes(2, "little")
    head += (crc & 0xFFFF).to_bytes(2, "little")
    return bytes(head) + body + tag + b"\x00" * pad


def _blocks(rnd, n):
    vals = []
    step = rnd.randrange(-3000, 3000)
    cur = rnd.randrange(-20000, 20000)
    for _ in range(n):
        cur += step + rnd.randrange(-400, 400)
        if cur > 32767:
            cur = 32767
        elif cur < -32768:
            cur = -32768
        vals.append(cur)
    return struct.pack("<%dh" % n, *vals)


def _build(rnd, nframes, seq0=0, ticks0=0):
    out = []
    seq = seq0
    ticks = ticks0
    for i in range(nframes):
        n = rnd.randrange(40, 900)
        body = _blocks(rnd, n)
        tag = b"K" * rnd.randrange(1, 4) if i % 7 == 0 else b""
        flags = (0x02 if i % 13 == 12 else 0) | (0x01 if tag else 0)
        out.append((seq, ticks, _frame(seq, ticks, body, flags,
                                       rnd.choice((0, 0, 1, 2, 3)), tag)))
        seq = (seq + 1) & 0xFFFF
        ticks = (ticks + rnd.choice((33, 40, 41))) & 0xFFFF
    return out


def _flatten(frames):
    return b"".join(f for _s, _t, f in frames)


def _attacked(rnd, nframes):
    frames = _build(rnd, nframes)
    for idx, kind, frame in (
            (6, "len-vs-body",
             _frame(700, 0, _blocks(rnd, 120), 0, body_len=255)),
            (15, "short-head",
             _frame(701, 0, _blocks(rnd, 60), 0, sub_len=8)),
            (24, "tag-vs-align",
             _frame(702, 0, _blocks(rnd, 80), 0, align=0, align_field=3)),
            (33, "forged-crc",
             _frame(703, 0, rnd.randbytes(260), 0, crc=0x0BAD)),
            (42, "declared-under-min",
             _frame(704, 0, _blocks(rnd, 40), 0, total=6)),
            (51, "tag-nibble-set",
             _frame(705, 0, _blocks(rnd, 70), 0, tag_field=4)),
    ):
        frames.insert(min(idx, len(frames)), (kind, kind, frame))
    return frames


def streams():
    rnd = random.Random(20261219)
    out = [("empty", b"")]
    out.append(("clean", _flatten(_build(rnd, 240))))
    out.append(("seq-wrap", _flatten(_build(rnd, 130, seq0=65500,
                                           ticks0=65500))))
    out.append(("attacked", _flatten(_attacked(rnd, 160))))
    audio = [("a", _frame(i, i, _blocks(rnd, 30), 0x04)) for i in range(40)]
    out.append(("audio-only", b"".join(f for _k, f in audio)))
    half = [("f", _frame(i, i, _blocks(rnd, 2), 0)) for i in range(40)]
    out.append(("single-block-frames", b"".join(f for _k, f in half)))
    edge = [
        _frame(0, 0, b"", 0),                                # no blocks
        _frame(1, 1, b"\x7f", 0),                            # odd byte only
        _frame(2, 2, struct.pack("<4h", 5, -5, 32767, -32768), 0),
        _frame(3, 3, b"", 0x01, 2, b""),                     # empty tag
        _frame(4, 4, rnd.randbytes(65515), 0),               # largest body
    ]
    out.append(("edge-classes", b"".join(edge)))
    out.append(("truncated", _flatten(_build(rnd, 40))[:-7]))
    return out


def timing():
    rnd = random.Random(3131)
    return _flatten(_build(rnd, 300))
