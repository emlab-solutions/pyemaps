# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that invalid cells and generateMxtal inputs raise errors.

With pyEMAPS 2.17.0 and emaps 2.14.0, these ended the Python process with exit status 0, in a
STOP in emaps: a cell length of 0 or a flat cell (60, 60 and 120 degrees), in any simulation;
and in generateMxtal, a singular or tiny trMatrix, a zero x or z direction, or a new cell over
1e7 Å³. Parallel x and z directions returned atom positions that were all NaN. Each case runs
in a child process, so a STOP shows up here as a failure instead of ending the test run.
"""
import json
import os
import subprocess
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

CHILD = r'''
import json, sys, warnings
import numpy as np
warnings.simplefilter('ignore')
from pyemaps import Crystal

case = json.loads(sys.argv[1])
if 'cell' in case:
    xtal = Crystal(name='Test', data={
        'cell': case['cell'], 'dw': 'iso', 'spg': {'number': 1, 'setting': 1},
        'atoms': [{'symb': 'si', 'x': 0, 'y': 0, 'z': 0, 'd-w': 0.4, 'occ': 1.0}]})
else:
    xtal = Crystal.from_builtin('Silicon')
try:
    if case['call'] == 'dif':
        xtal.generateDif()
        outcome = 'ok'
    else:
        mx = xtal.generateMxtal(**case.get('kwargs', {}))
        xyz = np.array([a.coord for a in mx.acoordList], float)
        outcome = 'ok' if xyz.size and np.all(np.isfinite(xyz)) else f'positions {xyz.tolist()[:2]}'
except Exception as e:
    outcome = f'{type(e).__name__}: {e}'
# A valid structure in the same process still works.
mx = Crystal.from_builtin('Silicon').generateMxtal()
xyz = np.array([a.coord for a in mx.acoordList], float)
print('RESULT', json.dumps([outcome, len(xyz), bool(np.all(np.isfinite(xyz)))]))
'''


def cell(a=5.0, b=5.0, c=5.0, alpha=90.0, beta=90.0, gamma=90.0):
    return {'a': a, 'b': b, 'c': c, 'alpha': alpha, 'beta': beta, 'gamma': gamma}


IDENTITY = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]

# (description, case, expected outcome: 'ok', or how the error message starts)
CASES = [
    ('cell length 0', {'call': 'dif', 'cell': cell(a=0)}, 'CellValueError'),
    ('negative cell length', {'call': 'dif', 'cell': cell(b=-5)}, 'CellValueError'),
    ('cell angle 0', {'call': 'dif', 'cell': cell(alpha=0)}, 'CellValueError'),
    ('cell angle 180', {'call': 'dif', 'cell': cell(gamma=180)}, 'CellValueError'),
    ('flat cell 60, 60, 120', {'call': 'dif', 'cell': cell(alpha=60, beta=60, gamma=120)},
     'CellDataError'),
    ('no cell 60, 60, 150', {'call': 'dif', 'cell': cell(alpha=60, beta=60, gamma=150)},
     'CellDataError'),
    ('cell of 1e-6 cubic angstroms', {'call': 'dif', 'cell': cell(a=0.01, b=0.01, c=0.01)},
     'CellDataError'),
    ('flat cell in generateMxtal', {'call': 'mxtal', 'cell': cell(alpha=60, beta=60, gamma=120)},
     'CellDataError'),
    ('singular trMatrix', {'call': 'mxtal', 'kwargs': {'trMatrix': [[1, 0, 0], [0, 1, 0],
                                                                   [0, 0, 0]]}}, 'MxtalError'),
    ('trMatrix 0.001 times identity',
     {'call': 'mxtal', 'kwargs': {'trMatrix': [[0.001, 0, 0], [0, 0.001, 0], [0, 0, 0.001]],
                                  'cellbox': [[0, 0, 0], [1, 1, 1]]}}, 'MxtalError'),
    ('trMatrix of 2 x 2', {'call': 'mxtal', 'kwargs': {'trMatrix': [[1, 0], [0, 1]]}},
     'MxtalError'),
    ('new cell over 1e7 cubic angstroms',
     {'call': 'mxtal', 'kwargs': {'trMatrix': [[50, 0, 0], [0, 50, 0], [0, 0, 50]],
                                  'cellbox': [[0, 0, 0], [1, 1, 1]]}},
     'MxtalError: Error generating mxtal: The new cell is'),
    ('unit cell over 1e7 cubic angstroms',
     {'call': 'mxtal', 'cell': cell(250, 250, 250), 'kwargs': {'cellbox': [[0, 0, 0], [1, 1, 1]]}},
     'MxtalError: Error generating mxtal: The new cell is'),
    ('x direction 0', {'call': 'mxtal', 'kwargs': {'xz': [[0, 0, 0], [0, 0, 1]]}}, 'MxtalError'),
    ('z direction 0', {'call': 'mxtal', 'kwargs': {'xz': [[1, 0, 0], [0, 0, 0]]}}, 'MxtalError'),
    ('parallel x and z', {'call': 'mxtal', 'kwargs': {'xz': [[0, 0, 1], [0, 0, 1]]}},
     'MxtalError'),
    ('antiparallel x and z', {'call': 'mxtal', 'kwargs': {'xz': [[1, 1, 0], [-2, -2, 0]]}},
     'MxtalError'),
    # valid inputs near the limits still work
    ('rhombohedral cell, 100 degrees',
     {'call': 'dif', 'cell': cell(alpha=100, beta=100, gamma=100)}, 'ok'),
    ('nearly parallel x and z', {'call': 'mxtal', 'kwargs': {'xz': [[0, 0.001, 1], [0, 0, 1]]}},
     'ok'),
    ('sheared trMatrix', {'call': 'mxtal', 'kwargs': {'trMatrix': [[1, 1, 0], [-1, 1, 0],
                                                                  [0, 0, 1]]}}, 'ok'),
    ('unit cell of 3.4e6 cubic angstroms',
     {'call': 'mxtal', 'cell': cell(150, 150, 150), 'kwargs': {'cellbox': [[0, 0, 0], [1, 1, 1]]}},
     'ok'),
    ('identity on the default cell', {'call': 'mxtal', 'kwargs': {'trMatrix': IDENTITY}}, 'ok'),
]


class CellMxtalInputTest(unittest.TestCase):
    def test_inputs(self):
        for name, case, expected in CASES:
            with self.subTest(name):
                proc = subprocess.run([sys.executable, '-c', CHILD, json.dumps(case)],
                                      capture_output=True, text=True, timeout=300)
                lines = [s for s in proc.stdout.splitlines() if s.startswith('RESULT ')]
                self.assertTrue(lines, f'no result (exit {proc.returncode}): '
                                       f'{proc.stdout[-300:]}{proc.stderr[-300:]}')
                outcome, natoms, finite = json.loads(lines[0][7:])
                if expected == 'ok':
                    self.assertEqual(outcome, 'ok')
                else:
                    self.assertTrue(outcome.startswith(expected), outcome)
                self.assertGreater(natoms, 0)
                self.assertTrue(finite)
                self.assertEqual(proc.returncode, 0)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
