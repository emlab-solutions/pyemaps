# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that Bloch sampling and powder runs past emaps' size limits raise errors.

emaps counts the values Bloch images are mapped from, (2 x sampling + 1)**2 for
each beam in the aperture, in 32-bit integers. With emaps 2.14.0, a sampling
past that limit (5,056 for Silicon with the defaults, 21 beams in the
aperture) started the session, and the images then wrote past the values'
memory, ending the Python process; from 23,170 the session itself did. pyEMAPS
didn't check sampling at all: 0 and -1 failed inside emaps with unclear
messages. generatePowder, when emaps failed, printed a message and returned an
all-zero profile; with more than 50,000 distinct d-spacings within smax,
emaps 2.14.0 also printed a line for each one over the limit.

A kinematic pattern or a Bloch run with more than 50,000 beams failed with a
message that didn't say why ("failed to generate diffraction patterns", "Error
bloch runtime1"). emaps after 2.14.0 tells pyEMAPS when that limit was the
cause, and the errors now say so; other failures keep their messages.

Each case runs in a child process, so a crash fails the case instead of ending
the test run, and checks that a valid run still works afterwards. The case
too large for the beams in the aperture uses BiMnO3 (269 beams, from sampling
1,413) rather than Silicon: emaps 2.14.0 builds the sampling grid before
pyEMAPS can count the beams, which takes about 10 s at 1,413 and 95 s at
Silicon's 5,056.
"""
import json
import os
import re
import subprocess
import sys
import unittest
from importlib.metadata import version

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
os.environ.setdefault('EMAPS_BLOCH_DEVICE', 'cpu')

CHILD = r'''
import json, sys, warnings
warnings.simplefilter('ignore')
from pyemaps import Crystal, BlochError, PowderError, DPError, EMC, SIMC

def cube(a):
    return Crystal(name='Big', data={
        'cell': {'a': a, 'b': a, 'c': a, 'alpha': 90, 'beta': 90, 'gamma': 90},
        'atoms': [{'symb': 'si', 'x': 0.0, 'y': 0.0, 'z': 0.0, 'd-w': 0.4, 'occ': 1.0}],
        'spg': {'number': 1, 'setting': 1}, 'dw': 'iso'})

kind = sys.argv[1]
si = Crystal.from_builtin('Silicon')
outcomes = []
if kind == 'beams':
    for what, a, gmax in json.loads(sys.argv[2]):
        xtal = cube(a)
        try:
            if what == 'dif':
                xtal.generateDP(em_controls=EMC(simc=SIMC(gmax=gmax)))
            else:
                xtal.beginBloch()
                xtal.endBloch()
            outcomes.append('no error')
        except (DPError, BlochError) as e:
            outcomes.append(f'{type(e).__name__}: {e}')
    emc, dp = si.generateDP()
    peak = float(len(dp.disks))
elif kind == 'bloch':
    for name, s in json.loads(sys.argv[2]):
        xtal = si if name == 'Silicon' else Crystal.from_builtin(name)
        try:
            xtal.beginBloch(sampling=s)
            xtal.endBloch()
            outcomes.append('no error')
        except BlochError as e:
            outcomes.append('BlochError: ' + str(e))
    after = si.generateBloch(sampling=4, det_size=64, device='cpu')
    peak = float(after.blochList[0][1].max())
else:
    big = cube(float(sys.argv[2]))
    try:
        big.generatePowder()
        outcomes.append('no error')
    except PowderError as e:
        outcomes.append('PowderError: ' + str(e))
    peak = float(si.generatePowder()[1].max())
print('RESULT', json.dumps([outcomes, peak]), flush=True)
'''


def run_child(test, *args):
    proc = subprocess.run([sys.executable, '-c', CHILD, *args],
                          capture_output=True, text=True, timeout=600)
    lines = [s for s in proc.stdout.splitlines() if s.startswith('RESULT ')]
    test.assertTrue(lines, f'no result (exit {proc.returncode & 0xFFFFFFFF:#x}): '
                           f'{proc.stdout[-300:]}{proc.stderr[-300:]}')
    test.assertEqual(proc.returncode, 0)
    return json.loads(lines[0][7:])


class SizeLimitTest(unittest.TestCase):
    def test_bloch_sampling(self):
        # not a whole number of at least 1; too large for BiMnO3's 269 beams in the aperture
        # (emaps 2.14.0 crashed making the images); too large for the grid alone (it crashed
        # starting the session)
        cases = [['Silicon', s] for s in (0, -1, 2.5, True, '8')] + \
                [['BiMnO3', 1413], ['Silicon', 25000]]
        outcomes, peak = run_child(self, 'bloch', json.dumps(cases))
        self.assertEqual(len(outcomes), len(cases))
        for (name, s), outcome in zip(cases, outcomes):
            with self.subTest(crystal=name, sampling=s):
                self.assertTrue(outcome.startswith('BlochError'), outcome)
                self.assertIn('too large' if isinstance(s, int) and s > 1 else 'whole number',
                              outcome)
        # a valid session still works in the same process
        self.assertGreater(peak, 0.0)

    def test_powder_failure_raises(self):
        # 400 A: emaps 2.14.0's box estimate wrapped negative (it returned 1); later ones stop
        # at 50,000 d-spacings (3)
        outcomes, peak = run_child(self, 'powder', '400')
        self.assertTrue(outcomes[0].startswith('PowderError'), outcomes[0])
        self.assertIn('lower smax', outcomes[0])
        self.assertGreater(peak, 0.0)

    def test_beam_limit_message(self):
        emaps_version = version('emaps')
        if tuple(int(x) for x in re.findall(r'\d+', emaps_version)[:3]) <= (2, 14, 0):
            self.skipTest(f'emaps {emaps_version} does not say which failure it was')
        # cubic P1 cells with one Si atom: over the limit at 25 A (kinematic, [001], gmax 3.5)
        # and 60 A (Bloch); at 5 A with gmax 0.19, no beam is within gmax (the shortest is 0.2)
        cases = [['dif', 25.0, 3.5], ['bloch', 60.0, None], ['dif', 5.0, 0.19]]
        outcomes, ndisks = run_child(self, 'beams', json.dumps(cases))
        self.assertEqual(len(outcomes), len(cases))
        limit = 'more than 50,000 beams'
        for (what, a, gmax), outcome, error in zip(cases, outcomes,
                                                    ('DPError', 'BlochError', 'DPError')):
            with self.subTest(what=what, a=a, gmax=gmax):
                self.assertTrue(outcome.startswith(error), outcome)
                if a < 10:
                    self.assertNotIn(limit, outcome)
                else:
                    self.assertIn(limit, outcome)
                    self.assertIn('Lower gmax', outcome)
        # a valid pattern still works in the same process
        self.assertGreater(ndisks, 1)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
