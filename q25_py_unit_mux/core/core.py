# -*- coding: utf-8 -*-
"""Media unit reassembly over a chunked fixed-grid packet flow.

Wire contract (fixture)
-----------------------
A byte stream is a run of 256 byte packets:

    [0]        magic 0x5A
    [1]        bit7 unit start, bits 3..6 must be 0, bits 0..2 stream id (0..7)
    [2]        low nibble continuity counter; high nibble must be 0
    [3]        extension length 0..24
    [4:6]      declared payload byte count, must be 248 - extension length
    [6:6+ext]  extension bytes
    [6+ext:254] payload, zero filled
    [254:256]  CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no
               final xor) over bytes [1:254], little endian

A packet whose magic byte is missing moves the reader one byte on and counts
as a resync.  A packet with the right magic is consumed whole: it counts as bad
and is dropped when any other header field is out of range, when the declared
payload count contradicts the extension length, or when the crc does not match.

Media units
-----------
One media unit at a time is open per stream id.  On a unit start packet the
payload begins with a six byte unit header: b"MU", a kind byte, a header length
byte and a declared unit length (two bytes).  The declared unit length counts
the unit header bytes plus the data, and it must not be smaller than the header
length; a start packet carrying an unusable unit header is dropped.  Opening a
unit drops the unit still open on that stream (it counts as aborted); an open
unit is also dropped when a packet of its stream is bad or when a continuity
counter does not advance by one.  Payload bytes belong to the open unit until
the declared length has been delivered; the rest of the packet is ignored.

Result tuple: (packets_ok, packets_bad, resyncs, units_done, units_aborted,
digest).  digest starts at 0x9E3779B97F4A7C15 and for every completed unit does
h = (h * 1000003 + ((kind << 32) | (header_len << 24) | declared))
& 0xFFFFFFFFFFFFFFFF.

The stream arrives in chunks of arbitrary size, so a packet may be split
anywhere; how the stream is split must not change the result.
"""


class UnitMuxer:
    def __init__(self):
        raise NotImplementedError

    def feed(self, chunk):
        raise NotImplementedError

    def finish(self):
        raise NotImplementedError
