# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that the simulation methods use the mode, disk size and other settings set in the controls.

generateDP takes the mode and disk size as arguments, and generateBloch (and beginBloch,
getBlochImages and getSCMatrix) the aperture, omega, sampling, disk size, pixel size, detector
size and thickness. The controls have them too, but pyEMAPS 2.18.0 ignored the ones set there
without a word: emc.dsize = 0.3 ran with 0.16, and the controls then said 0.16.

An argument now comes first, then the value the caller set in the controls, then the default.
The simulations record the values they ran with in the controls; those aren't the caller's, so
they must not carry over to the next run with the same controls.
"""
import copy
import os
import pickle
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import numpy as np

from pyemaps import (DEF_CBED_DSIZE, DEF_SAMPLING, EMC, SIMC, BlochError, BlochListError, Crystal,
                     EMCError)

# generateBloch's argument, the control, whether it's in simc, and a value other than the default
BLOCH = [('aperture', 'aperture', False, 0.5), ('disk_size', 'dsize', False, 0.3),
         ('pix_size', 'pix_size', False, 40), ('det_size', 'det_size', False, 100),
         ('omega', 'omega', True, 20), ('sampling', 'sampling', True, 5),
         ('sample_thickness', 'sth', True, 900)]
# A small image and few sampling points, for speed, where the test isn't about them
FAST = {'det_size': 128, 'sampling': 3}


def bloch_controls(**given):
    emc = EMC(cl=200, simc=SIMC(gmax=2.0))    # enough beams for omega to matter
    for k, v in given.items():
        setattr(emc.simc if k in ('omega', 'sampling', 'sth') else emc, k, v)
    return emc


class ControlsValuesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.si = Crystal.from_builtin('Silicon')

    def dp(self, emc=None, **kw):
        return self.si.generateDP(em_controls=EMC() if emc is None else emc, **kw)[1]

    def bloch(self, emc, **kw):
        """generateBloch's images as an array, and the first one's controls."""
        imgs = self.si.generateBloch(em_controls=emc, device='cpu', **kw).blochList
        return np.array([im for _, im in imgs]), imgs[0][0]

    def test_generateDP(self):
        normal, cbed, wide = self.dp(), self.dp(mode=2), self.dp(mode=2, dsize=0.3)
        self.assertNotEqual(normal, cbed)
        self.assertNotEqual(cbed, wide)

        emc = EMC()
        emc.mode = 2
        self.assertEqual(self.dp(emc), cbed)
        self.assertEqual((emc.mode, emc.dsize), (2, DEF_CBED_DSIZE))
        emc(dsize=0.3)
        self.assertEqual(self.dp(emc), wide)
        self.assertEqual((emc.mode, emc.dsize), (2, 0.3))
        # the disk size alone doesn't turn a normal pattern into CBED
        emc = EMC()
        emc.dsize = 0.3
        self.assertEqual(self.dp(emc), normal)
        self.assertEqual(self.dp(emc, mode=2), wide)

    def test_generateDP_argument_first(self):
        emc = EMC()
        emc(mode=2, dsize=0.3)
        self.assertEqual(self.dp(emc, mode=1), self.dp())
        self.assertEqual(emc.mode, 1, 'the controls record the mode used')
        self.assertEqual(self.dp(emc, dsize=0.2), self.dp(mode=2, dsize=0.2))
        self.assertEqual(emc.dsize, 0.2, 'the controls record the disk size used')
        # the arguments were for those calls only
        self.assertEqual(self.dp(emc), self.dp(mode=2, dsize=0.3))

    def test_generateDP_recorded_values_dont_carry_over(self):
        emc = EMC()
        self.dp(emc, mode=2, dsize=0.3)
        self.assertEqual((emc.mode, emc.dsize), (2, 0.3))
        self.assertEqual(self.dp(emc, mode=2), self.dp(mode=2))
        self.assertEqual(self.dp(emc), self.dp())
        self.assertEqual(emc.mode, 1)

    def test_generateDif(self):
        emc = EMC()
        emc(mode=2, dsize=0.3)
        dif = self.si.generateDif(em_controls=emc)
        self.assertEqual(dif.mode, 2)
        self.assertEqual(dif.diffList[0][1], self.dp(mode=2, dsize=0.3))
        self.assertEqual(self.si.generateDif().mode, 1)
        self.assertEqual(self.si.generateDif(mode=1, em_controls=emc).mode, 1)

    def test_generateBloch(self):
        for arg, control, in_simc, value in BLOCH:
            with self.subTest(control):
                fast = {k: v for k, v in FAST.items() if k != arg}
                a = (value, value, 100) if arg == 'sample_thickness' else value
                default, _ = self.bloch(bloch_controls(), **fast)
                expected, _ = self.bloch(bloch_controls(), **fast, **{arg: a})
                self.assertFalse(np.array_equal(default, expected), 'the value must matter')
                emc = bloch_controls(**{control: value})
                images, used = self.bloch(emc, **fast)
                self.assertTrue(np.array_equal(images, expected))
                self.assertEqual(getattr(used.simc if in_simc else used, control), value)

    def test_generateBloch_argument_first(self):
        emc = bloch_controls(dsize=0.3, sampling=5, det_size=100, sth=900)
        args = dict(disk_size=0.2, sampling=3, det_size=128, sample_thickness=(300, 500, 200))
        images, used = self.bloch(emc, **args)
        self.assertTrue(np.array_equal(images, self.bloch(bloch_controls(), **args)[0]))
        self.assertEqual((used.dsize, used.simc.sampling, used.det_size, used.simc.sth),
                         (0.2, 3, 128, 300))
        # the arguments were for that call only
        images, used = self.bloch(emc)
        self.assertEqual((used.dsize, used.simc.sampling, used.det_size, used.simc.sth),
                         (0.3, 5, 100, 900))
        self.assertTrue(np.array_equal(images, self.bloch(
            bloch_controls(), disk_size=0.3, sampling=5, det_size=100,
            sample_thickness=(900, 900, 100))[0]))

    def test_generateBloch_recorded_values_dont_carry_over(self):
        emc = bloch_controls()
        self.bloch(emc, disk_size=0.3, sampling=5, omega=12, aperture=0.5, pix_size=40, det_size=100)
        self.assertEqual((emc.mode, emc.dsize, emc.simc.sampling), (2, 0.3, 5))
        images, used = self.bloch(emc)
        self.assertEqual((used.dsize, used.simc.sampling), (DEF_CBED_DSIZE, DEF_SAMPLING))
        self.assertTrue(np.array_equal(images, self.bloch(bloch_controls())[0]))
        # nor into another kind of simulation: Bloch simulations record mode 2
        kinematic = lambda e: self.si.generateDP(em_controls=e)
        self.assertEqual(kinematic(emc)[1], kinematic(bloch_controls())[1])
        # nor from an image's own controls, a copy
        used.mode = None
        self.assertEqual(kinematic(used)[0].mode, 1)

    def test_session(self):
        emc = bloch_controls(sampling=3, det_size=100, sth=900)
        try:
            n, points = self.si.beginBloch(em_controls=emc)
            _, scm, _, _ = self.si.getSCMatrix()
            _, scm_900, _, _ = self.si.getSCMatrix(sample_thickness=900)
            _, scm_200, _, _ = self.si.getSCMatrix(sample_thickness=200)
            image = self.si.getBlochImages(device='cpu').blochList[0][1]
            thin = self.si.getBlochImages(sample_thickness=(200, 200, 100),
                                          device='cpu').blochList[0][1]
        finally:
            self.si.endBloch()
        try:
            self.assertEqual(n, self.si.beginBloch(sampling=3, em_controls=bloch_controls())[0])
        finally:
            self.si.endBloch()
        self.assertTrue(np.array_equal(scm, scm_900))
        self.assertFalse(np.array_equal(scm, scm_200))
        self.assertEqual(image.shape, (100, 100))
        self.assertFalse(np.array_equal(image, thin))

    def test_whole_numbers(self):
        # the controls take these as any number, the simulation as whole numbers
        whole, _ = self.bloch(bloch_controls(omega=12, sth=900), **FAST)
        self.assertTrue(np.array_equal(self.bloch(bloch_controls(omega=12.0, sth=900.0), **FAST)[0],
                                       whole))
        with self.assertRaisesRegex(BlochError, 'omega must be a whole number, not 10.5'):
            self.bloch(bloch_controls(omega=10.5), **FAST)
        with self.assertRaisesRegex(BlochListError, 'whole numbers.*250.5'):
            self.bloch(bloch_controls(sth=250.5), **FAST)
        with self.assertRaisesRegex(BlochError, 'range'):
            self.bloch(bloch_controls(dsize=5), **FAST)

    def test_controls(self):
        emc = EMC()
        emc(mode=2, dsize=0.3)
        emc.simc.sampling = 20
        # None sets the default again
        other = copy.copy(emc)
        other.dsize = None
        self.assertEqual((other._setting('dsize'), emc._setting('dsize')), (DEF_CBED_DSIZE, 0.3))
        # a value the control doesn't accept isn't kept
        with self.assertRaises(EMCError):
            emc.dsize = 0.0001
        self.assertEqual(emc._setting('dsize'), 0.3)
        # copies keep them, as for another process
        for c in (copy.deepcopy(emc), pickle.loads(pickle.dumps(emc))):
            self.assertEqual((c, c._setting('mode'), c._setting('dsize'), c.simc._setting('sampling')),
                             (emc, 2, 0.3, 20))
        # controls pickled by earlier versions have none
        old = copy.deepcopy(emc)
        del old.__dict__['_given'], old.simc.__dict__['_given']
        self.assertEqual((old._setting('mode'), old.simc._setting('sampling')), (1, DEF_SAMPLING))
        old.mode = 2
        self.assertEqual((old._setting('mode'), EMC()._setting('mode')), (2, 1))
        # who set a value doesn't matter when controls are compared and sorted
        recorded = EMC()
        recorded._record(mode=2, dsize=0.3)
        recorded.simc._record(sampling=20)
        self.assertEqual(recorded, emc)
        self.assertFalse(recorded < emc or emc < recorded)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
