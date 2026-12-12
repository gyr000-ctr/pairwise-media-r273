# -*- coding: utf-8 -*-
"""Print the two metrics for the pair merger."""
import os
import sys
import time
import tracemalloc

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cases
from core import PairMerger


def run(data, step):
    inst = PairMerger()
    for i in range(0, len(data), step):
        inst.feed(data[i:i + step])
    return inst.finish()


def main():
    data = cases.timing()
    t0 = time.perf_counter()
    run(data, 1024)
    dt = time.perf_counter() - t0
    tracemalloc.start()
    run(data, 1024)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    print("bytes=%d seconds=%.4f MB/s=%.2f peak_bytes=%d"
          % (len(data), dt, len(data) / 1e6 / dt if dt else 0.0, peak))


main()
