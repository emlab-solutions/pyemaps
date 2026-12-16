# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that invalid powder inputs raise ValueError (#119).

With pyEMAPS 2.15.0, generatePowder(gamma=0) reached a STOP in emaps, which
ended the Python process with exit status 0. Each case runs in a child
process, so a STOP shows up here as a failure instead of ending the test run.
"""
import json
import os
import subprocess
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

CHILD = r'''
import json, sys
import numpy as np
from pyemaps import Crystal

si = Crystal.from_builtin('Silicon')
try:
    si.generatePowder(**json.loads(sys.argv[1]))
    outcome = 'no error'
except ValueError as e:
    outcome = 'ValueError: ' + str(e)
p = si.generatePowder()
print('RESULT', json.dumps([outcome, float(p[1].max()), bool(np.isnan(p[1]).any())]))
'''

INVALID = [
    {'gamma': 0},
    {'gamma': -0.001},
    {'gamma': 1e-20},
    {'gamma': float('nan')},
    {'eta': -0.1},
    {'eta': 1.5},
    {'t2max': 0},
    {'smax': -1},
    {'kv': 0},
    {'kv': 'abc'},
    {'bg': True, 'bgamma': 0},
    {'bg': True, 'bmfact': 0},
]


class PowderInputTest(unittest.TestCase):
    def test_invalid_inputs(self):
        for kw in INVALID:
            with self.subTest(**{k: repr(v) for k, v in kw.items()}):
                proc = subprocess.run([sys.executable, '-c', CHILD, json.dumps(kw)],
                                      capture_output=True, text=True, timeout=300)
                lines = [s for s in proc.stdout.splitlines() if s.startswith('RESULT ')]
                self.assertTrue(lines, f'no result (exit {proc.returncode}): '
                                       f'{proc.stdout[-300:]}{proc.stderr[-300:]}')
                outcome, peak, nan = json.loads(lines[0][7:])
                self.assertTrue(outcome.startswith('ValueError'), outcome)
                # A valid calculation in the same process still works.
                self.assertGreater(peak, 0.0)
                self.assertFalse(nan)
                self.assertEqual(proc.returncode, 0)

    def test_background_values_unchecked_without_bg(self):
        # bgamma and bmfact only matter with the background on.
        from pyemaps import Crystal
        p = Crystal.from_builtin('Silicon').generatePowder(bgamma=0, bmfact=0)
        self.assertGreater(float(p[1].max()), 0.0)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
