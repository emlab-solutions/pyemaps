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

import pyemaps
from pyemaps import Crystal, CrystalClassError, EMC
from pyemaps.errors import XTLError
from pyemaps.fileutils import loadCrystalData


def factors(crystal, sftype):
    rows = crystal.generateCSF(kv=100, smax=0.3, sftype=sftype)[1:]
    return {r['hkl']: complex(r['amp_re'], r['phase_im']) for r in rows}


class XTLOccupancyTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'sites.xtl'

    def write(self, header, *atoms):
        self.path.write_text(f'crystal Sites: {header}\ncell 4 4 4 90 90 90\n'
                             + ''.join(f'atom {row}\n' for row in atoms) + 'spg 1 1\n')

    def test_full_occupancy(self):
        for header in ('dw = iso', 'dw = iso occ = 1', 'DW=ISO\tOCC=1'):
            with self.subTest(header=header):
                self.write(header, 'Si 0 0 0 0.5', 'Al 0.5 0 0 0.3 1.000')
                cr = Crystal.from_xtl(str(self.path))
                self.assertEqual([a.loc[-1] for a in cr.atoms], [1.0, 1.0])

    def test_per_site_occupancy(self):
        for dw in ('iso', 'uij', 'bij', 'beta'):
            with self.subTest(dw=dw):
                thermal = '0.5' if dw == 'iso' else '0.01 0.02 0.03 0 0 -0.001'
                self.write(f'dw={dw} OCC = PAR', f'Si#1 0 0 0 {thermal} 0',
                           f'Si#2 0.25 0 0 {thermal}\t3.75e-1', f'Al 0.5 0 0 {thermal} 1')
                cr = Crystal.from_xtl(str(self.path))
                self.assertEqual([a.loc[-1] for a in cr.atoms], [0.0, 0.375, 1.0])

    def test_invalid_header(self):
        for suffix in ('occ = 0', 'occ = 2', 'occ = half', 'occ', 'occ =',
                       'occ = 1 occ = par', 'other = par', 'occ = par extra'):
            with self.subTest(suffix=suffix):
                self.write('dw = iso ' + suffix, 'Si 0 0 0 0.5 1')
                with self.assertRaisesRegex(XTLError, 'line 1'):
                    loadCrystalData(str(self.path))
                with self.assertRaisesRegex(CrystalClassError, 'line 1'):
                    Crystal.from_xtl(str(self.path))

    def test_invalid_occupancies(self):
        for mode, values in [('', ['0', '0.72', 'NaN']),
                             (' occ = 1', ['0', '0.72', '2', 'bad']),
                             (' occ = par', ['', '-0.1', '1.01', 'nan', 'inf', '-inf', 'bad', '1 1'])]:
            for dw, thermal in [('iso', '0.5'), ('uij', '0.01 0.02 0.03 0 0 0')]:
                for value in values:
                    with self.subTest(mode=mode, dw=dw, value=value):
                        self.write(f'dw = {dw}{mode}', f'Si 0 0 0 {thermal} 1',
                                   f'Al 0.5 0 0 {thermal} {value}')
                        with self.assertRaisesRegex(CrystalClassError, 'line 4'):
                            Crystal.from_xtl(str(self.path))

    def test_bundled_partial_sites(self):
        expected = {'LeadZirconateTitanate': [0.52, 0.48],
                    'Li2MnO3': [0.875, 0.125, 0.875, 0.125], 'limno2': [0.48, 0.89]}
        for name, values in expected.items():
            with self.subTest(crystal=name):
                cr = Crystal.from_builtin(name)
                self.assertEqual([a.loc[-1] for a in cr.atoms if a.loc[-1] != 1], values)

        # SiAlONa ships as a dynamic sample. The source tree also has a
        # copy in cdata for the Bloch stress test, excluded from the wheel.
        source = Path(__file__).resolve().parents[2]
        package = Path(pyemaps.__file__).resolve().parent
        for path in (source / 'cdata' / 'SiAlONa.xtl',
                     package / 'samples' / 'dynamic' / 'SiAlONa.xtl'):
            with self.subTest(path=path):
                cr = Crystal.from_xtl(str(path))
                self.assertEqual([a.loc[-1] for a in cr.atoms if a.loc[-1] != 1], [0.72, 0.28])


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
        header = 'crystal Mixed: dw = iso{mode}\ncell 4 4 4 90 90 90\n'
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
            def xtl(atoms, mode=''):
                path = Path(tmp) / 'mixed.xtl'
                path.write_text(header.format(mode=mode) + atoms + 'spg 1 1\n')
                return Crystal.from_xtl(str(path))

            si = xtl('atom Si 0.125 0.25 0.375 0.5\n')
            al = xtl('atom Al 0.125 0.25 0.375 0.5\n')
            mix = xtl('atom Si 0.125 0.25 0.375 0.5 0.72\n'
                      'atom Al 0.125 0.25 0.375 0.5 0.28\n', ' occ = par')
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
