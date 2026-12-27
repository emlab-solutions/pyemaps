# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that inputs emaps takes as integers raise an error when they have decimals.

pyEMAPS 2.18.0 cut the decimals off without a word: an intensity scale of 5.7 ran as 5, though
the controls said 5.7; generateMxtal filled 2 cells for a cellbox of 2.7; generateStereo drew
zone axis (1.9, 1.9, 1) as (1, 1, 1), and cut its horizontal axis the same way; and generateDPDB
covered another orientation range than the vertices given. Whole numbers given as decimals, such
as 3.0, still work, and give what the integers give.
"""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import numpy as np

from pyemaps import EMC, SIMC, Crystal, DPError, EMCError, MxtalError, StereodiagramError

NOT_WHOLE = 'must be .*whole number'


class Stop(Exception):
    pass


class WholeNumbersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.si = Crystal.from_builtin('Silicon')

    def test_intensity_scale(self):
        for scale in (5.7, float('nan'), float('inf')):
            with self.subTest(scale=scale), self.assertRaisesRegex(EMCError, NOT_WHOLE):
                SIMC(intensity=(0.0, scale))
        with self.assertRaisesRegex(EMCError, NOT_WHOLE):
            SIMC()(intensity=(0.0, 5.7))
        # the cutoff level isn't an integer
        self.assertEqual(SIMC(intensity=(0.5, 5)).intensity, (0.5, 5))
        a, b = (self.si.generateDP(em_controls=EMC(simc=SIMC(intensity=(0.0, s))))[1]
                for s in (6, 6.0))
        self.assertEqual(a, b)

    def test_cellbox(self):
        for box in ([[0, 0, 0], [2.7, 2.7, 2.7]], [[-0.5, 0, 0], [2, 2, 2]],
                    [[0, 0, 0], [2, 2, float('nan')]], [[0, 0], [2, 2]], [0, 0, 0], None, 'box'):
            with self.subTest(box=box), self.assertRaisesRegex(MxtalError, NOT_WHOLE):
                self.si.generateMxtal(cellbox=box)
        expected = str(self.si.generateMxtal(cellbox=[[-1, 0, 0], [2, 2, 1]]))
        for box in ([[-1.0, 0.0, 0.0], [2.0, 2.0, 1.0]], np.array([[-1.0, 0, 0], [2, 2, 1]]),
                    [np.array([-1, 0, 0]), (2, 2, 1)]):
            with self.subTest(box=box):
                self.assertEqual(str(self.si.generateMxtal(cellbox=box)), expected)

    def test_stereo(self):
        for name, kwargs in (('zone', {'zone': (1.9, 1.9, 1)}), ('xa', {'xa': (2.9, -2.9, 0)}),
                             ('zone', {'zone': (1, 1)}), ('zone', {'zone': 1})):
            with self.subTest(**kwargs), \
                    self.assertRaisesRegex(StereodiagramError, f'{name} {NOT_WHOLE}'):
                self.si.generateStereo(**kwargs)
        self.assertEqual(self.si.generateStereo(xa=(2.0, -2.0, 0.0), zone=(1.0, 1.0, 1.0)),
                         self.si.generateStereo(xa=(2, -2, 0), zone=(1, 1, 1)))
        self.assertEqual(self.si.generateStereo(xa=[2, -2, 0], zone=np.array([1, 1, 1])),
                         self.si.generateStereo(xa=(2, -2, 0), zone=(1, 1, 1)))

    def test_dpdb_vertices(self):
        # Making the database needs a license, so valid vertices stop at its file name.
        with mock.patch.object(Crystal, '_getDPDBFN', side_effect=Stop):
            for v in ([[0, 0, 1], [1.9, 1.9, 8], [0, 1, 8]], [[0, 0], [1, 1], [0, 1]], [0, 0, 1]):
                with self.subTest(vertices=v), self.assertRaisesRegex(DPError, NOT_WHOLE):
                    self.si.generateDPDB(emc=EMC(), vertices=v)
            for v in ([[0, 0, 1], [1, 1, 1], [0, 1, 1]], [[0.0, 0.0, 1.0], [1.0, 1.0, 8.0], (0, 1, 8)],
                      np.array([[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]])):
                with self.subTest(vertices=v), self.assertRaises(Stop):
                    self.si.generateDPDB(emc=EMC(), vertices=v)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
