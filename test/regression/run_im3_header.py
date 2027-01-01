# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check the image count in the header of saved Bloch image stacks (#316).

pyEMAPS 2.15.0 wrote the number of thicknesses as the image count of a saved
LACBED stack, which holds one image per beam and thickness, so a reader that
trusts the header saw only the first images. Each case saves a stack, reads
the raw file back and compares it with the returned images.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
os.environ.setdefault('EMAPS_BLOCH_DEVICE', 'cpu')

from pyemaps import Crystal, TY_LACBED, TY_NORMAL

DET = 64


def read_im3(path):
    raw = Path(path).read_bytes()
    ncol, nrow, ndepth, kind = np.frombuffer(raw[:8], dtype='<u2')
    data = np.frombuffer(raw[8:], dtype='<f4')
    return (int(ncol), int(nrow), int(ndepth), int(kind)), data


class Im3HeaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.old = os.environ.get('PYEMAPS_DATA')
        os.environ['PYEMAPS_DATA'] = cls.folder.name
        cls.si = Crystal.from_builtin('Silicon')
        cls.si.beginBloch(sampling=4)

    @classmethod
    def tearDownClass(cls):
        cls.si.endBloch()
        if cls.old is None:
            os.environ.pop('PYEMAPS_DATA', None)
        else:
            os.environ['PYEMAPS_DATA'] = cls.old
        cls.folder.cleanup()

    def saved(self, thickness, kind):
        before = set(Path(self.folder.name).rglob('*.im3'))
        imgs = self.si.getBlochImages(det_size=DET, sample_thickness=thickness,
                                      nType=kind, bSave=True, device='cpu')
        new = sorted(set(Path(self.folder.name).rglob('*.im3')) - before)
        self.assertEqual(len(new), 1, f'expected one new .im3 file, found {new}')
        return [image for _, image in imgs.blochList], new[0]

    def check(self, thickness, kind):
        images, path = self.saved(thickness, kind)
        (ncol, nrow, ndepth, _), data = read_im3(path)
        # The file name has a one-second time stamp: remove it, so the next save is new.
        path.unlink()
        self.assertEqual((ncol, nrow), (DET, DET))
        self.assertEqual(ndepth, len(images))
        self.assertEqual(data.size, ndepth * DET * DET)
        planes = data.reshape(ndepth, DET, DET)
        for i, image in enumerate(images):
            np.testing.assert_array_equal(planes[i], np.asarray(image, dtype=np.float32),
                                          err_msg=f'plane {i}')
        return ndepth

    def test_normal_one_thickness(self):
        self.assertEqual(self.check((200, 200, 10), TY_NORMAL), 1)

    def test_normal_three_thicknesses(self):
        self.assertEqual(self.check((100, 300, 100), TY_NORMAL), 3)

    def test_lacbed_one_thickness(self):
        self.assertGreater(self.check((200, 200, 10), TY_LACBED), 1)

    def test_lacbed_three_thicknesses(self):
        n = self.check((100, 300, 100), TY_LACBED)
        self.assertEqual(n % 3, 0)
        self.assertGreater(n, 3)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
