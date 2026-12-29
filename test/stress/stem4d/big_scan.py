# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.
"""
Stress test for large 4D-STEM scans: more patterns than an .im3 file holds (65,535), and more
pixels than a 32-bit offset reaches (2**31), which emaps 2.11 and earlier refused (5000
patterns at most). It needs a full build with an activated license, and memory: the defaults,
140,000 patterns of 128 x 128 16-bit integers, take 4.6 GB, twice while emaps holds its copy,
and the new scans shiftPatterns and averageNeighbors make, 9.2 GB each in floats, go to
temporary files if memory is short. findShifts takes many minutes with emaps 2.15 and earlier:
--no-shifts skips it.

Usage: python big_scan.py [--patterns N] [--size S] [--width W] [--no-new-scans] [--no-shifts]

Each pattern p is a fixed gradient plus p % 997, so every result has a closed form. For
findShifts, the scan is then refilled with one pattern moved by known shifts. Exits 1 on any
failure.
"""
import argparse
import gc
import os
import sys
import time

import numpy as np


def scan_patterns(n, size):
    """n patterns of size x size 16-bit integers: a gradient plus p % 997 in pattern p."""
    yy, xx = np.indices((size, size))
    base = ((xx + 2 * yy) % 50).astype(np.int16)
    pats = np.empty((n, size, size), np.int16)
    step = 4096
    for f in range(0, n, step):
        k = np.arange(f, min(n, f + step))
        pats[f:f + len(k)] = base + (k % 997).astype(np.int16)[:, None, None]
    return pats, base


def fill_moved(pats, reach):
    """Refill pats with one pattern of random numbers, moved in pattern p, around the edges, by the
    p-th of the whole-pixel shifts up to reach each way, plus p % 997: the pattern, and the
    (column, row) shifts that move each one back."""
    n, size, _ = pats.shape
    still = np.random.default_rng(0).integers(0, 1000, (size, size), dtype=np.int16)
    side = 2 * reach + 1
    back = np.empty((n, 2))
    for k in range(min(n, side * side)):
        col, row = k % side - reach, k // side - reach
        part = pats[k::side * side]
        part[:] = np.roll(still, (row, col), axis=(0, 1))
        part += (np.arange(k, n, side * side) % 997).astype(np.int16)[:, None, None]
        back[k::side * side] = (-col, -row)
    return still, back


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--patterns', type=int, default=140000)
    ap.add_argument('--size', type=int, default=128)
    ap.add_argument('--width', type=int, default=400, help='the scan width, which must divide '
                    'the patterns')
    ap.add_argument('--no-new-scans', action='store_true',
                    help='skip shiftPatterns and averageNeighbors')
    ap.add_argument('--no-shifts', action='store_true', help='skip findShifts')
    args = ap.parse_args()
    n, size, width = args.patterns, args.size, args.width
    if n % width:
        sys.exit(f'--width {width} must divide --patterns {n}')
    from pyemaps import StackImage, EL_ONE, stem4d, stackimg
    print(f'emaps takes up to {stem4d.MAX_IMAGESTACK} patterns; memory available '
          f'{(stackimg._available_memory() or 0) / 2**30:.1f} GB')
    if n > stem4d.MAX_IMAGESTACK:
        sys.exit(f'this emaps takes up to {stem4d.MAX_IMAGESTACK} patterns, not {n}')
    print(f'{n} patterns of {size} x {size} ({n * size * size / 2**31:.2f} x 2**31 pixels, '
          f'{n * size * size * 2 / 2**30:.1f} GB as int16), scan {n // width} x {width}')
    fails = []
    t = time.perf_counter()
    pats, base = scan_patterns(n, size)
    # taken over, not copied as from_array would, to keep to two copies of the scan
    scan = StackImage._from_stack(pats, (n // width, width))
    print(f'made in {time.perf_counter() - t:.1f} s')

    t = time.perf_counter()
    avg = scan.averagePattern()
    want = base + np.mean(np.arange(n) % 997)
    err = float(np.max(np.abs(avg - want)))
    print(f'averagePattern {time.perf_counter() - t:.1f} s, largest error {err:.2e}')
    if not err < 1e-3:
        fails.append(f'averagePattern off by {err}')

    # the last patterns, past every 32-bit offset
    c = (size / 2 + 0.3, size / 2 - 0.4)
    last = n - 1
    t = time.perf_counter()
    polar = scan.polarTransform(c, pattern=last)
    pair = StackImage.from_array(np.stack([pats[last], pats[last]]))
    if not np.array_equal(polar, pair.polarTransform(c, pattern=0)):
        fails.append('polarTransform of the last pattern differs')
    del pair
    print(f'polarTransform of the last pattern {time.perf_counter() - t:.1f} s')
    scan.loadImage(rmode=EL_ONE, stack=n)
    one = np.asarray(scan.data, dtype=np.int16).reshape(size, size)
    if not np.array_equal(one, pats[last]):
        fails.append('loadImage(EL_ONE) of the last pattern differs')

    if not args.no_new_scans:
        t = time.perf_counter()
        moved = scan.shiftPatterns(np.zeros((n, 2)))
        where = 'a file' if isinstance(moved._stack, np.memmap) else 'memory'
        for p in (0, n // 2, last - 1, last):
            if not np.array_equal(moved._stack[p], pats[p].astype(np.float32)):
                fails.append(f'shiftPatterns by 0 changed pattern {p}')
        print(f'shiftPatterns {time.perf_counter() - t:.1f} s, in {where}')
        del moved
        gc.collect()

        t = time.perf_counter()
        av = scan.averageNeighbors(3)
        where = 'a file' if isinstance(av._stack, np.memmap) else 'memory'
        rows = n // width
        for (i, j) in ((0, 0), (rows // 2, width // 2), (rows - 1, width - 1), (rows - 1, 3)):
            nb = [(a, b) for a in range(i - 1, i + 2) for b in range(j - 1, j + 2)
                  if 0 <= a < rows and 0 <= b < width]
            want = np.mean([pats[a * width + b].astype(np.float64) for a, b in nb], axis=0)
            err = float(np.max(np.abs(av._stack[i * width + j] - want)))
            if not err < 1e-3:
                fails.append(f'averageNeighbors at scan point ({i}, {j}) off by {err}')
        print(f'averageNeighbors {time.perf_counter() - t:.1f} s, in {where}')
        del av
        gc.collect()

    if not args.no_shifts:
        # in the same memory, as a new image: emaps still holds the old patterns
        del scan
        gc.collect()
        still, back = fill_moved(pats, 10)
        scan = StackImage._from_stack(pats, (n // width, width))
        scan.averagePattern()       # loads the scan, to time findShifts alone
        t = time.perf_counter()
        got = scan.findShifts(reference=still, max_shift=10)
        err = float(np.max(np.abs(got - back)))
        print(f'findShifts {time.perf_counter() - t:.1f} s, largest error {err:.2e} pixels')
        if not err < 1e-4:
            fails.append(f'findShifts off by {err} pixels')

    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
        return 1
    print(f'RESULT PASS {n} patterns: the average, the last pattern and, unless skipped, the '
          f'new scans and the shifts match their closed forms')
    return 0


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    sys.exit(main())
