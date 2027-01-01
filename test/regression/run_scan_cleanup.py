# This file is part of pyEMAPS.
# Copyright (C) 2021-2027 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Check that deleting a StackImage leaves the one in use alone.

emaps holds one scan and one diffraction pattern database for the whole process. Deleting any
StackImage freed them, also while another StackImage was using them. Python's garbage collector
can delete an unused one at any moment, so now and then a method failed for no visible reason, or
an orientation map lost the patterns after that moment without a word (up to pyEMAPS 2.19.0).

Now only the StackImage that used emaps' memory last frees it. emaps is replaced by a stand-in
here, so these tests need no license; run_stem4d.py runs the real thing.
"""
import contextlib
import copy
import gc
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

import numpy as np

from pyemaps import PKG_TYPE, TYPE_FREE

if PKG_TYPE != TYPE_FREE:
    from pyemaps import StackImage, XDPImageError, stackimg

SHAPE = (4, 100, 100)       # patterns, rows, columns


class Header:
    nlayer, nrow, ncol = SHAPE


class Emaps:
    """Stands in for stem4d and ediom: what emaps' memory holds, and how often it was freed."""

    def __init__(self):
        self.real = stackimg.stem4d
        self.scan = self.database = None
        self.loads = self.freed = 0
        self.during = {}            # {routine: what happens while it runs}
        self.cvar = self.ximg = self
        self.h = Header

    def __getattr__(self, name):    # constants and whatever the tests don't stand in for
        return getattr(self.real, name)

    def happen(self, name):
        self.during.pop(name, lambda: None)()

    def setStack_from_numpy(self, patterns, rmode, stack):
        self.scan = np.array(patterns)
        self.loads += 1
        self.happen('load')
        return 0

    def getImageData(self, stack):
        return self.scan[0]

    def stackImageAverage(self, n):
        self.happen('average')
        if self.scan is None:
            return 1, None          # "load the scan first"
        return 0, self.scan.mean(axis=0).ravel()

    def readDPDB(self, path):
        self.database = path
        self.happen('database')
        return 0, 1, 1

    def freeStem4d(self):
        self.scan = self.database = None
        self.freed += 1
        return 0


@unittest.skipIf(PKG_TYPE == TYPE_FREE, 'StackImage is not in the free package')
class ScanCleanup(unittest.TestCase):
    def setUp(self):
        gc.collect()                # whatever earlier tests left
        self.emaps = Emaps()
        for name in ('stem4d', 'ediom'):
            patch = mock.patch.object(stackimg, name, self.emaps)
            patch.start()
            self.addCleanup(patch.stop)
        # the scans stay in memory, whatever this computer has free
        patch = mock.patch.object(stackimg, '_memory_scans', lambda: True)
        patch.start()
        self.addCleanup(patch.stop)

    def scan(self, value):
        return StackImage.from_array(np.full(SHAPE, value, np.float32), (2, 2), in_memory=True)

    def average(self, scan):
        return float(scan.averagePattern()[0, 0])

    def test_unused_image(self):
        """Deleting an image that loaded nothing, or whose scan was replaced, frees nothing."""
        idle, old, scan = self.scan(1), self.scan(2), self.scan(3)
        self.assertEqual(self.average(old), 2)
        self.assertEqual(self.average(scan), 3)
        del idle
        del old
        self.assertEqual(self.emaps.freed, 0)
        self.assertEqual(self.average(scan), 3)
        self.assertEqual(self.emaps.loads, 2, 'the scan in use was loaded again')

    def test_image_in_use(self):
        """Deleting the image in use frees emaps' memory, and the next one loads its own."""
        scan, other = self.scan(1), self.scan(2)
        self.average(scan)
        del scan
        self.assertEqual(self.emaps.freed, 1)
        self.assertIsNone(self.emaps.scan)
        self.assertEqual(self.average(other), 2)

    def test_deleted_during_a_method(self):
        """An old image collected while a method runs, or while its scan is being loaded."""
        for when in ('average', 'load'):
            with self.subTest(when=when):
                old, scan = self.scan(1), self.scan(2)
                self.average(old)
                ring = {'scan': old}
                ring['self'] = ring         # only the garbage collector can delete it
                del old, ring
                self.emaps.during[when] = gc.collect
                self.assertEqual(self.average(scan), 2)
                self.assertEqual(self.emaps.freed, 0)
                del scan
                self.emaps.freed = 0

    def test_deleted_after_the_database(self):
        """The maps and indexImage load the database first, then the patterns: an old image
        deleted in between must not take the database with it."""
        settings = dict(cc=29.0, sigma=3.0, img_center=(49.5, 49.5))
        calls = {'mapOrientation': lambda s: s.mapOrientation('db.bin', **settings),
                 'indexImage': lambda s: s.indexImage('db.bin', **settings)}
        for name, call in calls.items():
            with self.subTest(method=name):
                images = {'old': self.scan(1)}
                self.average(images['old'])
                scan = self.scan(2)
                self.emaps.freed = 0

                class Seen(Exception):
                    pass

                def load(*args, **kwargs):      # the patterns come next: the database is there
                    self.assertEqual(self.emaps.database, 'db.bin')
                    raise Seen

                self.emaps.during['database'] = images.clear
                with mock.patch.object(StackImage, 'loadImage', load), \
                        mock.patch.object(StackImage, 'showDPDBMMask', lambda *a: None), \
                        mock.patch('pyemaps.orientmap._DatabaseGeometry', lambda s: None), \
                        contextlib.redirect_stdout(io.StringIO()):
                    with self.assertRaises(XDPImageError) as caught:
                        call(scan)
                self.assertIsInstance(caught.exception.__cause__, Seen)
                self.assertEqual(images, {})
                self.assertEqual(self.emaps.freed, 0)
                del scan

    def test_copy(self):
        """A copy reuses the scan that the image it was made from loaded; then it's the copy's."""
        scan = self.scan(1)
        self.average(scan)
        twin = copy.copy(scan)
        self.assertEqual(self.average(twin), 1)
        self.assertEqual(self.emaps.loads, 1)
        del scan
        self.assertEqual(self.emaps.freed, 0)
        self.assertEqual(self.average(twin), 1)
        del twin
        self.assertEqual(self.emaps.freed, 1)

    def test_temporary_file(self):
        """A scan's temporary file goes with its image, in use or not."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(tempfile, 'tempdir', tmp):
            old = StackImage.from_array(np.ones(SHAPE, np.float32), (2, 2), in_memory=False)
            path = old._stack_file
            self.assertTrue(os.path.exists(path))
            scan = self.scan(2)
            self.average(scan)
            del old
            self.assertFalse(os.path.exists(path))
            self.assertEqual(self.emaps.freed, 0)

    def test_failed_image(self):
        """An image that couldn't be created is deleted quietly and frees nothing."""
        scan = self.scan(1)
        self.average(scan)
        with mock.patch.object(sys, 'unraisablehook') as hook:
            broken = StackImage.__new__(StackImage)
            del broken
        hook.assert_not_called()
        self.assertEqual(self.emaps.freed, 0)


if __name__ == '__main__':
    unittest.main(argv=sys.argv[:1])        # ci_sanity.py passes every script -bc all
