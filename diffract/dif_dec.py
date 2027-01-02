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
import weakref

# The simulation backend holds one crystal at a time for the whole process. This records which
# Crystal is in it, as a weak reference, so that loading another crystal can mark the previous
# one as unloaded: otherwise the previous one would skip its next load and simulate with the
# other crystal's data. A crystal's _loaded flag is therefore True only while its data is in
# the backend.
_in_backend = {'crystal': None}


def _crystal_in_backend():
    ref = _in_backend['crystal']
    return ref() if ref is not None else None


def _backend_key(crystal, cty):
    # Everything load() sends to the backend. Comparing it with the key saved at the last load
    # tells whether the crystal was edited since: a replaced cell, atom list or space group, or
    # an in-place change such as cell.a = 6 or atoms[0].loc[3] = 0.5.
    atoms = tuple((a.symb, a.atype, tuple(a.prepare())) for a in crystal._atoms)
    spg = crystal._spg
    return (cty, crystal._dw, tuple(crystal._cell.prepare()), atoms,
            (spg._number, spg._setting))


def add_dif(target):
    import numpy as np
    from numpy import asfortranarray as farray

    from . import dif
    from .. import EMC, DP
    from .. import DEF_MODE, DEF_XAXIS
    from .. import EMCError,DPListError,CrystalClassError,DPError
    from ._resources import BEAM_LIMIT_MESSAGE
    from ._special import special_positions

    def load(self, cty=0):
        """
        Load the crystal's data into the simulation backend.

        Coordinates that are a special position rounded to 3 or more decimals, such as 0.3333
        for 1/3, go to the backend as that position. As written, the site's symmetry copies
        would be separate atoms. The crystal's own atoms don't change.

        The backend uses each atom's occupancy, including zero. An omitted
        occupancy means a fully occupied site. Editing the crystal after it's
        loaded, by replacing its cell, atoms or space group or changing them in
        place, makes the next simulation load it again.

        The data stays in the backend's memory until :py:meth:`~pyemaps.crystals.Crystal.unload` is called or another crystal
        is loaded. The backend holds one crystal at a time for the whole process: using one
        crystal after another is fine, since each loads itself again when it's used next, but
        running simulations for different crystals concurrently in one process gives wrong
        results; use separate processes instead.

        :param cty: 0 for simulations, 1 for the crystal constructor (:py:meth:`~pyemaps.crystals.Crystal.generateMxtal`).
        :type cty: int, optional
        :raise ~pyemaps.errors.CellValueError: if a cell length isn't positive or a cell angle
            isn't between 0 and 180 degrees.
        :raise ~pyemaps.errors.CellDataError: if the cell angles make no cell (each must be less
            than the sum of the other two, and the three less than 360 degrees together), or the
            cell volume is below 3.2e-4 Å³.
        :raise ~pyemaps.errors.CrystalClassError: if the thermal factor types disagree,
            an atom symbol is longer than 10 characters, or the backend can't load the crystal.

        .. note::

            The simulation methods call this themselves, and skip it when the crystal is already
            loaded and unchanged, so you don't need to call it directly. A Bloch session
            uses the crystal as it was at :py:meth:`~pyemaps.crystals.Crystal.beginBloch`.
        """
        key = _backend_key(self, cty)
        # A deep copy of a loaded crystal also says it's loaded, so check which one is.
        if self.loaded() and _crystal_in_backend() is self and \
                key == getattr(self, '_lkey', None):
            return

        diff_cell = self._cell.prepare() #cell constant
        # A cell emaps can't invert ends the Python process there: check it first.
        from ..crystals import _cell_volume
        _cell_volume(diff_cell)

        num_atoms = len(self._atoms)
        atn = farray(np.empty((num_atoms, 10), dtype='c'))
        
        for i, atom in enumerate(self._atoms):
            # B and U tensors have the same width. The backend receives just
            # one type for the whole table and cannot detect a unit mismatch.
            if atom.atype != self._dw:
                raise CrystalClassError(
                    f'Atom {i+1} has thermal factor type {atom.atype}, expected {self._dw}')
            an = atom.symb
            if len(an) > 10:
                raise CrystalClassError(f"Atomic symbol {an} length cannot exceed 10")
            atn[i] = an.ljust(10)

        diff_atoms = farray([at.prepare() for at in self._atoms], dtype=float)
        # 0.3333 for 1/3: put rounded coordinates back on their special position
        diff_atoms[:, :3] = special_positions(diff_atoms[:, :3], self._spg)
        ndw = self._dw
        if ndw == 2:
            # Send CIF B as U. Native mode 2 expects dimensionless beta
            # in the corrected engine and was treated as U in emaps 2.12.0.
            # Only convert the backend copy, leaving occupancy unchanged.
            diff_atoms[:, 3:9] /= 8 * np.pi**2
            ndw = 3
        
        diff_spg = self._spg.prepare()

        # This crystal's data replaces whichever crystal is in the backend now.
        previous = _crystal_in_backend()
        if previous is not None and previous is not self:
            previous._loaded = False
        _in_backend['crystal'] = None

        # Atom.prepare() includes occupancy, defaulting to 1 when omitted.
        # Older emaps versions ignore that column unless nocc=0 is explicit.
        ret = dif.loadcrystal(diff_cell, diff_atoms, atn, diff_spg,
                              ndw=ndw, nocc=0, cty=cty)

        if ret != 0:
            dif.crystaldelete() #remove any memory from backend module
            self._loaded = False
            raise CrystalClassError('Failed to load crystal')

        self._loaded = True
        self._ltype = cty
        self._lkey = key
        _in_backend['crystal'] = weakref.ref(self)

    def unload(self):
        """
        Remove the crystal's data from the simulation backend's memory. It does nothing if
        another crystal has been loaded since, so the other crystal's data stays.
        """
        if self.loaded():
            dif.crystaldelete()
            if _crystal_in_backend() is self:
                _in_backend['crystal'] = None
        self._loaded = False

    def generateDP(self, mode = None, dsize = None, em_controls = None):
        """
        Simulate a kinematic diffraction pattern.

        :param mode: 1 for normal diffraction or 2 for convergent beam (CBED). Defaults to the
            mode set in *em_controls*, or else 1.
        :type mode: int, optional
        :param dsize: diffracted beam (disk) size, used only in CBED mode. Defaults to the one set
            in *em_controls*, or else *DEF_CBED_DSIZE* (0.16).
        :type dsize: float, optional
        :param em_controls: microscope and simulation controls. Defaults to ``EMC()``.
        :type em_controls: :py:class:`~pyemaps.emcontrols.EMControl`, optional
        :return: ``(emc, dp)``: the controls used and the diffraction pattern, a
            :py:class:`~pyemaps.kdiffs.diffPattern`. *emc* is the same object as *em_controls*,
            updated with the mode, the disk size (CBED) and the horizontal axis the backend used:
            the one it chose if none was set, or in place of one that isn't perpendicular to the
            zone axis, with a warning.
        :rtype: tuple
        :raise ~pyemaps.errors.EMCError: if *mode* isn't 1 or 2, *dsize* isn't numeric, or a control is missing.
        :raise ~pyemaps.errors.DPError: if the simulation fails, for example when the pattern would
            have more than 50,000 beams, as it can for a large unit cell; see :ref:`large_cells`.
        """

        if em_controls is None:
            em_controls =EMC()

        # if not sim_controls:
        #     em_controls =SIMC()

        tx0, ty0 = em_controls.tilt
        dx0, dy0 = em_controls.defl
        cl, vt = em_controls.cl, em_controls.vt
        zone = em_controls.zone
        sc = em_controls.simc
        if em_controls.xaxis != DEF_XAXIS:
            xa = em_controls.xaxis
        else:
            xa = None

        # the arguments, or else what the caller set in the controls, or else the defaults
        mode = em_controls._setting('mode', mode or None)
        if mode == 2:
            dsize = em_controls._setting('dsize', dsize)

        ret, diffp = self._get_diffraction(zone,mode,tx0,ty0,dx0,dy0,cl,vt,dsize,xa,sc)
        
        
        if ret != 200:
            raise DPError('failed to generate diffraction patterns')

        # update the controls
        
        em_controls._record(mode=mode)
        if mode == 2:
            em_controls._record(dsize=dsize)
        
        # record the horizontal axis the backend used: the one it chose for (0, 0, 0), or in
        # place of one that isn't perpendicular to the zone axis (with a warning)
        em_controls._record_xaxis(dif.get_xaxis())

        return em_controls, DP(diffp)

    def _get_diffraction(self, zone = None, 
                              mode = None, 
                              tx0 = None, 
                              ty0 = None, 
                              dx0 = None,
                              dy0 = None,
                              cl = None,
                              vt = None, 
                              dsize = None,
                              xa = None,
                              simc = None):
        """
        This routine returns raw diffraction data from emaps dif extension

        If none of the parameters are supplied, the routine will
        generate the diffraction patterns in default set in the fortran
        backend indicated below:
            zone = (0,0,1) zone axis
            mode = normal  kinematic diffraction mode (CBED is the other)
            (tx0,ty0) = (0.0,0.0) tilt angles
            (dx0,dy0) = (0.0,0.0) deflection move
            cl = 1000 EM length
            vt = 200  voltage
            cl and vt must be set togather
            dsize = 0.05 spot disk size in nm
        If any of the values are set, the following tuples must be set togather
            (tx0,ty0,dx0,dy0) 
            (cl,vt)
            if mode == 2 (CBED), then dsize must be set

        """
        import copy

        if mode != DEF_MODE and mode != DEF_MODE + 1:
            raise EMCError('Simulation mode is invalid: 1 = normal (default), 2 = CBED')

        dif.initcontrols()
        # mode defaults to DEF_MODE, in which dsize is not used
        # Electron Microscope controls defaults - DEF_CONTROLS
        
        if mode == 2:
            dif.setmode(mode)
            try:
                fd = float(dsize)
            except ValueError:
                raise EMCError('Invalid diffracted beams disk size')
            else: 
                dif.setdisksize(fd)

        if tx0 is not None and \
           ty0 is not None and \
           dx0 is not None and \
           dy0 is not None:
            
            dif.setsamplecontrols(tx0, ty0, dx0, dy0)
        else:
            print(f'tilt and deflection values: {tx0},{ty0}, {dx0}, {dy0}')
            raise EMCError('Control parameters invalid: tilt and deflection')

        if cl is not None and vt is not None:
            dif.setemcontrols(cl, vt)
        else:
            raise EMCError('Control parameters invalid: cl and vt')

        if zone is not None:
            dif.setzone(zone[0], zone[1], zone[2])
        else:
            raise EMCError('Control parameters invalid: zone')

        # setting simulation parameters
        self.set_sim_controls(simc)
        if xa:
            dif.set_xaxis(1, xa[0], xa[1], xa[2])
        
        self.load()
        
        ret = dif.diffract()
        if ret == 0:
            if dif.get_nbeams() < 0:    # see _resources.BEAM_LIMIT_MESSAGE
                raise DPError(BEAM_LIMIT_MESSAGE)
            return 500, ({})

        shiftx, shifty = dif.get_shifts()
        bounds = (shiftx, shifty)
        
        # dif.diff_printall()
        #remove module internal global memory
        dif.diff_internaldelete(0)

        klines=[]
        num_klines = dif.getknum()
        
        if (num_klines > 0):
            klines_arr = farray(np.zeros((num_klines, 5)), dtype=np.single)
            
            if dif.get_klines(klines_arr) == 0:
                for i in range(num_klines):
                    j=i+1
                    x1,y1,x2,y2,intensity=klines_arr[i][0:]
                    klines.append((x1,y1,x2,y2,intensity))
            else:
                print(f"Error: retrieving klines!")
                return 500, ({})

        disks=[]
        num_disks = dif.getdnum()
        if (num_disks > 0):
            disks_arr = farray(np.zeros((num_disks, 6)), dtype=np.single)
            if dif.get_disks(disks_arr) == 0:
                # for i in range(num_disks):
                #     x1,y1,r,i1,i2,i3=disks_arr[i][0:]
                #     disk={}
                #     disk['c']=(x1,y1)
                #     disk['r']=r
                #     disk['idx']=(int(i1),int(i2),int(i3))
                #     disks.append(disk)
                for d in disks_arr:
                    x1,y1,r,i1,i2,i3=d
                    disk={}
                    disk['c']=(x1,y1)
                    disk['r']=r
                    disk['idx']=(int(i1),int(i2),int(i3))
                    disks.append(disk)

            else:
                print(f"Error: retrieving disks!")
                return 500, ({})

        hlines=[]
        num_hlines = 0
        if (mode == 2):
            num_hlines = dif.gethnum()
            
            if (num_hlines > 0):
                hlines_arr = farray(np.zeros((num_hlines, 5)), dtype=np.single)
                if dif.get_hlines(hlines_arr) == 0:
                    for i in range(num_hlines):
                        x1,y1,x2,y2,intensity = hlines_arr[i][0:]
                        hlines.append((x1,y1,x2,y2,intensity))
                else:
                    print(f"Info: no hlines detected!")
                    return 500, ({})

        nums = {"nklines" : num_klines, "ndisks" : num_disks, "nhlines" : num_hlines}
        data = {"nums" : copy.deepcopy(nums), "bounds": copy.deepcopy(bounds), \
                    "klines": copy.deepcopy(klines), "hlines": copy.deepcopy(hlines), \
                    "disks": copy.deepcopy(disks), "name" : self.name}

        # delete diff pattern memory
        dif.diff_delete()
        return 200, data

    def generateDif(self, mode = None, dsize = None, em_controls = None):
        """
        Simulate a kinematic diffraction pattern and return it in a list.

        .. deprecated::
            Use :py:meth:`~pyemaps.crystals.Crystal.generateDP`, which returns the pattern and its controls directly.

        :param mode: 1 for normal diffraction or 2 for convergent beam (CBED). Defaults to the
            mode set in *em_controls*, or else 1.
        :type mode: int, optional
        :param dsize: diffracted beam (disk) size, used only in CBED mode. Defaults to the one set
            in *em_controls*, or else *DEF_CBED_DSIZE* (0.16).
        :type dsize: float, optional
        :param em_controls: microscope and simulation controls.
        :type em_controls: :py:class:`~pyemaps.emcontrols.EMControl`, optional
        :return: a list holding the one pattern, with its controls.
        :rtype: :py:class:`DPList <pyemaps.kdiffs.Diffraction>`
        :raise ~pyemaps.errors.CrystalClassError: if the simulation fails.
        """
        from .. import DPList
        try:
            emc, cdp = self.generateDP(mode = mode, dsize=dsize, em_controls = em_controls)
            myDif = DPList(self._name, mode = emc.mode)
            myDif.add(emc, cdp)

        except (DPListError, EMCError, DPError) as e:
            raise CrystalClassError('failed to generate diffraction')

        return myDif   

    def d2r(self, v = (0.0, 0.0, 0.0)):
        """
        Transform a vector from real space to reciprocal space, using the crystal's metric tensor.

        :param v: the vector's three components.
        :type v: tuple of float, optional
        :return: the transformed vector.
        :rtype: tuple of float
        """
        
        self.load()

        x, y, z = v
        rx, ry, rz = dif.drtrans(x, y, z, 0)

        # dif.crystaldelete()
        return rx, ry, rz

    def r2d(self, v = (0.0, 0.0, 0.0)):
        """
        Transform a vector from reciprocal space to real space, using the crystal's reciprocal
        metric tensor.

        :param v: the vector's three components.
        :type v: tuple of float, optional
        :return: the transformed vector.
        :rtype: tuple of float
        """
   
        self.load()

        x, y, z = v
        dx, dy, dz = dif.drtrans(x, y, z, 1)

        # dif.crystaldelete()
        return dx, dy, dz

    def angle(self, v1 =(1.0, 0.0, 0.0), \
                     v2 = (0.0, 0.0, 1.0),
                     ty = 0):
        """
        Calculate the angle between two vectors, both in real space or both in reciprocal space.

        :param v1: the first vector.
        :type v1: tuple of float, optional
        :param v2: the second vector.
        :type v2: tuple of float, optional
        :param ty: 0 for real-space vectors, 1 for reciprocal-space vectors.
        :type ty: int, optional
        :return: the angle, in degrees.
        :rtype: float
        :raise ValueError: if either vector is zero.
        """
        x1, y1, z1 = v1
        if x1 == 0.0 and y1 == 0.0 and z1 == 0.0:
            raise ValueError("Error: input vector can't be zero")
        
        x2, y2, z2 = v2
        if x2 == 0.0 and y2 == 0.0 and z2 == 0.0:
            raise ValueError("Error: input vector can't be zero")           
   
        self.load()

        a = dif.ang(x1, y1, z1, x2, y2, z2, ty)

        # dif.crystaldelete()
        return a

    def vlen(self, v = (1.0, 0.0, 0.0), ty = 0):
        
        """
        Calculate the length of a real-space or reciprocal-space vector.

        :param v: the vector's three components.
        :type v: tuple of float, optional
        :param ty: 0 for a real-space vector (length in Å), 1 for a reciprocal-space vector
            (length in 1/Å).
        :type ty: int, optional
        :return: the vector's length.
        :rtype: float
        """
              
        self.load()

        x, y, z = v
        ln = dif.vlen(x, y, z, ty)

        # dif.crystaldelete()
        return ln

    @staticmethod
    def wavelength(kv = 100):
        """
        Calculate the relativistic electron wavelength for an accelerating voltage.

        :param kv: accelerating voltage, in kV.
        :type kv: float or int, optional
        :return: the wavelength, in Å.
        :rtype: float
        :raise ValueError: if *kv* isn't positive.
        """
        import math

        if kv <= 0.0:
            raise ValueError("Error: input kv must be positive number")

        wlen = 0.3878314/math.sqrt(kv*(1.0+0.97846707e-03*kv))
        return wlen
	
    def set_sim_controls(self, simc = None):
        """
        Send the simulation controls to the backend. Values left at their defaults aren't sent,
        since the backend already has them.

        :param simc: simulation controls. If omitted, the backend defaults are used.
        :type simc: :py:class:`~pyemaps.emcontrols.SIMControl`, optional

        .. note::

            The simulation methods call this themselves; you don't need to call it directly.
        """
        # from pyemaps import 
        if not simc:
            # all defaults set in backend set by dif.initcontrols()
            return
                     
        if not simc._check_def('excitation'):
            sgmin, sgmax = simc.excitation
            dif.setexcitation(sgmin, sgmax)

        if not simc._check_def('gmax'):
            dif.setglen(simc.gmax)

        if not simc._check_def('bmin'):
            dif.setgcutoff(simc.bmin)

        if not simc._check_def('intensity'):
            intz0, intctl = simc.intensity
            dif.setintensities(intctl, intz0)

        if not simc._check_def('gctl'):
            dif.setgctl(simc.gctl)

        if not simc._check_def('zctl'):
            dif.setzctl(simc.zctl)

    target.generateDP = generateDP
    target._get_diffraction = _get_diffraction
    target.generateDif=generateDif
    target.d2r = d2r
    target.r2d = r2d
    target.angle = angle
    target.vlen = vlen
    target.wavelength = wavelength
    target.set_sim_controls = set_sim_controls
    target.load = load
    target.unload = unload
    

    return target
