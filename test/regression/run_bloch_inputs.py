# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check the sizes and thicknesses of Bloch images, and the stereodiagram's zone axis (#384).

pyEMAPS 2.20.0 took a negative sample thickness, in which the beams grow instead of being
absorbed, and a zero or negative pixel or detector size. generateStereo never returned for the
zone axis (0, 0, 0), which the microscope controls already refused.
"""
import os
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import numpy as np

from pyemaps import EMC, SIMC, BlochError, Crystal, EMCError, StereodiagramError
from pyemaps.errors import BlochListError

FAST = dict(sampling=2, det_size=64, device='cpu')

BAD_IMAGES = [dict(sample_thickness=t) for t in
              ((-200, -200, 100), (-200, 200, 100), (200, 100, 100), (200, 100, -50),
               (100, 200, 0), (100, 200, -50), (100, 200), (100.5, 200, 100))] + \
             [{k: v} for k in ('pix_size', 'det_size') for v in (0, -1, -25, 2.5, '25')]


class BlochInputsTest(unittest.TestCase):
    def setUp(self):
        self.si = Crystal.from_builtin('Silicon')
        self.addCleanup(self.si.endBloch)

    def test_images(self):
        for bad in BAD_IMAGES:
            with self.subTest(**bad), self.assertRaises(BlochListError):
                self.si.generateBloch(**{**FAST, **bad})
        self.si.beginBloch(sampling=2)
        for bad in BAD_IMAGES:
            with self.subTest('in a session', **bad), self.assertRaises(BlochListError):
                self.si.getBlochImages(**{'det_size': 64, 'device': 'cpu', **bad})

    def test_smallest_values(self):
        images = self.si.generateBloch(**{**FAST, 'sample_thickness': (0, 100, 100)})
        self.assertEqual([emc.simc.sth for emc, _ in images.blochList], [0, 100])
        self.assertTrue(all(np.all(np.isfinite(im)) for _, im in images.blochList))
        image = self.si.generateBloch(sampling=2, det_size=1, pix_size=1, device='cpu')
        self.assertEqual(image.blochList[0][1].shape, (1, 1))

    def test_scattering_matrix(self):
        self.si.beginBloch(sampling=2)
        for bad in (-200, -1, 2.5, '200'):
            with self.subTest(thickness=bad), self.assertRaises(BlochError):
                self.si.getSCMatrix(sample_thickness=bad)
        self.assertGreater(self.si.getSCMatrix(sample_thickness=0)[0], 0)

    def test_controls(self):
        emc = EMC()
        for name, bad in (('pix_size', 0), ('pix_size', -25), ('pix_size', 2.5),
                          ('det_size', 0), ('det_size', -512), ('det_size', '512')):
            with self.subTest(name, value=bad), self.assertRaises(EMCError):
                emc(**{name: bad})
        with self.assertRaises(EMCError):
            emc.simc(sth=-200)
        # they kept their values
        self.assertEqual(emc, EMC())
        emc(pix_size=1, det_size=1)
        emc.simc(sth=0)
        self.assertEqual((emc.pix_size, emc.det_size, emc.simc.sth), (1, 1, 0))


class StereoZoneTest(unittest.TestCase):
    def test_zero_zone(self):
        si = Crystal.from_builtin('Silicon')
        for zone in ((0, 0, 0), [0, 0, 0], (0.0, 0.0, 0.0)):
            with self.subTest(zone=zone), self.assertRaisesRegex(StereodiagramError, 'zone'):
                si.generateStereo(zone=zone)
        # a zero horizontal axis lets the simulation choose one
        self.assertTrue(si.generateStereo(xa=(0, 0, 0), zone=(1, 1, 1)))


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
