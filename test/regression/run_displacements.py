# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Compare equivalent displacement conventions through file import and simulation."""
from collections import Counter
import contextlib
import io
import math
import os
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

import numpy as np

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import Atom, Crystal, CrystalClassError, EMC, Probe
from pyemaps.errors import CIFError, PyemapsWarning
from pyemaps.fileutils import loadCrystalCIFData
from pyemaps.probe import _isotropic_b, _lattice, probesim


CELL = """data_oblique
_cell_length_a 4
_cell_length_b 5
_cell_length_c 6
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 120
_symmetry_Int_Tables_number 1
loop_
_symmetry_equiv_pos_as_xyz
x,y,z
loop_
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
"""
COMPONENTS = ('11', '22', '33', '12', '13', '23')
REFLECTIONS = [(1, 1, 1), (1, -1, 0), (2, 0, 1), (0, -1, 2)]
# The reciprocal angle gamma* is 60 degrees. No factor of 2 pi in a*, b*, c*.
LENGTHS = np.array([2 / (4*math.sqrt(3)), 2 / (5*math.sqrt(3)), 1 / 6])
U = np.array([[0.011, 0.003, -0.002], [0.003, 0.021, 0.004], [-0.002, 0.004, 0.014]])


def components(tensor):
    return ' '.join(str(tensor[int(i)-1, int(j)-1]) for i, j in COMPONENTS)


def cif(sites, iso='B', unit=None, tensor=None):
    text = CELL + f'_atom_site_{iso}_iso_or_equiv\n{sites}\n'
    if unit:
        text += 'loop_\n_atom_site_aniso_label\n'
        text += ''.join(f'_atom_site_aniso_{unit}_{k}\n' for k in COMPONENTS)
        text += f'Al {components(tensor)}\n'
    return read_cif_crystal(text)


def read_cif_crystal(text):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'oblique.cif'
        path.write_text(text)
        return Crystal.from_cif(str(path))


def factors(crystal, kind):
    rows = crystal.generateCSF(kv=100, smax=0.45, sftype=kind)[1:]
    return {r['hkl']: complex(r['amp_re'], r['phase_im']) for r in rows}


def silicon(ndw):
    si = Crystal.from_builtin('Silicon')
    if ndw != 1:
        b = float(si.atoms[0].loc[3])
        value = b if ndw == 2 else b / (8 * math.pi**2)
        si.dw = ndw
        row = [0.125]*3 + [value]*3 + [0.0]*3 + [1.0]
        si.atoms = [Atom(a_type=ndw, sym='Si', data=row)]
    return si


