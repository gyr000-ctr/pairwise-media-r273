"""Seed corpus for q25_py_pair_ledger.

The wire contract and the six counters are documented in the package stub;
this module only assembles the seeded byte streams.
"""
import binascii
import random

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


def _build(rnd, nframes, aseq0=0, vseq0=0, at=0, vt=0):
    out = []
    aseq, vseq = aseq0, vseq0
    for i in range(nframes):
        if i % 3 == 2:
            if i and i % 19 == 10:
                vseq = (vseq + rnd.choice((1, 140))) & 0xFFFF
            body = rnd.randbytes(rnd.randrange(40, 700))
            tag = b"V" * rnd.randrange(1, 4) if i % 8 == 5 else b""
            flags = (0x02 if i % 15 == 14 else 0) | (0x01 if tag else 0)
            out.append(("v", _frame(vseq, vt, body, flags,
                                    rnd.choice((0, 0, 2)), tag)))
            vseq = (vseq + 1) & 0xFFFF
            vt = (vt + 40) & 0xFFFF
        else:
            if i and i % 23 == 7:
                aseq = (aseq + rnd.choice((2, 3, 130))) & 0xFFFF
            nsamp = rnd.randrange(30, 260)
            body = rnd.randbytes(2 * nsamp)
            tag = b"A" * rnd.randrange(1, 3) if i % 6 == 0 else b""
            flags = 0x04 | (0x01 if tag else 0)
            out.append(("a", _frame(aseq, at, body, flags,
                                    rnd.choice((0, 0, 1, 3)), tag)))
            aseq = (aseq + 1) & 0xFFFF
            at = (at + nsamp) & 0xFFFF
    return out


def _flatten(frames):
    return b"".join(f for _k, f in frames)


def _attacked(rnd, nframes):
    """Well formed frames with six damaged ones spliced in."""
    frames = _build(rnd, nframes)
    for idx, kind, frame in (
            (5, "len-vs-body", _frame(7, 100, b"\x00" * 200, body_len=213)),
            (13, "short-head", _frame(8, 130, b"\x00" * 120, sub_len=9)),
            (21, "tag-vs-align",
             _frame(9, 160, b"\x00" * 160, align=0, align_field=2)),
            (29, "forged-crc",
             _frame(10, 190, rnd.randbytes(240), crc=0x5A17)),
            (37, "declared-under-min",
             _frame(11, 220, b"\x00" * 80, total=9)),
            (45, "tag-nibble-set",
             _frame(12, 250, b"\x00" * 96, flags=0, tag_field=2)),
    ):
        frames.insert(min(idx, len(frames)), (kind, frame))
    return frames


def streams():
    rnd = random.Random(20261216)
    out = [("empty", b"")]
    out.append(("clean", _flatten(_build(rnd, 260))))
    out.append(("seq-wrap", _flatten(_build(rnd, 150, aseq0=65500,
                                          vseq0=65490, at=65200, vt=60000))))
    out.append(("attacked", _flatten(_attacked(rnd, 170))))
    out.append(("audio-only",
                _flatten([p for p in _build(rnd, 130) if p[0] == "a"])))
    out.append(("video-only",
                _flatten([p for p in _build(rnd, 130) if p[0] == "v"])))
    early = _flatten([p for p in _build(rnd, 60) if p[0] == "v"])
    early += _flatten([p for p in _build(rnd, 60) if p[0] == "a"])
    out.append(("video-before-audio", early))
    edge = [
        _frame(0, 0, b"", flags=0x04),                              # no body
        _frame(1, 7, b"", flags=0x05, tag=b"", align=3),            # empty tag
        _frame(2, 14, rnd.randbytes(65515), flags=0x04),            # largest
        _frame(3, 21, rnd.randbytes(40), flags=0x02, align=1),      # keyframe
        _frame(4, 28, rnd.randbytes(2), flags=0x04, align=2),
    ]
    out.append(("edge-classes", b"".join(edge)))
    out.append(("truncated", _flatten(_build(rnd, 40))[:-5]))
    return out


def timing():
    rnd = random.Random(7717)
    return _flatten(_build(rnd, 330))
