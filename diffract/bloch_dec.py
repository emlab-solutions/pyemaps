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
def add_bloch(target):    
    """
    
    Dynamic Simulation Specific Controls Default Values:
    ---------------------------------------------------- 

    .. data:: DEF_APERTURE
        :value: 1.0

    .. data:: DEF_OMEGA
        :value: 10

    .. data:: DEF_SAMPLING
        :value: 8

    .. data:: DEF_PIXSIZE
        :value: 25

    .. data:: DEF_DETSIZE
        :value: 512

    .. data:: DEF_CBED_DSIZE
        :value: 0.16

    .. data:: DEF_THICKNESS
        :value: (200, 200, 100)

    .. data:: DEF_DSIZE_LIMITS
        :value: (0.01, 1.0)

    """
    from . import bloch, dif
    from .. import DEF_THICKNESS, \
                   MAX_DEPTH, \
                   DEF_MODE, \
                   DEF_DSIZE_LIMITS, \
                   DEF_XAXIS
    from .. import BImgList, EMC, SIMC

    def _default_bloch_controls():
        # a new object for each call: beginBloch updates the controls it's given
        return EMC(cl=200, # set smaller that 1000 default value
                   simc = SIMC(gmax=1.0, excitation=(0.3,1.0)))

    from ..fileutils import _new_file, _discard_empty
    from ._inputs import whole_numbers
    from .. import BlochError, BlochListError, PyemapsWarning
    import numpy as np
    from numpy import asfortranarray as farray
    from .. import TY_NORMAL, TY_LACBED
    import os
    import time
    import warnings
    from . import _backend
    from . import _resources as _res
    from .. import gpu as _gpu

    BIMG_EXT = '.im3'
    MAX_BIMGFN = 256
    MAX_IM3_IMAGES = 65535  # the .im3 header's image count is an unsigned 16-bit number
    CBED_MODE = DEF_MODE + 1
    GPU_UNAVAILABLE = -4    # getimage: the GPU can't make the images, and nothing was done
    # emaps counts the values it maps the images from in 32-bit integers: (2 x sampling + 1)**2
    # grid points for each beam in the aperture. Past this, emaps 2.14.0 and earlier crashed.
    MAX_GRID_VALUES = 2**31 - 1
    SAMPLING_RANGE = 4      # dobloch: the sampling is below 1, or its grid values don't fit

    def _whole(v):
        # 12.0 as 12: the controls keep a whole number written as a decimal as it is
        return int(v) if isinstance(v, float) and v.is_integer() else v

    def _samplingError(sampling, nout=None):
        beams = f'the {nout:,} beams in the aperture' if nout else 'each beam in the aperture'
        return BlochError(f'sampling {sampling:,} is too large: emaps keeps (2 × sampling + 1)² '
                          f'values for {beams}, at most {MAX_GRID_VALUES:,} in all. Lower '
                          f'sampling or the aperture, and retry')

    def _getBlochFN(self):
        '''
        Constructs a bloch image output file name.
        
        Refer to :ref:`Environment Variables <Environment Variables>` 
        for how this file name is constructed.

        '''
        cfn = _new_file(self.name, 'bloch', BIMG_EXT)

        l = len(cfn)
        if l > MAX_BIMGFN-1:
            _discard_empty(cfn)
            raise BlochError(f'File name must not exceed {MAX_BIMGFN-1}')

        ffn = farray(np.empty((256), dtype='c'))
        for i in range(l):
            ffn[i] = cfn[i]

        return cfn, ffn, l
        
    def beginBloch(self, aperture = None,
                         omega = None,
                         sampling = None,
                         dbsize = None,
                         em_controls = None
                    ):
        """
        Start a dynamic diffraction (Bloch wave) simulation session.

        The results stay in the backend until :py:meth:`~pyemaps.crystals.Crystal.endBloch`. Between the two calls you can
        retrieve them with:

        1. :py:meth:`~pyemaps.crystals.Crystal.getBlochImages`: the diffraction images, for one or more sample thicknesses;
        2. :py:meth:`~pyemaps.crystals.Crystal.getSCMatrix`: the scattering matrix, eigenvalues and diffracted beams at one
           sampling point;
        3. :py:meth:`~pyemaps.crystals.Crystal.getIBDetails`: the sampling points and their beam tilts;
        4. :py:meth:`~pyemaps.crystals.Crystal.getCalculatedBeams`: the diffracted beams used in the calculation.

        To get images in one call, use :py:meth:`~pyemaps.crystals.Crystal.generateBloch` instead.

        The backend holds one session at a time. :py:meth:`~pyemaps.crystals.Crystal.generateDP`,
        :py:meth:`~pyemaps.crystals.Crystal.generateStereo`, :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` and another Bloch simulation, for this
        or any other crystal, take its place, so they end it: the calls above then raise
        ``BlochError``. Other calculations leave it running.

        Without *aperture*, *omega*, *sampling* or *dbsize*, the value set in *em_controls*
        (``aperture`` and ``dsize``, and ``omega`` and ``sampling`` in its ``simc``) is used, or
        else the default below.

        :param aperture: objective aperture. Defaults to *DEF_APERTURE* (1.0).
        :type aperture: float, optional
        :param omega: diagonalization cutoff. Defaults to *DEF_OMEGA* (10).
        :type omega: int, optional
        :param sampling: number of sampling points along the disk radius, at least 1. Defaults to
            *DEF_SAMPLING* (8). emaps keeps (2 × *sampling* + 1)² values for each beam in the
            aperture, at most 2,147,483,647 in all: up to a sampling of 5,055 for Silicon with the
            defaults (21 beams in the aperture), and less for more beams.
        :type sampling: int, optional
        :param dbsize: diffracted beam (disk) size, within *DEF_DSIZE_LIMITS* (0.01 to 1.0).
            Defaults to *DEF_CBED_DSIZE* (0.16).
        :type dbsize: float, optional
        :param em_controls: microscope and simulation controls. Defaults to a camera length of
            200 mm, ``gmax`` 1.0 and excitation error limits (0.3, 1.0). The object is updated with
            the settings used, including the horizontal axis (see
            :py:class:`~pyemaps.emcontrols.EMControl`), and kept as the crystal's session controls.
        :type em_controls: :py:class:`~pyemaps.emcontrols.EMControl`, optional
        :return: ``(n, points)``: the number of sampling points, and the points as a list of
            ``(i, j)`` tuples.
        :rtype: tuple
        :raise ~pyemaps.errors.BlochError: if an input is invalid, *sampling* is too large for the
            beams in the aperture, the backend's resource limit is reached, the
            beam matrix (8 bytes for each pair of beams) needs more memory than is free, or the
            simulation fails. The memory is checked before the session allocates it, and a
            Python warning says if it needs more than half of what's free.
        """
        if em_controls is None:
            em_controls = _default_bloch_controls()

        if not isinstance(em_controls, EMC):
            raise BlochError('Control object must be of EMControl type')

        # the arguments, or else what the caller set in the controls, or else the defaults
        aperture = em_controls._setting('aperture', aperture)
        dbsize = em_controls._setting('dsize', dbsize)
        omega = _whole(em_controls.simc._setting('omega', omega))
        sampling = em_controls.simc._setting('sampling', sampling)

        if not isinstance(aperture, (int, float)):
            raise BlochError(f'aperture must be a number, not {aperture!r}')

        if not isinstance(omega, int):
            raise BlochError(f'omega must be a whole number, not {omega!r}')

        if not isinstance(dbsize, (int,float)) or \
            dbsize < DEF_DSIZE_LIMITS[0] or dbsize > DEF_DSIZE_LIMITS[1]:
            raise BlochError(f'Diffracted beam size must be in range {DEF_DSIZE_LIMITS}')

        if isinstance(sampling, bool) or not isinstance(sampling, (int, np.integer)) or \
            sampling < 1:
            raise BlochError(f'sampling must be a whole number of at least 1, not {sampling!r}')
        sampling = int(sampling)
        if (2 * sampling + 1) ** 2 > MAX_GRID_VALUES:
            raise _samplingError(sampling)

        _backend.replace_session(self, 'beginBloch')
        dif.initcontrols()
        dif.setmode(CBED_MODE) # alway in CBED mode

        
        # setting default simulation controls
        self.set_sim_controls(em_controls.simc)

        dif.setdisksize(dbsize)
   
        self.load()

        tx, ty = em_controls.tilt[0], em_controls.tilt[1]
        dx, dy = em_controls.defl[0], em_controls.defl[1]
        z = em_controls.zone
        vt, cl = em_controls.vt,  em_controls.cl
        
        dif.setsamplecontrols(tx, ty, dx, dy)
        dif.setemcontrols(cl, vt)        
        dif.setzone(z[0], z[1], z[2])
        
        xa = em_controls._given_xaxis()
        if xa != DEF_XAXIS:
            dif.set_xaxis(1, xa[0], xa[1], xa[2])
        
        ret = dif.diffract(1)
        if ret == 0:
            over_limit = dif.get_nbeams() < 0    # see _res.BEAM_LIMIT_MESSAGE
            dif.diff_internaldelete(1)
            if over_limit:
                raise BlochError(_res.BEAM_LIMIT_MESSAGE)
            raise BlochError('Error bloch runtime1')

        # The session allocates the beam matrix first, 8 bytes per pair of beams: stop here,
        # before it does, if it can't fit in the free memory.
        nbeams = dif.get_nbeams()
        need, free = _res.beam_matrix_bytes(nbeams), _res.available_memory()
        if free is not None and need > free:
            dif.diff_internaldelete(1)
            raise BlochError(f'This crystal and zone have {nbeams:,} beams, which need '
                             f'{_res.gb(need)} of memory for the Bloch run, and this computer has '
                             f'{_res.gb(free)} free. Lower gmax or the excitation error limits '
                             f'in em_controls, or choose another zone, and retry')
        if free is not None and need > _res.MEMORY_WARN_FRACTION * free:
            warnings.warn(f'This crystal and zone have {nbeams:,} beams, which need '
                          f'{_res.gb(need)} of memory for the Bloch run, more than half of the '
                          f'{_res.gb(free)} free; the computer may slow down. Lowering gmax or '
                          f'the excitation error limits in em_controls uses less.',
                          PyemapsWarning, stacklevel=2)

        dif.diff_internaldelete(1)

        ret = bloch.dobloch(aperture,omega,sampling,0.0)

        if ret == 2:
            raise BlochError('Predefined Bloch computation resource limit reached')

        if ret == -200:
            raise BlochError(f'Too many beams to diagonalize ({int(bloch.ndiag_max):,}) for this '
                             f'crystal and zone: lower omega, or gmax or the excitation error '
                             f'limits in em_controls, and retry')

        if ret == SAMPLING_RANGE:
            # emaps after 2.14.0 checks it, and frees the session
            raise _samplingError(sampling)

        if ret != 0:
            raise BlochError('Error computing dynamic diffraction')

        # emaps 2.14.0 and earlier start the session, and crash making its images
        nout = int(bloch.getncalcbeams())
        if nout * (2 * sampling + 1) ** 2 > MAX_GRID_VALUES:
            bloch.free_bloch()
            raise _samplingError(sampling, nout)

        nsampling = bloch.get_nsampling()
        sampling_points = farray(np.zeros((2, nsampling)), dtype=int)
        sampling_points, ret = bloch.get_samplingpoints(sampling_points)

        if ret != 0:
            raise BlochError('Failed to retrive sampling points used in scattering matrix run')
        
        spoints = np.transpose(sampling_points)

        # convert the np array to a array of python native tuple
        sp = [(list(p)[0].item(),list(p)[1].item()) for p in spoints]

        # updating controls with input params as optional attributes for easy handling
        em_controls._record(mode = 2,
                            dsize = dbsize,
                            aperture = aperture)

        em_controls.simc._record(omega = omega,
                                 sampling = sampling
                                )
        # record the horizontal axis the backend used: the one it chose for (0, 0, 0), or in
        # place of one that isn't perpendicular to the zone axis (with a warning)
        em_controls._record_xaxis(dif.get_xaxis())

        self.session_controls=em_controls
        _backend.start_session(self)
        return nsampling, sp

    class _CpuTime:
        '''
        The images' estimated time on the CPU, in seconds, known to lie between *low* and
        *high*. A question about it whose answer differs across that range narrows it to one
        value, by solving the timing point side by side, one copy on each thread, as the images
        will (emaps' image_timing; see SIDE_BY_SIDE_FLOOR).
        '''
        def __init__(self, thicknesses, ntilt, low, high):
            self.thicknesses, self.ntilt = thicknesses, ntilt
            self.low, self.high = low, max(high, low)

        @property
        def known(self):
            return self.low == self.high

        def at_least(self, seconds):
            '''Whether the images take *seconds* or more on the CPU.'''
            if self.low >= seconds:
                return True
            if self.high < seconds:
                return False
            return self.measure() >= seconds

        def measure(self):
            '''The estimate itself; if the point fails side by side, the high end, the cautious
            one for a warning.'''
            if not self.known:
                _, per_point, ret = bloch.image_timing(self.thicknesses, 1)
                value = per_point * self.ntilt if ret == 0 and per_point > 0 else self.high
                self.low = self.high = value
            return self.low

        def text(self):
            '''For a note: "about 1.4 s", or "at most 1.6 s" when it wasn't narrowed.'''
            return f'about {self.low:.1f} s' if self.known else f'at most {self.high:.1f} s'

    def _timeBlochPoint(thicknesses, ntilt, threads):
        '''
        Solve the centre sampling point on its own, as the images will solve it: (method, the
        images' _CpuTime), or (None, None) if that failed. With emaps' image_timing it's solved
        alone on one thread, which bounds the images' time: at least its time x the points /
        *threads*, since a point is no faster side by side, and at most 1 / SIDE_BY_SIDE_FLOOR
        times that. With an older emaps, image_pilot solves it on all threads, and
        the estimate scales its time by pilot_factor: a fast point is solved up to
        PILOT_TIMINGS times, within PILOT_BUDGET_SECONDS, and the fastest time kept, since one
        timing can run long. With emaps before 2.8.0, which has no such timing point, the
        eigenproblem's scattering matrix stands in.
        '''
        th = farray(np.array(thicknesses), dtype=np.int32)
        if hasattr(bloch, 'image_timing'):
            method, seconds, ret = bloch.image_timing(th, 0)
            if ret != 0:
                return None, None
            low = seconds * ntilt / max(threads, 1)
            high = min(low / _res.SIDE_BY_SIDE_FLOOR, seconds * ntilt)
            return int(method), _CpuTime(th, ntilt, low, high)

        def once():
            start = time.perf_counter()
            if hasattr(bloch, 'image_pilot'):
                method, ret = bloch.image_pilot(th)
            else:
                _, ret = bloch.compute_scm([0, 0])
                method = _res.SCATTERING_MATRIX
            return method, ret, time.perf_counter() - start

        method, ret, seconds = once()
        spent = seconds
        for _ in range(_res.PILOT_TIMINGS - 1):
            if ret != 0 or spent >= _res.PILOT_BUDGET_SECONDS:
                break
            method2, ret2, again = once()
            if ret2 != 0:
                break
            spent += again
            method, seconds = method2, min(seconds, again)
        if ret != 0:
            return None, None
        seconds *= _res.pilot_factor(int(method)) * ntilt
        return int(method), _CpuTime(th, ntilt, seconds, seconds)

    def _setDevice(dev):
        '''The images' device in emaps: 0 the CPU, 1 the GPU. An emaps without GPU support
        has only the CPU.'''
        if hasattr(bloch, 'set_device'):
            bloch.set_device(dev)

    def _imageDevice():
        '''How emaps made the last images: (sampling points on the GPU, on the CPU, why the GPU
        couldn't make them or stopped, empty if it didn't).'''
        _, ngpu, ncpu, msg = bloch.get_image_device()
        return int(ngpu), int(ncpu), _gpu._text(msg)

    def _gpuError(info, reason):
        '''The BlochError for device='gpu' when the GPU can't make the images.'''
        where = f'the GPU ({info.name})' if info is not None and info.name else 'the GPU'
        return BlochError(f"Bloch images can't run on {where}: {reason}. With device='cpu' "
                          f"or 'auto', the CPU makes them.")

    def _autoDevice(ndiag, cpu):
        '''
        device='auto': ('gpu' or 'cpu', the GPUInfo if the GPU was checked, emaps' answer for it,
        why the CPU makes the images). *cpu* is the images' _CpuTime, or None if they weren't
        timed. Checking the GPU starts it, so that happens only for images estimated at
        GPU_MIN_SECONDS or more on the CPU.
        '''
        if not hasattr(bloch, 'set_device'):
            return 'cpu', None, None, 'this emaps has no GPU support'
        if ndiag < _res.PILOT_MIN_NDIAG:
            return 'cpu', None, None, (f'{ndiag:,} strong beams, fewer than '
                                       f'{_res.PILOT_MIN_NDIAG}: a short run')
        if cpu is None:
            return 'cpu', None, None, "the images couldn't be timed"
        if not cpu.at_least(_res.GPU_MIN_SECONDS):
            return 'cpu', None, None, (f'{cpu.text()} on the CPU, under the '
                                       f'{_res.GPU_MIN_SECONDS:g} s that makes the GPU worth '
                                       f'starting')
        stat, info = _gpu._gpu_status()
        if not info.usable:
            return 'cpu', info, stat, info.reason
        return 'gpu', info, stat, ''

    def _warnLongRun(device, info, ndiag, ntilt, cpu, why, stacklevel):
        '''
        Warn if the images will take LONG_RUN_SECONDS or more: *cpu*, their _CpuTime, on the
        CPU, less on the GPU. *why*, for the CPU, says why the GPU isn't making them, if that
        helps. A time that only its bounds put over the limit is given as their range: solving
        the point side by side would cost a long run about one sampling point per thread.
        '''
        where, speedup = 'on this computer', 1.0
        if device == 'gpu':
            speedup = _res.gpu_speedup(ndiag)
            where = f'on the GPU ({info.name})' if info is not None and info.name else 'on the GPU'
        if not cpu.at_least(_res.LONG_RUN_SECONDS * speedup):
            return
        if cpu.known:
            when = _res.duration(cpu.low / speedup)
        else:
            when = _res.duration_range(cpu.low / speedup, cpu.high / speedup)
        msg = (f'These Bloch images will take {when} {where}: {ndiag:,} strong '
               f'beams at each of {ntilt} sampling points. To shorten it, lower sampling (the time '
               f'grows with its square), omega, or gmax in em_controls.')
        if device == 'cpu' and why:
            msg += f' {why}'
        warnings.warn(msg, PyemapsWarning, stacklevel=stacklevel + 1)

    def _checkBlochImages(self, det_size, nslices, thicknesses, device='cpu'):
       """
       Before the session's images are made: choose the device, raise BlochError if they need
       more memory than is free or *device* is 'gpu' and the GPU can't make them, and warn if
       they will take long. The time is measured on this computer, by solving one sampling
       point on the CPU as the images will solve it, and scaling to all of them; only when at
       least PILOT_MIN_NDIAG (400) beams are strong, since smaller runs are short. The point is
       solved alone on one thread, which bounds the time, and then, if the device or the
       warning depends on where in those bounds the time falls, side by side on every thread,
       as the images solve theirs (see _CpuTime). That point also says how the images are
       solved: by propagating the beams through the thicknesses, or as an eigenproblem, which
       needs more memory.

       *device* is 'cpu', 'gpu', or 'auto' to choose: the GPU when it can make the images and
       the CPU would take at least GPU_MIN_SECONDS (2), else the CPU. Returns (the device,
       'cpu' or 'gpu'; the GPUInfo if the GPU was checked, else None; why 'auto' chose the CPU,
       empty otherwise; the images' _CpuTime, None if not timed).
       """
       ndiag, ntilt = int(bloch.ndiag_max), int(bloch.ntilt)
       info = None
       if device == 'gpu':
            info = _gpu.gpu_info()
            if not info.usable:
                raise _gpuError(info, info.reason)
       threads = min(_res.openmp_threads(), max(ntilt, 1))
       method, cpu = None, None
       if ndiag >= _res.PILOT_MIN_NDIAG:
            method, cpu = _timeBlochPoint(thicknesses, ntilt, threads)
       propagated = method == _res.PROPAGATED
       # the session's grid of (2 x sampling + 1)**2 points, a value for each beam in the
       # aperture at each point and thickness
       session = self.session_controls
       sampling = int(session.simc.sampling) if session is not None else 0
       grid = int(bloch.getncalcbeams()) * (2 * sampling + 1) ** 2 * len(thicknesses)
       need = _res.images_bytes(ndiag, threads, det_size, nslices, propagated, grid)
       free = _res.available_memory()
       if free is not None and need > free:
            images = f'{nslices:,} image' + ('' if nslices == 1 else 's')
            raise BlochError(f'The images need {_res.gb(need)} of memory ({ndiag:,} strong beams '
                             f'on {threads} threads, sampling {sampling:,}, and {images} of '
                             f'{det_size} x {det_size}), and this computer has {_res.gb(free)} '
                             f'free. Lower omega, gmax or the excitation error limits, or '
                             f'sampling, or make fewer or smaller images, and retry')
       if free is not None and need > _res.MEMORY_WARN_FRACTION * free:
            warnings.warn(f'The images need {_res.gb(need)} of memory, more than half of the '
                          f'{_res.gb(free)} free; the computer may slow down.',
                          PyemapsWarning, stacklevel=3)

       note, stat = '', None
       if device == 'auto':
            device, info, stat, note = _autoDevice(ndiag, cpu)
       if cpu is not None:
            # an NVIDIA GPU that a new driver or the gpu extra would put to work
            why = (f'An NVIDIA GPU would be faster, but {info.reason}.'
                   if stat in _gpu._FIXABLE else '')
            _warnLongRun(device, info, ndiag, ntilt, cpu, why, stacklevel=3)
       return device, info, note, cpu

    def getBlochImages(self,
                  sample_thickness = None,
                  pix_size = None,
                  det_size = None,
                  nType = TY_NORMAL,
                  bSave = False,
                  device = 'auto'):
       """
       Get the dynamic diffraction images from the session started by :py:meth:`~pyemaps.crystals.Crystal.beginBloch`:
       one image per sample thickness, or, for large-angle CBED, one per thickness and calculated
       beam.

       Without *sample_thickness*, *pix_size* or *det_size*, the value set in the session's
       controls (``pix_size`` and ``det_size``, and ``sth`` in its ``simc``, one image at that
       thickness) is used, or else the default below.

       :param sample_thickness: ``(start, end, step)``, in Å. Images are made at *start*,
           *start* + *step*, ... below *end*, and at *end*. At most *MAX_DEPTH* (200) thicknesses,
           none negative. Defaults to *DEF_THICKNESS*, ``(200, 200, 100)``: one image at 200 Å.
       :type sample_thickness: tuple of int, optional
       :param pix_size: detector pixel size, in µm, at least 1. Defaults to *DEF_PIXSIZE* (25).
       :type pix_size: int, optional
       :param det_size: detector size in pixels, at least 1; each image is *det_size* ×
           *det_size*. Defaults to *DEF_DETSIZE* (512).
       :type det_size: int, optional
       :param nType: ``TY_NORMAL`` (0) for normal images, or ``TY_LACBED`` (1) for large-angle
           CBED images.
       :type nType: int, optional
       :param bSave: if ``True``, also save the images to a raw ``.im3`` file in the ``bloch``
           folder of the pyEMAPS data folder; see :ref:`Environment Variables <Environment Variables>`.
       :type bSave: bool, optional
       :param device: ``'auto'`` (the default), ``'cpu'`` or ``'gpu'``: where to make the
           images. ``'auto'`` uses an NVIDIA GPU that can make them (see
           :py:func:`~pyemaps.gpu.gpu_info`) when they would take 2 seconds or more on the CPU,
           and the CPU otherwise. ``'gpu'`` raises ``BlochError``, saying why, if the GPU can't
           make them. ``'cpu'`` never starts the GPU. The images record where they were made
           (:py:attr:`~pyemaps.ddiffs.BlochImgs.device`); see
           :ref:`Bloch images on the GPU <bloch_gpu>`.
       :type device: str, optional
       :return: the images, each with the controls and thickness it was made with.
       :rtype: :py:class:`~pyemaps.ddiffs.BlochImgs`
       :raise ~pyemaps.errors.BlochListError: if *sample_thickness*, *pix_size* or *det_size* is invalid, or there
           are too many thicknesses.
       :raise ~pyemaps.errors.BlochError: if the crystal has no session running, the images need more memory
           than is free, they can't be made, the file can't be written, *device* isn't one of the
           three, or it's ``'gpu'`` and the GPU can't make them.

       .. warning::

           Dynamic diffraction needs a lot of memory, and large-angle CBED
           (``nType = TY_LACBED``) needs much more than normal images. To reduce it, lower:

           - the detector size *det_size*: 256 instead of the default 512, for example, uses a
             quarter of the image memory;
           - the number of sampling points *sampling*.

           Before making the images, pyEMAPS checks that they fit in the free memory. When 400
           or more beams are diagonalized, it also times one sampling point on this computer, and
           if the images will take more than a minute, a Python warning says roughly how long,
           on the GPU if it makes them. The time grows with the square of *sampling*
           and steeply with the number of beams diagonalized, which *omega* and *gmax* set.
       """
       from copy import deepcopy

       _backend.use_session(self)

       # the arguments, or else what the caller set in the controls, or else the defaults
       session = self.session_controls
       pix_size = session._setting('pix_size', pix_size)
       det_size = session._setting('det_size', det_size)
       if sample_thickness is None:
            sth = _whole(session.simc._setting('sth'))
            sample_thickness = (sth, sth, DEF_THICKNESS[2])

       for name, v in (('pix_size', pix_size), ('det_size', det_size)):
            if not isinstance(v, int) or v < 1:
                raise BlochListError(f'{name} must be a whole number of at least 1, not {v!r}')

       if not all(isinstance(v, int) for v in sample_thickness) or \
          len(sample_thickness) !=3:
            raise BlochListError(f'The sample thickness must be three whole numbers, '
                                 f'(start, end, step), not {sample_thickness!r}')

       th_start, th_end, th_step = sample_thickness

       if th_start < 0 or th_start > th_end or th_step <= 0:
            raise BlochListError(f'The sample thickness must have 0 <= start <= end and a '
                                 f'positive step, not {sample_thickness!r}')

       thlist = []
       if th_start == th_end:
            thlist.append(th_start)
       else:
            thlist = list(range(th_start, th_end, th_step))
            thlist.append(th_end)

       ndep = len(thlist)

       if ndep > MAX_DEPTH:
            raise BlochListError(f'Number of sample thickness cannot exceed {MAX_DEPTH}')

       if not isinstance(device, str) or device.lower() not in _gpu._DEVICES:
            raise BlochError(f"device must be 'auto', 'cpu' or 'gpu', not {device!r}")
       requested = _gpu._requested_device(device.lower())

       use, info, note, cpu_time = self._checkBlochImages(
            det_size, ndep * (bloch.getncalcbeams() if nType == TY_LACBED else 1), thlist,
            requested)

       isLACBED = (nType == TY_LACBED)
       nslices = ndep
       nout = 0
       if isLACBED:
           nout = bloch.getncalcbeams()
           nslices = ndep*nout

       # save the input as optional control attributes
       imgfn =''
       if bSave:
            # The file's header holds the image count in 16 bits. A LACBED run writes one
            # image per beam and thickness, so the count is nslices, not ndep (#316).
            if nslices > MAX_IM3_IMAGES:
                raise BlochError(f'Cannot save {nslices:,} images to one file: its header '
                                 f'holds at most {MAX_IM3_IMAGES:,}. Use fewer thicknesses '
                                 f'or beams, or save the returned images yourself.')
            imgfn, bfn, l = self._getBlochFN()
            if bloch.openimgfile(det_size, nslices, bfn, l) != 0:
                _discard_empty(imgfn)
                raise BlochError('Error opening file for write, check if you have write permission')

       # in Fortran order from the start: farray would copy the array, needing twice the memory
       bimg = np.zeros((det_size, det_size, nslices), dtype=np.float32, order='F')
       thl = np.array(thlist, dtype=np.int32)

       def images(bimg):
            return bloch.getimage(thl,
                                  bimg,
                                  teta = 0,
                                  pix = pix_size,
                                  det = det_size,
                                  blacbed = isLACBED,
                                  bsave = bSave)

       _setDevice(1 if use == 'gpu' else 0)
       try:
            bimg, ret = images(bimg)
            if ret == GPU_UNAVAILABLE and use == 'gpu':
                # the GPU can't make them, and nothing was done: no image, nothing in the file
                reason = _imageDevice()[2] or 'no reason given'
                if requested == 'gpu':
                    if bSave:
                        bloch.closeimgfile()
                        try:
                            os.remove(imgfn)
                        except OSError:
                            pass
                    raise _gpuError(info, reason)
                use, note = 'cpu', f"the GPU couldn't make them: {reason}"
                if cpu_time is not None:
                    _warnLongRun('cpu', info, int(bloch.ndiag_max), int(bloch.ntilt),
                                 cpu_time, f'The GPU couldn\'t make them: {reason}.',
                                 stacklevel=2)
                _setDevice(0)
                bimg.fill(0)
                bimg, ret = images(bimg)
       finally:
            _setDevice(0)       # the default, for the session's next images

       if(ret != 0):
            raise BlochError("bloch image generation failed!")

       gpu_name = None
       if use == 'gpu':
            ngpu, ncpu, msg = _imageDevice()
            if msg:             # the GPU stopped partway, and the CPU made the rest
                note = (f'the GPU stopped partway ({msg}): it made {ngpu:,} of the '
                        f'{ngpu + ncpu:,} sampling points, and the CPU the rest')
                warnings.warn(f'Bloch images: {note}. The images are complete.',
                              PyemapsWarning, stacklevel=2)
            elif ncpu:
                note = f'the CPU solved {ncpu:,} of the {ngpu + ncpu:,} sampling points'
            if ngpu:
                gpu_name = info.name if info is not None and info.name else None
            else:
                use = 'cpu'

