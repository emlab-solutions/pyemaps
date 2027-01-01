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
import warnings
from pathlib import Path

import numpy as np

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import pyemaps
from pyemaps import Crystal, CrystalClassError, EMC
from pyemaps.errors import CIFError, PyemapsWarning, XTLError
from pyemaps.fileutils import loadCrystalCIFData, loadCrystalData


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


CIF_CELL = """data_occ
_cell_length_a 4
_cell_length_b 5
_cell_length_c 6
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
"""
SITES = ('loop_\n_atom_site_label\n_atom_site_type_symbol\n_atom_site_fract_x\n'
         '_atom_site_fract_y\n_atom_site_fract_z\n_atom_site_B_iso_or_equiv\n')


def operators(number, *ops):
    return (f'_symmetry_Int_Tables_number {number}\nloop_\n_symmetry_equiv_pos_as_xyz\n'
            + ''.join(f"'{op}'\n" for op in ops))


P1 = operators(1, 'x,y,z')
P_1 = operators(2, 'x,y,z', '-x,-y,-z')
I222 = operators(23, *[f'{x}{t},{y}{t},{z}{t}' for t in ('', '+1/2')
                       for x, y, z in (('x', 'y', 'z'), ('-x', '-y', 'z'),
                                       ('-x', 'y', '-z'), ('x', '-y', '-z'))])


