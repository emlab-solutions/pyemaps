# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Memory and time estimates for dynamic diffraction (Bloch) sessions, so that a run too large
for the computer stops with a clear message before it allocates the memory, and a long run
says how long it will take before it starts.

The memory figures follow the backend's allocations:

* the beam matrix, one complex value (8 bytes) for each pair of beams: 8 x nbeams**2 bytes;
* at each sampling point, for each thread working on one, with N strong beams: the strong-beam
  matrix and the weak beams' correction, 24 x N**2 bytes, plus 16 KB per strong beam for the
  correction's working blocks; another 8 x N**2 for the eigenvectors and their inverse when the
  point is solved as an eigenproblem; and the math library's working memory, about 64 MB
  (80 MB for an eigenproblem), measured at 565 to 1,038 strong beams and taken to shrink in
  proportion below 500;
* the values the images are mapped from, 4 bytes for each beam in the aperture, point of the
  (2 x sampling + 1)**2 grid and thickness;
* the images, 4 bytes per pixel.

emaps from 2.8.0 solves each sampling point of the images whichever way is cheaper: by
propagating the beams through the thicknesses (Chebyshev expansion), or as an eigenproblem.
'''

import os
import sys

BEAM_MATRIX_BYTES = 8           # bytes per beam pair (COMPLEX)
PIXEL_BYTES = 4                 # float32 images

# emaps' limit on the beams of a kinematic pattern or a Bloch run (BEAMSMAX). Every failure of
# emaps' beam search returns 0; emaps after 2.14.0 leaves the beam count, dif.get_nbeams(), at
# -1 when it failed for this limit, and at 0 for the others (no beams within gmax, ...).
BEAMS_MAX = 50000
BEAM_LIMIT_MESSAGE = (f'This crystal and zone have more than {BEAMS_MAX:,} beams, the most emaps '
                      'can handle. Lower gmax or the excitation error limits in em_controls, and '
                      'retry')

# How the timing point was solved: emaps' image_timing and image_pilot return EIGENPROBLEM or
# PROPAGATED; SCATTERING_MATRIX is the stand-in timing point for emaps before 2.8.0
SCATTERING_MATRIX, EIGENPROBLEM, PROPAGATED = 0, 1, 2

# For each thread working on a sampling point of N strong beams (measured with emaps 2.8.0 on
# paracetamol forms I and II and BiMnO3, 565 to 1,038 strong beams, 3 to 12 threads)
PROPAGATION_BYTES = 24          # bytes per N**2: the strong-beam matrix, the weak beams' correction
EIGEN_BYTES = 32                # bytes per N**2: those, the eigenvectors and their inverse
CORRECTION_BYTES = 16 * 1024    # bytes per strong beam: the correction's working blocks
LIBRARY_BYTES = {PROPAGATED: 64 * 1024**2, EIGENPROBLEM: 80 * 1024**2}
LIBRARY_NDIAG = 500             # below this many strong beams, LIBRARY_BYTES shrinks in proportion

# Memory use above this fraction of the free memory gets a warning
MEMORY_WARN_FRACTION = 0.5

# With emaps' image_timing (#274), the images' run time is estimated from one sampling point,
# the timing point, solved the way the images solve theirs: side by side, one copy on each
# thread. How much slower a point gets side by side depends on the computer: its cores, and
# how the threads share the memory bandwidth. On a 24-thread desktop (8 performance and 16
# efficient cores) a point ran at 0.36 to 0.84 of its speed alone, depending on the threads and
# the crystal, so no one factor fits. The point is first solved alone on one thread, which costs
# less: the images take at least that time x points / threads, and at most 1 /
# SIDE_BY_SIDE_FLOOR times that. Only when a decision's threshold (the GPU's, the long-run
# warning's) falls between the two is the point solved side by side, which costs about one
# sampling point per thread. On that desktop, at 6, 12 and 24 threads, for paracetamol forms I
# and II and SiAlONa, the side-by-side estimate came to 0.84 to 1.04 times the images' time.
# On a 12-thread laptop (6 cores with hyper-threading) a point side by side ran at only 0.19 to
# 0.22 of its speed alone, so the floor is 0.15, below both computers, and the side-by-side
# estimate there came to 0.83 to 0.94 times the images' time. A lower floor widens the bounds,
# so the point is solved side by side more often.
SIDE_BY_SIDE_FLOOR = 0.15

# Before image_timing, the run time was estimated from the timing point solved on all threads
# (image_pilot), which runs faster than a point side by side. On a 6-core PC the sampling points
# took 0.35 to 0.7 times as long each when solved as eigenproblems (565 to 1,038 strong beams),
# and 0.75 to 0.97 times as long when propagated, since they then share the memory bandwidth.
# With the factors below, and the timing point's own time, the estimates for paracetamol forms
# I and II and BiMnO3 came within 15% of the run, but 2.4 to 6 times too long on the 24-thread
# desktop. Before emaps 2.8.0 the timing point solved the eigenproblem's scattering matrix: 0.35
# to 0.5.
PILOT_FACTORS = {SCATTERING_MATRIX: 0.5, EIGENPROBLEM: 0.75, PROPAGATED: 1.0}

# With image_pilot, the timing point is solved up to PILOT_TIMINGS times, while the timings
# together take less than PILOT_BUDGET_SECONDS, and the fastest is kept. One timing right after
# other work can run up to 1.8 times the settled time (SiAlONa on a 12-thread laptop, #254), and
# the estimate with it; the fastest of three came within 1.35 times. A point slower than the
# budget is timed once: its run is long, and the noise small beside it. With image_timing, the
# point solved alone comes first and warms up the one solved side by side.
PILOT_TIMINGS = 3
PILOT_BUDGET_SECONDS = 1.0

# Runs estimated to take longer than this get a warning
LONG_RUN_SECONDS = 60

# The timing point is solved only when this many beams or more are diagonalized: below it, runs on
# a 6-core PC took under 10 seconds at the default sampling, and the point would cost up to 3%.
# device='auto' never starts the GPU below it either.
PILOT_MIN_NDIAG = 400

# device='auto' makes the images on the GPU, when it can, if the timing point estimates at least
# this long on the CPU: below it, starting the GPU costs about as much as it saves.
GPU_MIN_SECONDS = 2.0


def available_memory():
    '''Free physical memory in bytes, or None if it can't be found.'''
    if sys.platform == 'win32':
        import ctypes

        class _MemoryStatusEx(ctypes.Structure):
            _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                        ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                        ('ullTotalPageFile', ctypes.c_ulonglong),
                        ('ullAvailPageFile', ctypes.c_ulonglong),
                        ('ullTotalVirtual', ctypes.c_ulonglong),
                        ('ullAvailVirtual', ctypes.c_ulonglong),
                        ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]

        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        try:
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullAvailPhys)
        except (AttributeError, OSError):
            return None
        return None
    try:
        return os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except (AttributeError, ValueError, OSError):
        return None


