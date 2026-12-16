# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that editing a loaded crystal changes the next calculation (#315).

pyEMAPS 2.15.0 skipped Crystal.load() whenever the crystal was already loaded,
so an edit made after a calculation, such as ``si.cell.a = 6``, had no effect
until ``unload()``. Each test edits a loaded crystal, calculates, and compares
the result with the same calculation after an explicit ``unload()``, which
always loads the current data.
"""
import copy
import os
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import Atom, Cell, Crystal, SPG


def factors(crystal):
    rows = crystal.generateCSF(kv=100, smax=0.3, sftype=1)[1:]
    return {r['hkl']: (round(r['amp_re'], 6), round(r['phase_im'], 6)) for r in rows}


class CrystalReloadTest(unittest.TestCase):
    def setUp(self):
        self.si = Crystal.from_builtin('Silicon')
        self.addCleanup(self.si.unload)

    def check(self, calc, edit):
        """calc after edit must differ from before and equal a fresh load."""
        before = calc(self.si)
        edit(self.si)
        after = calc(self.si)
        self.si.unload()
        fresh = calc(self.si)
        self.assertNotEqual(before, fresh, 'the edit should change the result')
        self.assertEqual(after, fresh)

    def test_cell_in_place(self):
        def edit(si):
            si.cell.a = si.cell.b = si.cell.c = 6.0
        self.check(lambda si: si.vlen((1, 0, 0)), edit)

    def test_cell_replaced(self):
        def edit(si):
            si.cell = Cell(data={'a': 6.0, 'b': 6.0, 'c': 6.0,
                                 'alpha': 90.0, 'beta': 90.0, 'gamma': 90.0})
        self.check(lambda si: si.vlen((1, 0, 0)), edit)

    def test_occupancy_in_place(self):
        def edit(si):
            si.atoms[0].loc[-1] = 0.5
        self.check(factors, edit)

    def test_displacement_in_place(self):
        def edit(si):
            si.atoms[0].loc[3] = 2.0
        self.check(factors, edit)

    def test_position_in_place(self):
        def edit(si):
            si.atoms[0].loc[0] = 0.13
        self.check(factors, edit)

    def test_atom_appended(self):
        def edit(si):
            si.atoms.append(Atom(sym='c', data={'x': 0.5, 'y': 0.5, 'z': 0.5,
                                                'd-w': 0.5, 'occ': 1.0}))
        self.check(factors, edit)

    def test_atom_symbol_in_place(self):
        def edit(si):
            si.atoms[0].symb = 'ge'
        self.check(factors, edit)

    def test_space_group_in_place(self):
        def edit(si):
            si.spg.setting = 1
        self.check(factors, edit)

    def test_space_group_replaced(self):
        def edit(si):
            si.spg = SPG(data={'number': 225, 'setting': 1})
        self.check(factors, edit)

    def test_unchanged_crystal_does_not_reload(self):
        # generateCSF unloads the crystal when it's done, so use calculations that don't.
        self.si.vlen((1, 0, 0))
        key = self.si._lkey
        self.si.vlen((1, 1, 0))
        self.si.d2r((1.0, 0.0, 0.0))
        self.assertIs(self.si._lkey, key)

    def test_copy_of_loaded_crystal(self):
        factors(self.si)
        twin = copy.deepcopy(self.si)
        self.addCleanup(twin.unload)
        twin.cell.a = twin.cell.b = twin.cell.c = 6.0
        self.assertAlmostEqual(twin.vlen((1, 0, 0)), 6.0, places=4)
        # self is no longer in the backend, so it loads its own cell again.
        self.assertAlmostEqual(self.si.vlen((1, 0, 0)), 5.4307, places=4)


if __name__ == '__main__':
    unittest.main()
