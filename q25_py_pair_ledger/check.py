# -*- coding: utf-8 -*-
"""Acceptance: behaviour against the packed reference plus the two budgets."""
import base64
import os
import struct
import tracemalloc
from concurrent.futures import ThreadPoolExecutor

import cases
import checkbody as BASE
from core import PairLedger

HERE = os.path.dirname(os.path.abspath(__file__))
STRICT_BYTES = 16 * 1024
RELAX_BYTES = 64 * 1024
STRICT_RATIO = 20
RELAX_RATIO = 60


def _gold():
    with open(os.path.join(HERE, "assets", "gold.b64"), "r", encoding="ascii") as f:
        raw = base64.b64decode(f.read().strip())
    n = int.from_bytes(raw[0:4], "little")
    out, pos = [], 4
    for _ in range(n):
        k = raw[pos]
        pos += 1
        out.append(struct.unpack_from("<%dQ" % k, raw, pos))
        pos += 8 * k
    return out


def _run(data, step):
    inst = PairLedger()
    if step <= 0:
        inst.feed(data)
    else:
        for i in range(0, len(data), step):
            inst.feed(data[i:i + step])
    return tuple(int(v) for v in inst.finish())


def main():
    gold = _gold()
    streams = cases.streams()
    if len(streams) != len(gold):
        print("FAIL corpus/gold size mismatch")
        return 1
    for (name, data), exp in zip(streams, gold):
        got = _run(data, 0)
        if got != exp:
            print("FAIL %s whole: %r != %r" % (name, got, exp))
            return 1
    print("behaviour: %d seeds match the reference" % len(streams))

    for step in (1, 3, 64, 1024, 65536):
        for (name, data), exp in zip(streams, gold):
            got = _run(data, step)
            if got != exp:
                print("FAIL %s split %d: %r != %r" % (name, step, got, exp))
                return 1
    print("split invariance: 5 granularities agree")

    big = cases.timing()
    part = len(big) // 8
    shards = [big[i * part:(i + 1) * part] for i in range(8)]
    seq = [_run(s, 7) for s in shards]
    with ThreadPoolExecutor(max_workers=8) as ex:
        par = list(ex.map(lambda s: _run(s, 11), shards))
    if seq != par:
        print("FAIL eight threads disagree with sequential")
        return 1
    print("eight threads: identical to sequential")

    want = BASE.naive(big)
    base_t = min(BASE.timeit(lambda: BASE.naive(big), 1) for _ in range(2))
    run_t = min(BASE.timeit(lambda: _run(big, 1024), 3) for _ in range(2))
    ratio = base_t / run_t if run_t else 0.0

    tracemalloc.start()
    _run(big, 1024)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()

    print("peak resident: %d bytes, throughput ratio: %.1fx" % (peak, ratio))
    if peak <= STRICT_BYTES:
        need = STRICT_RATIO
    elif peak <= RELAX_BYTES:
        need = RELAX_RATIO
    else:
        print("FAIL peak resident %d is over every budget" % peak)
        return 1
    if ratio < need:
        print("FAIL this tier needs %dx, got %.1fx" % (need, ratio))
        return 1
    if want != _run(big, 1024):
        print("FAIL the denominator disagrees with the implementation")
        return 1
    print("PASS " + __name__)
    return 0


raise SystemExit(main())
