# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check the list of Bloch images: what add refuses, its comparison, and lists from old files."""
import os
import pickle
import sys
import unittest

import numpy as np

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps.ddiffs import BlochImgs, EMC
from pyemaps.errors import BlochListError


class TestBlochImageRobustness(unittest.TestCase):

    def setUp(self):
        self.emc = EMC()
        self.img = np.zeros((8, 8))
        self.images = BlochImgs("Silicon")

    def test_py006_invalid_image_type(self):
        with self.assertRaises(BlochListError):
            self.images.add(
                self.emc, [[1, 2], [3, 4]]
            )

    def test_py007_atomic_insertion(self):
        try:
            self.images.add(
                self.emc,
                self.img,
                beam=("invalid", 0, 0)
            )
        except (ValueError, BlochListError):
            pass
        else:
            self.fail("Invalid beam accepted")

        self.assertEqual(len(self.images.blochList), 0)
        self.assertEqual(len(self.images.beams), 0)

    def test_py008_invalid_miller_indices(self):
        cases = [
            (1.9, 2.8, 3.7),
            (1, 2),
            (1, 2, 3, 4),
            (True, False, True)
        ]

        for beam in cases:
            with self.subTest(beam=beam):
                images = BlochImgs("Silicon")

                with self.assertRaises(BlochListError):
                    images.add(
                        self.emc, self.img, beam=beam
                    )

    def test_py009_metadata_consistency(self):
        self.images.add(
            self.emc, self.img, beam=(1, 1, 1)
        )

        external = self.images.blochList
        external.clear()

        self.assertEqual(
            len(self.images.blochList),
            len(self.images.beams)
        )

    def test_py046_symmetric_equality(self):
        a = BlochImgs("Silicon")
        b = BlochImgs("Silicon")

        a.add(self.emc, self.img.copy())
        a.add(self.emc, self.img.copy())

        b.add(self.emc, self.img.copy())
        b.add(self.emc, np.ones((8, 8)))

        self.assertFalse(a == b)
        self.assertFalse(b == a)

    def test_py046_beam_identity(self):
        a = BlochImgs("Silicon")
        b = BlochImgs("Silicon")

        a.add(self.emc, self.img, beam=(1, 0, 0))
        b.add(self.emc, self.img, beam=(0, 1, 0))

        self.assertFalse(a == b)

    def test_valid_image_insertion(self):
        self.images.add(
            self.emc, self.img, beam=(1, 1, 1)
        )

        self.assertEqual(len(self.images.blochList), 1)
        self.assertEqual(self.images.beams, [(1, 1, 1)])

    def test_identical_images_equal(self):
        a = BlochImgs("Silicon")
        b = BlochImgs("Silicon")

        a.add(self.emc, self.img.copy())
        b.add(self.emc, self.img.copy())

        self.assertTrue(a == b)
        self.assertTrue(b == a)

    def test_valid_sort(self):
        self.images.add(
            self.emc, self.img, beam=(1, 1, 1)
        )

        self.images.sort()

        self.assertEqual(self.images.beams, [(1, 1, 1)])

    def test_list_pickled_without_beams(self):
        # as pyEMAPS pickled lists before it kept the beams and the device
        other = EMC(zone=(1, 1, 0))
        for emc in (self.emc, other):
            self.images.add(emc, self.img.copy())
        for name in ('_beams', '_device', '_gpu_name', '_device_note'):
            del self.images.__dict__[name]
        old = pickle.loads(pickle.dumps(self.images))

        self.assertFalse(hasattr(old, '_beams'))
        self.assertEqual(old.beams, [None, None])
        self.assertEqual((old.device, old.gpu_name, old.device_note), (None, None, ''))
        self.assertTrue(old == old)
        old.sort()
        self.assertEqual(len(old.blochList), 2)
        old.add(self.emc, self.img, beam=(1, 1, 1))
        self.assertEqual(old.beams, [None, None, (1, 1, 1)])

    def test_one_pixel_differs(self):
        # the quick look at a few pixels doesn't decide: a difference between them counts too
        image = np.random.default_rng(1).random((64, 64))
        for pixel in ((0, 0), (1, 1), (30, 17), (63, 63)):
            other = image.copy()
            other[pixel] += 1e-2
            a, b, same = (BlochImgs("Silicon") for _ in range(3))
            a.add(self.emc, image)
            b.add(self.emc, other)
            same.add(self.emc, image + 1e-6)
            self.assertFalse(a == b)
            self.assertFalse(b == a)
            self.assertTrue(a == same)

    def test_compared_with_another_type(self):
        self.assertFalse(self.images == [])
        self.assertFalse(self.images.matches([]))


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
