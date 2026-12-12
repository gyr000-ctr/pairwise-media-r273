# -*- coding: utf-8 -*-
"""Adjacent pair merge over a chunked video byte flow.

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

Adjacent merge (six counters)
-----------------------------
Only kept frames without bit2 carry energy blocks; the body of such a frame is
a run of little endian signed 16 bit blocks and a trailing odd byte, when
present, is ignored.  Frames with bit2 are consumed and ignored.  Inside one
frame, neighbouring blocks are taken two at a time (block i with block i + 1,
for i stepping by one) and never across a frame boundary.  For each such pair
lo and hi are the smaller and the larger signed value; pairs grows by one,
sum_lo adds (lo & 0xFFFF), widest keeps the largest hi - lo, and drops grows by
one when the earlier block is greater than the later one.  digest starts at
0x9E3779B97F4A7C15 and for every pair does
h = (h * 1000003 + (((hi & 0xFFFF) << 16) | (lo & 0xFFFF)))
& 0xFFFFFFFFFFFFFFFF.

Result tuple: (video_frames, pairs, drops, sum_lo, widest, digest).

The stream arrives in chunks of arbitrary size, so a frame may be split
anywhere; how the stream is split must not change the result.
"""


class PairMerger:
    def __init__(self):
        raise NotImplementedError

    def feed(self, chunk):
        raise NotImplementedError

    def finish(self):
        raise NotImplementedError
