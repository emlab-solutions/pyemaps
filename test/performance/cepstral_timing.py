# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.
"""
Times Cepstral STEM images (StackImage.cepstralImage) on the CPU and on the NVIDIA GPU: the
numbers of the landing page's chart (docs/scripts/gpu_speedup_chart.py).

    python cepstral_timing.py            # each case once on each device, a minute or two
    python cepstral_timing.py -n 3       # three times, in turn: the medians

Each run is a new process, and its time is the whole call's: handing the scan to emaps, the
scan's average, the GPU's start and the image. Reading the scan from a file isn't in it. The scans
are synthetic, diffuse patterns with counting noise in 16-bit integers; the time depends on the
sizes, not on what the patterns show. The call is the user guide's, with the default size and
fft_size:

    scan.cepstralImage('differential', rads=(10, 40))

It needs a full build of emaps with an activated license, the gpu extra, and about 5 GB of free
memory for the largest scan. It also checks that the two devices' images agree, and exits 1 if
they don't, or if a run fails.
"""
import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time

import numpy as np

CASES = [  # scan rows and columns, the patterns' side
    (128, 128),
    (128, 256),
    (256, 128),
]
RING = (10, 40)
TOL = 1e-5          # the images' largest rms difference, as a fraction of their contrast


def make_scan(side, size):
    """side x side patterns of size x size: a few dozen different ones, repeated."""
    rng = np.random.default_rng(0)
    y, x = np.indices((size, size)) - size / 2
    r = np.hypot(x, y) / size
    mean = 2000 * np.exp(-r / 0.08) + 40 * np.exp(-((r - 0.25) / 0.03) ** 2) + 5
    some = rng.poisson(mean, (61, size, size)).astype(np.int16)
    pats = np.empty((side * side, size, size), np.int16)
    for f in range(0, len(pats), len(some)):
        part = pats[f:f + len(some)]
        part[:] = some[:len(part)]
    return pats


def child(side, size, device, out):
    """One image in this process: prints its time in seconds."""
    from pyemaps import StackImage
    # taken over, not copied as from_array would, as after reading a file
    scan = StackImage._from_stack(make_scan(side, size), (side, side))
    start = time.perf_counter()
    image = scan.cepstralImage('differential', rads=RING, device=device)
    seconds = time.perf_counter() - start
    np.save(out, image)
    print('RESULT ' + json.dumps(seconds), flush=True)


def run(side, size, device, tmp):
    """(seconds, image) of one run in a new process."""
    out = os.path.join(tmp, f'{device}.npy')
    r = subprocess.run([sys.executable, os.path.abspath(__file__), '--child', str(side), str(size),
                        device, out], capture_output=True, text=True, cwd=tmp)
    res = [line for line in r.stdout.splitlines() if line.startswith('RESULT ')]
    if r.returncode or not res:
        sys.exit(f'The {device} run failed (exit {r.returncode}): {(r.stdout + r.stderr)[-1500:]}')
    return json.loads(res[-1][7:]), np.load(out)


def main():
    ap = argparse.ArgumentParser(description='Time Cepstral STEM images on the CPU and the GPU.')
    ap.add_argument('-n', type=int, default=1, metavar='RUNS', help='runs of each case')
    args = ap.parse_args()
    from pyemaps import gpu_info
    print(f'{os.cpu_count()} CPU threads; GPU: {gpu_info()}')
    print(f'{"scan":<12}{"patterns":<12}{"CPU s":>8}{"GPU s":>8}{"faster":>8}   differ by')
    differ = False
    with tempfile.TemporaryDirectory(prefix='cepstral_timing_') as tmp:
        for side, size in CASES:
            secs = {'cpu': [], 'gpu': []}
            for _ in range(args.n):
                image = {}
                for device in secs:
                    s, image[device] = run(side, size, device, tmp)
                    secs[device].append(s)
            rms = float(np.std(image['gpu'] - image['cpu']) / np.std(image['cpu']))
            differ |= not rms < TOL
            cpu, gpu = (statistics.median(secs[d]) for d in secs)
            print(f'{f"{side} x {side}":<12}{f"{size} x {size}":<12}{cpu:>8.2f}{gpu:>8.2f}'
                  f'{cpu / gpu:>7.1f}x   {rms:.1e} of the contrast')
            if args.n > 1:
                print('            each run: ' + '; '.join(
                    f'{d.upper()} ' + ' '.join(f'{s:.2f}' for s in secs[d]) for d in secs))
    if differ:
        print(f'FAIL: the images differ by more than {TOL:g} of their contrast')
    return int(differ)


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    if sys.argv[1:2] == ['--child']:
        child(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5])
        sys.exit(0)
    sys.exit(main())
