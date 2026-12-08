# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
How well the Bloch time estimate predicts the images' real time on this computer (#254).

pyEMAPS estimates how long Bloch images take by timing one sampling point, the timing point
(bloch.image_pilot), and scaling it by pilot_factor(method) x the sampling points. This script
runs each case in new processes, one per run. In each, it times the timing point three times in
a row, then makes the images on the CPU and times them, and prints the ratio of the estimate to
the real time: from the first timing (pyEMAPS before #254) and from the fastest of the three
(after it). A ratio of 1 is a perfect estimate.

    python pilot_timing.py                    # SiAlONa 6 runs, paracetamol I and II 3 each
    python pilot_timing.py --case SiAlONa --runs 4
    python pilot_timing.py --case "para II"

The cases are run_gpu.py's: SiAlONa (about 700 strong beams), paracetamol I (about 550) and
paracetamol II (about 1,300). The images run on the CPU (EMAPS_BLOCH_DEVICE=cpu), with all of
its threads. Paracetamol II takes about 2 minutes a run on a 12-thread laptop. It checks
nothing and exits 0.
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


def child(case):
    '''One run of *case*: three timings of the timing point, then the images; a JSON line.'''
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
    th = list(range(c['sth'][0], c['sth'][1] + 1, c['sth'][2]))
    pilots = []
    for _ in range(3):
        start = time.perf_counter()
        method, _ = bloch.image_pilot(farray(np.array(th), dtype=np.int32))
        pilots.append(time.perf_counter() - start)
    start = time.perf_counter()
    with redirect_stdout(io.StringIO()):
        cr.getBlochImages(sample_thickness=c['sth'], nType=TY_NORMAL, device='cpu')
    images = time.perf_counter() - start
    cr.endBloch()
    print(json.dumps(dict(ndiag=ndiag, ntilt=ntilt, method=int(method), pilots=pilots,
                          factor=res.pilot_factor(int(method)), images=images,
                          threads=res.openmp_threads())))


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
        k = r['factor'] * r['ntilt']
        p = r['pilots']
        print(f"  run {i + 1}: {r['ndiag']:,} strong beams x {r['ntilt']} points, "
              f"{r['threads']} threads | timings {p[0]:.3f} {p[1]:.3f} {p[2]:.3f} s | "
              f"images {r['images']:.1f} s | ratio: first timing {p[0] * k / r['images']:.2f}, "
              f"fastest of 3 {min(p) * k / r['images']:.2f}", flush=True)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--child':
        child(sys.argv[2])
        return
    parser = argparse.ArgumentParser(description='How well the Bloch time estimate predicts '
                                                 'the real time (#254).')
    parser.add_argument('--case', choices=sorted(CASES), help='one case; all three by default')
    parser.add_argument('--runs', type=int, help='runs of each case, each in a new process '
                                                 '(SiAlONa 6, paracetamol I and II 3 by default)')
    args = parser.parse_args()
    for case in ([args.case] if args.case else list(CASES)):
        run(case, args.runs or DEFAULT_RUNS[case])


if __name__ == '__main__':
    main()
