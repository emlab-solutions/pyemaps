# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that a horizontal axis not perpendicular to the zone axis is recorded and warned about (#354).

The simulation replaces a horizontal axis that isn't perpendicular to the zone axis with one it
chooses. pyEMAPS 2.18.0 kept the axis given in the controls, without a word, so the panel beside
a pattern, and a series' captions, showed an axis the pattern didn't use. generateDP (and
generateDif through it), beginBloch (and generateBloch), generateStereo and generateDPDB now
record the axis used, and warn that the axis given was replaced. An axis an earlier simulation
chose, in controls used again, is replaced quietly: the caller didn't give it.

Each test checks that the recorded axis is the one used: the same result comes out of the
recorded axis given directly, with no warning. The warning points at the line that called
pyEMAPS, even through generateDif and generateBloch.
"""
import os
import sys
import unittest
import warnings
from unittest import mock

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import numpy as np

from pyemaps import EMC, Crystal, DEF_XAXIS, PyemapsWarning
from pyemaps.diffract import dif

# (zone axis, a horizontal axis that isn't perpendicular to it)
CASES = [((1, 1, 1), (0, 2, 0)), ((0, 1, 1), (2, 2, 0)), ((1, 1, 0), (2, 0, 0))]
HERE = os.path.normcase(os.path.abspath(__file__))


class Stop(Exception):
    pass


def controls(zone, xaxis=DEF_XAXIS):
    emc = EMC(zone=zone)
    emc.xaxis = xaxis
    return emc


def dot(u, v):
    return sum(a * b for a, b in zip(u, v))


class HorizontalAxisTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.si = Crystal.from_builtin('Silicon')

    def axis_warnings(self, call, emc):
        """Run call(emc); return its result and the warnings about the horizontal axis."""
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            result = call(emc)
        return result, [w for w in caught if 'horizontal axis' in str(w.message)]

    def warned(self, call, zone, xaxis):
        """Run call on controls with this zone and axis: check that it records an axis
        perpendicular to the zone and warns once about the replacement, at this file. Return
        the result and the controls."""
        emc = controls(zone, xaxis)
        result, caught = self.axis_warnings(call, emc)
        used = emc.xaxis
        self.assertNotEqual(used, xaxis)
        self.assertEqual(dot(used, zone), 0, 'the axis used must be perpendicular to the zone')
        self.assertEqual(len(caught), 1, [str(w.message) for w in caught])
        w = caught[0]
        self.assertTrue(issubclass(w.category, PyemapsWarning))
        self.assertIn('({} {} {})'.format(*xaxis), str(w.message))
        self.assertIn('({} {} {})'.format(*used), str(w.message))
        self.assertEqual(os.path.normcase(os.path.abspath(w.filename)), HERE,
                         'the warning must point at the caller')
        return result, emc

    def quiet(self, call, zone, xaxis=DEF_XAXIS):
        """Run call on controls with this zone and axis: check that it doesn't warn. Return the
        result and the controls."""
        emc = controls(zone, xaxis)
        result, caught = self.axis_warnings(call, emc)
        self.assertEqual(caught, [])
        return result, emc

    def test_generateDP(self):
        call = lambda e: self.si.generateDP(em_controls=e)[1]
        for zone, xaxis in CASES:
            with self.subTest(zone=zone, xaxis=xaxis):
                dp, emc = self.warned(call, zone, xaxis)
                dp_used, emc_used = self.quiet(call, zone, emc.xaxis)
                self.assertEqual(emc_used.xaxis, emc.xaxis)
                self.assertEqual(dp, dp_used)

    def test_generateDif(self):
        # generateDif calls generateDP: the warning still points here
        for zone, xaxis in CASES:
            with self.subTest(zone=zone, xaxis=xaxis):
                _, emc = self.warned(lambda e: self.si.generateDif(em_controls=e), zone, xaxis)
                _, emc_dp = self.warned(lambda e: self.si.generateDP(em_controls=e), zone, xaxis)
                self.assertEqual(emc.xaxis, emc_dp.xaxis)

    def test_beginBloch(self):
        def begin(e):
            n = self.si.beginBloch(em_controls=e)[0]
            self.si.endBloch()
            return n
        for zone, xaxis in CASES:
            with self.subTest(zone=zone, xaxis=xaxis):
                n, emc = self.warned(begin, zone, xaxis)
                n_used, emc_used = self.quiet(begin, zone, emc.xaxis)
                self.assertEqual((n, emc_used.xaxis), (n_used, emc.xaxis))

    def test_generateBloch(self):
        # generateBloch calls beginBloch: the warning still points here, and the images are
        # the ones made with the axis recorded
        call = lambda e: self.si.generateBloch(em_controls=e, sampling=3, det_size=128,
                                               device='cpu')
        zone, xaxis = CASES[0]
        imgs, emc = self.warned(call, zone, xaxis)
        imgs_used, _ = self.quiet(call, zone, emc.xaxis)
        self.assertEqual(len(imgs.blochList), len(imgs_used.blochList))
        for (_, a), (_, b) in zip(imgs.blochList, imgs_used.blochList):
            self.assertTrue(np.array_equal(a, b))

    def test_generateStereo(self):
        call = lambda e: self.si.generateStereo(em_controls=e)
        for zone, xaxis in CASES:
            with self.subTest(zone=zone, xaxis=xaxis):
                stereo, emc = self.warned(call, zone, xaxis)
                stereo_used, _ = self.quiet(call, zone, emc.xaxis)
                self.assertEqual(stereo, stereo_used)

    def test_perpendicular_axis_kept(self):
        zone, xaxis = (1, 1, 1), (2, -2, 0)
        for name, call in (('generateDP', lambda e: self.si.generateDP(em_controls=e)),
                           ('generateStereo', lambda e: self.si.generateStereo(em_controls=e))):
            with self.subTest(name):
                _, emc = self.quiet(call, zone, xaxis)
                self.assertEqual(emc.xaxis, xaxis)

    def test_default_axis_recorded_quietly(self):
        for zone, _ in CASES:
            with self.subTest(zone=zone):
                _, emc = self.quiet(lambda e: self.si.generateDP(em_controls=e), zone)
                self.assertNotEqual(emc.xaxis, DEF_XAXIS)
                self.assertEqual(dot(emc.xaxis, zone), 0)

    def test_reused_controls_quiet(self):
        # The first run records the axis it chose. On another zone axis it isn't perpendicular,
        # but the caller never gave it: no warning. An axis the caller then sets still warns.
        for name, call in (('generateDP', lambda e: self.si.generateDP(em_controls=e)),
                           ('generateStereo', lambda e: self.si.generateStereo(em_controls=e))):
            with self.subTest(name):
                _, emc = self.quiet(call, (0, 0, 1))
                first = emc.xaxis
                emc.zone = (1, 1, 1)
                self.assertNotEqual(dot(first, emc.zone), 0)
                _, caught = self.axis_warnings(call, emc)
                self.assertEqual(caught, [])
                self.assertEqual(dot(emc.xaxis, emc.zone), 0)
                emc.xaxis = first
                _, caught = self.axis_warnings(call, emc)
                self.assertEqual(len(caught), 1)

    def test_reused_controls_choose_again(self):
        # An axis chosen for one zone axis or crystal can be perpendicular to the next zone axis
        # too. It was kept then, so the result depended on what the controls were used for before.
        zones = [(0, 0, 1), (0, 1, 1), (1, 1, 1), (1, 1, 0), (1, 0, 0), (1, 1, 2), (0, 1, 2)]
        zinc = Crystal.from_builtin('Zinc_HCP')
        for name, call in (('generateDP', lambda c, e: c.generateDP(em_controls=e)[1]),
                           ('generateStereo', lambda c, e: c.generateStereo(em_controls=e))):
            fresh = {}
            for zone in zones:
                emc = EMC(zone=zone)
                fresh[zone] = call(self.si, emc), emc.xaxis
            for crystal in (self.si, zinc):
                for before in zones:
                    emc = EMC(zone=before)
                    for zone in zones:
                        with self.subTest(name, first=crystal.name, before=before, zone=zone):
                            emc.zone = before
                            call(crystal, emc)
                            emc.zone = zone
                            result = call(self.si, emc)
                            self.assertEqual(emc.xaxis, fresh[zone][1])
                            self.assertEqual(result, fresh[zone][0])

    def dpdb(self, **kw):
        """A call to generateDPDB that stops short of making the database, which needs a license,
        when it asks for the file name: the axis is settled by then. It returns the axis the
        backend used."""
        def call(emc):
            with mock.patch.object(Crystal, '_getDPDBFN', side_effect=Stop), \
                    self.assertRaises(Stop):
                self.si.generateDPDB(emc=emc, **kw)
            return tuple(int(v) for v in dif.get_xaxis())
        return call

    def test_generateDPDB(self):
        for zone, xaxis in CASES:
            with self.subTest(zone=zone, xaxis=xaxis):
                # given in the controls, and as xa
                used, emc = self.warned(self.dpdb(), zone, xaxis)
                self.assertEqual(emc.xaxis, used)
                emc = controls(zone)
                used, caught = self.axis_warnings(self.dpdb(xa=xaxis), emc)
                self.assertEqual((len(caught), emc.xaxis), (1, used))
                # none given
                used, emc = self.quiet(self.dpdb(), zone)
                self.assertEqual(emc.xaxis, used)
                self.assertEqual(dot(used, zone), 0)

    def test_generateDPDB_axis_choice(self):
        zone, a, b = (1, 1, 1), (0, 2, -2), (2, 0, -2)
        used, emc = self.quiet(self.dpdb(), zone, a)
        self.assertEqual((used, emc.xaxis), (a, a), 'the axis set in the controls is used')
        used, emc = self.quiet(self.dpdb(xa=b), zone, a)
        self.assertEqual((used, emc.xaxis), (b, b), 'xa comes before the one in the controls')
        # an axis an earlier simulation chose isn't the caller's: the backend chooses again
        emc = controls((0, 0, 1))
        self.si.generateDP(em_controls=emc)
        emc.zone = zone
        used, caught = self.axis_warnings(self.dpdb(), emc)
        self.assertEqual((used, caught), (self.dpdb()(controls(zone)), []))

    def test_stereo_without_controls_quiet(self):
        # Without controls there is nothing to record: the default xa, (0, 2, 0), isn't
        # perpendicular to most zone axes, and the simulation chooses another quietly.
        for zone, xaxis in CASES:
            with self.subTest(zone=zone, xaxis=xaxis):
                with warnings.catch_warnings():
                    warnings.simplefilter('error', PyemapsWarning)
                    self.si.generateStereo(zone=zone)
                    self.si.generateStereo(xa=xaxis, zone=zone)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
