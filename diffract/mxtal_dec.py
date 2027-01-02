# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Author:             EMLab Solutions, Inc.
Date Created:       May 07, 2022
'''
# emaps' INVERT (metric.f) ends the Python process when a matrix's determinant is below 1e-7.
# generateMxtal inverts trMatrix, the new cell's metric tensor (determinant: the new cell's
# volume squared) and the matrix that orients the new cell (determinant: 1 over its volume).
# So trMatrix's determinant must be at least 1e-7 in size, and the new cell between
# sqrt(1e-7) and 1e7 Å³; 9.9e6 leaves room for rounding.
_MIN_DET = 1e-7
_MAX_NEW_VOLUME = 9.9e6


def _numbers(value, shape, name):
    '''*value* as a float array of *shape*, or MxtalError.'''
    import numpy as np
    from .. import MxtalError
    try:
        m = np.array(value, dtype=float)
    except (TypeError, ValueError):
        m = None
    if m is None or m.shape != shape or not np.all(np.isfinite(m)):
        raise MxtalError(f'{name} must be {shape[0]} × {shape[1]} numbers, not {value!r}')
    return m


def _check_mxtal(tm, xz, volume):
    '''
    Check what generateMxtal sends to emaps, which would otherwise end the Python process (a
    singular or tiny trMatrix, a zero x or z direction, a new cell too large to orient) or
    return atom positions that aren't numbers (parallel x and z). *volume* is the crystal's
    cell volume in Å³.
    '''
    import numpy as np
    from .. import MxtalError
    from ..crystals import _MIN_CELL_VOLUME
    det = float(np.linalg.det(tm))
    if abs(det) <= 1e-6 * np.prod(np.linalg.norm(tm, axis=0)):
        raise MxtalError(f'trMatrix is singular (determinant {det:.3g}), so it makes no cell')
    if abs(det) < _MIN_DET:
        raise MxtalError(f'trMatrix shrinks the cell too much: its determinant, {det:.3g}, must '
                         f'be at least {_MIN_DET:g} in size')
    new_volume = abs(det) * volume
    if not _MIN_CELL_VOLUME <= new_volume <= _MAX_NEW_VOLUME:
        raise MxtalError(f'The new cell is {new_volume:.3g} Å³: emaps builds from cells of '
                         f'{_MIN_CELL_VOLUME:.2g} to {_MAX_NEW_VOLUME:.2g} Å³')
    x, z = xz
    for name, v in (('x', x), ('z', z)):
        if not np.any(v):
            raise MxtalError(f'xz: the {name} direction must not be (0, 0, 0)')
    if np.linalg.norm(np.cross(x, z)) <= 1e-6 * np.linalg.norm(x) * np.linalg.norm(z):
        raise MxtalError(f'xz: the x and z directions, {x.tolist()} and {z.tolist()}, must not '
                         'be parallel')


def add_mxtal(target):
    from . import dif
    from .. import (ID_MATRIX, MLEN, DEF_CELLBOX, 
                   DEF_XZ, DEF_ORSHIFT, DEF_TRSHIFT,
                   DEF_LOCASPACE)
    from .. import MxtalError
    from ..fileutils import compose_ofn, _new_file
    from ..xtal import Xtal
    
    @staticmethod
    def printXYZ( mx):
        """
        Print a crystal structure from :py:meth:`~pyemaps.crystals.Crystal.generateMxtal` in XYZ format. See
        `XYZ format <https://en.wikipedia.org/wiki/XYZ_file_format>`_.

        :param mx: the crystal structure.
        :type mx: :py:class:`~pyemaps.xtal.Xtal`, required
        :raise ~pyemaps.errors.MxtalError: if *mx* isn't an Xtal.

        Example output for Silicon:

        .. code-block:: console

            216
                50.0 50.0 50.0 90.0 90.0 90.0
            SI        	 0.6788375000   0.6788375000   0.6788375000
            SI        	 3.3941875000   3.3941875000   0.6788375000
            SI        	 4.7518625000   2.0365125000   2.0365125000
            ...
        """
        if not isinstance(mx, Xtal): 
            raise MxtalError("The print object is not valid atomic structure object.")
        print(f'{str(mx)}')

    def writeXYZ(self, mx, fn=None):
        """
        Save a crystal structure from :py:meth:`~pyemaps.crystals.Crystal.generateMxtal` to an XYZ file, which tools such as
        Jmol can open.

        :param mx: the crystal structure.
        :type mx: :py:class:`~pyemaps.xtal.Xtal`, required
        :param fn: file name, without the ``.xyz`` extension, which is added. A file with that
            name is replaced. If omitted, a new name is made from the crystal name and the time.
            Without a directory, the file goes in the ``mxtal`` folder of the pyEMAPS data folder;
            see :ref:`Environment Variables <Environment Variables>`.
        :type fn: str, optional
        :return: 0 on success, -1 if the file can't be written.
        :rtype: int
        :raise ~pyemaps.errors.MxtalError: if *mx* isn't an Xtal.
        """
        
        if not isinstance(mx, Xtal): 
            raise MxtalError("The print object is not valid atomic structure object.")
        

        if fn:
            xyzfn = compose_ofn(fn, self.name, ty='mxtal') +'.xyz'
        else:
            xyzfn = _new_file(self.name, 'mxtal', '.xyz')
        
        try:
            with open(xyzfn, 'w') as f:
                f.writelines(str(mx))
        except (FileNotFoundError, IOError, PermissionError) as e:
            print(f'Error writing xyz data file {fn}')
            return -1
        except Exception:
            return -1
        else:
            print(f'Successfully saved mxtal data in file: {xyzfn}')
            return 0

    def generateMxtal(self, 
                      trMatrix = ID_MATRIX, 
                      trShift = DEF_TRSHIFT, #Transformation shift
                      cellbox = DEF_CELLBOX,
                      xz = DEF_XZ,
                      orShift = DEF_ORSHIFT, #Origin shift
                      locASpace = DEF_LOCASPACE,
                      bound = None): #location in A Space
        """
        Build a block of the crystal's atomic structure (a supercell) from its unit cell.

        :param trMatrix: 3 × 3 matrix that transforms the unit cell into the new cell. Defaults to
            the identity matrix. Its determinant must be at least 1e-7 in size, and the new
            cell, the unit cell's volume times the determinant, 3.2e-4 to 9.9e6 Å³.
        :type trMatrix: list or array, optional
        :param trShift: origin shift of the transformation, three numbers. Defaults to
            ``[0, 0, 0]``.
        :type trShift: list or array, optional
        :param cellbox: the range of cells to fill, as ``[[x0, y0, z0], [x1, y1, z1]]`` in cell
            units, whole numbers. Defaults to ``[[0, 0, 0], [3, 3, 3]]``.
        :type cellbox: list or array, optional
        :param xz: two real-space directions, ``[x_direction, z_direction]``, to align with the
            output's x and z axes. Defaults to ``[[1, 0, 0], [0, 0, 1]]``. z follows
            *z_direction*. If *x_direction* isn't perpendicular to it, as with the default in a
            monoclinic or triclinic cell, x is the part of *x_direction* perpendicular to z.
            Before emaps 2.8.0, the structure came out sheared instead. Neither direction may
            be ``[0, 0, 0]``, and they must not be parallel.
        :type xz: list or array, optional
        :param orShift: shift added to the atom positions in cell coordinates, before they're
            oriented. Defaults to ``[0, 0, 0]``.
        :type orShift: list or array, optional
        :param locASpace: shift added to the final atom positions, in Å. Defaults to ``[0, 0, 0]``.
        :type locASpace: list or array, optional
        :param bound: if given, also include atoms up to this distance, in Å, outside the cell
            range.
        :type bound: float, optional
        :return: the atomic structure.
        :rtype: :py:class:`~pyemaps.xtal.Xtal`
        :raise ~pyemaps.errors.MxtalError: if *trMatrix*, *cellbox* or *xz* isn't valid (see
            above), or the structure can't be built or retrieved.
        :raise ~pyemaps.errors.CellError: if the crystal's cell isn't valid; see
            :py:meth:`~pyemaps.crystals.Crystal.load`.

        To print or save the result, use :py:meth:`~pyemaps.crystals.Crystal.printXYZ` or :py:meth:`~pyemaps.crystals.Crystal.writeXYZ`.
        """
        import numpy as np
        from numpy import asfortranarray as farray
        from . import mxtal as MX
        from ..crystals import _cell_volume
        from ._inputs import whole_numbers

        tm = _numbers(trMatrix, (3, 3), 'trMatrix')
        pxz0 = _numbers(xz, (2, 3), 'xz')
        cellbox = whole_numbers(cellbox, (2, 3), 'cellbox', MxtalError)

        dif.initcontrols()

        self.load(cty=1)
        _check_mxtal(tm, pxz0, _cell_volume(self._cell.prepare()))

        tmat = farray(np.array(trMatrix))

        pxz = farray(np.array(xz))

        if bound is not None:
            ret = MX.do_mxtal(tmat, trShift, cellbox[0], cellbox[1],
                            pxz[0], pxz[1], orShift, locASpace, bound)
        else:
            ret = MX.do_mxtal(tmat, trShift, cellbox[0], cellbox[1],
                            pxz[0], pxz[1], orShift, locASpace)
        
        if ret != 1:
            raise MxtalError('Failed to starting mxtal module')
        
        na = MX.get_nxyz()
        
        if na <=0:
            raise MxtalError('Failed to generate data')

        xyz, ret = MX.get_xyzdata(na)

        if ret != 1:
            raise MxtalError('Failed to retrieve data')

        if not np.all(np.isfinite(xyz)):
            MX.cleanup()
            raise MxtalError('emaps returned atom positions that are not numbers; check '
                             'trMatrix and xz')

        sym = farray(np.empty((MLEN, na), dtype='c'))
        sym, ret = MX.get_symdata(sym)
    
        if ret != 1:
            raise MxtalError('Failed to retrieve data')

        tsym = np.transpose(sym)
        txyz = np.transpose(xyz)
        
        mx = Xtal()
        for i in range(na):          
            s = bytearray(tsym[i]).decode('utf-8').strip(" \x00")
            
            mx.add(s, txyz[i])

        nc = 6
        cell, ret = MX.get_cellconst(nc)
        
        mx.cell = cell

        if ret !=0:
            raise MxtalError(f'Failed to retrieve cell constants: {ret}')

        # clean up
        MX.cleanup()
        return mx

    target.generateMxtal = generateMxtal
    target.printXYZ = printXYZ
    target.writeXYZ =writeXYZ
    return target
