# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check DPList's comparison, and the points of kinematic patterns.

An empty DPList wasn't equal to itself, nor was one with two patterns for the same controls. And
Point raised TypeError or OverflowError for some coordinates, where it says it raises PointError.
"""
import os
import pickle
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import EMC, Crystal, DPList
from pyemaps.errors import PointError
from pyemaps.kdiffs import Point


class DPListTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        si = Crystal.from_builtin('Silicon')
        cls.a = si.generateDP(em_controls=EMC(zone=(0, 0, 1)))
        cls.b = si.generateDP(em_controls=EMC(zone=(1, 1, 0)))

    def patterns(self, *items, name='Silicon', mode=1):
        out = DPList(name, mode=mode)
        for emc, dp in items:
            out.add(emc, dp)
        return out

    def test_equal(self):
        a, b = self.a, self.b
        same_controls = (a[0], b[1])        # another pattern with a's controls
        for items in ((), (a,), (a, b), (a, a), (a, same_controls), (same_controls, a, b)):
            with self.subTest(len(items)):
                x = self.patterns(*items)
                self.assertTrue(x == x)
                self.assertTrue(x == self.patterns(*items[::-1]), 'in any order')
                self.assertTrue(x == pickle.loads(pickle.dumps(x)))

    def test_not_equal(self):
        a, b = self.a, self.b
        for x, y in (((), (a,)), ((a,), (b,)), ((a, a), (a, b)), ((a, b), (b, b)),
                     ((a,), ((a[0], b[1]),)), ((a,), ((b[0], a[1]),))):
            self.assertFalse(self.patterns(*x) == self.patterns(*y))
            self.assertFalse(self.patterns(*y) == self.patterns(*x))
        self.assertFalse(self.patterns(name='Silicon') == self.patterns(name='Gold'))
        self.assertFalse(self.patterns(mode=1) == self.patterns(mode=2))
        self.assertFalse(self.patterns() == [])


class PointTest(unittest.TestCase):
    def test_invalid(self):
        for p in ((None, 0), (0, None), ([1], 0), (10 ** 400, 0), (0, 10 ** 400), ('abc', 0),
                  (1j, 0), (1,), (), None, 5):
            with self.subTest(str(p)[:20]), self.assertRaises(PointError):
                Point(p)
        point = Point((1, 2))
        for v in (None, [1], 10 ** 400, 'abc'):
            with self.subTest(str(v)[:20]):
                with self.assertRaises(PointError):
                    point.x = v
                with self.assertRaises(PointError):
                    point.y = v
        self.assertEqual(tuple(point), (1.0, 2.0), 'unchanged')

    def test_valid(self):
        for p in ((1, 2.5), [1, 2.5], ('1', '2.5')):
            self.assertEqual(tuple(Point(p)), (1.0, 2.5))
        self.assertEqual(tuple(Point()), (0.0, 0.0))


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
