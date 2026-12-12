"""Seed corpus for q25_py_pcm_probe.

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


def _pcm(rnd, n):
    vals = []
    for _ in range(n):
        r = rnd.randrange(100)
        if r < 9:
            vals.append(0)
        elif r < 13:
            vals.append(rnd.choice((30000, 32767, -32768, -31000, 29999)))
        else:
            vals.append(rnd.randrange(-22000, 22000))
    return struct.pack("<%dh" % n, *vals)


def _build(rnd, nframes, aseq0=0):
    out = []
    aseq = aseq0
    at = 0
    for i in range(nframes):
        if i % 5 == 4:
            body = rnd.randbytes(rnd.randrange(60, 380))
            out.append(("v", _frame(aseq, at, body, 0x02 if i % 9 == 8 else 0,
                                    rnd.choice((0, 0, 2)))))
        else:
            if i and i % 31 == 12:
                aseq = (aseq + rnd.choice((1, 4))) & 0xFFFF
            n = rnd.randrange(40, 320)
            body = _pcm(rnd, n)
            tag = b"G" * rnd.randrange(1, 3) if i % 11 == 0 else b""
            out.append(("a", _frame(aseq, at, body, 0x04 | (0x01 if tag else 0),
                                    rnd.choice((0, 0, 1, 3)), tag)))
            aseq = (aseq + 1) & 0xFFFF
            at = (at + n) & 0xFFFF
    return out


def _flatten(frames):
    return b"".join(f for _k, f in frames)


def _attacked(rnd, nframes):
    frames = _build(rnd, nframes)
    for idx, kind, frame in (
            (4, "len-vs-body", _frame(900, 0, _pcm(rnd, 90), 0x04, body_len=193)),
            (12, "short-head", _frame(901, 0, _pcm(rnd, 50), 0x04, sub_len=10)),
            (20, "tag-vs-align",
             _frame(902, 0, _pcm(rnd, 70), 0x04, align=0, align_field=1)),
            (28, "forged-crc",
             _frame(903, 0, rnd.randbytes(180), 0x04, crc=0x2C8F)),
            (36, "declared-under-min",
             _frame(904, 0, _pcm(rnd, 40), 0x04, total=11)),
            (44, "tag-nibble-set",
             _frame(905, 0, _pcm(rnd, 60), 0x04, tag_field=3)),
    ):
        frames.insert(min(idx, len(frames)), (kind, frame))
    return frames


def streams():
    rnd = random.Random(20261217)
    out = [("empty", b"")]
    out.append(("clean", _flatten(_build(rnd, 280))))
    out.append(("seq-wrap", _flatten(_build(rnd, 140, aseq0=65500))))
    out.append(("attacked", _flatten(_attacked(rnd, 180))))
    out.append(("video-only",
                _flatten([p for p in _build(rnd, 100) if p[0] == "v"])))
    quiet = [("a", _frame(i, i, struct.pack("<8h", *([0] * 8)), 0x04))
             for i in range(30)]
    out.append(("digital-silence", _flatten(quiet)))
    edge = [
        _frame(0, 0, b"", flags=0x04),                          # no samples
        _frame(1, 1, b"\x11", flags=0x04),                      # odd byte only
        _frame(2, 2, struct.pack("<3h", 100, 0, -30000), 0x04),  # clipped
        _frame(3, 3, b"", flags=0x05, tag=b"", align=2),        # empty tag
        _frame(4, 4, rnd.randbytes(65515), 0x04),               # largest body
        _frame(5, 5, _pcm(rnd, 3), 0x02),                       # video frame
    ]
    out.append(("edge-classes", b"".join(edge)))
    out.append(("truncated", _flatten(_build(rnd, 40))[:-3]))
    return out


def timing():
    rnd = random.Random(9911)
    return _flatten(_build(rnd, 260))