class BuiltinDisplacementTest(unittest.TestCase):
    def test_pentacene_cell(self):
        # Mattheus et al., Acta Cryst. C57 (2001), Iat293K, Hall -P 1, Z=2.
        cr = Crystal.from_builtin('Pentacene')
        np.testing.assert_array_equal(cr.spg.prepare(), [2, 1])
        block = cr.generateMxtal(cellbox=[[0, 0, 0], [1, 1, 1]], bound=0.0)
        self.assertEqual(Counter(a.symb.strip() for a in block.acoordList),
                         {'C': 44, 'H': 28})

    def test_pentacene_displacements(self):
        # DOI 10.1107/S010827010100703X, 293 K. C1 and C22 originally
        # had different conversions from the intervening carbon sites.
        cr = Crystal.from_builtin('Pentacene')
        self.assertEqual(cr.dw, 3)
        rows = np.array([a.loc for a in cr.atoms], dtype=float)
        self.assertEqual(rows.shape, (36, 10))
        np.testing.assert_array_equal(rows[:, -1], 1.0)
        np.testing.assert_allclose(rows[[0, 1, 21], 3:9], [
            [0.028, 0.021, 0.046, 0, -0.009, -0.006],
            [0.027, 0.024, 0.038, -0.003, -0.003, -0.008],
            [0.022, 0.034, 0.040, -0.001, -0.009, -0.015],
        ], rtol=0, atol=1e-9)
        # Compute the reciprocal angles by the cosine rule independently
        # of the CIF reader's inverse metric. Uij = Uiso cos(angle_ij*).
        a, b, c = np.deg2rad([76.475, 87.682, 84.684])
        def reciprocal_cos(x, y, z):
            return (math.cos(x)*math.cos(y) - math.cos(z)) / (math.sin(x)*math.sin(y))

        shape = [1, 1, 1, reciprocal_cos(a, b, c), reciprocal_cos(a, c, b),
                 reciprocal_cos(b, c, a)]
        hydrogen = [0.0383, 0.0422, 0.0474, 0.0595, 0.0583, 0.0471, 0.0400,
                    0.0370, 0.0383, 0.0465, 0.0554, 0.0563, 0.0488, 0.0381]
        np.testing.assert_allclose(rows[22:, 3:9], np.outer(hydrogen, shape),
                                   rtol=0, atol=5.1e-10)

    def test_pzt_displacements(self):
        # Cox et al., Phys. Rev. B 71, 134110, Table V, Frantti Cm column
        # and footnote d. Pb is anisotropic, Zr/Ti and O have scalar U.
        cr = Crystal.from_builtin('LeadZirconateTitanate')
        self.assertEqual(cr.dw, 3)
        rows = np.array([a.loc for a in cr.atoms], dtype=float)
        np.testing.assert_array_equal(rows[:, -1], [1, 0.52, 0.48, 1, 1])
        np.testing.assert_array_equal(rows[0, 3:9], [0.027, 0.026, 0.011, 0, 0.013, 0])
        # The monoclinic reciprocal angle beta* is 180 degrees minus beta.
        shape = [1, 1, 1, 0, -math.cos(math.radians(90.199)), 0]
        np.testing.assert_allclose(rows[1:, 3:9], np.outer([0.004, 0.004, 0.013, 0.013], shape),
                                   rtol=0, atol=5.1e-10)


