# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check the errors for invalid crystal data, and the data folder.

Crystal.from_dict and from_json raised ValueError, UCError and others for invalid data, where
they say they raise CrystalClassError. And with PYEMAPS_DATA naming a file, or a folder inside one
that doesn't exist, pyEMAPS used the file as its data folder, or the working directory without a
word.
"""
import copy
import json
import os
import sys
import tempfile
import unittest
import warnings
from unittest import mock

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps import Crystal, CrystalClassError, PyemapsWarning, fileutils


class DataFolderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def home(self, path):
        """The data folder and its bloch folder with PYEMAPS_DATA set to *path*, and the warnings."""
        with mock.patch.dict(os.environ, PYEMAPS_DATA=path), \
                mock.patch.object(fileutils, 'pyemaps_datahome', None), \
                mock.patch('os.getcwd', lambda: self.folder), \
                warnings.catch_warnings(record=True) as caught:
            os.environ.pop('PYEMAPS_CRYSTALS', None)
            warnings.simplefilter('always')
            home = fileutils.find_datahome()
            return home, fileutils.find_pyemaps_datahome('bloch'), \
                [str(w.message) for w in caught if issubclass(w.category, PyemapsWarning)]

    def test_created_with_the_folders_above(self):
        for names in (('one',), ('a', 'b', 'c')):
            path = os.path.join(self.folder, *names)
            for _ in range(2):          # created, then found
                with self.subTest(names):
                    self.assertEqual(self.home(path), (path, os.path.join(path, 'bloch'), []))
                    self.assertTrue(os.path.isdir(os.path.join(path, 'bloch')))

    def test_made_by_another_program_meanwhile(self):
        # the folder isn't there when pyEMAPS looks, and is when it makes it
        path = os.path.join(self.folder, 'new')
        os.mkdir(path)
        seen = []

        def is_dir(p):
            seen.append(str(p))
            return len(seen) > 1 and os.path.isdir(p)
        with mock.patch.object(fileutils.Path, 'is_dir', is_dir):
            self.assertEqual(self.home(path), (path, os.path.join(path, 'bloch'), []))
        self.assertEqual(seen[0], path)

    def test_file(self):
        path = os.path.join(self.folder, 'notes.txt')
        with open(path, 'w') as f:
            f.write('mine')
        for given in (path, os.path.join(path, 'inside')):
            with self.subTest(os.path.basename(given)):
                home, bloch, caught = self.home(given)
                self.assertEqual((home, bloch),
                                 (self.folder, os.path.join(self.folder, 'bloch')))
                self.assertIn(given, caught[0])
                self.assertIn('current folder', caught[0])
        with open(path) as f:
            self.assertEqual(f.read(), 'mine')


GOOD = {'cell': {'a': '5.4307', 'b': '5.4307', 'c': '5.4307', 'alpha': '90.0', 'beta': '90.0',
                 'gamma': '90.0'},
        'atoms': [{'symb': 'si', 'x': '0.125', 'y': '0.125', 'z': '0.125', 'd-w': '0.4668',
                   'occ': '1.00'}],
        'spg': {'number': '227', 'setting': '2'}, 'dw': 'iso', 'name': 'Silicon'}


def bad(*path, value=None, remove=False):
    data = copy.deepcopy(GOOD)
    at = data
    for key in path[:-1]:
        at = at[key]
    if remove:
        del at[path[-1]]
    else:
        at[path[-1]] = value
    return data


# (a space group number or setting out of range is found when the crystal is loaded)
BAD = {
    'no name': bad('name', remove=True), 'name not text': bad('name', value=5),
    'no cell': bad('cell', remove=True), 'cell not a dictionary': bad('cell', value=7),
    'cell length not a number': bad('cell', 'a', value='long'),
    'no cell length': bad('cell', 'a', remove=True),
    'atoms missing': bad('atoms', value=None), 'atom not a dictionary': bad('atoms', value=[3]),
    'atom without a symbol': bad('atoms', 0, 'symb', remove=True),
    'atom without x': bad('atoms', 0, 'x', remove=True),
    'symbol too long': bad('atoms', 0, 'symb', value='unobtainium'),
    'symbol not text': bad('atoms', 0, 'symb', value=14),
    'unknown dw': bad('dw', value='xyz'), 'dw of a wrong length': bad('dw', value='isotropic'),
    'dw out of range': bad('dw', value=9), 'no dw': bad('dw', remove=True),
    'space group not a number': bad('spg', 'number', value='Fd-3m'),
    'no setting': bad('spg', 'setting', remove=True),
}


class CrystalDataTest(unittest.TestCase):
    def test_good(self):
        made, builtin = Crystal.from_dict(GOOD), Crystal.from_builtin('Silicon')
        self.assertEqual(made.name, 'Silicon')
        self.assertEqual(made.generatePowder().tolist(), builtin.generatePowder().tolist())

    def test_from_dict(self):
        for what, data in BAD.items():
            with self.subTest(what), self.assertRaises(CrystalClassError):
                Crystal.from_dict(data)
        for data in (None, [], 'Silicon', 5):
            with self.subTest(data), self.assertRaises(CrystalClassError):
                Crystal.from_dict(data)

    def test_from_json(self):
        with tempfile.TemporaryDirectory() as folder:
            fn = os.path.join(folder, 'crystal.json')
            for what, data in {**BAD, 'a list': [1], 'a number': 5}.items():
                with open(fn, 'w') as f:
                    json.dump(data, f)
                with self.subTest(what), self.assertRaises(CrystalClassError):
                    Crystal.from_json(fn)


if __name__ == '__main__':
    # ci_sanity passes -bc all, but these checks require no saved baseline.
    unittest.main(argv=[__file__] if sys.argv[1:] == ['-bc', 'all'] else None)
