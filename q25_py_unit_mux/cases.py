"""Seed corpus for q25_py_unit_mux.

The wire contract and the six counters are documented in the package stub;
this module only assembles the seeded byte streams.
"""
import binascii
import random

PKT = 256
EXT_MAX = 24
HDR = 6


def _packet(sid, pusi, cc, payload, ext=0, payload_len=None):
    plen = 248 - ext if payload_len is None else payload_len
    body = bytearray()
    body += bytes((0x5A, (0x80 if pusi else 0) | (sid & 0x07), cc & 0x0F, ext))
    body += (plen & 0xFFFF).to_bytes(2, "little")
    body += b"\x00" * ext
    body += payload
    body += b"\x00" * (254 - len(body))
    crc = binascii.crc_hqx(bytes(body[1:254]), 0xFFFF)
    return bytes(body) + crc.to_bytes(2, "little")


def _resign(pkt):
    x = bytearray(pkt)
    crc = binascii.crc_hqx(bytes(x[1:254]), 0xFFFF)
    x[254] = crc & 0xFF
    x[255] = crc >> 8
    return bytes(x)


def _unit(kind, data, hdr=b"", declared=None, hdr_len=None):
    hl = len(hdr) if hdr_len is None else hdr_len
    total = hl + len(data) if declared is None else declared
    return (b"MU" + bytes((kind & 0xFF, hl & 0xFF))
            + (total & 0xFFFF).to_bytes(2, "little") + hdr + data)


def _mux(data, sid, cc0=0):
    out = []
    cc = cc0
    pos = 0
    first = True
    while first or pos < len(data):
        chunk = data[pos:pos + 248]
        pos += len(chunk)
        out.append(_packet(sid, first, cc, chunk))
        cc = (cc + 1) & 0x0F
        first = False
    return out


def _stream(rnd, npids, nunits, lo, hi, ext_at=()):
    lists = []
    for p in range(npids):
        sid = p
        data = b""
        for k in range(nunits):
            body = rnd.randbytes(rnd.randrange(lo, hi))
            data += _unit(0x10 * p + (k % 4), body, hdr=b"\x00" * (k % 4))
        packets = _mux(data, sid, cc0=p * 5)
        lists.append(packets)
    out = []
    while any(lists):
        live = [q for q in lists if q]
        q = live[rnd.randrange(len(live))]
        out.append(q.pop(0))
    return out


def _attacked(rnd):
    pk = _stream(rnd, 2, 7, 900, 2600)
    n = len(pk)
    if n > 5:
        x = bytearray(pk[4])
        x[3] = 30
        pk[4] = _resign(bytes(x))
    if n > 10:
        x = bytearray(pk[9])
        x[4] = (x[4] + 7) & 0xFF
        pk[9] = _resign(bytes(x))
    start = -1
    for i in range(n):
        if pk[i][1] & 0x80:
            start = i
            break
    if start >= 0:
        x = bytearray(pk[start])
        x[10] = 3
        x[11] = 0
        x[8] = 0
        x[9] = 2
        pk[start] = _resign(bytes(x))
    if n > 15:
        x = bytearray(pk[14])
        x[60] ^= 0xFF
        pk[14] = bytes(x)
    if n > 20:
        x = bytearray(pk[19])
        x[0] = 0x00
        x[1] = 0x00
        pk[19] = bytes(x)
    del pk[n // 3]
    return pk


def streams():
    rnd = random.Random(20261218)
    out = [("empty", b"")]
    out.append(("clean", b"".join(_stream(rnd, 2, 4, 200, 3000))))
    out.append(("multi-stream", b"".join(_stream(rnd, 5, 3, 150, 1400))))
    out.append(("attacked", b"".join(_attacked(rnd))))
    big = _unit(0x21, rnd.randbytes(60000))
    out.append(("long-unit", b"".join(_mux(big, 0x06, cc0=2))))
    empty = _unit(0x22, b"")
    out.append(("empty-unit", b"".join(_mux(empty, 0x05, cc0=7))))
    edge = []
    edge += _mux(_unit(0x30, b""), 0x01, cc0=1)                  # zero length
    edge += _mux(_unit(0x31, rnd.randbytes(17)), 0x02, cc0=3)    # one packet
    edge.append(_packet(0x03, False, 4, b""))                    # no unit open
    edge.append(_packet(0x04, True, 5, b"\x00" * 8))             # bad unit hdr
    out.append(("edge-classes", b"".join(edge)))
    tail = b"".join(_stream(rnd, 1, 3, 300, 900))
    out.append(("truncated", tail[:-40]))
    return out


def timing():
    rnd = random.Random(5150)
    return b"".join(_stream(rnd, 4, 6, 1200, 4200))
