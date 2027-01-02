# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check atoms on special positions written with few decimals, and equivalent reflections.

emaps took the symmetry copies of an atom at 0.3333, 0.6667, z for three atoms, so the structure
factors of GalliumNitride, CadmiumSelenide_Hex, CadmiumSulfide_Hex and TungstenDiselenide, and
of CIF files with 3 to 5 decimals, were three times too large. And the assistant's
structure_factor took a reflection with the same indices in another order for an equivalent one.

The expected values are calculated here, from the exact positions and the operators.
"""
import os
import sys
import tempfile
import unittest

import numpy as np

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import SPG, Crystal
from pyemaps.assistant import tools
from pyemaps.diffract._special import operators, special_positions


def factors(crystal):
    """The electron structure factors, in volts, by Miller indices."""
    return {tuple(int(v) for v in e['hkl']): e['amp_re']
            for e in crystal.generateCSF(kv=200, smax=0.6, sftype=2, aptype=1)[1:]}


def wurtzite(x, y):
    atoms = [dict(symb=s, x=x, y=y, z=z, occ=1.0, **{'d-w': 0.5})
             for s, z in (('ga', 0.0), ('n', 0.377))]
    return Crystal('GaN', {'cell': dict(a=3.16, b=3.16, c=5.14, alpha=90, beta=90, gamma=120),
                           'atoms': atoms, 'spg': dict(number=186, setting=1), 'dw': 'iso'})


CIF = """data_GaN
_cell_length_a 3.16
_cell_length_b 3.16
_cell_length_c 5.14
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 120
_space_group_IT_number 186
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
_atom_site_B_iso_or_equiv
Ga1 Ga %s %s 0.0 1.0 0.5
N1 N %s %s 0.377 1.0 0.5
"""


def unit_cell(crystal):
    """(symbol, position) of every atom in the unit cell, each once."""
    rotations, translations = operators(crystal.spg)
    out = []
    for atom in crystal.atoms:
        x = special_positions([atom.prepare()[:3]], crystal.spg)[0]
        found = []
        for p in rotations @ x + translations:
            if not any(np.abs(p - q - np.round(p - q)).max() < 1e-4 for q in found):
                found.append(p)
        out += [(atom.symb, p) for p in found]
    return out


class RoundedPositionTest(unittest.TestCase):
    def assertSameFactors(self, a, b):
        self.assertEqual(a.keys(), b.keys())
        self.assertLess(max(abs(a[h] - b[h]) for h in a), 1e-4)

    def test_rounded_or_cut_off_thirds(self):
        exact = factors(wurtzite(1 / 3, 2 / 3))
        self.assertGreater(max(exact.values()), 1)
        for n in (3, 4, 5, 6, 8):
            with self.subTest(decimals=n):
                self.assertSameFactors(factors(wurtzite(round(1 / 3, n), round(2 / 3, n))), exact)
                cut = [int(v * 10 ** n) / 10 ** n for v in (1 / 3, 2 / 3)]
                self.assertSameFactors(factors(wurtzite(*cut)), exact)

    def test_cif(self):
        import warnings
        exact = factors(wurtzite(1 / 3, 2 / 3))
        for x, y in (('0.333', '0.667'), ('0.3333(2)', '0.6667(2)'), ('0.33333', '0.66667')):
            with self.subTest(x), tempfile.TemporaryDirectory() as folder:
                fn = os.path.join(folder, 'gan.cif')
                with open(fn, 'w') as f:
                    f.write(CIF % (x, y, x, y))
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore')
                    crystal = Crystal.from_cif(fn)
                self.assertSameFactors(factors(crystal), exact)

    def test_builtin_crystals(self):
        # in volts, V(000) is 47.878 times the sum of the scattering factors at 0 over the
        # volume; counting the atoms needs no scattering factors: a supercell has them all
        for name, atoms in (('GalliumNitride', 4), ('CadmiumSelenide_Hex', 4),
                            ('CadmiumSulfide_Hex', 4), ('TungstenDiselenide', 6),
                            ('ZincOxide', 4), ('Zinc_HCP', 2), ('Silicon', 8)):
            with self.subTest(name):
                crystal = Crystal.from_builtin(name)
                self.assertEqual(len(unit_cell(crystal)), atoms)
                block = crystal.generateMxtal(cellbox=[[0, 0, 0], [1, 1, 1]])
                self.assertEqual(len(block.acoordList), atoms)

    def test_crystal_keeps_its_own_positions(self):
        crystal = wurtzite(0.3333, 0.6667)
        factors(crystal)
        self.assertEqual(crystal.atoms[0].loc[:2], [0.3333, 0.6667])

    def test_other_positions_stay(self):
        hexagonal, cubic = SPG(data={'number': 186, 'setting': 1}), \
            SPG(data={'number': 227, 'setting': 2})
        for spg, p in ((hexagonal, (0.3345, 0.6655, 0.1)),      # near the axis, not by rounding
                       (hexagonal, (0.33, 0.67, 0.1)),          # two decimals are taken as exact
                       (hexagonal, (0.1234, 0.3719, 0.0005)),   # no symmetry element near
                       (cubic, (0.125, 0.125, 0.125)),
                       (SPG(data={'number': 1, 'setting': 1}), (0.3333, 0.6667, 0.1234))):
            with self.subTest(p):
                self.assertEqual(special_positions([p], spg)[0].tolist(), list(p))

    def test_mirror(self):
        # x, 2x, z rounded: the nearest point on the mirror plane
        x, y, z = special_positions([(0.1235, 0.2469, 0.1)], SPG(data={'number': 186,
                                                                       'setting': 1}))[0]
        self.assertAlmostEqual(y, 2 * x, 12)
        self.assertAlmostEqual(x, 0.1235, 4)
        self.assertEqual(z, 0.1)


class EquivalentReflectionTest(unittest.TestCase):
    def test_pyrite(self):
        # absent and strong in Pa-3; the built-in crystal is a slightly distorted one in P1
        weak = tools.structure_factor('FeS2_Pyrite', [1, 2, 0])[0]
        strong = tools.structure_factor('FeS2_Pyrite', [2, 1, 0])[0]
        values = sorted(r['electron_amplitude_volts'] for r in (weak, strong))
        self.assertLess(values[0], 0.1)
        self.assertGreater(values[1], 4)

    def test_same_reflection_as_the_sum_over_atoms(self):
        # one element, so the amplitude over the geometric sum depends on d alone
        for name in ('Silicon', 'Zinc_HCP', 'Diamond', 'Boron_Tetra'):
            crystal = Crystal.from_builtin(name)
            cell = np.array([p for _, p in unit_cell(crystal)])
            ratio = {}
            for h in np.ndindex(3, 3, 3):
                for hkl in {h, (-h[0], h[1], h[2]), (h[0], -h[1], h[2])} - {(0, 0, 0)}:
                    total = abs(np.exp(2j * np.pi * (cell @ hkl)).sum())
                    with self.subTest(name, hkl=hkl):
                        try:
                            r = tools.structure_factor(name, list(hkl))[0]
                        except tools.ToolError:     # not listed: the centring forbids it
                            self.assertLess(total, 1e-3)
                            continue
                        if name == 'Boron_Tetra':       # different sites: absent or not
                            if total < 1e-3:
                                self.assertLess(r['electron_amplitude_volts'], 0.02)
                            continue
                        if total < 1e-3:
                            self.assertLess(r['electron_amplitude_volts'], 1e-3)
                            continue
                        f = r['electron_amplitude_volts'] / total
                        self.assertAlmostEqual(f, ratio.setdefault(r['d_angstrom'], f), 3)

    def test_low_symmetry_pairs(self):
        # the listed reflection is the same as the one asked for, by an operator
        for name in ('FeS2_Pyrite', 'ErbiumPyrogermanate', 'TelluriumDioxide', 'Pentacene'):
            crystal = Crystal.from_builtin(name)
            rotations, _ = operators(crystal.spg)
            for hkl in ((1, 2, 0), (2, 1, 0), (1, 2, 3), (2, 1, 3), (1, 1, 2)):
                with self.subTest(name, hkl=hkl):
                    listed = tools.structure_factor(name, list(hkl))[0]['listed_as']
                    images = {tuple(v) for v in (np.array(hkl) @ rotations).tolist()}
                    images |= {tuple(-x for x in v) for v in images}
                    self.assertIn(tuple(int(v) for v in listed), images)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