# build a image list
       bimgs = BImgList(self.name)
       bimgs._set_device(use, gpu_name, note)

       self.session_controls._record(pix_size=pix_size, det_size=det_size)
       # each LACBED image is one diffracted beam's, in the order emaps lists them
       beams = self.getCalculatedBeams()[1] if isLACBED else None
       
       for i, th in enumerate(thlist):
          emc = deepcopy(self.session_controls)
          emc.simc._record(sth=th)
          if isLACBED:
                for j in range(nout):
                    bimgs.add(emc, bimg[:,:,i*nout + j], beam=beams[j])
          else:
              bimgs.add(emc, bimg[:,:,i])


       if bSave:
            if bloch.closeimgfile() != 0:
                raise BlochError('Error closing file')

            print(f'The raw bloch image(s) of dimensions {det_size}x{det_size}x{nslices} and an offset of 8 bytes successfully saved to: \n{imgfn}')
            print(f'To view, import the file into ImageJ or other raw image visualization tools')

       return bimgs
           
    def getIBDetails(self, bPrint=True):
        """
        Get the sampling points of the session started by :py:meth:`~pyemaps.crystals.Crystal.beginBloch`, with the incident
        beam tilt at each one.

        :param bPrint: also print them.
        :type bPrint: bool, optional
        :return: ``(n, details)``: the number of sampling points, and a list of dictionaries with
            the keys ``ib``, the point as an ``(i, j)`` tuple, and ``tilt``, the beam tilt in
            reciprocal space as three numbers.
        :rtype: tuple
        :raise ~pyemaps.errors.BlochError: if the crystal has no session running, or the sampling points
            can't be retrieved.
        """
        _backend.use_session(self)

        nib = bloch.get_nsampling()
        if nib <=0:
            raise BlochError("Failed to retrieve number of incidental beams")

        if nib == 0:
            raise BlochError("No incidental beams found")
        
        
        net = farray(np.zeros((2, nib), dtype=int))
        tilt = farray(np.zeros((3, nib), dtype=float))

        net, tilt, ret = bloch.getibinfo(net, tilt)
        if ret != 0:
            raise BlochError("failed to retrieve incidental beams info")
        
        if bPrint:
            print(f'\n-------Dynamic Diffraction Simulation Session for {self._name}---------\n')
            print(f'Total Number of sampling points: {nib}\n')

            smp = "Sampling"
            stilt = "Beam Tilts In Reciprical Space"
            
            print(f"{smp:^11}{stilt:^48}")
            print(f"{'Points':^11}\n")
            
        ibnet = np.transpose(net)
        ibtilt = np.transpose(tilt)
        
        # if bPrint:
        ibs_list =[]
        for i in range(1, nib+1, 1):
            net1, net2 = ibnet[i-1]
            t1,t2,t3 = ibtilt[i-1]
            ibs_list.append(dict(ib=(int(net1), int(net2)), tilt=ibtilt[i-1]))
            if bPrint:
                sn1 = '{0: < #06d}'. format(int(net1))
                sn2 = '{0: < #06d}'. format(int(net2))
                st1 = '{0: < #016.10f}'. format(float(t1))
                st2 = '{0: < #016.10f}'. format(float(t2))
                st3 = '{0: < #016.7g}'. format(float(t3))

                print(f"{sn1}{sn2}{st1}{st2}{st3}")  

        return nib, ibs_list

    def getCalculatedBeams(self, bPrint=False):
        """
        Get the diffracted beams used in the session started by :py:meth:`~pyemaps.crystals.Crystal.beginBloch`.

        :param bPrint: also print them.
        :type bPrint: bool, optional
        :return: ``(n, beams)``: the number of beams, and their Miller indices as an n × 3 array.
        :rtype: tuple
        :raise ~pyemaps.errors.BlochError: if the crystal has no session running, or the beams can't be
            retrieved.
        """
        _backend.use_session(self)

        ncalcbeams = bloch.getncalcbeams()
        if ncalcbeams <= 0:
            raise BlochError("failed to retrieve diffracted beams info")

        cb = farray(np.zeros((3, ncalcbeams), dtype=int))
        
        cb, ret = bloch.getcalcbeams(cb)

        if ret != 0:
            raise BlochError("failed to retrieve incidental beams info")

        cbms = np.transpose(cb) 
        
        if bPrint:
            print('---------Calculated Beams in Miller Indexes---------')
            shkl = "h   K   l"
            print(f"{shkl:^12}")

            for cbm in cbms:
                h,k,l = cbm
                sh = '{0: < #04d}'. format(int(h))
                sk = '{0: < #04d}'. format(int(k))
                sl = '{0: < #04d}'. format(int(l))

                print(f"{sh}{sk}{sl}") 

        return ncalcbeams, cbms  
     
