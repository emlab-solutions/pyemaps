# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that a stereodiagram's controls show the horizontal axis it used (#352).

pyEMAPS 2.18.0's generateStereo took its own xa, tilt and zone and never read an EMC, so
showStereo's panel showed the paired EMC's horizontal axis, (0 0 0) by default, while the
stereodiagram had used (0 2 0) or, for a zone axis that (0 2 0) isn't perpendicular to, an axis
the simulation chose. generateStereo now takes em_controls and records the axis it used when
the controls leave it at (0, 0, 0).

Each test checks that the recorded axis is the one used: the same stereodiagram comes out of
xa, tilt and zone given directly.
"""
import os
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import EMC, Crystal, DEF_XAXIS, EMCError, StereodiagramError

ZONES = [(0, 0, 1), (1, 1, 1), (1, -1, 1), (-3, 3, 1), (0, 1, 1)]


class StereoAxisTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.si = Crystal.from_builtin('Silicon')

    def direct(self, emc):
        """The stereodiagram for emc's zone, tilt and horizontal axis, given directly."""
        return self.si.generateStereo(xa=emc.xaxis, tilt=emc.tilt, zone=emc.zone)

    def test_records_the_axis_it_chose(self):
        for zone in ZONES:
            with self.subTest(zone=zone):
                emc = EMC(zone=zone)
                stereo = self.si.generateStereo(em_controls=emc)
                self.assertNotEqual(emc.xaxis, DEF_XAXIS)
                self.assertEqual(sum(a * b for a, b in zip(emc.xaxis, zone)), 0,
                                 'the horizontal axis must be perpendicular to the zone axis')
                self.assertEqual(stereo, self.direct(emc))

    def test_panel_shows_the_axis_used(self):
        emc = EMC(zone=(0, 0, 1))
        self.si.generateStereo(em_controls=emc)
        row = [r for r in emc._rows() if r[1] == 'Horizontal axis']
        self.assertEqual(row[0][2], '({} {} {})'.format(*emc.xaxis))
        self.assertNotEqual(row[0][2], '(0 0 0)')

    def test_explicit_axis_kept(self):
        emc = EMC(zone=(0, 0, 1))
        emc.xaxis = (2, 0, 0)
        stereo = self.si.generateStereo(em_controls=emc)
        self.assertEqual(emc.xaxis, (2, 0, 0))
        self.assertEqual(stereo, self.si.generateStereo(xa=(2, 0, 0), zone=(0, 0, 1)))

    def test_tilt_used(self):
        emc = EMC(tilt=(1.0, 0.0))
        stereo = self.si.generateStereo(em_controls=emc)
        self.assertEqual(stereo, self.direct(emc))
        self.assertNotEqual(stereo, self.si.generateStereo(em_controls=EMC()))

    def test_defaults_without_controls_unchanged(self):
        self.assertEqual(self.si.generateStereo(),
                         self.si.generateStereo(xa=(0, 2, 0), tilt=(0.0, 0.0), zone=(0, 0, 1)))
        # the positional form of earlier releases
        self.assertEqual(self.si.generateStereo((0, 2, 0), (0.0, 0.0), (1, 1, 1)),
                         self.si.generateStereo(zone=(1, 1, 1)))

    def test_controls_and_orientation_together_refused(self):
        for kwargs in ({'zone': (0, 0, 1)}, {'tilt': (0.0, 0.0)}, {'xa': (0, 2, 0)}):
            with self.subTest(**kwargs):
                emc = EMC()
                with self.assertRaises(StereodiagramError):
                    self.si.generateStereo(em_controls=emc, **kwargs)
                self.assertEqual(emc.xaxis, DEF_XAXIS)

    def test_controls_must_be_emc(self):
        with self.assertRaises(EMCError):
            self.si.generateStereo(em_controls={'zone': (0, 0, 1)})


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
