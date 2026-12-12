# -*- coding: utf-8 -*-
"""Pair ledger over a chunked two-stream media byte flow.

Wire contract (fixture)
-----------------------
A byte stream is a run of frames.  Little endian; the frame header is 16 bytes:

    [0:2]   magic b"MS"
    [2:4]   total      whole frame length in bytes, header included
    [4:6]   body_len
    [6]     sub_len    declared header size, must be 12
    [7]     flags      bit0 optional tag present, bit1 keyframe, bit2 audio
                       stream, bit3 must be 0, bits 4..7 the tag byte count
    [8]     align      0..3; when non-zero the frame length is padded up to a
                       multiple of 4*align
    [9]     reserved   must be 0
    [10:12] seq        per-stream sequence counter, wraps at 65536
    [12:14] ticks      per-stream media ticks, wraps at 65536
    [14:16] crc        CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no
                       reflection, no final xor) over the body
    [16:16+body_len] body, then the tag bytes, then zero padding.

A candidate frame is plausible when the magic matches, 16 <= total <= 65535,
sub_len is 12, reserved is 0, bit3 of the flags is clear, the tag count is 0
unless bit0 is set, align is at most 3, and total equals
16 + body_len + tag_count + pad with
pad = (-(16 + body_len + tag_count)) % (4*align) when align is non-zero.
A plausible frame is kept only when its crc matches; it is consumed whole
either way.  A non-plausible candidate moves the reader one byte on and the
skipped bytes are dropped silently.

Ledger (six counters)
---------------------
A kept frame belongs to the audio stream when bit2 is set, else to the video
stream.  For every kept frame, delta is 0xFFFF when it is the first kept frame
of its stream; otherwise delta = (seq - previous seq) & 0xFFFF of that stream
and the tick span (ticks - previous ticks) & 0xFFFF is added to span.  A delta
other than 1 counts as a gap, and a gap with 2 <= delta <= 100 adds
delta - 1 to lost.  digest starts at 0x9E3779B97F4A7C15 and for every kept
frame does
h = (h * 1000003 + ((seq << 32) | (ticks << 16) | delta)) & 0xFFFFFFFFFFFFFFFF.

Result tuple: (audio_frames, video_frames, gaps, lost, span, digest).

The stream arrives in chunks of arbitrary size, so a frame may be split
anywhere; how the stream is split must not change the result.
"""


class PairLedger:
    def __init__(self):
        raise NotImplementedError

    def feed(self, chunk):
        raise NotImplementedError

    def finish(self):
        raise NotImplementedError