# ----------------deprecated and folded into getSCMatrix call----------------
    # def getEigen(self, ib_coords=(0,0)):
    #     '''
    #     Returns eigen values for given sampling point.
    #     It must be called during a dynamic diffraction simulation session
    #     marked by
    #     `beginBloch <pyemaps.crystals.html#pyemaps.crystals.Crystal.beginBloch>`_ and 
    #     `endBloch <pyemaps.crystals.html#pyemaps.crystals.Crystal.endBloch>`_.   
    #     :param ib_coords: Sampling point coordinates tuple
    #     :type ib_coords: tuple, optional, default (0,0)
    #     :return: a list of complex eigen values at sampling point location
    #     :rtype: numpy.ndarray

    #     Example of the eigen vales:
    #     .. code-block:: console
    #         Eigen values at: (0, 0):
    #         [ 0.04684002-0.00218389j -0.2064669 -0.00147516j -0.30446348+0.00055009j
    #         -0.27657617+0.00023512j -0.2765751 +0.00023515j  0.00539041-0.00382443j
    #         -0.535879  -0.00023585j -0.5612881 +0.00045343j -0.55369247+0.00026236j
    #         -0.55368818+0.00026249j -0.19093572+0.00066419j -0.1550311 +0.00045471j
    #         -0.15503166+0.00045471j -0.58842399-0.00202841j -0.67850191+0.00042728j
    #         -0.72713566+0.00060655j -0.70972681+0.00052279j -0.72092338+0.0005903j
    #         -0.72093237+0.00059052j -0.64608335-0.0001983j  -0.64607544-0.00019853j]
    #     '''
    #     #  validate the input values

    #     if ib_coords is None or not all(isinstance(v, int) for v in ib_coords) or len(ib_coords) != 2:
    #          raise BlochError("Invalid incident beam coordinates input, must be tuple of two integers")

    #     scmdim = bloch.get_scmdim(ib_coords)
    #     if scmdim <= 0:
    #         raise BlochError("Error finding corresponding scattering matrix, use getIBDetails to find potential input for ib_coords")
        
    #     ev = farray(np.zeros(scmdim, dtype=np.complex64))
    #     ev, ret = bloch.geteigenvalues(ib_coords, ev)
    #     if ret < 0 or ret > scmdim:
    #         raise BlochError("failed to retrieve incidental beams info")
        
    #     return ev

    def getSCMatrix(self,
                    ib_coords = (0,0),
                    sample_thickness = None,
                    rvec = (0.0,0.0,0.0)
                    ):
        """
        Get the scattering matrix at one sampling point of the session started by
        :py:meth:`~pyemaps.crystals.Crystal.beginBloch`, with its eigenvalues and diffracted beams. For the session's sampling
        points, call :py:meth:`~pyemaps.crystals.Crystal.getIBDetails`.

        :param ib_coords: the sampling point, as an ``(i, j)`` tuple of integers.
        :type ib_coords: tuple, optional
        :param sample_thickness: sample thickness, in Å, not negative. Defaults to ``sth`` in the
            simulation controls if it was set there, or else 200.
        :type sample_thickness: int, optional
        :param rvec: the R vector, three numbers between 0.0 and 1.0, that shifts the atom
            positions in the crystal.
        :type rvec: tuple of float, optional
        :return: ``(n, scm, ev, beams)``: the matrix dimension; the n × n complex scattering matrix;
            the n complex eigenvalues; and the diffracted beams' Miller indices as an n × 3 array.
        :rtype: tuple
        :raise ~pyemaps.errors.BlochError: if the crystal has no session running, an input is invalid, or
            there's no scattering matrix for that point.

        Example eigenvalues:

        .. code-block:: console

            [ 0.04684002-0.00218389j -0.2064669 -0.00147516j -0.30446348+0.00055009j
             -0.27657617+0.00023512j -0.2765751 +0.00023515j  0.00539041-0.00382443j
             ...]
        """

        _backend.use_session(self)

        #  validate the input values
        ib_coords = whole_numbers(ib_coords, (2,), 'ib_coords', BlochError)

        sample_thickness = _whole(self.session_controls.simc._setting('sth', sample_thickness))
        if not isinstance(sample_thickness, int) or sample_thickness < 0:
            raise BlochError(f'sample_thickness must be a whole number, 0 or more, not '
                             f'{sample_thickness!r}')

        if rvec is None or not all(isinstance(v, (int,float)) for v in rvec) or len(rvec) != 3:
            raise BlochError("Invalid R-vector input, must be tuple of three floats")

        # get the dimension of the scattering matrix
        scmdim, RET = bloch.compute_scm([ib_coords[0], ib_coords[1]])
        
        if RET != 0 or scmdim <= 0:
            raise BlochError("Error finding corresponding scattering matrix")

        scm = np.zeros((scmdim, scmdim), dtype=np.complex64, order='F')
        ev = np.zeros(scmdim, dtype=np.complex64)
        bms = np.zeros((3, scmdim), dtype=np.int32, order='F')
        scm, ev, bms, ret = bloch.getscm(sample_thickness, rvec, scm, ev, bms)
        if ret != 0:
            raise BlochError('Error retieving scattering matrix, input matrix dimension too small, use getIBDetails to find extact dimentsion')

        return scmdim, scm, ev, np.transpose(bms)

    def endBloch(self):
       """
       End the dynamic diffraction session started by :py:meth:`~pyemaps.crystals.Crystal.beginBloch`, and free the
       backend's memory for it. It does nothing while another crystal's session is running.
       """
       _backend.end_session(self)
        
    def generateBloch(self, aperture = None,
                            omega = None,
                            sampling = None,
                            pix_size = None,
                            det_size = None,
                            disk_size = None,
                            sample_thickness = None,
                            em_controls = None,
                            nType = TY_NORMAL,
                            bSave = False,
                            device = 'auto'):
        """
        Simulate dynamic diffraction (Bloch wave) images in one call. It's the same as calling
        :py:meth:`~pyemaps.crystals.Crystal.beginBloch`, :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` and :py:meth:`~pyemaps.crystals.Crystal.endBloch`.

        Without one of the arguments from *aperture* to *sample_thickness*, the value set in
        *em_controls* is used, or else the default below. The controls call *disk_size*
        ``dsize``; ``omega``, ``sampling`` and ``sth``, the sample thickness, are in the
        simulation controls, ``simc``.

        :param aperture: objective aperture. Defaults to *DEF_APERTURE* (1.0).
        :type aperture: float, optional
        :param omega: diagonalization cutoff. Defaults to *DEF_OMEGA* (10).
        :type omega: int, optional
        :param sampling: number of sampling points along the disk radius, at least 1. Defaults to
            *DEF_SAMPLING* (8). Its upper limit depends on the beams in the aperture; see
            :py:meth:`~pyemaps.crystals.Crystal.beginBloch`.
        :type sampling: int, optional
        :param pix_size: detector pixel size, in µm, at least 1. Defaults to *DEF_PIXSIZE* (25).
        :type pix_size: int, optional
        :param det_size: detector size in pixels, at least 1; each image is *det_size* ×
            *det_size*. Defaults to *DEF_DETSIZE* (512).
        :type det_size: int, optional
        :param disk_size: diffracted beam (disk) size, within *DEF_DSIZE_LIMITS* (0.01 to 1.0).
            Defaults to *DEF_CBED_DSIZE* (0.16).
        :type disk_size: float, optional
        :param sample_thickness: ``(start, end, step)``, in Å, none negative: one image at
            *start*, *start* + *step*, ... below *end*, and at *end*. Defaults to
            *DEF_THICKNESS*, ``(200, 200, 100)``.
        :type sample_thickness: tuple of int, optional
        :param em_controls: microscope and simulation controls. Defaults to a camera length of
            200 mm, ``gmax`` 1.0 and excitation error limits (0.3, 1.0).
        :type em_controls: :py:class:`~pyemaps.emcontrols.EMControl`, optional
        :param nType: ``TY_NORMAL`` (0) for normal images, or ``TY_LACBED`` (1) for large-angle
            CBED images, one per thickness and calculated beam.
        :type nType: int, optional
        :param bSave: if ``True``, also save the images to a raw ``.im3`` file in the ``bloch``
            folder of the pyEMAPS data folder.
        :type bSave: bool, optional
        :param device: ``'auto'`` (the default), ``'cpu'`` or ``'gpu'``: where to make the
            images; see :py:meth:`~pyemaps.crystals.Crystal.getBlochImages`.
        :type device: str, optional
        :return: the images, each with the controls and thickness it was made with.
        :rtype: :py:class:`~pyemaps.ddiffs.BlochImgs`
        :raise ~pyemaps.errors.BlochError: if an input is invalid, *sampling* is too large for the
            beams in the aperture, the run needs more memory than is free,
            *device* is ``'gpu'`` and the GPU can't make the images, or the simulation fails.
        :raise ~pyemaps.errors.BlochListError: if *sample_thickness*, *pix_size* or *det_size* is invalid.

        .. warning::

            Dynamic diffraction needs a lot of memory, and large-angle CBED
            (``nType = TY_LACBED``) needs much more than normal images. To reduce it, lower:

            - the detector size *det_size*: 256 instead of the default 512, for example, uses a
              quarter of the image memory;
            - the number of sampling points *sampling*.

            The run stops with a ``BlochError`` before allocating memory that isn't free, and a
            Python warning says if the images will take more than a minute, timed on this
            computer (see :py:meth:`~pyemaps.crystals.Crystal.getBlochImages`).
        """
        try:
           
            _, _ = self.beginBloch(aperture=aperture, 
                            omega=omega, 
                            sampling=sampling, 
                            dbsize = disk_size,
                            em_controls=em_controls)

        except BlochError as e:
            # re-raise the same error, so that the caller can handle it
            raise e

        except Exception as e:
            # Any other exception will be handled by the callers as BlochError from this point on
            raise BlochError(f'Something went wrong in starting bloch simulation') from e
        
        else:
            try:
                bimgs = self.getBlochImages(
                    sample_thickness = sample_thickness,
                    pix_size = pix_size,
                    det_size = det_size,
                    nType = nType,
                    bSave = bSave,
                    device = device)

            except (BlochError, BlochListError) as e:
                raise

            except Exception as e:
                raise BlochError(f'Something went wrong when retrieving bloch image {e}') from e

            else:
                return bimgs

            finally:
                self.endBloch()

        finally:
            self.endBloch()

                

    target.beginBloch = beginBloch
    target._getBlochFN = _getBlochFN

    # ---These calls must be between beginBloch and endBloch calls
    target.getIBDetails = getIBDetails
    # target.getBeams = getBeams     <-------deprecate
    target.getSCMatrix = getSCMatrix
    target.getBlochImages = getBlochImages
    target.getCalculatedBeams = getCalculatedBeams
    target._checkBlochImages = _checkBlochImages
    # target.getLACBEDImage = getLACBEDImage
    # ---These calls must be between beginBloch and endBloch calls

    target.endBloch = endBloch

    target.generateBloch = generateBloch

    return target