class CIFDisplacementTest(unittest.TestCase):
    sites = CELL + 'Si1 0 0 0 0.625\nAl1 0 0 0 0.375\n'
    table = 'loop_\n_atom_site_aniso_label\n' + ''.join(
        f'_atom_site_aniso_U_{k}\n' for k in COMPONENTS)
    rows = 'Al1 .02 .03 .04 0 0 0\nSi1 .01 .02 .03 0 0 0\n'

    def test_silicon_111(self):
        # Compare with a static, fully occupied site to expose
        # both a common unit conversion error and a lost occupancy column.
        a, b = 5.4307, 0.4668
        u, beta = b / (8*math.pi**2), b / (4*a*a)
        header = f"""data_silicon
_cell_length_a {a}
_cell_length_b {a}
_cell_length_c {a}
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_space_group_IT_number 227
_symmetry_space_group_setting 2
_atom_site_label Si1
_atom_site_fract_x 0.125
_atom_site_fract_y 0.125
_atom_site_fract_z 0.125
"""
        forms = {'Biso': f'_atom_site_B_iso_or_equiv {b}\n',
                 'Uiso': f'_atom_site_U_iso_or_equiv {u}\n'}
        for unit, value in [('B', b), ('U', u), ('beta', beta)]:
            forms[unit] = '_atom_site_aniso_label Si1\n' + ''.join(
                f'_atom_site_aniso_{unit}_{k} {v}\n'
                for k, v in zip(COMPONENTS, [value]*3 + [0]*3))
        static = read_cif_crystal(header + '_atom_site_B_iso_or_equiv 0\n')
        hkl = (1, 1, 1)
        ref = {kind: factors(static, kind)[hkl] for kind in (1, 3)}
        for form, fields in forms.items():
            for weight in (1.0, 0.5, 0.0):
                cr = read_cif_crystal(header + f'_atom_site_occupancy {weight}\n' + fields)
                for kind, full in ref.items():
                    with self.subTest(form=form, weight=weight, kind=kind):
                        self.assertNotEqual(full, 0)
                        actual = factors(cr, kind)[hkl]
                        expected = full * weight * math.exp(-3*b/(4*a*a))
                        np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-10)

    def test_mixed_units_by_label(self):
        # Each row supplies one complete tensor in a different convention.
        # Both species share a position, so the occupancies must stay in site order.
        table = self.table + ''.join(f'_atom_site_aniso_B_{k}\n' for k in COMPONENTS)
        rows = (f'Al1 . . . . . . {components(8*math.pi**2*U)}\n'
                'Si1 .01(2) .02 3E-2 0 0 0 . . . . . .\n')
        cr = read_cif_crystal(self.sites + table + rows)
        self.assertEqual(cr.dw, 3)
        si, al = cr.atoms
        np.testing.assert_allclose(si.prepare()[3:], [.01, .02, .03, 0, 0, 0, .625])
        np.testing.assert_allclose(al.prepare()[3:], [.011, .021, .014, .003, -.002, .004, .375])

    def test_invalid_tensor_component(self):
        for token in ('?', '.', '0.04junk', '1/2', 'NaN', '1e999'):
            with self.subTest(token=token):
                text = self.sites + self.table + self.rows.replace('.04', token)
                with self.assertRaisesRegex(CrystalClassError, r'data_oblique.*Al1.*_atom_site_aniso_U_33'):
                    read_cif_crystal(text)

    def test_redundant_units(self):
        # The B entries are rounded to the last digit shown.
        table = self.table + ''.join(f'_atom_site_aniso_B_{k}\n' for k in COMPONENTS)
        rows = ('Al1 .0200 .0300 .0400 0 0 0 1.579 2.369 3.158 0 0 0\n'
                'Si1 .0100 .0200 .0300 0 0 0 0.790 1.579 2.369 0 0 0\n')
        text = self.sites + table + rows
        self.assertEqual(read_cif_crystal(text).atoms[1].loc[3], .02)
        with self.assertRaisesRegex(CrystalClassError, 'Al1.*conflicting'):
            read_cif_crystal(text.replace('1.579', '0.020', 1))
        with self.assertRaisesRegex(CrystalClassError, 'Si1.*conflicting'):
            read_cif_crystal(CELL + '_atom_site_U_iso_or_equiv\n_atom_site_B_iso_or_equiv\n'
                             'Si1 0 0 0 1 .01 .01\n')

    def test_missing_tensor_components(self):
        for component in ('11', '23'):
            with self.subTest(component=component):
                tag = '_atom_site_aniso_U_' + component
                table = self.table.replace(tag + '\n', '')
                with self.assertRaisesRegex(CrystalClassError, tag):
                    read_cif_crystal(self.sites + table + 'Al1 .02 .03 0 0 0\nSi1 .01 .02 0 0 0\n')

    def test_missing_site_displacement(self):
        with self.assertRaisesRegex(CrystalClassError, 'Si1'):
            read_cif_crystal(self.sites + self.table + 'Al1 .02 .03 .04 0 0 0\n')
        for unit in ('B', 'U'):
            with self.subTest(unit=unit):
                with self.assertRaisesRegex(CrystalClassError, 'Si1'):
                    cif('Si1 0 0 0 1 ?', iso=unit)

    def test_ambiguous_tensor_labels(self):
        for sites, table, rows, message in [
                # a site label must name one site, with or without a tensor table
                (self.sites.replace('Si1', 'Al1'), self.table, self.rows,
                 'Al1.*another site.*has this label'),
                (self.sites, self.table, self.rows.replace('Si1', 'Al1'), 'duplicate.*Al1'),
                (self.sites.replace('_atom_site_label', '_atom_site_type_symbol'),
                 self.table, self.rows, '_atom_site_label'),
                (self.sites, self.table.replace('_atom_site_aniso_label\n', ''),
                 self.rows.replace('Al1 ', '').replace('Si1 ', ''), '_atom_site_aniso_label')]:
            with self.subTest(message=message):
                with self.assertRaisesRegex(CrystalClassError, message):
                    read_cif_crystal(sites + table + rows)


