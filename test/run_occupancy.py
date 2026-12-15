# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check structure-factor amplitudes against explicit site weights."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import Crystal, EMC


def factors(crystal, sftype):
    rows = crystal.generateCSF(kv=100, smax=0.3, sftype=sftype)[1:]
    return {r['hkl']: complex(r['amp_re'], r['phase_im']) for r in rows}


class OccupancyTest(unittest.TestCase):
    def test_single_site(self):
        for sftype in (1, 3):
            full = factors(Crystal.from_builtin('Silicon'), sftype)[1, 1, 1]
            self.assertGreater(abs(full), 0)
            for occ in (0.5, 0.0):
                with self.subTest(sftype=sftype, occupancy=occ):
                    si = Crystal.from_builtin('Silicon')
                    si.atoms[0].loc[-1] = occ
                    self.assertEqual(factors(si, sftype)[1, 1, 1], occ * full)

    def test_vacant_site(self):
        # A site with zero weight must give the same diffraction as removing
        # that site. This holds even for intensities that are nonlinear in F.
        vacant = Crystal.from_builtin('GalliumArsenide')
        vacant.atoms[1].loc[-1] = 0.0
        removed = Crystal.from_builtin('GalliumArsenide')
        removed.atoms.pop(1)

        def disks(crystal):
            _, pattern = crystal.generateDP(em_controls=EMC())
            return [tuple(d) for d in pattern.disks]

        def image(crystal):
            images = crystal.generateBloch(sampling=4, det_size=128, device='cpu',
                                           sample_thickness=(200, 200, 100))
            return images.blochList[0][1]

        self.assertEqual(disks(vacant), disks(removed))
        powder = removed.generatePowder()
        self.assertGreater(powder[1].max(), 0)
        np.testing.assert_array_equal(vacant.generatePowder(), powder)
        np.testing.assert_array_equal(image(vacant), image(removed))

    def test_mixed_site(self):
        # The pure XTL controls omit occupancy. Put the mixed site away
        # from the origin in P1 to exercise both real and imaginary parts.
        header = 'crystal Mixed: dw = iso\ncell 4 4 4 90 90 90\n'
        cif = """data_mixed
_cell_length_a 4
_cell_length_b 4
_cell_length_c 4
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_Int_Tables_number 1
loop_
_symmetry_equiv_pos_as_xyz
x,y,z
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_B_iso_or_equiv
_atom_site_occupancy
Si 0.125 0.25 0.375 0.5 0.72
Al 0.125 0.25 0.375 0.5 0.28
"""
        with tempfile.TemporaryDirectory() as tmp:
            def xtl(atoms):
                path = Path(tmp) / 'mixed.xtl'
                path.write_text(header + atoms + 'spg 1 1\n')
                return Crystal.from_xtl(str(path))

            si = xtl('atom Si 0.125 0.25 0.375 0.5\n')
            al = xtl('atom Al 0.125 0.25 0.375 0.5\n')
            mix = xtl('atom Si 0.125 0.25 0.375 0.5 0.72\n'
                      'atom Al 0.125 0.25 0.375 0.5 0.28\n')
            path = Path(tmp) / 'mixed.cif'
            path.write_text(cif)
            imported = Crystal.from_cif(str(path))

        for sftype in (1, 3):
            a, b = factors(si, sftype), factors(al, sftype)
            self.assertTrue(any(z.imag != 0 for z in a.values()))
            self.assertEqual(a.keys(), b.keys())
            for source, crystal in [('XTL', mix), ('CIF', imported)]:
                with self.subTest(source=source, sftype=sftype):
                    actual = factors(crystal, sftype)
                    self.assertEqual(actual.keys(), a.keys())
                    np.testing.assert_allclose([actual[h] for h in a],
                                               [0.72 * a[h] + 0.28 * b[h] for h in a],
                                               rtol=1e-6, atol=1e-8)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
