# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check Bloch sessions and crystal copies against other calculations (#384).

The simulation backend holds one crystal and one Bloch session at a time, and pyEMAPS 2.20.0 didn't
keep track of them in three cases:

- a calculation for another crystal between beginBloch and endBloch changed the session's images,
  by up to 84% of the peak for Silicon after Germanium's vlen, and generateDP there ended the
  Python process;
- reading a session after endBloch ended the process;
- deleting a deep copy of a loaded crystal freed the original's data, and the original's next
  simulation ended the process.

Now a session's results don't depend on the calculations run in between, or the session has
ended and reading it raises BlochError.
"""
import copy
import gc
import os
import pickle
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import numpy as np

from pyemaps import EMC, SIMC, BlochError, Crystal
from pyemaps.errors import BlochListError


def controls():
    # nothing at its default, so that a reset of any setting shows in the images
    return EMC(zone=(1, 1, 0), tilt=(0.3, 0.2), defl=(1.0, 0.5), cl=300, vt=120,
               simc=SIMC(gmax=1.0, excitation=(0.3, 1.0)))


READERS = {
    'getBlochImages': lambda c: c.getBlochImages(sample_thickness=(200, 400, 200), det_size=128,
                                                 device='cpu'),
    'getSCMatrix': lambda c: c.getSCMatrix(ib_coords=(1, 0), rvec=(0.1, 0.2, 0.3)),
    'getIBDetails': lambda c: c.getIBDetails(bPrint=False),
    'getCalculatedBeams': lambda c: c.getCalculatedBeams(),
}


def results(crystal):
    """Everything a session gives, as a list of arrays."""
    images = READERS['getBlochImages'](crystal)
    lacbed = crystal.getBlochImages(sample_thickness=(300, 300, 100), det_size=64, nType=1,
                                    device='cpu')
    _, scm, ev, beams = READERS['getSCMatrix'](crystal)
    _, points = READERS['getIBDetails'](crystal)
    _, calculated = READERS['getCalculatedBeams'](crystal)
    return [im for _, im in images.blochList] + [im for _, im in lacbed.blochList] + \
        [scm, ev, beams, np.array([p['tilt'] for p in points]), calculated]


def pattern(crystal, **kwargs):
    _, dp = crystal.generateDP(em_controls=EMC(**kwargs))
    return [(d.c.x, d.c.y, *tuple(d)[3:]) for d in dp.disks]


def begin(crystal):
    return crystal.beginBloch(sampling=3, dbsize=0.3, em_controls=controls())


class SessionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        si = Crystal.from_builtin('Silicon')
        begin(si)
        cls.expected = results(si)
        si.endBloch()

    def setUp(self):
        self.si, self.ge = Crystal.from_builtin('Silicon'), Crystal.from_builtin('Germanium')
        self.addCleanup(self.si.endBloch)
        self.addCleanup(self.ge.endBloch)

    def check(self, crystal, expected=None):
        for a, b in zip(results(crystal), expected or self.expected, strict=True):
            self.assertTrue(np.array_equal(a, b))

    def check_no_session(self, crystal, message):
        for name, read in READERS.items():
            with self.subTest(method=name), self.assertRaisesRegex(BlochError, message):
                read(crystal)

    def test_other_calculations_leave_it_alone(self):
        def edited_length(si, ge):
            a, si.cell.a = si.cell.a, 6.0
            self.assertEqual(round(si.vlen((1, 0, 0)), 5), 6.0)
            si.cell.a = a

        def copy_deleted(si, ge):
            twin = copy.deepcopy(si)
            twin.vlen((1, 1, 0))
            del twin
            gc.collect()

        def crystals_deleted(si, ge):
            Crystal.from_builtin('Diamond').vlen((1, 0, 0))
            gc.collect()

        calculations = {
            'vlen': lambda si, ge: ge.vlen((1, 0, 0)),
            'angle': lambda si, ge: ge.angle((1, 0, 0), (1, 1, 0)),
            'd2r': lambda si, ge: ge.d2r((1, 0, 0)),
            'r2d': lambda si, ge: ge.r2d((1, 0, 0)),
            'its own vlen': lambda si, ge: si.vlen((1, 0, 0)),
            'its own vlen, edited': edited_length,
            'unload': lambda si, ge: si.unload(),
            'generateCSF': lambda si, ge: ge.generateCSF(kv=300, smax=0.4, sftype=3),
            'its own generateCSF': lambda si, ge: si.generateCSF(kv=300, smax=0.4, sftype=3),
            'generatePowder': lambda si, ge: ge.generatePowder(kv=300),
            'its own generatePowder': lambda si, ge: si.generatePowder(kv=300),
            'generateMxtal': lambda si, ge: ge.generateMxtal(),
            'its own generateMxtal': lambda si, ge: si.generateMxtal(
                trMatrix=[[1, 1, 0], [-1, 1, 0], [0, 0, 1]]),
            'a copy, deleted': copy_deleted,
            'another crystal, deleted': crystals_deleted,
        }
        for name, calculate in calculations.items():
            with self.subTest(calculation=name):
                si, ge = Crystal.from_builtin('Silicon'), Crystal.from_builtin('Germanium')
                begin(si)
                try:
                    calculate(si, ge)
                    self.check(si)
                finally:
                    si.endBloch()

    def test_edited_crystal(self):
        # the session uses the crystal as it was at beginBloch, and the next one the edited one
        begin(self.si)
        self.si.cell.a = self.si.cell.b = self.si.cell.c = 6.0
        self.check(self.si)
        self.assertEqual(round(self.si.vlen((1, 0, 0)), 5), 6.0)
        self.check(self.si)
        self.assertEqual(round(self.si.vlen((1, 0, 0)), 5), 6.0)
        begin(self.si)
        with self.assertRaises(AssertionError):
            self.check(self.si)

    def test_simulations_end_it(self):
        def other_session(si, ge):
            begin(ge)
            # its own results, as without a session before it
            self.check(ge, germanium)
            ge.endBloch()

        begin(self.ge)
        germanium = results(self.ge)
        self.ge.endBloch()
        zone = dict(zone=(1, 1, 1))
        expected = {c.name: pattern(c, **zone) for c in (self.si, self.ge)}
        poles = self.ge.generateStereo()

        def kinematic(crystal):
            self.assertEqual(pattern(crystal, **zone), expected[crystal.name])

        simulations = {
            "Germanium's generateDP": lambda si, ge: kinematic(ge),
            'its generateDP': lambda si, ge: kinematic(si),
            "Germanium's generateStereo":
                lambda si, ge: self.assertEqual(ge.generateStereo(), poles),
            "Germanium's beginBloch": other_session,
        }
        for name, simulate in simulations.items():
            with self.subTest(simulation=name):
                begin(self.si)
                simulate(self.si, self.ge)
                self.check_no_session(self.si, f"Silicon's Bloch session has ended, because "
                                               f'{name} ran')
                begin(self.si)
                self.check(self.si)
                self.si.endBloch()

    def test_no_session(self):
        self.check_no_session(self.si, 'Silicon has no Bloch session')
        begin(self.si)
        self.si.endBloch()
        self.check_no_session(self.si, 'Silicon has no Bloch session')
        self.si.endBloch()      # again, harmless
        # generateBloch ends its own
        self.si.generateBloch(sampling=2, det_size=64, device='cpu')
        self.check_no_session(self.si, 'Silicon has no Bloch session')

    def test_another_crystals_session(self):
        begin(self.si)
        self.check_no_session(self.ge, 'Germanium has no Bloch session')
        self.check_no_session(copy.deepcopy(self.si), 'Silicon has no Bloch session')
        self.ge.endBloch()
        self.check(self.si)

    def test_invalid_input_leaves_it_alone(self):
        begin(self.si)
        for bad in (dict(sampling=0), dict(dbsize=5), dict(omega=1.5)):
            for crystal in (self.si, self.ge):
                with self.subTest(crystal=crystal.name, **bad), self.assertRaises(BlochError):
                    crystal.generateBloch(**{'disk_size' if k == 'dbsize' else k: v
                                             for k, v in bad.items()}) \
                        if crystal is self.ge else crystal.beginBloch(**bad)
        with self.assertRaises(BlochListError):
            self.si.getBlochImages(pix_size=0)
        self.check(self.si)


class CopyTest(unittest.TestCase):
    def test_copies_arent_loaded(self):
        for name, make in {'deepcopy': copy.deepcopy, 'copy': copy.copy,
                           'pickle': lambda c: pickle.loads(pickle.dumps(c))}.items():
            with self.subTest(copy=name):
                si = Crystal.from_builtin('Silicon')
                expected = pattern(si)
                self.assertTrue(si.loaded())
                twin = make(si)
                self.assertFalse(twin.loaded())
                twin.unload()
                self.assertTrue(si.loaded())
                # deleting it ended the process at the original's next simulation
                del twin
                gc.collect()
                self.assertTrue(si.loaded())
                self.assertEqual(pattern(si), expected)
                self.assertEqual(len(si.generatePowder()), 2)

    def test_loaded(self):
        si, ge = Crystal.from_builtin('Silicon'), Crystal.from_builtin('Germanium')
        self.assertFalse(si.loaded())
        si.vlen((1, 0, 0))
        self.assertTrue(si.loaded())
        ge.vlen((1, 0, 0))
        self.assertEqual((si.loaded(), ge.loaded()), (False, True))
        si.unload()
        self.assertTrue(ge.loaded())
        ge.unload()
        self.assertFalse(ge.loaded())


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
