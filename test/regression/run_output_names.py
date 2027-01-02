# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that no saved result overwrites another, and that getSCMatrix takes getIBDetails' points.

Results are named after the crystal and the time, in whole seconds. In pyEMAPS 2.20.0, two
results of a crystal saved in the same second got the same name, and the second replaced the
first without a word. Here the time in the names stands still, so every save is in the same second.

getIBDetails also gave its sampling points as NumPy integers, and getSCMatrix, which its guide
sends users to getIBDetails for, took only Python ones.
"""
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
os.environ.setdefault('EMAPS_BLOCH_DEVICE', 'cpu')

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from pyemaps import BlochError, Crystal, fileutils

STAMP = 'Silicon-20270102093015'
DET = 64


class OutputNamesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for patch in (mock.patch.object(fileutils, 'pyemaps_datahome', folder.name),
                      mock.patch.object(fileutils, 'auto_fn', lambda name: STAMP)):
            patch.start()
            self.addCleanup(patch.stop)
        self.si = Crystal.from_builtin('Silicon')

    def files(self, ty):
        return sorted(p.name for p in (self.folder / ty).iterdir())

    def test_bloch_images(self):
        self.si.beginBloch(sampling=4)
        self.addCleanup(self.si.endBloch)
        for i, thickness in enumerate((100, 900, 2000)):
            image = self.si.getBlochImages(det_size=DET, sample_thickness=(thickness, thickness, 1),
                                           bSave=True, device='cpu')[0][1]
            with self.subTest(thickness=thickness):
                name = STAMP + ('' if i == 0 else f'_{i + 1}') + '.im3'
                saved = np.fromfile(self.folder / 'bloch' / name, dtype='<f4', offset=8)
                np.testing.assert_array_equal(saved.reshape(DET, DET), image)
        self.assertEqual(len(self.files('bloch')), 3)

    def test_xyz(self):
        one = self.si.generateMxtal(cellbox=[[0, 0, 0], [1, 1, 1]])
        two = self.si.generateMxtal(cellbox=[[0, 0, 0], [2, 1, 1]])
        for mx in (one, two):
            self.assertEqual(self.si.writeXYZ(mx), 0)
        self.assertEqual(self.files('mxtal'), [STAMP + '.xyz', STAMP + '_2.xyz'])
        self.assertEqual((self.folder / 'mxtal' / (STAMP + '.xyz')).read_text(), str(one))
        self.assertEqual((self.folder / 'mxtal' / (STAMP + '_2.xyz')).read_text(), str(two))

    def test_named_by_the_user(self):
        """A file the user names is replaced, as before."""
        one = self.si.generateMxtal(cellbox=[[0, 0, 0], [1, 1, 1]])
        two = self.si.generateMxtal(cellbox=[[0, 0, 0], [2, 1, 1]])
        for mx in (one, two):
            self.assertEqual(self.si.writeXYZ(mx, 'mine'), 0)
        self.assertEqual(self.files('mxtal'), ['mine.xyz'])
        self.assertEqual((self.folder / 'mxtal' / 'mine.xyz').read_text(), str(two))

    def test_plots(self):
        """Numbered images of two plots: the second plot's image 1 isn't the first's image 2."""
        from pyemaps import display
        plotter = display.DifPlotter()
        plotter.save, plotter.type, plotter.save_size = 1, display.TY_DIF, None
        plotter.fig = plt.figure(figsize=(1, 1))
        self.addCleanup(plt.close, plotter.fig)
        for _ in range(2):
            for suffix in ('-1', '-2'):
                plotter._saveFigure(suffix)
        self.assertEqual(self.files('dif'), sorted(STAMP + end for end in
                                                   ('-1.png', '-2.png', '_2-1.png', '_2-2.png')))
        for p in (self.folder / 'dif').iterdir():
            self.assertTrue(p.read_bytes().startswith(b'\x89PNG'), p.name)

    def test_at_once(self):
        """Saves side by side each get a file of their own."""
        fileutils.find_pyemaps_datahome('bloch')        # makes the folder
        with ThreadPoolExecutor(8) as pool:
            names = list(pool.map(lambda _: fileutils._new_file('Silicon', 'bloch', '.im3'),
                                  range(100)))
        self.assertEqual(len(set(names)), 100)
        self.assertEqual(len(self.files('bloch')), 100)

    def test_failed_save(self):
        """A name too long for emaps is an error, and leaves no file behind."""
        self.si.beginBloch(sampling=4)
        self.addCleanup(self.si.endBloch)
        long = 'x' * (256 - len(str(self.folder / 'bloch')) - len('.im3'))
        with mock.patch.object(fileutils, 'auto_fn', lambda name: long):
            with self.assertRaisesRegex(BlochError, 'must not exceed 255'):
                self.si.getBlochImages(det_size=DET, bSave=True, device='cpu')
        self.assertEqual(self.files('bloch'), [])

    def test_folder_missing(self):
        """A folder that can't be written to gives the same error as before."""
        mx = self.si.generateMxtal(cellbox=[[0, 0, 0], [1, 1, 1]])
        gone = str(self.folder / 'gone')
        with mock.patch.object(fileutils, 'find_pyemaps_datahome', lambda home_type: gone):
            self.assertEqual(self.si.writeXYZ(mx), -1)


class SamplingPointsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.si = Crystal.from_builtin('Silicon')
        cls.n, cls.points = cls.si.beginBloch(sampling=3)

    @classmethod
    def tearDownClass(cls):
        cls.si.endBloch()

    def test_points_of_get_ib_details(self):
        n, details = self.si.getIBDetails(bPrint=False)
        self.assertEqual(n, self.n)
        self.assertEqual([d['ib'] for d in details], [tuple(p) for p in self.points])
        for d in details:
            self.assertEqual([type(v) for v in d['ib']], [int, int])
            self.assertGreater(self.si.getSCMatrix(ib_coords=d['ib'])[0], 0)

    def test_kinds_of_numbers(self):
        point = tuple(self.points[-1])
        self.assertNotEqual(point, (0, 0))
        n, scm, ev, beams = self.si.getSCMatrix(ib_coords=point)
        for given in (list(point), np.array(point), np.array(point, dtype=np.int32),
                      tuple(float(v) for v in point)):
            with self.subTest(given=repr(given)):
                got = self.si.getSCMatrix(ib_coords=given)
                self.assertEqual(got[0], n)
                for a, b in zip(got[1:], (scm, ev, beams)):
                    np.testing.assert_array_equal(a, b)

    def test_not_a_point(self):
        for given in (None, 1, (0,), (0, 0, 0), (0.5, 0), ('a', 'b'), (float('nan'), 0)):
            with self.subTest(given=given), self.assertRaisesRegex(BlochError, 'ib_coords must be'):
                self.si.getSCMatrix(ib_coords=given)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
