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
* at each sampling point, the strong-beam eigenproblem of N beams (the beams diagonalized):
  about 48 x N**2 bytes for each thread working on one;
* the images, 4 bytes per pixel.
'''

import os
import sys

BEAM_MATRIX_BYTES = 8           # bytes per beam pair (COMPLEX)
EIGEN_BYTES = 48                # bytes per N**2, for each thread solving a sampling point
PIXEL_BYTES = 4                 # float32 images

# Memory use above this fraction of the free memory gets a warning
MEMORY_WARN_FRACTION = 0.5

# The images' run time is estimated from one sampling point solved on its own, which the
# backend does with all threads: on a 6-core PC the sampling points then took 0.35 to 0.5
# times as long each, run side by side, for 500 to 1300 beams diagonalized.
PILOT_FACTOR = 0.5

# Runs estimated to take longer than this get a warning
LONG_RUN_SECONDS = 60

# The timing point is solved only when this many beams or more are diagonalized: below it, runs on
# a 6-core PC took under 10 seconds at the default sampling, and the point would cost up to 3%.
PILOT_MIN_NDIAG = 400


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


def images_bytes(ndiag, threads, det_size, nslices):
    '''Memory the images need: the eigenproblems solved at once, and the images themselves.'''
    return EIGEN_BYTES * ndiag * ndiag * threads + PIXEL_BYTES * det_size * det_size * nslices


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
