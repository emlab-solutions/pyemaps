# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
How well the Bloch time estimate predicts the images' real time on this computer (#254, #274).

pyEMAPS estimates how long Bloch images take on the CPU by solving one sampling point, the
timing point, as the images will. With emaps' bloch.image_timing it first solves the point
alone on one thread, which bounds the images' time: at least that time x the points / the
threads, at most 1 / SIDE_BY_SIDE_FLOOR times more. When a decision depends on where in those
bounds the time falls, it solves the point side by side, one copy on each thread, as the images
solve theirs, and that gives the estimate. Before image_timing, it solved the point on all
threads (bloch.image_pilot) and scaled the fastest of three timings by pilot_factor(method).

This script runs each case in new processes, one per run. In each, it does what pyEMAPS does
(the point alone, then side by side), then the older image_pilot timing, then makes the images
on the CPU and times them. It prints each estimate's ratio to the real time (1 is exact), and
what the timings cost. With an emaps that has no image_timing, it prints only the older one.

    python pilot_timing.py                    # SiAlONa 6 runs, paracetamol I and II 3 each
    python pilot_timing.py --case SiAlONa --runs 4
    python pilot_timing.py --case "para II"

The cases are run_gpu.py's: SiAlONa (about 700 strong beams), paracetamol I (about 550) and
paracetamol II (about 1,300). The images run on the CPU (EMAPS_BLOCH_DEVICE=cpu), with all of
its threads, or OMP_NUM_THREADS of them. Paracetamol II takes about 2 minutes a run on a
12-thread laptop. It checks nothing and exits 0.
'''

import argparse
import io
import json
import os
import subprocess
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEST = HERE.parent
CDATA = TEST.parent / 'cdata'

CASES = {
    'SiAlONa': dict(xtl='SiAlONa.xtl', gmax=2.0, exc=(0.3, 1.0), zone=(1, 1, 0), cl=400,
                    omega=20, sampling=10, dsize=0.05, sth=(200, 250, 500)),
    'para I': dict(cif=str(TEST / 'cifdata' / 'organic' / '2104364.cif'), zone=(0, 1, 0),
                   cl=400, omega=20, sampling=12, dsize=0.05, sth=(200, 1000, 400)),
    'para II': dict(cif=str(TEST / 'cifdata' / 'organic' / '7105574.cif'), zone=(0, 0, 1),
                    cl=400, omega=20, sampling=8, dsize=0.05, sth=(200, 1000, 400)),
}
DEFAULT_RUNS = {'SiAlONa': 6, 'para I': 3, 'para II': 3}


def timed(f, *args):
    start = time.perf_counter()
    out = f(*args)
    return out, time.perf_counter() - start


def child(case):
    '''One run of *case*: the timings, then the images; a JSON line.'''
    import numpy as np
    from numpy import asfortranarray as farray
    from pyemaps import EMC, SIMC, TY_NORMAL, Crystal
    from pyemaps.diffract import bloch, _resources as res

    c = CASES[case]
    with redirect_stdout(io.StringIO()):
        if 'cif' in c:
            cr = Crystal.from_cif(c['cif'])
        else:
            cr = Crystal.from_xtl(str(CDATA / c['xtl']))
        simc = SIMC(gmax=c['gmax'], excitation=c['exc']) if 'gmax' in c else SIMC()
        cr.beginBloch(omega=c['omega'], sampling=c['sampling'], dbsize=c['dsize'],
                      em_controls=EMC(cl=c['cl'], zone=c['zone'], simc=simc))
    ndiag, ntilt = int(bloch.ndiag_max), int(bloch.ntilt)
    threads = min(res.openmp_threads(), max(ntilt, 1))
    th = farray(np.array(list(range(c['sth'][0], c['sth'][1] + 1, c['sth'][2]))),
                dtype=np.int32)
    r = dict(ndiag=ndiag, ntilt=ntilt, threads=threads)
    if hasattr(bloch, 'image_timing'):
        (method, alone, ret0), cost0 = timed(bloch.image_timing, th, 0)
        (_, side, ret1), cost1 = timed(bloch.image_timing, th, 1)
        r.update(alone=alone, side=side, ret=[int(ret0), int(ret1)], cost=[cost0, cost1],
                 floor=res.SIDE_BY_SIDE_FLOOR)
    pilots = []
    for _ in range(3):
        (method, _), seconds = timed(bloch.image_pilot, th)
        pilots.append(seconds)
    with redirect_stdout(io.StringIO()):
        _, images = timed(lambda: cr.getBlochImages(sample_thickness=c['sth'], nType=TY_NORMAL,
                                                    device='cpu'))
    cr.endBloch()
    r.update(method=int(method), pilots=pilots, factor=res.pilot_factor(int(method)),
             images=images)
    print(json.dumps(r))


def run(case, runs):
    env = dict(os.environ, KMP_DUPLICATE_LIB_OK='TRUE', EMAPS_BLOCH_DEVICE='cpu')
    print(f'{case}: ratio = estimate / real time of the images (1 is exact)', flush=True)
    for i in range(runs):
        out = subprocess.run([sys.executable, __file__, '--child', case], env=env,
                             capture_output=True, text=True)
        lines = [line for line in out.stdout.splitlines() if line.startswith('{')]
        if not lines:
            print(f'  run {i + 1} failed: {out.stderr.strip()[-500:]}')
            continue
        r = json.loads(lines[-1])
        real, n = r['images'], r['ntilt']
        old = min(r['pilots']) * r['factor'] * n
        text = (f"  run {i + 1}: {r['ndiag']:,} strong beams x {n} points, {r['threads']} "
                f"threads | images {real:.1f} s |")
        if 'alone' in r:
            if any(r['ret']):
                text += f" image_timing failed {r['ret']} |"
            else:
                low = r['alone'] * n / r['threads']
                high = min(low / r['floor'], r['alone'] * n)
                side = r['side'] * n
                text += (f" alone {r['alone']:.3f} s: bounds {low:.1f}-{high:.1f} s "
                         f"({low / real:.2f}-{high / real:.2f}) | side by side {side:.1f} s "
                         f"({side / real:.2f}) | cost {r['cost'][0]:.2f} + {r['cost'][1]:.2f} s"
                         f" ({(r['cost'][0] + r['cost'][1]) / real:.0%}) |")
        text += f" image_pilot {old:.1f} s ({old / real:.2f})"
        print(text, flush=True)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--child':
        child(sys.argv[2])
        return
    parser = argparse.ArgumentParser(description='How well the Bloch time estimate predicts '
                                                 'the real time (#254, #274).')
    parser.add_argument('--case', choices=sorted(CASES), help='one case; all three by default')
    parser.add_argument('--runs', type=int, help='runs of each case, each in a new process '
                                                 '(SiAlONa 6, paracetamol I and II 3 by default)')
    args = parser.parse_args()
    for case in ([args.case] if args.case else list(CASES)):
        run(case, args.runs or DEFAULT_RUNS[case])


if __name__ == '__main__':
    main()
