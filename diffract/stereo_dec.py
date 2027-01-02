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
def add_stereo(target):
    def generateStereo(self, xa = None,
                            tilt = None,
                            zone = None,
                            em_controls = None):
        """
        Calculate the crystal's stereographic projection (stereodiagram).

        Give the orientation either as *em_controls* or as *xa*, *tilt* and *zone*, not both.
        With *em_controls*, :py:func:`~pyemaps.display.showStereo` can show the controls beside
        the stereodiagram, including the horizontal axis it used.

        :param xa: the crystal's horizontal axis in reciprocal space, as three integers. Defaults
            to (0, 2, 0). If it isn't perpendicular to the zone axis, the simulation chooses one.
        :type xa: tuple of int, optional
        :param tilt: sample tilt ``(x, y)``, in degrees. Defaults to (0, 0).
        :type tilt: tuple of float, optional
        :param zone: zone axis, as three integers. Defaults to (0, 0, 1).
        :type zone: tuple of int, optional
        :param em_controls: microscope controls. The stereodiagram uses their zone axis, tilt
            and horizontal axis, and no other control. If the horizontal axis is (0, 0, 0), the
            default, the simulation chooses one and records it in *em_controls*, as
            :py:meth:`~pyemaps.crystals.Crystal.generateDP` does. It also chooses one, with a
            warning, in place of an axis that isn't perpendicular to the zone axis.
        :type em_controls: :py:class:`~pyemaps.emcontrols.EMControl`, optional
        :return: the projected poles, one dictionary each:

            .. code-block:: python

                {
                    'c': (x, y),          # center
                    'r': r,               # radius
                    'idx': (h, k, l)      # Miller indices
                }

        :rtype: list of dict
        :raise ~pyemaps.errors.StereodiagramError: if the calculation fails, *xa* or *zone* isn't
            three whole numbers, *zone* is (0, 0, 0), or *em_controls* is given together with
            *xa*, *tilt* or *zone*.
        :raise ~pyemaps.errors.EMCError: if *em_controls* isn't an
            :py:class:`~pyemaps.emcontrols.EMControl`.

        To display the result, use :py:func:`~pyemaps.display.showStereo`, with the controls:

        .. code-block:: python

            emc = EMC(zone=(1, 1, 1))
            showStereo([(emc, si.generateStereo(em_controls=emc))], name='Silicon')
        """
        from . import _backend, dif, stereo

        import numpy as np
        from numpy import asfortranarray as farray

        from ..errors import StereodiagramError
        from .. import DEF_XAXIS, EMC, EMCError
        from ._inputs import whole_numbers

        if em_controls is not None:
            if not isinstance(em_controls, EMC):
                raise EMCError('em_controls must be an EMControl (EMC) object')
            if xa is not None or tilt is not None or zone is not None:
                raise StereodiagramError('give the orientation as em_controls or as xa, tilt '
                                         'and zone, not both')
            xa, tilt, zone = em_controls._given_xaxis(), em_controls.tilt, em_controls.zone
        else:
            xa = (0, 2, 0) if xa is None else xa
            tilt = (0.0, 0.0) if tilt is None else tilt
            zone = (0, 0, 1) if zone is None else zone
            # (the controls check theirs)
            xa, zone = (tuple(whole_numbers(v, (3,), name, StereodiagramError).tolist())
                        for v, name in ((xa, 'xa'), (zone, 'zone')))
            if zone == (0, 0, 0):       # emaps would never return
                raise StereodiagramError("zone can't be (0, 0, 0)")

        _backend.replace_session(self, 'generateStereo')
        dif.initcontrols()
        dif.setzone(zone[0], zone[1], zone[2])        
        
        if xa != DEF_XAXIS:
            dif.set_xaxis(1, xa[0], xa[1], xa[2])
        dif.setsamplecontrols(tilt[0], tilt[1], 0.0, 0.0)

        # load the crystal
        
        self.load()

        ret = dif.diffract(3)
        if ret != 1:
            raise StereodiagramError('Stereodiagram generation failed')

        sl = stereo.get_stereolimit()

        sdata = farray(np.zeros((6, sl)), dtype=float)
      
        sdata, ns, ret = stereo.do_stereogram(sdata)

        if ret != 1:
            raise StereodiagramError('Stereodiagram generation failed')

        # record the horizontal axis the simulation used: the one it chose for (0, 0, 0), or in
        # place of one that isn't perpendicular to the zone axis (with a warning)
        if em_controls is not None:
            em_controls._record_xaxis(dif.get_xaxis())

        stereo_list = []
        for i in range(ns):
            item = {}
            s = sdata[0:, i]
            item['c'] = (s[0], s[1])
            item['r'] = s[2]
            item['idx'] = (s[3], s[4],s[5])
            stereo_list.append(item)

        #release the memory
        dif.diff_internaldelete(0)
        dif.diff_delete()
        
        return stereo_list
        
    target.generateStereo = generateStereo
    
    return target