def load_cif(text):
    '''loadCrystalCIFData: the data, the PyemapsWarning messages and the printed output.'''
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'oblique.cif'
        path.write_text(text)
        printed = io.StringIO()
        with warnings.catch_warnings(record=True) as caught, \
                contextlib.redirect_stdout(printed):
            warnings.simplefilter('always', PyemapsWarning)
            _, data = loadCrystalCIFData(str(path))
    return data, [str(w.message) for w in caught if w.category is PyemapsWarning], \
        printed.getvalue()


class CIFDisplacementTypeTest(unittest.TestCase):
    '''Displacement types (_atom_site_adp_type) against the data, and the warnings.'''
    # Si1 (line 20) is isotropic; Al1 (line 21) has a tensor
    typed = CELL + '_atom_site_U_iso_or_equiv\n_atom_site_adp_type\n'
    sites = 'Si1 0 0 0 1 0.01 {}\nAl1 0.5 0.5 0.5 1 0.02 {}\n'
    table = CIFDisplacementTest.table + 'Al1 .02 .03 .04 0 0 0\n'

    def text(self, si='Uiso', al='Uani', tag='_atom_site_adp_type', table=None):
        return (self.typed.replace('_atom_site_adp_type', tag) + self.sites.format(si, al)
                + (self.table if table is None else table))

    def refused(self, text, *fragments):
        with self.assertRaises(CIFError) as caught:
            load_cif(text)
        for fragment in fragments:
            self.assertIn(fragment, str(caught.exception))
        with self.assertRaises(CrystalClassError):
            read_cif_crystal(text)

    def test_no_displacements(self):
        # pyEMAPS' default, not a CIF one: one warning for the structure
        data, warned, _ = load_cif(CELL + 'Si1 0 0 0 0.5\nAl1 0.5 0.5 0.5 1\n')
        self.assertEqual(data['dw'], 'iso')
        self.assertEqual([a['d-w'] for a in data['atoms']], [0.05, 0.05])
        self.assertEqual(len(warned), 1, warned)
        self.assertIn('no displacement parameters', warned[0])
        self.assertIn('0.05', warned[0])
        _, warned, _ = load_cif(CELL + '_atom_site_B_iso_or_equiv\nSi1 0 0 0 1 0.5\n')
        self.assertEqual(warned, [])

    def test_unmatched_tensor_row(self):
        # Ignored, with a warning naming it, not a printed message
        reference, _, _ = load_cif(self.text())
        data, warned, printed = load_cif(self.text() + 'X9 .01 .01 .01 0 0 0\n')
        self.assertEqual(data, reference)
        self.assertEqual(len(warned), 1, warned)
        self.assertIn('ignoring the tensor row of X9', warned[0])
        self.assertNotIn('X9', printed)

    def test_types_that_agree(self):
        untyped, _, _ = load_cif(CELL + '_atom_site_U_iso_or_equiv\n'
                                 'Si1 0 0 0 1 0.01\nAl1 0.5 0.5 0.5 1 0.02\n' + self.table)
        self.assertEqual(untyped['dw'], 'uij')
        cases = [('Uiso', 'Uani'), ('uiso', 'UANI'), ('?', '.'), ('Biso', 'Bani'),
                 ('Uiso', 'betaani'), ('Uovl', 'Umpe'), ('Bovl', 'Uovl')]
        for tag in ('_atom_site_adp_type', '_atom_site_thermal_displace_type',
                    '_atom_site.adp_type'):
            for si, al in cases:
                with self.subTest(tag=tag, si=si, al=al):
                    data, warned, _ = load_cif(self.text(si, al, tag))
                    self.assertEqual(data, untyped)
                    self.assertEqual(warned, [])
        # The older and the current name together must agree
        both = self.text().replace('_atom_site_adp_type\n', '_atom_site_adp_type\n'
                                   '_atom_site_thermal_displace_type\n')
        self.assertEqual(load_cif(both.replace(' Uiso\n', ' Uiso Uiso\n')
                                  .replace(' Uani\n', ' Uani Uani\n'))[0], untyped)
        self.refused(both.replace(' Uiso\n', ' Uiso Uiso\n').replace(' Uani\n', ' Uani Uiso\n'),
                     '_atom_site_adp_type', '_atom_site_thermal_displace_type', 'differ')

    def test_anisotropic_without_tensor(self):
        for kind in ('Uani', 'Bani', 'betaani'):
            with self.subTest(kind=kind):
                self.refused(self.text(si=kind),
                             f'data_oblique, Si1, _atom_site_adp_type = {kind} (line 20): the '
                             'site is declared anisotropic, but the tensor table',
                             'has no row for it. Add the tensor, or set the type to Uiso or '
                             'Biso to use the equivalent isotropic value.')
        # Without any tensor table, or any displacement values at all
        self.refused(self.text('Uani', 'Uani', table=''), 'Si1', 'The same holds for Al1.')
        self.refused(CELL + '_atom_site_adp_type\nSi1 0 0 0 1 Uani\n', 'declared anisotropic')

    def test_isotropic_with_tensor(self):
        for kind in ('Uiso', 'Biso'):
            with self.subTest(kind=kind):
                self.refused(self.text(al=kind),
                             f'data_oblique, Al1, _atom_site_adp_type = {kind} (line 21): the '
                             'site is declared isotropic, but the tensor table',
                             'has a row for it. Correct the type')

    def test_not_a_type(self):
        for value in ('Uaniso', 'x', "'?'", '1'):
            with self.subTest(value=value):
                self.refused(self.text(si=value), 'Si1, _atom_site_adp_type',
                             'not a displacement type. Use Uani, Bani, betaani, Uiso')
        # A column in a loop of its own must still have one value per site
        self.refused(CELL + '_atom_site_U_iso_or_equiv\nSi1 0 0 0 1 0.01\nAl1 0.5 0.5 0.5 1 0.02\n'
                     'loop_\n_atom_site_adp_type\nUiso\n' + self.table,
                     '_atom_site_adp_type has 1 values for 2 atom sites')


