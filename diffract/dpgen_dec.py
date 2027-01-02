# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
.. Author:             EMLab Solutions, Inc.
.. Date Created:       May 07, 2022  
'''
def add_dpgen(target):
    try:
        from . import _backend, dif, dpgen

    except ImportError as e:             
        # return an empty target if non-extant
        return target
    else:
        LOW_RES = dpgen.get_lowres()
        HIGH_RES = dpgen.get_highres()
    
    from numpy import asfortranarray as farray
    from .. import DEF_XAXIS, DEF_KV, DEF_ZONE, DEF_CL, \
                   SIMC, EMC

    from .. import DPError

    DPDB_EXT = 'bin'
    MAX_DPDBFN = 256
    DEF_VERTMAT = [[0,0,1],[1,1,1],[0,1,1]]

    def _getDPDBFN(self):
        """
        Make a new, empty file for a diffraction pattern database, and return its path without
        the ``.bin`` extension. See :ref:`Environment Variables <Environment Variables>`.
        """

        from ..fileutils import _new_file, _discard_empty

        fp = _new_file(self.name, 'dpdb', '.' + DPDB_EXT)
        cfn = fp[:-len('.' + DPDB_EXT)]

        l = len(cfn)
        if l > MAX_DPDBFN:
            _discard_empty(fp)
            raise DPError('Diffraction database file name must not excced 256')

        return cfn

    def generateDPDB(self, emc = None,
                           xa = DEF_XAXIS,
                           res = LOW_RES,
                           vertices = DEF_VERTMAT
                    ):
        
        """
        Generate a database of kinematic diffraction patterns for this crystal, over a range of
        orientations, and save it to a ``.bin`` file. 4D-STEM pattern indexing
        (:py:meth:`~pyemaps.stackimg.StackImage.indexImage`) uses it. This is a licensed feature.

        The file is saved in the ``dpdb`` folder of the pyEMAPS data folder; see
        :ref:`Environment Variables <Environment Variables>`.

        :param emc: microscope and simulation controls. Its accelerating voltage, zone axis,
            horizontal axis (see *xa*) and simulation controls are used. For 4D-STEM indexing, the
            simulation controls' *gmax* must reach as far out as the experimental peaks used: at
            least their outer radius in pixels divided by the camera constant, in 1/Å (see
            :py:meth:`~pyemaps.stackimg.StackImage.indexImage`). The default, 3.5, covers most
            patterns; a smaller one leaves out reflections and tilted orientations index worse.
        :type emc: :py:class:`~pyemaps.emcontrols.EMControl`, optional
        :param xa: the crystal's horizontal axis, as three integers. Defaults to ``(0, 0, 0)``,
            which uses the one set in *emc*, or lets the backend choose if none is. The backend
            also chooses one, with a warning, in place of an axis that isn't perpendicular to the
            zone axis. The axis used is recorded in *emc*.
        :type xa: tuple of int, optional
        :param res: resolution of the stereographic projection map: the number of sampling points
            along its radius, from 100 to 500. Higher resolutions put more patterns in the database.
            Defaults to 100.
        :type res: int, optional
        :param vertices: three or four zone axes, each ``[h, k, l]`` in whole numbers, that enclose
            the orientation range to cover (see the figure below). Defaults to
            ``[[0,0,1], [1,1,1], [0,1,1]]``, the standard triangle for a cubic crystal.
        :type vertices: list of list of int, optional
        :return: ``(status, file_name)``: 0 and the database file's path on success, or -1 and
            ``None`` (or the intended path) on failure. A message is printed either way.
        :rtype: tuple
        :raise ~pyemaps.errors.DPError: if *vertices* aren't whole numbers.
        :raise ~pyemaps.errors.LicenseError: without an active pyEMAPS license (emaps 2.6.0
            and later).

        .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/stereoprojectionmap.png
           :width: 75%
           :align: center
        """
        import os
        
        from ._inputs import whole_numbers
        from ..fileutils import _discard_empty

        if (res > HIGH_RES) or (res < LOW_RES):
            print(f'Resolution input {res} is out of range: ({LOW_RES}, {HIGH_RES})')
            return -1, None

        vertices = whole_numbers(vertices, (None, 3), 'vertices', DPError)

        if emc is None:
            emc = EMC()

        _backend.replace_session(self, 'generateDPDB')
        self.load()
        dif.initcontrols()

        vt = emc.vt
        zone = emc.zone
        # xa, or else the axis the caller set in emc; not one that an earlier simulation chose
        if xa is not None and xa != DEF_XAXIS:
            emc(xaxis=xa)
        elif emc._xaxis_chosen:
            emc(xaxis=DEF_XAXIS)
        xa = emc.xaxis
        simc = emc.simc

        if vt != DEF_KV:
            dif.setemcontrols(DEF_CL, vt)

        if zone != DEF_ZONE:
            dif.setzone(zone[0], zone[1], zone[2])

        if xa != DEF_XAXIS:
            dif.set_xaxis(1, xa[0], xa[1], xa[2])
        
        self.set_sim_controls(simc=simc)


        # TODO: need to replace hard code of 2 here later
        ret = dif.diffract(2)
        
        if ret == 0:
            print('Error running dif module')
            return -1, None

        # record the horizontal axis the backend used, as generateDP does
        emc._record_xaxis(dif.get_xaxis())

        vertices = farray(vertices.transpose(), dtype=int)
        
        output_fn = self._getDPDBFN()
        
        final_fp= output_fn+'.' + DPDB_EXT

        ret = dpgen.do_dpgen(res, vertices, output_fn)
        
        #release the memory
        dpgen.cleanup()

        if ret != 0:
            _discard_empty(final_fp)
        if ret in (-5, -7):
            # -5 no license, -7 expired (a trial that has ended, from emaps 2.8.0)
            from ..errors import LicenseError, license_message, LICENSE_NONE, LICENSE_EXPIRED
            raise LicenseError(license_message('Diffraction pattern database generation',
                                               LICENSE_EXPIRED if ret == -7 else LICENSE_NONE))
        if ret != 0:
            print(f'Error generating diffraction patterns for {self.name}')
            return -1, final_fp

        print('*******************************************************************************')
        print(f'* The diffraction pattern database for {self.name} has been generated successfully')
        print(f'* and saved in:')
        print(f'* {final_fp}')
        print('*******************************************************************************')
        return 0, final_fp
    
    target.generateDPDB = generateDPDB
    target._getDPDBFN = _getDPDBFN

    return target