def openmp_threads():
    '''The number of threads the backend's OpenMP loops use.'''
    try:
        n = int(os.environ.get('OMP_NUM_THREADS', '').split(',')[0])
        if n > 0:
            return n
    except ValueError:
        pass
    return os.cpu_count() or 1


def beam_matrix_bytes(nbeams):
    return BEAM_MATRIX_BYTES * nbeams * nbeams


def images_bytes(ndiag, threads, det_size, nslices, propagated=False, grid_values=0):
    '''
    Memory the images need: the sampling points solved at once, propagated or as eigenproblems,
    the *grid_values* values the images are mapped from, and the images themselves.
    '''
    method = PROPAGATED if propagated else EIGENPROBLEM
    per_n2 = PROPAGATION_BYTES if propagated else EIGEN_BYTES
    library = LIBRARY_BYTES[method] * min(1.0, ndiag / LIBRARY_NDIAG)
    point = per_n2 * ndiag * ndiag + CORRECTION_BYTES * ndiag + library
    return int(point * threads) + PIXEL_BYTES * (det_size * det_size * nslices + grid_values)


def pilot_factor(method):
    '''How much shorter, each, the sampling points take side by side than image_pilot's timing
    point, solved on all threads.'''
    return PILOT_FACTORS.get(method, PILOT_FACTORS[EIGENPROBLEM])


def gpu_speedup(ndiag):
    '''
    Roughly how many times faster the GPU makes the images than the CPU, for the long-run
    warning. An RTX 5070 Ti against a 24-thread Core Ultra 9 285 was 4.8 times faster at about
    700 strong beams and 7.9 times at 1,300; taken lower, ndiag / 250 from 2 to 8, since smaller
    GPUs gain less.
    '''
    return min(max(ndiag / 250, 2.0), 8.0)


def gb(nbytes):
    '''A memory size: "8.6 GB", "250 MB" below 1 GB, "4 KB" below 1 MB.'''
    if nbytes < 1024**2:
        return f'{max(1, round(nbytes / 1024))} KB'
    if nbytes < 1024**3:
        return f'{max(1, round(nbytes / 1024**2))} MB'
    return f'{nbytes / 1024**3:.1f} GB'


def duration(seconds):
    '''A rough duration: "about 3 minutes", "about 1.5 hours".'''
    if seconds < 90:
        n = max(1, round(seconds))
        return f'about {n} second{"" if n == 1 else "s"}'
    if seconds < 5400:
        return f'about {round(seconds / 60)} minutes'
    return f'about {seconds / 3600:.1f} hours'


def duration_range(low, high):
    '''A rough span, in the unit duration(high) would use: "20 to 80 seconds", "2 to 8
    minutes", "1.5 to 6.0 hours"; duration(high) when the two round the same.'''
    if high < 90:
        a, b, unit = str(max(1, round(low))), str(max(1, round(high))), 'seconds'
    elif high < 5400:
        a, b, unit = str(max(1, round(low / 60))), str(round(high / 60)), 'minutes'
    else:
        a, b, unit = f'{low / 3600:.1f}', f'{high / 3600:.1f}', 'hours'
    return duration(high) if a == b else f'{a} to {b} {unit}'
