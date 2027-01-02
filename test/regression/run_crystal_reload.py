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

The calculations used, vlen and generatePowder, leave the crystal loaded.
generateCSF unloads it when it's done, so it can't show the problem.
"""
import copy
import os
import sys
import unittest

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import Atom, Cell, Crystal, SPG
from pyemaps.diffract import _backend


def length(crystal):
    return round(crystal.vlen((1, 0, 0)), 5)


def profile(crystal):
    # The intensities are normalized, so an edit must change their ratios.
    return crystal.generatePowder()[1].tobytes()


class CrystalReloadTest(unittest.TestCase):
    def check(self, name, calc, edit):
        """calc after edit must differ from before and equal a fresh load."""
        crystal = Crystal.from_builtin(name)
        self.addCleanup(crystal.unload)
        before = calc(crystal)
        edit(crystal)
        after = calc(crystal)
        crystal.unload()
        fresh = calc(crystal)
        self.assertNotEqual(before, fresh, 'the edit should change the result')
        self.assertEqual(after, fresh)

    def test_cell_in_place(self):
        def edit(si):
            si.cell.a = si.cell.b = si.cell.c = 6.0
        self.check('Silicon', length, edit)

    def test_cell_replaced(self):
        def edit(si):
            si.cell = Cell(data={'a': 6.0, 'b': 6.0, 'c': 6.0,
                                 'alpha': 90.0, 'beta': 90.0, 'gamma': 90.0})
        self.check('Silicon', length, edit)

    def test_occupancy_in_place(self):
        def edit(gaas):
            gaas.atoms[0].loc[-1] = 0.5
        self.check('GalliumArsenide', profile, edit)

    def test_displacement_in_place(self):
        def edit(gaas):
            gaas.atoms[0].loc[3] = 3.0
        self.check('GalliumArsenide', profile, edit)

    def test_position_in_place(self):
        def edit(gaas):
            gaas.atoms[1].loc[0] = 0.3
        self.check('GalliumArsenide', profile, edit)

    def test_atom_appended(self):
        def edit(gaas):
            gaas.atoms.append(Atom(sym='c', data={'x': 0.5, 'y': 0.5, 'z': 0.5,
                                                  'd-w': 0.5, 'occ': 1.0}))
        self.check('GalliumArsenide', profile, edit)

    def test_atom_symbol_in_place(self):
        def edit(gaas):
            gaas.atoms[0].symb = 'al'
        self.check('GalliumArsenide', profile, edit)

    def test_space_group_in_place(self):
        def edit(si):
            si.spg.setting = 1
        self.check('Silicon', profile, edit)

    def test_space_group_replaced(self):
        def edit(si):
            si.spg = SPG(data={'number': 225, 'setting': 1})
        self.check('Silicon', profile, edit)

    def test_unchanged_crystal_does_not_reload(self):
        si = Crystal.from_builtin('Silicon')
        self.addCleanup(si.unload)
        si.vlen((1, 0, 0))
        key = _backend.loaded_key()
        si.vlen((1, 1, 0))
        si.generatePowder()
        self.assertIs(_backend.loaded_key(), key)

    def test_copy_of_loaded_crystal(self):
        si = Crystal.from_builtin('Silicon')
        self.addCleanup(si.unload)
        self.assertEqual(length(si), 5.4307)
        twin = copy.deepcopy(si)
        self.addCleanup(twin.unload)
        twin.cell.a = twin.cell.b = twin.cell.c = 6.0
        self.assertEqual(length(twin), 6.0)
        # si is no longer in the backend, so it loads its own cell again.
        self.assertEqual(length(si), 5.4307)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