class DisplacementTest(unittest.TestCase):
    def test_conflicting_units(self):
        si = silicon(2)
        si.dw = 3
        with self.assertRaisesRegex(CrystalClassError, 'thermal factor type'):
            si.load()

    def test_silicon(self):
        for kind in (1, 3):
            control = factors(silicon(1), kind)[1, 1, 1]
            self.assertGreater(abs(control), 0)
            for ndw in (2, 3):
                with self.subTest(kind=kind, ndw=ndw):
                    si = silicon(ndw)
                    row = si.atoms[0].loc.copy()
                    np.testing.assert_allclose(factors(si, kind)[1, 1, 1], control, rtol=1e-6)
                    self.assertEqual(si.atoms[0].loc, row)
                    self.assertEqual(si.dw, ndw)

    def test_silicon_simulations(self):
        def simulate(crystal):
            _, pattern = crystal.generateDP(em_controls=EMC())
            disks = np.asarray([tuple(d) for d in pattern.disks])
            bloch = crystal.generateBloch(sampling=4, det_size=128, device='cpu',
                                          sample_thickness=(200, 200, 100))
            results = dict(disks=disks, powder=crystal.generatePowder()[1],
                           bloch=bloch.blochList[0][1])
            if hasattr(probesim, 'crystalpotential'):
                a = float(crystal.cell.a)
                results['probe'] = Probe(size=4*a, sampling=128).crystal_potential(
                    crystal, thickness=5*a, x_axis=(1, 0, 0))
            return results

        reference = simulate(silicon(1))
        for ndw in (2, 3):
            for name, data in simulate(silicon(ndw)).items():
                with self.subTest(ndw=ndw, simulation=name):
                    expected = reference[name]
                    peak = np.abs(expected).max()
                    self.assertGreater(peak, 0)
                    # emaps 2.12.0 rounded 2 pi^2 to 19.7392 for U.
                    np.testing.assert_allclose(data, expected, rtol=0, atol=1e-5 * peak)

    def test_oblique_isotropic_cif(self):
        u = 0.013
        as_b = cif(f'Si 0 0 0 1 {8*math.pi**2*u}')
        as_u = cif(f'Si 0 0 0 1 {u}', 'U')
        for kind in (1, 3):
            b, v = factors(as_b, kind), factors(as_u, kind)
            for hkl in REFLECTIONS:
                np.testing.assert_allclose(b[hkl], v[hkl], rtol=1e-6)

    def test_mixed_cif(self):
        # Al has its own tensor. Si only has an isotropic parameter, in
        # the other convention. Compare to two static single-site amplitudes.
        u_iso = 0.013
        beta = 2 * math.pi**2 * U * np.outer(LENGTHS, LENGTHS)
        si = cif('Si 0 0 0 1 0')
        al = cif('Al 0.125 0.25 0.375 1 0')
        for unit, tensor, iso, scalar in [('U', U, 'B', 8*math.pi**2*u_iso),
                                          ('B', 8*math.pi**2*U, 'U', u_iso),
                                          ('beta', beta, 'U', u_iso)]:
            cr = cif(f'Si 0 0 0 1 {scalar}\nAl 0.125 0.25 0.375 0.5 0', iso, unit, tensor)
            for kind in (1, 3):
                with self.subTest(unit=unit, kind=kind):
                    s, a, actual = factors(si, kind), factors(al, kind), factors(cr, kind)
                    for hkl in REFLECTIONS:
                        q = LENGTHS * hkl
                        g2 = q @ q + q[0]*q[1]  # 2 cos(gamma*) = 1
                        expected = (s[hkl] * math.exp(-2*math.pi**2*u_iso*g2) +
                                    0.5 * a[hkl] * math.exp(-2*math.pi**2*(q @ U @ q)))
                        np.testing.assert_allclose(actual[hkl], expected, rtol=2e-6)

    def test_xtl_and_probe(self):
        results = []
        beta = 2*math.pi**2*U*np.outer(LENGTHS, LENGTHS)
        for unit, tensor in [('uij', U), ('bij', beta), ('beta', beta)]:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'oblique.xtl'
                path.write_text(f'crystal Oblique: dw = {unit} occ = par\ncell 4 5 6 90 90 120\n'
                                f'atom Al 0.125 0.25 0.375 {components(tensor)} 0.375\nspg 1 1\n')
                cr = Crystal.from_xtl(str(path))
            self.assertEqual(float(cr.atoms[0].loc[-1]), 0.375)
            if unit in ('bij', 'beta'):
                self.assertEqual(cr.dw, 2)
                expected_b = 8*math.pi**2 * U[[0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]]
                np.testing.assert_allclose(np.array(cr.atoms[0].loc[3:9], dtype=float),
                                           expected_b)
            # B_eq = 8 pi^2 tr(U_cart) / 3 with gamma = 120 degrees.
            expected = 8 * math.pi**2 / 3 * (4/3 * (U[0, 0] + U[1, 1] - U[0, 1]) + U[2, 2])
            self.assertAlmostEqual(_isotropic_b(cr.atoms[0], _lattice(cr.cell)), expected)
            f = factors(cr, 3)
            results.append([f[hkl] for hkl in REFLECTIONS])
        np.testing.assert_allclose(results[0], results[1], rtol=1e-6)
        np.testing.assert_allclose(results[0], results[2], rtol=1e-6)

    def test_invalid_xtl_displacement(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'invalid.xtl'
            for unit in ('iso', 'uij', 'bij', 'beta'):
                for token in ('?', 'nan', '1e999'):
                    with self.subTest(unit=unit, token=token):
                        thermal = token if unit == 'iso' else f'.01 .02 .03 0 0 {token}'
                        path.write_text(f'crystal Invalid: dw = {unit} occ = par\n'
                                        'cell 4 5 6 90 90 120\n'
                                        f'atom Al 0 0 0 {thermal} 0.375\nspg 1 1\n')
                        with self.assertRaisesRegex(CrystalClassError, 'line 3.*displacement'):
                            Crystal.from_xtl(str(path))


if __name__ == '__main__':
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