class CIFOccupancyTest(unittest.TestCase):
    '''Occupancies read from CIF files: defaults, ranges, uncertainties and shared sites.'''

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'occ.cif'

    def write(self, rows, symmetry=P1, columns=('_atom_site_occupancy',)):
        self.path.write_text(CIF_CELL + symmetry + SITES
                             + ''.join(f'{c}\n' for c in columns) + rows)
        return str(self.path)

    def load(self, *args, **kwargs):
        '''The atoms' occupancies and the PyemapsWarning messages.'''
        path = self.write(*args, **kwargs)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always', PyemapsWarning)
            _, data = loadCrystalCIFData(path)
        return ([a['occ'] for a in data['atoms']],
                [str(w.message) for w in caught if w.category is PyemapsWarning])

    def refused(self, rows, *fragments, **kwargs):
        path = self.write(rows, **kwargs)
        with self.assertRaises(CIFError) as caught:
            loadCrystalCIFData(path)
        for fragment in fragments:
            self.assertIn(fragment, str(caught.exception))
        with self.assertRaises(CrystalClassError):
            Crystal.from_cif(path)

    def test_omitted_column(self):
        # The core dictionary's default, 1.0, with one warning that says so
        occ, warned = self.load('Si1 Si 0 0 0 0.5\nAl1 Al 0.5 0.5 0.5 0.3\n', columns=())
        self.assertEqual(occ, [1.0, 1.0])
        self.assertEqual(len(warned), 1, warned)
        self.assertIn('no _atom_site_occupancy', warned[0])
        self.assertIn('fully occupied', warned[0])
        for column in ('_atom_site_occupancy', '_atom_site.occupancy'):
            with self.subTest(column=column):
                self.assertEqual(self.load('Si1 Si 0 0 0 0.5 1\nAl1 Al 0.5 0.5 0.5 0.3 1\n',
                                           columns=(column,)), ([1.0, 1.0], []))

    def test_values_in_range(self):
        for text, value in [('0', 0.0), ('0.65', 0.65), ('1', 1.0), ('1.', 1.0),
                            ('0.65(3)', 0.65), ('1.0(1)', 1.0), ('6.5e-1', 0.65)]:
            with self.subTest(occupancy=text):
                self.assertEqual(self.load(f'Si1 Si 0 0 0 0.5 {text}\n'), ([value], []))

    def test_values_out_of_range(self):
        cases = [
            ('1.01', 'above 1; it must be from 0 to 1. Write 1'),
            ('-0.01', 'below 0; it must be from 0 to 1. Write 0'),
            ('1.01(2)', 'within 3 standard uncertainties of 1'),
            ('-0.02(1)', 'within 3 standard uncertainties of 0'),
            ('1.07(2)', 'above 1, by more than 3 standard uncertainties'),
            ('-0.04(1)', 'below 0, by more than 3 standard uncertainties'),
        ]
        for text, problem in cases:
            with self.subTest(occupancy=text):
                self.refused(f'Si1 Si 0 0 0 0.5 1\nAl1 Al 0.5 0.5 0.5 0.3 {text}\n',
                             f'data_occ, Al1, _atom_site_occupancy = {text} (line 21)', problem)
        self.refused('Al1 Al 0.5 0.5 0.5 0.3 1.01(2)\n', 'a simulation needs a weight from 0 to 1')

    def test_uncertainty_column(self):
        for column in ('_atom_site_occupancy_su', '_atom_site.occupancy_su'):
            su = ('_atom_site_occupancy', column)
            with self.subTest(column=column):
                self.refused('Al1 Al 0.5 0.5 0.5 0.3 1.01 0.02\n',
                             'within 3 standard uncertainties of 1', columns=su)
                self.refused('Al1 Al 0.5 0.5 0.5 0.3 1.01 ?\n', 'it must be from 0 to 1',
                             columns=su)
                self.assertEqual(self.load('Al1 Al 0.5 0.5 0.5 0.3 0.65(3) 0.03\n'
                                           'Si1 Si 0 0 0 0.5 1 .\n', columns=su),
                                 ([0.65, 1.0], []))
                self.refused('Al1 Al 0.5 0.5 0.5 0.3 0.65(3) 0.02\n',
                             '_atom_site_occupancy = 0.65(3) (line 21) has a standard '
                             'uncertainty of 0.03', '= 0.02 gives 0.02', columns=su)
                for bad in ('x', '-0.1', "'0.02'"):
                    self.refused(f'Al1 Al 0.5 0.5 0.5 0.3 0.65 {bad}\n',
                                 'not a standard uncertainty', columns=su)

    def test_shared_positions_accepted(self):
        # The occupancies at one position add up to at most 1, allowing for the rounding of
        # the values as written: 0.67 + 0.34 can be 0.665 + 0.335
        for occupancies in (['0.83', '0.17'], ['0.6', '0.2'], ['0.67', '0.34'],
                            ['0.334', '0.333', '0.334'], ['0.17'] * 6, ['1', '0']):
            with self.subTest(occupancies=occupancies):
                rows = ''.join(f'S{i} {("Si", "Al")[i % 2]} 0.1 0.2 0.3 0.5 {o}\n'
                               for i, o in enumerate(occupancies))
                occ, warned = self.load(rows)
                self.assertEqual(occ, [float(o) for o in occupancies])
                self.assertEqual(warned, [])

    def test_shared_positions_refused(self):
        self.refused('F1 F 0.24 0 0 0.5 0.8\nO1 O 0.24 0 0 0.5 0.5\n',
                     'sites F1 (0.8), O1 (0.5) are at the same position, and their '
                     'occupancies add up to 1.3, more than 1')
        self.refused('F1 F 0.24 0 0 0.5 1\nO1 O 0.24 0 0 0.5 0.2\n', 'add up to 1.2')
        self.refused('S0 Si 0.1 0.2 0.3 0.5 0.334\nS1 Al 0.1 0.2 0.3 0.5 0.334\n'
                     'S2 Si 0.1 0.2 0.3 0.5 0.334\n', 'add up to 1.002')
        # The same position after a lattice translation, or a coordinate rounded as written
        self.refused('Fe1 Fe 0 0 0 0.5 1\nFe2 Fe 1 0 -1 0.5 1\n', 'Fe1 (1), Fe2 (1)')
        self.refused('Fe1 Fe 0.3333 0 0 0.5 1\nFe2 Fe 0.33333 0 0 0.5 1\n', 'add up to 2')
        # Split positions a tenth of an angstrom apart are different sites
        self.assertEqual(self.load('Fe1 Fe 0.3 0 0 0.5 0.6\nFe2 Fe 0.325 0 0 0.5 0.6\n'),
                         ([0.6, 0.6], []))

    def test_symmetry_copies(self):
        # A site listed again as a symmetry copy of another, by the file's own operators
        self.refused('Si1 Si 0.1 0.2 0.3 0.5 1\nSi2 Si 0.9 0.8 -0.3 0.5 1\n',
                     'sites Si1 (1), Si2 (1) are at the same position (Si2 is Si1 moved by '
                     'the symmetry operator -x,-y,-z)', 'add up to 2', symmetry=P_1)
        self.refused('Fe1 Fe 0 0 0 0.5 1\nFe2 Fe 0.5 0.5 0.5 0.5 1\n',
                     'moved by the symmetry operator x+1/2,y+1/2,z+1/2', symmetry=I222)
        # The operators under their other names, DDLm's included
        for name in ('_space_group_symop_operation_xyz', '_space_group_symop.operation_xyz',
                     '_symmetry_equiv.pos_as_xyz'):
            with self.subTest(name=name):
                self.refused('Si1 Si 0.1 0.2 0.3 0.5 1\nSi2 Si 0.9 0.8 -0.3 0.5 1\n',
                             'Si2 is Si1 moved by the symmetry operator -x,-y,-z',
                             symmetry=P_1.replace('_symmetry_equiv_pos_as_xyz', name))
        self.assertEqual(self.load('Fe1 Fe 0 0 0 0.5 1\n', symmetry=I222), ([1.0], []))
        # Copies whose occupancies add up to 1 are a shared site, and so is a site at a
        # special position with a copy of itself
        self.assertEqual(self.load('Si1 Si 0.1 0.2 0.3 0.5 0.72\nAl1 Al 0.9 0.8 0.7 0.5 0.28\n'
                                   'O1 O 0.5 0 0 0.5 1\n', symmetry=P_1), ([0.72, 0.28, 1.0], []))
        # Without an operator list, only the same coordinates are compared
        self.assertEqual(self.load('Si1 Si 0.1 0.2 0.3 0.5 1\nSi2 Si 0.9 0.8 0.7 0.5 1\n',
                                   symmetry='_symmetry_space_group_name_H-M \'P -1\'\n'),
                         ([1.0, 1.0], []))

    def test_dummy_sites_not_counted(self):
        # A dummy site's occupancy isn't read, so it can't push a position over 1
        self.assertEqual(self.load('F1 F 0.24 0 0 0.5 0.83 d\nO1 O 0.24 0 0 0.5 0.17 d\n'
                                   'H1 H 0.24 0 0 0.5 1.25 dum\n',
                                   columns=('_atom_site_occupancy', '_atom_site_calc_flag'))[0],
                         [0.83, 0.17])

    def crystal(self, rows, symmetry=P1):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', PyemapsWarning)
            return Crystal.from_cif(self.write(rows, symmetry))

    def test_single_site_amplitudes(self):
        # One site at a general position in P1: F is linear in the occupancy
        site = 'Si1 Si 0.125 0.25 0.375 0.5 {}\n'
        for sftype in (1, 3):
            full = factors(self.crystal(site.format(1)), sftype)
            self.assertTrue(any(z.imag != 0 for z in full.values()))
            half = factors(self.crystal(site.format(0.5)), sftype)
            empty = factors(self.crystal(site.format(0)), sftype)
            with self.subTest(sftype=sftype):
                self.assertEqual(half.keys(), full.keys())
                self.assertEqual(empty.keys(), full.keys())
                np.testing.assert_allclose([half[h] for h in full],
                                           [0.5 * full[h] for h in full], rtol=1e-6, atol=1e-8)
                self.assertTrue(all(empty[h] == 0 for h in full), empty)

    def test_mixed_symmetry_copies(self):
        # Si 0.72 and Al 0.28 written at two symmetry-equivalent positions of P -1 scatter
        # as the weighted sum of the two pure crystals
        si = self.crystal('Si1 Si 0.125 0.25 0.375 0.5 1\n', P_1)
        al = self.crystal('Al1 Al 0.125 0.25 0.375 0.5 1\n', P_1)
        mixed = self.crystal('Si1 Si 0.125 0.25 0.375 0.5 0.72\n'
                             'Al1 Al -0.125 0.75 0.625 0.5 0.28\n', P_1)
        for sftype in (1, 3):
            a, b, m = (factors(c, sftype) for c in (si, al, mixed))
            with self.subTest(sftype=sftype):
                self.assertEqual(m.keys(), a.keys())
                # Near-extinct reflections carry the engine's rounding (about 1e-6 of the
                # largest amplitude), as the two orbits are summed in different orders
                expected = [0.72 * a[h] + 0.28 * b[h] for h in a]
                np.testing.assert_allclose([m[h] for h in a], expected, rtol=1e-6,
                                           atol=1e-6 * max(abs(z) for z in expected))


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
