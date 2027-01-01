# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

product_name = "pyEMAPS"
from . import stem4d, send, ediom

from . import (E_INT, EM_INT,
               E_FLOAT, EM_FLOAT,
               E_DOUBLE, EM_DOUBLE,
               
               MAX_IMAGESIZE, MIN_IMAGESIZE, 
               MAX_IMAGESTACK, MIN_IMAGESTACK,
               DEF_FILTER_THRESHOLD, DEF_SEARCH_THRESHOLD,
               
               DEF_RMIN, DEF_BOXSIZE,
               DEF_XSCALE, DEF_TSCALE,
               
               E_SH,
               E_RAW,
               E_NPY,
               E_FILE,
               # imageloading mode
               EL_ONE, #STEM4D image loading only one particular stack
               EL_MORE #STEM4D image loading all stacks
            )
import os
import numpy as np


from .errors import XDPImageError, PyemapsWarning

from .display import normalizeImage, displayXImage

    
def _getDateTimeString():
    '''
    Helper function to create a unique name for the image file name.

    '''
    from datetime import datetime

    # Get the current date and time
    current_time = datetime.now()

    # Format the date-time string (up to seconds); no characters that Windows file names reject
    return current_time.strftime("%Y%m%d_%H%M%S")


def _remove_quietly(path):
    # the module's os, not an import here: at interpreter exit, when a scan's __del__ may be
    # the one removing its file, imports are refused
    try:
        os.remove(path)
    except OSError:
        pass


# Each StackImage's key, renewed whenever its source changes (its file, format or data).
_SCAN_KEYS = __import__('itertools').count(1)

# What emaps' loaded-pattern buffer holds: the source key (StackImage._scan_key) of the scan
# StackImage._scan_for loaded whole last, or None. Anything else that loads, changes or frees
# the buffer clears it: loadImage, generateBDF and generateMaskedImage (through loadImage),
# and deleting the StackImage that uses the buffer (which frees it).
_loaded_scan = None

# The id() of the StackImage that uses emaps' 4D-STEM memory, or None. emaps has one set for the
# process: the patterns loaded, the peak search's images and the diffraction pattern database.
# Only this StackImage's deletion frees it. Python's garbage collector can delete an unused one
# at any moment, such as in the middle of another one's orientation map (StackImage._use_emaps).
_emaps_user = None

# A scan pyEMAPS makes or reads is held in memory if it takes at most this share of the memory
# that would be available without it; a larger one goes to a temporary file. emaps keeps its own
# copy of the scan while it is loaded, so a scan in memory takes about twice its size.
SCAN_MEMORY_SHARE = 0.25

# mapOrientation averages similar patterns this many bytes of averages at a time.
_GROUP_BYTES = 256 * 1024 ** 2

# The most values one emaps call returns, as its output's length is a 32-bit int: larger results
# come in parts of at most _SCAN_PART_VALUES values, 256 MB of floats, and so do the scans emaps
# makes (shiftPatterns, averageNeighbors), of any size.
_MAX_CALL_VALUES = 2 ** 31 - 1
_SCAN_PART_VALUES = 2 ** 26
# The patterns cepstralImage has emaps do in one call on the CPU and on the GPU, which takes a
# moment to start each: Ctrl-C can stop it between calls. With device 'auto', the time the first
# _CEPSTRA_TIMED patterns take on the CPU decides: the GPU makes the image if the rest would take
# more than _GPU_SECONDS on the CPU.
_CEPSTRA_PER_CALL = 4096
_CEPSTRA_PER_GPU_CALL = 65536
_CEPSTRA_TIMED = 128
_GPU_SECONDS = 2.0
# Without img_center, one center is measured for the whole scan, unless in a tenth of its patterns
# the beam is further than this from it, in pixels: 2 pixels off already gives wrong phases.
_BEAM_DRIFT = 1.5
# It's measured on at most this many patterns, taking at most this many bytes: mapping reads a scan
# pattern by pattern, so one too large for the memory must not have to be loaded for its center.
_CENTER_PATTERNS = 1000
_CENTER_BYTES = 128 * 1024 ** 2
# The same for sigma, the width of the diffraction peaks: about 1 second's work.
_WIDTH_PATTERNS = 200
_WIDTH_BYTES = 16 * 1024 ** 2


def _available_memory():
    """The physical memory available, in bytes, or None if it can't be found."""
    try:
        if os.name == 'nt':
            import ctypes

            class _MemoryStatus(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong),
                            ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong),
                            ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong),
                            ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            st = _MemoryStatus()
            st.dwLength = ctypes.sizeof(_MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return int(st.ullAvailPhys)
            return None
        return int(os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE'))
    except (AttributeError, OSError, ValueError):
        return None


def _keep_in_memory(nbytes, in_memory, held=True):
    """Whether a scan of *nbytes* is held in memory: never with an emaps that can't load it from
    memory; else *in_memory* if given, else if it takes at most SCAN_MEMORY_SHARE of the memory
    that would be available without it (or the memory available is unknown). *held*: whether
    it is in memory already, so that the memory it takes would be freed if it went to a
    file."""
    if not _memory_scans():
        return False
    if in_memory is not None:
        return bool(in_memory)
    avail = _available_memory()
    return avail is None or nbytes <= SCAN_MEMORY_SHARE * (avail + (nbytes if held else 0))


def _scan_buffer(shape, dtype, in_memory=None):
    """An empty stack of *shape* and *dtype* for a scan: in memory, or in a memory-mapped
    temporary file if it would take more than SCAN_MEMORY_SHARE of the memory available (see
    _keep_in_memory). Needs an emaps that loads scans from memory."""
    nbytes = int(np.prod(shape, dtype=np.int64)) * np.dtype(dtype).itemsize
    if _keep_in_memory(nbytes, in_memory, held=False):
        return np.empty(shape, dtype)
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix='pyemaps_', suffix='.raw')
    os.close(fd)
    try:
        return np.memmap(tmp, dtype=dtype, mode='w+', shape=shape)
    except Exception:
        _remove_quietly(tmp)
        raise


def _parts(count, per, limit=None):
    """(first, count) parts of *count* items of *per* values each, at most *limit* values a part
    (by default _MAX_CALL_VALUES), at least one item each."""
    step = max(1, (_MAX_CALL_VALUES if limit is None else limit) // max(1, per))
    return [(f, min(step, count - f)) for f in range(0, count, step)]


def _all_pages(call, page, count, per, what):
    """The values call(page, olen) returns, for *count* patterns of *per* values each, as a
    (count, per) array: one call (page -1 for all), or with *page* -1 and more values than one
    call returns, a call for each block of patterns: *page* is its first pattern, and *olen* says
    how many. An emaps before 2.16.0 (without STACK_BLOCKS) takes one pattern a call, which leaves
    all but one of its threads idle."""
    if page >= 0 or count * per <= _MAX_CALL_VALUES:
        ret, out = call(page, count * per)
        _check_scan_call(ret, what)
        return out.reshape(count, per)
    out = np.empty((count, per), np.float32)
    limit = _SCAN_PART_VALUES if hasattr(stem4d, 'STACK_BLOCKS') else per
    for first, n in _parts(count, per, limit):
        ret, part = call(first, n * per)
        _check_scan_call(ret, what)
        out[first:first + n] = part.reshape(n, per)
    return out


def _memory_scans():
    """Whether emaps can load a scan from memory (IMAGE.setStack_from_numpy); with an older
    emaps, every scan goes to a temporary file, as before."""
    image = getattr(stem4d, 'IMAGE', None)
    return image is not None and hasattr(image, 'setStack_from_numpy')


def _warn_not_diffraction(img, path, reader):
    '''
    Warn when the file says the image read isn't diffraction patterns, which the 4D-STEM
    features index: a real-space image (such as a STEM image) or a map computed from a spectrum
    image. Images whose kind the file doesn't tell get no warning. Return the message, or None.
    '''
    import os
    import warnings
    from .readerbase import DIFFRACTION, REAL_SPACE, SPECTRUM_MAP
    if img.kind not in (REAL_SPACE, SPECTRUM_MAP):
        return None
    from .expimage import image_datasets
    what = ('a map computed from a spectrum image' if img.kind == SPECTRUM_MAP
            else 'a real-space image, such as a STEM image')
    title = img.metadata.get('title') if isinstance(img.metadata, dict) else None
    label = f' ({title})' if title else ''
    try:
        found = [d for d in image_datasets(path, reader) if d['kind'] == DIFFRACTION]
    except (OSError, ValueError, ImportError):
        found = []
    if found:
        d = found[0]
        named = f" ({d['title']})" if d['title'] else ''
        hint = f" The file's diffraction patterns are dataset={d['dataset']}{named}."
    else:
        hint = ' The file holds no diffraction patterns.'
    msg = (f'{os.path.basename(path)}: the image read{label} is {what}, not diffraction '
           f'patterns, which indexing and orientation mapping need.{hint}')
    warnings.warn(msg, PyemapsWarning, stacklevel=3)
    return msg


def _search_peaks(search_box, peak_threshold, min_snr, remove_beam=True):
    '''
    Run the backend peak search. *min_snr* needs an emaps that has it; with 0, the search
    runs as in every emaps. An emaps that can't take the direct beam's background out
    (*remove_beam*) searches the pattern as it is.
    '''
    if min_snr and min_snr < 0:
        raise ValueError('min_snr must be 0 or more')
    if remove_beam:
        try:
            return ediom.searchXPeaks(search_box, peak_threshold, min_snr or 0.0, 1)
        except TypeError:
            pass                        # emaps 2.15.0 or earlier
    if not min_snr:
        return ediom.searchXPeaks(search_box, threshold=peak_threshold)
    try:
        return ediom.searchXPeaks(search_box, peak_threshold, min_snr)
    except TypeError as e:
        raise XDPImageError('min_snr needs a newer emaps: pip install --upgrade emaps') from e


def _license_state(ret):
    '''The license state a stem4d routine's return code means, or None if it isn't one.'''
    from .errors import LICENSE_NONE, LICENSE_EXPIRED, LICENSE_UNREADABLE
    return {stem4d.LICENSE_NONEXISTENT: LICENSE_NONE, stem4d.LICENSE_EXPIRED: LICENSE_EXPIRED,
            stem4d.LICENSE_OTHERS: LICENSE_UNREADABLE}.get(ret)


def _check_license_code(ret, feature):
    '''Raise XDPImageError with the license message if *ret* is a license code.'''
    state = _license_state(ret)
    if state is not None:
        from .errors import license_message
        raise XDPImageError(license_message(feature, state))


def _warn_chance(pm, min_confidence):
    '''Warn if a phase of the PhaseMap *pm* scores so high by chance that no other can lead it.'''
    import warnings
    high = {k: v for k, v in pm.chance_level().items() if v > 1.0 - min_confidence}
    if high:
        what = ' and '.join(f'{k} {v:.2f}' for k, v in high.items())
        warnings.warn(f'by chance alone, the spacing score is already {what} of 1, because of the '
                      f'many reflection spacings, so another phase can hardly lead by '
                      f"min_confidence ({min_confidence:g}). Try spacing_score='corrected'",
                      PyemapsWarning, stacklevel=3)


def _check_spacing(spacing_score, spacing_tol, spacing_window):
    '''Check the spacing score's settings, for mapPhases and PhaseMap.decide.'''
    if not spacing_tol > 0:
        raise XDPImageError('spacing_tol must be positive')
    if spacing_score not in ('plain', 'corrected'):
        raise XDPImageError("spacing_score must be 'plain' or 'corrected', "
                            f'not {spacing_score!r}')
    if not spacing_window > 0:
        raise XDPImageError('spacing_window must be positive')


def _decide_phases(npat, nphase, min_confidence, min_rindex, orientation_weight):
    '''
    Decide the phase map scored in emaps and read it. Returns the
    :py:class:`~pyemaps.phasemap.PhaseMap` arrays by name, and what decides a phase besides them:
    each phase's reliability index and whether its indexing succeeded.
    '''
    _check_phase_map(stem4d.phaseMapDecide(float(min_confidence), float(min_rindex),
                                           float(orientation_weight)), 'decide')
    per = 4 + 7 * nphase
    ret, out = stem4d.getPhaseMapResults(npat * per)
    _check_phase_map(ret, 'read the results')
    out = np.asarray(out).reshape(npat, per)
    scores = out[:, 4:].reshape(npat, nphase, 7)
    arrays = dict(phase=out[:, 0], ambiguous=out[:, 1] > 0.5, confidence=out[:, 2],
                  best=out[:, 3], spacing=scores[..., 0], explained=scores[..., 1],
                  predicted=scores[..., 2])
    if hasattr(stem4d, 'getPhaseMapChance'):            # later than emaps 2.16.0
        ret, chance = stem4d.getPhaseMapChance(npat * 2 * nphase)
        _check_phase_map(ret, 'read the scores by chance')
        chance = np.asarray(chance).reshape(npat, nphase, 2)
        arrays.update(chance=chance[..., 0], corrected=chance[..., 1])
    return arrays, scores[..., 3], scores[..., 4] > 0.5


def _no_indexing(arrays):
    '''Take the scores the indexing gives out of the PhaseMap *arrays*: there was none.'''
    for k in ('explained', 'predicted'):
        arrays[k] = np.full_like(arrays[k], np.nan)


def _check_phase_map(ret, what):
    # a phase-map routine's return: 0, a license code, or -1
    if ret == 0:
        return
    _check_license_code(ret, 'Phase mapping')
    raise XDPImageError(f'Phase map: could not {what}')


def _run_patterns(order, one, label, progress):
    '''
    Call one(k) for each pattern k of *order*, quietly, printing with *progress* how many are done
    and about how long is left. Ctrl+C stops it and keeps what is done.
    '''
    import time
    total, done = len(order), 0
    step = max(1, total // 20)
    start = time.perf_counter()
    stem4d.setVerbose(0)
    try:
        for k in order:
            one(k)
            done += 1
            if progress and (done % step == 0 or done == total):
                left = (time.perf_counter() - start) / done * (total - done)
                print(f'{label}: {done} of {total} patterns, '
                      f'about {left / 60:.1f} min left', flush=True)
    except KeyboardInterrupt:
        print(f'{label} stopped: {done} of {total} patterns done', flush=True)
    finally:
        stem4d.setVerbose(1)


def _check_rmax(rmax, rmin):
    '''*rmax* must be None (automatic) or a radius larger than *rmin*.'''
    if rmax is None:
        return
    if isinstance(rmax, bool) or not isinstance(rmax, (int, float, np.integer, np.floating)) \
            or not np.isfinite(rmax) or rmax <= rmin:
        raise ValueError(f'rmax must be None or a radius in pixels larger than rmin ({rmin}), '
                         f'not {rmax!r}')


def _check_near_best(near_best):
    '''Raise ValueError unless *near_best* is a fraction from 0 to below 1.'''
    if not 0 <= near_best < 1:
        raise ValueError(f'near_best must be 0 or more and below 1, not {near_best}')


def _check_group(group):
    '''
    mapOrientation's *group*: a similarity as a float, or labels as a flat int64 array. Raises
    ValueError for anything else.
    '''
    a = np.asarray(group)
    if a.dtype == bool or not np.issubdtype(a.dtype, np.number) or np.iscomplexobj(a):
        a = None
    elif a.ndim == 0:
        if 0 < a < 1:
            return float(a)
        a = None
    elif not (np.all(np.abs(a) < 2 ** 31) and np.all(a == np.round(a))):
        a = None
    if a is None:
        raise ValueError('group must be None, a similarity between 0 and 1, or one integer '
                         'label per pattern')
    return a.ravel().astype(np.int64)


def _index_peaks(rmin, soption, filter_threshold, rmax, near_best=0.1):
    '''
    Run the backend indexing. *rmax* needs an emaps that has it; with None (the automatic outer
    radius), indexing runs as in every emaps. An emaps without *near_best* takes the best score,
    and one without *getIndexMirror* (2.16.0 or earlier) can't match the mirror images of the
    database's patterns.
    '''
    if hasattr(stem4d, 'getIndexMirror'):
        return ediom.indexXPeaks(rmin, soption, filter_threshold, 1, 0, 0, 0, -1, 1,
                                 float(rmax or 0), float(near_best), 1)
    if near_best:
        try:
            return ediom.indexXPeaks(rmin, soption, filter_threshold, 1, 0, 0, 0, -1, 1,
                                     float(rmax or 0), float(near_best))
        except TypeError:
            pass                        # emaps 2.15.0 or earlier
    if rmax is None:
        return ediom.indexXPeaks(rmin, soption, filter_threshold)
    try:
        # the backend's defaults for the parameters before rmax
        return ediom.indexXPeaks(rmin, soption, filter_threshold, 1, 0, 0, 0, -1, 1, float(rmax))
    except TypeError as e:
        raise XDPImageError('rmax needs a newer emaps: pip install --upgrade emaps') from e


def _find_beam(mean):
    '''
    The direct beam in a scan's *mean* pattern: its ``(column, row)`` and radius, in pixels. It
    must be the one bright spot, in the pattern's middle half, and its centroid must hardly
    depend on how much of the spot is taken; otherwise raises ValueError, which says why.
    '''
    a = np.asarray(mean, dtype=np.float64)
    rows, cols = a.shape
    p = np.pad(a, 1, mode='edge')               # 3 x 3 means, so that a hot pixel isn't a spot
    s = sum(p[i:i + rows, j:j + cols] for i in range(3) for j in range(3)) / 9.0
    row, col = np.unravel_index(np.argmax(s), s.shape)
    background = np.median(a)
    height = s[row, col] - background
    if not height > 0:
        raise ValueError('the average pattern is flat')
    yy, xx = np.indices(a.shape)

    def spot(fraction):
        # the pixels above this fraction of the height that are joined to the brightest one
        above = s - background - fraction * height
        inside = above >= 0
        found = np.zeros_like(inside)
        found[row, col] = True
        size = 0
        while size != np.count_nonzero(found):
            size = np.count_nonzero(found)
            grown = found.copy()
            grown[1:] |= found[:-1]
            grown[:-1] |= found[1:]
            grown[:, 1:] |= found[:, :-1]
            grown[:, :-1] |= found[:, 1:]
            found = grown & inside
        weight = np.where(found, above, 0.0) + 1e-9 * height * found
        total = weight.sum()
        return (weight * xx).sum() / total, (weight * yy).sum() / total, np.sqrt(size / np.pi)

    centers = np.array([spot(f) for f in (0.25, 0.5, 0.75)])
    radius = centers[0, 2]
    c, r = centers[1, :2]
    if s[int(round(r)), int(round(c))] - background < 0.5 * height:
        # a ring, whose middle isn't the beam's position when a beam stop hides part of it
        raise ValueError(f'the brightest part, around ({c:.0f}, {r:.0f}), is a ring or an arc')
    if abs(c - (cols - 1) / 2) > cols / 4 or abs(r - (rows - 1) / 2) > rows / 4:
        raise ValueError(f'the brightest spot, at ({c:.1f}, {r:.1f}), is far from the middle')
    far = np.hypot(xx - c, yy - r) > 2 * radius + 3
    if np.any(far) and s[far].max() - background > 0.5 * height:
        y, x = np.unravel_index(np.argmax(np.where(far, s, -np.inf)), s.shape)
        raise ValueError(f'there are bright spots at both ({c:.1f}, {r:.1f}) and ({x}, {y})')
    if max(np.hypot(*(centers[i, :2] - centers[j, :2])) for i, j in ((0, 1), (0, 2), (1, 2))) > 1:
        raise ValueError(f'the brightest spot, near ({c:.0f}, {r:.0f}), is smeared or uneven, '
                         'perhaps because the beam moves across the scan (see centerPatterns)')
    return float(c), float(r), float(radius)


def _image_center(what, image, center):
    '''
    The pattern center for *what*: *center* or, where it's None, the direct beam's in the pattern
    *image*, which is printed.
    '''
    if center is not None:
        return center
    try:
        col, row, _ = _find_beam(image)
    except ValueError as e:
        raise XDPImageError(f"{what} can't find the direct beam in the pattern: {e}. Give the "
                            'pattern center, center=(column, row), in pixels') from e
    print(f'{what}: pattern center ({col:.2f}, {row:.2f}), measured on the direct beam in the '
          'pattern', flush=True)
    return col, row


def _outer_radius(img_center, dim, rmax):
    '''
    The outer radius, in pixels, of the peaks indexing matches, as the backend sets it: *rmax*,
    or by default 2/3 of the distance from the center to the nearest edge; at most that
    distance.
    '''
    col, row = img_center
    edge = min(col, dim[0] - col, row, dim[1] - row)
    return min(float(rmax), edge) if rmax is not None else edge * 2.0 / 3.0


_REACH = {}


def _database_reach(dpdbfn):
    '''
    The longest reflection, in 1/Å, of the patterns in the loaded database: how far out it can
    index a pattern. Computed once per database file. None if the emaps can't tell.
    '''
    import os
    if not hasattr(stem4d, 'getDPDBPattern') or not hasattr(stem4d, 'getDPDBSize'):
        return None
    try:
        st = os.stat(dpdbfn)
        key = (os.path.abspath(dpdbfn), st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key is not None and key in _REACH:
        return _REACH[key]
    ret, n = stem4d.getDPDBSize()
    if ret != 0:
        return None
    reach = 0.0
    for k in range(n):
        ret, refl, ng = stem4d.getDPDBPattern(k, 6 * 256)
        if ret == 0 and ng > 256:
            ret, refl, ng = stem4d.getDPDBPattern(k, 6 * ng)
        if ret != 0 or ng <= 0:
            continue
        r = np.asarray(refl, dtype=float).reshape(-1, 6)[:ng]
        reach = max(reach, float(np.hypot(r[:, 3], r[:, 4]).max()))
    if key is not None:
        _REACH[key] = reach
    return reach


def _check_reach(dpdbfn, cc, img_center, dim, rmax):
    '''
    Warn when the database's reflections stop short of the pattern's outer radius: peaks
    beyond them can't be indexed, and tilted orientations then index worse. Returns the
    message, or None.
    '''
    import os
    import warnings
    reach = _database_reach(dpdbfn)
    if not reach or cc <= 0:
        return None
    radius = _outer_radius(img_center, dim, rmax)
    need = radius / cc
    if reach >= 0.95 * need:
        return None
    msg = (f'The database {os.path.basename(dpdbfn)} has reflections out to {reach:.2f} 1/Å, but '
           f'indexing uses peaks out to {need:.2f} 1/Å (outer radius {radius:.0f} pixels / camera '
           f'constant {cc:g}). Peaks further out can\'t be indexed, so tilted orientations index '
           f'worse. Generate the database with gmax {need:.1f} or more: '
           f'Crystal.generateDPDB(emc=EMC(simc=SIMC(gmax=...))).')
    warnings.warn(msg, PyemapsWarning, stacklevel=3)
    return msg


def _check_stem4d_size(img):
    '''
    Check that patterns read from a file suit the 4D-STEM features, and say what to change
    if they don't: binning for large patterns, a scan region for too many.
    '''
    import math
    rows, cols = img.pattern_shape
    big, small = max(rows, cols), min(rows, cols)
    if big > MAX_IMAGESIZE:
        b = math.ceil(big / MAX_IMAGESIZE)
        hint = (f' Read it with binning={b} or more.' if small // b >= MIN_IMAGESIZE else
                ' Binning can\'t bring both sides into that range.')
        raise XDPImageError(f'The patterns in {img.source} are {cols} x {rows} pixels; the 4D-STEM '
                            f'features take {MIN_IMAGESIZE} to {MAX_IMAGESIZE} per side.{hint}')
    if small < MIN_IMAGESIZE:
        raise XDPImageError(f'The patterns in {img.source} are {cols} x {rows} pixels; the 4D-STEM '
                            f'features take {MIN_IMAGESIZE} to {MAX_IMAGESIZE} per side.')
    if img.npatterns > MAX_IMAGESTACK:
        shape = ' x '.join(str(n) for n in img.scan_shape)
        hint = ('scan_roi=(row, column, rows, columns)' if len(img.scan_shape) == 2 else
                'scan_roi=(first, count)')
        raise XDPImageError(f'{img.source} has {img.npatterns} patterns (scan {shape}); the 4D-STEM '
                            f'features take up to {MAX_IMAGESTACK}. Read part of the scan with '
                            f'{hint}.')

def _check_scan_call(ret, what):
    """A scan-analysis routine's return: 0, a license code, or -1 (with its reason printed)."""
    if ret == 0:
        return
    _check_license_code(ret, what)
    raise XDPImageError(f'{what} failed; the reason is printed above')


def _need_scan_routines(what):
    if not hasattr(stem4d, 'stackImageAverage'):
        raise XDPImageError(f'{what} needs a newer emaps: pip install --upgrade emaps')


def _need_routine(name, what):
    if not hasattr(stem4d, name):
        raise XDPImageError(f'{what} needs a newer emaps: pip install --upgrade emaps')


def _pattern_like(a, shape, name):
    """*a* as a flat float32 array, checked to be one pattern of *shape* (rows, columns)."""
    a = np.asarray(a)
    if a.shape != tuple(shape):
        raise ValueError(f'{name} must be {shape[0]} x {shape[1]} like the patterns, not '
                         f'{"x".join(str(n) for n in a.shape) or "a scalar"}')
    a = a.astype(np.float32).ravel()
    if not np.all(np.isfinite(a)):
        raise ValueError(f'{name} must be finite')
    return np.ascontiguousarray(a)


def _mask_like(mask, shape):
    """The mask as a flat float32 array: all pixels if None."""
    if mask is None:
        return np.ones(shape[0] * shape[1], dtype=np.float32)
    m = _pattern_like(mask, shape, 'The mask')
    if np.count_nonzero(m > 0.5) < 2:
        raise ValueError('The mask must keep at least two pixels (values above 0.5, or True)')
    return m


def _small_factors(n):
    """Whether *n*'s prime factors are all 7 or less, as emaps' FFT needs."""
    for p in (2, 3, 5, 7):
        while n % p == 0:
            n //= p
    return n == 1


def _polar_center(center):
    try:
        ccol, crow = (float(v) for v in center)
    except (TypeError, ValueError):
        raise ValueError(f'center must be (column, row) in pixels, not {center!r}') from None
    return ccol, crow


def polar_transform(image, center=None, dtheta=1.0):
    """
    The polar transform of one diffraction pattern: its intensity at radius *r* pixels from
    *center* and angle *θ*, interpolated bilinearly. Row *r* of the result is the circle of
    radius *r*, from 0 to the pattern's nearest edge, and column *k* is the angle
    ``k * dtheta`` degrees, counterclockwise from the pattern's +column direction as it is
    displayed (rows running down). Rings about the center become straight rows, and a
    pattern's symmetry about the center shows as a repeat along the rows.

    This is a licensed feature, computed in emaps. For the patterns of a scan, see
    :py:meth:`StackImage.polarTransform`.

    :param image: the pattern, ``(rows, columns)``.
    :type image: numpy.ndarray
    :param center: the center, ``(column, row)`` in pixels, inside the pattern; by default
        measured on the direct beam and printed (see :ref:`scan-calibration`).
    :type center: tuple of float, optional
    :param dtheta: the angle step, degrees: ``360 / dtheta`` angles.
    :type dtheta: float, optional
    :return: the transform, ``(radii, angles)``.
    :rtype: numpy.ndarray
    :raise ValueError: if the image isn't 2-D, or *center* or *dtheta* is out of range.
    :raise ~pyemaps.errors.XDPImageError: without a valid license.
    """
    _need_scan_routines('polar_transform')
    a = np.asarray(image)
    if a.ndim != 2 or min(a.shape) < 2:
        raise ValueError(f'image must be a 2-D pattern, not an array of shape {a.shape}')
    center = _image_center('polar_transform', a, center)
    ccol, crow = _polar_center(center)
    ret, nr, nt = stem4d.polarShape(a.shape[1], a.shape[0], ccol, crow, float(dtheta))
    if ret != 0:
        raise ValueError(f'center {center} must be inside the {a.shape[1]} x {a.shape[0]} pattern '
                         f'and dtheta in (0, 360], not {dtheta}')
    ret, out = stem4d.polarImage(np.ascontiguousarray(a, dtype=np.float32), ccol, crow,
                                 float(dtheta), nr * nt)
    _check_scan_call(ret, 'The polar transform')
    return out.reshape(nr, nt)


RF_NANGLE = 360     # the rays fit_rings searches along, a degree apart


class RingFit:
    """
    The rings of a diffraction pattern fitted by :py:func:`fit_rings`: their common center,
    each ring's radius, and its distortion. Each ring's fitted radius at angle *a* is

    ``R + a2 cos 2a + b2 sin 2a + a3 cos 3a + b3 sin 3a``,

    *a* counterclockwise from the pattern's +column direction as it is displayed (rows running
    down). The 2-fold terms are a lens's elliptical distortion and the 3-fold terms its
    3-fold distortion. The center is where the rings have no 1-fold term.

    :ivar center: the rings' center, ``(column, row)`` in pixels.
    :ivar radii: each ring's mean radius *R*, in pixels.
    :ivar ellipticity: each ring's 2-fold amplitude over its radius: the ellipse's semi-axes
        are about ``R (1 ± ellipticity)``.
    :ivar ellipse_angle: the direction of each ellipse's long axis, degrees from -90 to 90.
    :ivar trefoil: each ring's 3-fold amplitude over its radius.
    :ivar trefoil_angle: the direction of a 3-fold maximum, degrees from -60 to 60.
    :ivar terms: ``(rings, 5)``: each ring's *R*, *a2*, *b2*, *a3* and *b3* in pixels, the
        distortion :py:func:`radial_profile` corrects.
    :ivar npeaks: the number of rays, of 360, along which each ring was found.
    :ivar rms: the root mean square distance of each ring's peaks from the fitted ring, pixels.
    :ivar peaks: ``(rings, 360, 2)``: the peak found along each ray, ``(column, row)``, one ray
        per degree counterclockwise from +column; NaN where none was found.
    """

    def __init__(self, out, nring):
        out = np.asarray(out, dtype=np.float64)
        self.center = (float(out[0]), float(out[1]))
        rows = out[2:2 + 7 * nring].reshape(nring, 7)
        self.terms = rows[:, :5].copy()
        R, a2, b2, a3, b3 = (rows[:, j] for j in range(5))
        self.radii = R.copy()
        self.ellipticity = np.hypot(a2, b2) / R
        self.ellipse_angle = np.degrees(np.arctan2(b2, a2) / 2)
        self.trefoil = np.hypot(a3, b3) / R
        self.trefoil_angle = np.degrees(np.arctan2(b3, a3) / 3)
        self.npeaks = rows[:, 5].astype(int)
        self.rms = rows[:, 6].copy()
        self.peaks = out[2 + 7 * nring:].reshape(nring, RF_NANGLE, 2)

    def ring(self, k, angles=None):
        """
        Ring *k*'s fitted curve, for drawing over the pattern.

        :param k: the ring, from 0.
        :type k: int
        :param angles: the angles, degrees counterclockwise from +column; by default 0 to 360.
        :type angles: numpy.ndarray, optional
        :return: ``(points, 2)``: ``(column, row)`` in pixels.
        :rtype: numpy.ndarray
        """
        a = np.radians(np.arange(0.0, 361.0) if angles is None else np.asarray(angles, float))
        R, a2, b2, a3, b3 = self.terms[k]
        r = R + a2 * np.cos(2 * a) + b2 * np.sin(2 * a) + a3 * np.cos(3 * a) + b3 * np.sin(3 * a)
        return np.stack([self.center[0] + r * np.cos(a), self.center[1] - r * np.sin(a)], axis=-1)

    def __repr__(self):
        e = ', '.join(f'{v:.4f}' for v in self.ellipticity)
        r = ', '.join(f'{v:.2f}' for v in self.radii)
        return (f'RingFit(center=({self.center[0]:.3f}, {self.center[1]:.3f}), radii=[{r}], '
                f'ellipticity=[{e}])')


def _image_2d(image):
    a = np.asarray(image)
    if a.ndim != 2 or min(a.shape) < 2:
        raise ValueError(f'image must be a 2-D pattern, not an array of shape {a.shape}')
    a = np.ascontiguousarray(a, dtype=np.float32)
    if not np.all(np.isfinite(a)):
        raise ValueError('image must be finite')
    return a


def _inside(center, shape):
    ccol, crow = _polar_center(center)
    if not (0 <= ccol <= shape[1] - 1 and 0 <= crow <= shape[0] - 1):
        raise ValueError(f'center {center} must lie inside the {shape[1]} x {shape[0]} patterns')
    return ccol, crow


def fit_rings(image, center, rings, threshold=None):
    """
    Fits the rings of a diffraction pattern, such as a polycrystalline standard's or an
    amorphous film's, to find their center and the distortion of the microscope's lenses: the
    ellipticity that projector lenses add, and its 3-fold counterpart. Each ring is found along
    360 rays from the center, a degree apart, as the centroid of the intensity above the
    background in a window about its radius; then all the rings are fitted together, by least
    squares, with one center and each ring's radius and 2- and 3-fold terms (see
    :py:class:`RingFit`). The peaks are found and fitted again from the fitted center.
    :py:func:`radial_profile` corrects the distortion. This is a licensed feature, computed in
    emaps.

    :param image: the pattern, ``(rows, columns)``.
    :type image: numpy.ndarray
    :param center: the center to start from, ``(column, row)`` in pixels; ``None`` to measure it
        on the direct beam and print it (see :ref:`scan-calibration`).
    :type center: tuple of float or None
    :param rings: 1 to 16 rings: each a radius in pixels, or ``(radius, width)``, the window
        reaching *width* pixels either side of the radius (5 by default). The window must hold
        the ring wherever it is, given how far *center* and the distortion are off, and should
        hold no other ring.
    :type rings: list
    :param threshold: the background, in the image's units; by default a straight line across
        each ray's window, which suits rings on a sloping background.
    :type threshold: float, optional
    :return: the fit.
    :rtype: RingFit
    :raise ValueError: if a parameter is out of range, or a ring is found along fewer than 12
        rays or the fit fails (the reason is printed).
    :raise ~pyemaps.errors.XDPImageError: if emaps is too old, or without a valid license.
    """
    _need_routine('ringFit', 'fit_rings')
    a = _image_2d(image)
    center = _image_center('fit_rings', a, center)
    ccol, crow = _inside(center, a.shape)
    spec = []
    try:
        for r in rings:
            rad, w = (r, 5.0) if np.ndim(r) == 0 else r
            spec.append((float(rad), float(w)))
    except (TypeError, ValueError):
        raise ValueError('rings must be a list of radii, or of (radius, width)') from None
    if not 1 <= len(spec) <= 16:
        raise ValueError(f'Give 1 to 16 rings, not {len(spec)}')
    for k, (rad, w) in enumerate(spec):
        if not (w >= 1 and rad > w and rad <= a.shape[0] + a.shape[1]):
            raise ValueError(f'Ring {k} needs a width of 1 pixel or more and a radius larger than '
                             f'its width, not ({rad:g}, {w:g})')
    thr = np.nan if threshold is None else float(threshold)
    if threshold is not None and not np.isfinite(thr):
        raise ValueError(f'threshold must be finite, or None, not {threshold}')
    nr = len(spec)
    flat = np.ascontiguousarray(np.array(spec, dtype=np.float32).ravel())
    ret, out = stem4d.ringFit(a, ccol, crow, flat, thr, 2 + 7 * nr + 2 * RF_NANGLE * nr)
    if ret == -1:
        raise ValueError('The ring fit failed; the reason is printed above')
    _check_scan_call(ret, 'The ring fit')
    return RingFit(out, nr)


def _profile_args(center, fit, shape, rmax, mask):
    """The radial profile's center, distortion terms, mask and number of radii."""
    if fit is not None and not isinstance(fit, RingFit):
        raise ValueError('fit must be a RingFit, from fit_rings or StackImage.fitRings')
    ccol, crow = _inside(fit.center if center is None else center, shape)
    dist = (np.zeros(0, dtype=np.float32) if fit is None
            else np.ascontiguousarray(np.asarray(fit.terms, dtype=np.float32).ravel()))
    if rmax is None:
        rmax = np.floor(min(ccol, crow, shape[1] - 1 - ccol, shape[0] - 1 - crow))
    rmax = float(rmax)
    if not 0 <= rmax < shape[0] + shape[1]:
        raise ValueError(f'rmax must be 0 to less than {shape[0] + shape[1]}, not {rmax:g}')
    m = (np.zeros(0, dtype=np.float32) if mask is None
         else _pattern_like(mask, shape, 'The mask'))
    return ccol, crow, dist, m, int(np.floor(rmax)) + 1


def radial_profile(image, center=None, fit=None, rmax=None, mask=None):
    """
    The radial profile of a diffraction pattern: the mean of its pixels at each whole-pixel
    radius from the center, each pixel in the radius nearest its own. With a *fit* from
    :py:func:`fit_rings`, each pixel's radius is first corrected for the lenses' distortion,
    so the rings come out sharp: it is divided by ``1 + e(a)``, *e(a)* the fitted 2- and 3-fold
    terms over the ring's radius at the pixel's angle *a*, interpolated between the fitted
    rings' radii and constant beyond them. This is a licensed feature, computed in emaps.
    For the patterns of a scan, see :py:meth:`StackImage.radialProfiles`.

    :param image: the pattern, ``(rows, columns)``.
    :type image: numpy.ndarray
    :param center: the center, ``(column, row)`` in pixels; by default the fit's or, without a
        *fit*, measured on the direct beam and printed (see :ref:`scan-calibration`).
    :type center: tuple of float, optional
    :param fit: the distortion to correct; by default none.
    :type fit: RingFit, optional
    :param rmax: the last radius, pixels; by default the pattern's nearest edge.
    :type rmax: float, optional
    :param mask: the pixels to use, a pattern of values above 0.5 (or ``True``), for example
        to leave out a beam stop; by default all of them.
    :type mask: numpy.ndarray, optional
    :return: ``(radii, profile)``: the radii 0 to *rmax* in whole pixels, and the mean
        intensity at each; NaN at a radius with no pixels.
    :rtype: tuple of numpy.ndarray
    :raise ValueError: if a parameter is out of range.
    :raise ~pyemaps.errors.XDPImageError: if emaps is too old, or without a valid license.
    """
    _need_routine('radialProfile', 'radial_profile')
    a = _image_2d(image)
    if fit is None:
        center = _image_center('radial_profile', a, center)
    ccol, crow, dist, m, nbin = _profile_args(center, fit, a.shape, rmax, mask)
    ret, out = stem4d.radialProfile(a, ccol, crow, dist, m, nbin, nbin)
    _check_scan_call(ret, 'The radial profile')
    return np.arange(nbin), out


SY_MAXOP = 360      # the operations one call can score


def _symmetry_ops(operations):
    """The operations as emaps takes them, a (kind, angle) pair each, and their labels."""
    if isinstance(operations, (str, int, np.integer)):
        operations = [operations]
    pairs, labels = [], []
    for op in operations:
        text = str(op).strip().lower()
        try:
            if text.startswith('m'):
                kind, angle = 1.0, float(text[1:])
            elif text.startswith('r'):
                kind, angle = 0.0, float(text[1:])
            else:
                n = int(text)
                if n < 2:
                    raise ValueError
                kind, angle = 0.0, 360.0 / n
        except ValueError:
            raise ValueError(f'Each operation must be an n-fold rotation such as 2 or 4, a '
                             f"rotation by an angle such as 'r90', or a mirror line such as "
                             f"'m45', not {op!r}") from None
        if not np.isfinite(angle):
            raise ValueError(f'The angle of operation {op!r} must be finite')
        pairs += [kind, angle]
        labels.append(text)
    if not 1 <= len(labels) <= SY_MAXOP:
        raise ValueError(f'Give 1 to {SY_MAXOP} operations, not {len(labels)}')
    return np.ascontiguousarray(np.array(pairs, dtype=np.float32)), labels


def _symmetry_args(center, shape, rmin, rmax, mask):
    """The center, the radii and the mask, checked: rmax defaults to the nearest edge."""
    ccol, crow = _inside(center, shape)
    rmin = float(rmin)
    if rmax is None:
        rmax = min(ccol, crow, shape[1] - 1 - ccol, shape[0] - 1 - crow)
    rmax = float(rmax)
    if not (np.isfinite(rmin) and np.isfinite(rmax) and 0 <= rmin < rmax):
        raise ValueError(f'The radii need 0 <= rmin < rmax, not {rmin:g} and {rmax:g}')
    m = (np.zeros(0, dtype=np.float32) if mask is None
         else _pattern_like(mask, shape, 'The mask'))
    return ccol, crow, rmin, rmax, m


def _search_distance(search):
    s = float(search)
    if not (np.isfinite(s) and s > 0):
        raise ValueError(f'search must be more than 0 pixels, not {search}')
    return s


def pattern_symmetry(image, center=None, operations=(2,), rmin=0.0, rmax=None, mask=None):
    """
    How symmetric a diffraction pattern is about a center under each of a list of rotations
    and mirrors: the correlation coefficient between the pattern's pixels and the pattern at
    their images under the operation, 1 for a pattern that has the symmetry exactly, and lower
    the more it departs from it. A rotation by 180 degrees measures Friedel symmetry; a
    convergent-beam pattern on a zone axis shows the zone's symmetry, which tilt, strain or
    defects break. The method is K.-H. Kim and J.-M. Zuo, "Symmetry quantification and mapping
    using convergent beam electron diffraction", Ultramicroscopy 124 (2013) 71-76. This is a
    licensed feature, computed in emaps. For the patterns of a scan, see
    :py:meth:`StackImage.symmetryMaps`.

    Each pixel between radii *rmin* and *rmax* that the mask keeps is paired with the pattern
    at its image under the operation, interpolated, if that image lies inside the pattern and
    the mask keeps it too.

    .. code-block:: python

        # the 2-, 4-fold and mirror symmetries of a pattern centered at (255, 255)
        pattern_symmetry(image, (255, 255), [2, 4, 'm0', 'm45'])
        # which mirror lines it has: the score of a line at every degree
        angles = np.arange(180)
        scores = pattern_symmetry(image, (255, 255), [f'm{a}' for a in angles])

    :param image: the pattern, ``(rows, columns)``.
    :type image: numpy.ndarray
    :param center: the center of the operations, ``(column, row)`` in pixels; by default measured
        on the direct beam and printed (see :ref:`scan-calibration`).
    :type center: tuple of float, optional
    :param operations: 1 to 360 operations, each an n-fold rotation, such as ``2`` or ``4``
        (a rotation by 360/n degrees), a rotation by any angle in degrees, such as ``'r90'``,
        or a mirror across the line through the center at an angle, such as ``'m45'``. Angles
        are counterclockwise from the +column direction as the pattern is displayed (rows
        running down).
    :type operations: list
    :param rmin: the inner radius, in pixels, for example to leave out a saturated central
        beam.
    :type rmin: float, optional
    :param rmax: the outer radius, in pixels; by default the pattern's nearest edge.
    :type rmax: float, optional
    :param mask: the pixels to use, a pattern of values above 0.5 (or ``True``); by default
        all of them.
    :type mask: numpy.ndarray, optional
    :return: each operation's score, from -1 to 1; NaN where fewer than 16 pixels pair up, or
        the pixels are flat.
    :rtype: numpy.ndarray
    :raise ValueError: if a parameter is out of range.
    :raise ~pyemaps.errors.XDPImageError: if emaps is too old, or without a valid license.
    """
    _need_routine('patternSymmetry', 'pattern_symmetry')
    a = _image_2d(image)
    center = _image_center('pattern_symmetry', a, center)
    ops, labels = _symmetry_ops(operations)
    ccol, crow, rmin, rmax, m = _symmetry_args(center, a.shape, rmin, rmax, mask)
    ret, out = stem4d.patternSymmetry(a, ccol, crow, ops, rmin, rmax, m, len(labels))
    _check_scan_call(ret, 'The symmetry')
    return out


def symmetry_center(image, center=None, operations=(2,), rmin=0.0, rmax=None, mask=None,
                    search=5.0):
    """
    The center about which a diffraction pattern is most symmetric under the operations, the
    mean of their scores from :py:func:`pattern_symmetry` largest, found by a simplex search
    from *center*. With a 2-fold rotation it is the pattern's center of Friedel symmetry,
    which needs no central beam: it works when the beam is saturated or blocked. This is a
    licensed feature, computed in emaps. For the patterns of a scan, see
    :py:meth:`StackImage.symmetryCenters`.

    :param image: the pattern, ``(rows, columns)``.
    :type image: numpy.ndarray
    :param center: the center to start from, ``(column, row)`` in pixels, within a few pixels
        of the true one; by default measured on the direct beam and printed
        (see :ref:`scan-calibration`).
    :type center: tuple of float, optional
    :param operations: as for :py:func:`pattern_symmetry`.
    :type operations: list, optional
    :param rmin: as for :py:func:`pattern_symmetry`, about each center tried.
    :type rmin: float, optional
    :param rmax: as for :py:func:`pattern_symmetry`, about each center tried; by default the
        nearest edge from *center*, less *search*.
    :type rmax: float, optional
    :param mask: as for :py:func:`pattern_symmetry`.
    :type mask: numpy.ndarray, optional
    :param search: how far from *center* the search may go, in pixels.
    :type search: float, optional
    :return: ``(column, row, score)``: the center and the operations' mean score there; all
        NaN if no score can be taken at *center*.
    :rtype: tuple of float
    :raise ValueError: if a parameter is out of range.
    :raise ~pyemaps.errors.XDPImageError: if emaps is too old, or without a valid license.
    """
    _need_routine('symmetryCenter', 'symmetry_center')
    a = _image_2d(image)
    center = _image_center('symmetry_center', a, center)
    ops, labels = _symmetry_ops(operations)
    s = _search_distance(search)
    if rmax is None:
        ccol, crow = _inside(center, a.shape)
        rmax = min(ccol, crow, a.shape[1] - 1 - ccol, a.shape[0] - 1 - crow) - s
    ccol, crow, rmin, rmax, m = _symmetry_args(center, a.shape, rmin, rmax, mask)
    ret, out = stem4d.symmetryCenter(a, ccol, crow, ops, rmin, rmax, m, s, 3)
    _check_scan_call(ret, 'The symmetry center')
    return float(out[0]), float(out[1]), float(out[2])


PCA_MAXCOMP = 256        # the components one call can return
PCA_EXACT_MAX = 2048     # the patterns up to which method='auto' is exact


class PCAResult:
    """
    The principal component analysis of a 4D-STEM scan, from :py:meth:`StackImage.pca`. Each
    pattern is a row of the data, and each detector pixel used a variable. The components are
    patterns: the directions in which the scan's patterns vary most, largest first. Each
    pattern's scores are its projections on them, so a component's scores across the scan are
    a map of where it is.

    :ivar variances: each component's variance, largest first, ``(n,)``.
    :vartype variances: numpy.ndarray
    :ivar explained: each component's share of the total variance, ``(n,)``.
    :vartype explained: numpy.ndarray
    :ivar total_variance: the variance of all the components together.
    :vartype total_variance: float
    :ivar scores: each component's score at each scan point, ``(n, scan rows, scan columns)``.
    :vartype scores: numpy.ndarray
    :ivar components: the components, ``(n, rows, columns)`` like a pattern, each of unit length,
        its largest value positive; NaN at the pixels left out.
    :vartype components: numpy.ndarray
    :ivar mean: the mean pattern, of the values the analysis used (scaled, with *poisson*);
        NaN at the pixels left out.
    :vartype mean: numpy.ndarray
    :ivar method: ``'exact'`` or ``'randomized'``.
    :vartype method: str
    :ivar poisson: whether the values were scaled for counting noise.
    :vartype poisson: bool
    :ivar pattern_factors: with *poisson*, the square root of each pattern's mean, ``(patterns,)``;
        else 1.
    :vartype pattern_factors: numpy.ndarray
    :ivar pixel_factors: with *poisson*, the square root of each pixel's mean, ``(rows,
        columns)``; else 1; NaN at the pixels left out.
    :vartype pixel_factors: numpy.ndarray
    """

    def __init__(self, out, k, npat, scan_shape, shape, poisson):
        npix = shape[0] * shape[1]
        o = 0
        self.total_variance = float(out[0])
        self.method = 'exact' if int(out[1]) == 1 else 'randomized'
        self.variances = np.array(out[2:2 + k], dtype=np.float64)
        o = 2 + k
        self.explained = (self.variances / self.total_variance if self.total_variance > 0
                          else np.full(k, np.nan))
        self.scores = out[o:o + k * npat].reshape(k, *scan_shape).copy()
        o += k * npat
        self.mean = out[o:o + npix].reshape(shape).copy()
        o += npix
        self.components = out[o:o + k * npix].reshape(k, *shape).copy()
        o += k * npix
        self.pattern_factors = out[o:o + npat].copy()
        o += npat
        self.pixel_factors = out[o:o + npix].reshape(shape).copy()
        self.poisson = bool(poisson)

    def reconstruct(self, n=None, patterns=None):
        """
        Patterns rebuilt from the mean and the first *n* components: with few components, the
        scan with its noise left out. With *poisson*, the scaling is undone.

        :param n: how many components, 0 to all of them (the default).
        :type n: int, optional
        :param patterns: the patterns' indexes, from 0, or ``None`` for all of them.
        :type patterns: int or list of int, optional
        :return: ``(patterns, rows, columns)``, or ``(rows, columns)`` for one index; NaN at
            the pixels left out.
        :rtype: numpy.ndarray
        """
        k = len(self.variances)
        n = k if n is None else int(n)
        if not 0 <= n <= k:
            raise ValueError(f'n must be 0 to {k}, not {n}')
        npat = self.pattern_factors.size
        one = patterns is not None and np.ndim(patterns) == 0
        idx = (np.arange(npat) if patterns is None
               else np.atleast_1d(np.asarray(patterns, dtype=np.int64)))
        if idx.size and (idx.min() < 0 or idx.max() >= npat):
            raise ValueError(f'patterns must be 0 to {npat - 1}')
        s = self.scores.reshape(k, -1)[:n, idx].T                       # (count, n)
        flat = self.components.reshape(k, -1)[:n]                        # (n, pixels)
        out = self.mean.reshape(1, -1) + s @ np.nan_to_num(flat)
        out = out * self.pattern_factors[idx, None] * self.pixel_factors.reshape(1, -1)
        out = out.reshape(idx.size, *self.mean.shape)
        return out[0] if one else out

    def __repr__(self):
        shown = ', '.join(f'{100 * e:.2f}%' for e in self.explained[:5])
        more = ', ...' if len(self.explained) > 5 else ''
        return (f'PCAResult({len(self.variances)} components, {self.method}, '
                f'explained=[{shown}{more}])')


class StackImage():
    """
    An experimental diffraction image, or a stack of them, for 4D-STEM analysis with the
    licensed stem4d module:

    - indexing a diffraction pattern against a database
      (:py:meth:`~pyemaps.stackimg.StackImage.indexImage`);
    - bright field, dark field and annular images
      (:py:meth:`~pyemaps.stackimg.StackImage.generateBDF`);
    - images from a detector mask
      (:py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage`).

    An image is read from a file or taken from a numpy array, depending on *nformat*:

    - ``E_SH``: pyEMAPS' own small-header format (``.im3``). The 8-byte header holds four
      short integers: the width, the height, the number of stacks and the data type.
    - ``E_RAW``: a headered raw file. The pixel data starts *noffset* bytes into the file,
      stored row by row, and you give the data type and dimensions yourself.
    - ``E_NPY``: a 2-D numpy array, set through the
      :py:attr:`~pyemaps.stackimg.StackImage.data` property. The file name is ignored.

    The image is read into the backend by :py:meth:`~pyemaps.stackimg.StackImage.loadImage`,
    or by the analysis methods, which load it themselves.

    To analyse a TIFF, DigitalMicrograph or EMD file, such as a 4D-STEM scan, create the image with
    :py:meth:`~pyemaps.stackimg.StackImage.from_file`.

    Images are 100 to 512 pixels per side (``MIN_IMAGESIZE``, ``MAX_IMAGESIZE``), with 1 to
    ``MAX_IMAGESTACK`` stacks: 1,048,576 (5000 with emaps 2.11 and earlier), as memory allows.
    See :doc:`/user_guide/stem4d/data` for the memory a scan takes.
    """
    def __init__(self, 
                 imgfn, 
                 nformat=E_SH,
                 ndtype = E_FLOAT,
                 dim = (MIN_IMAGESIZE,
                        MIN_IMAGESIZE,
                        MIN_IMAGESTACK),
                 noffset = 8):

        """
        :param imgfn: path of the image file. Ignored for ``E_NPY``.
        :type imgfn: str
        :param nformat: the image format: ``E_SH`` (the default), ``E_RAW`` or ``E_NPY``.
        :type nformat: int, optional
        :param ndtype: the pixel data type, used for ``E_RAW`` files. Defaults to ``E_FLOAT``.
            See :py:attr:`~pyemaps.stackimg.StackImage.ndtype`.
        :type ndtype: int, optional
        :param dim: the image dimensions ``(width, height, stacks)``, used for ``E_RAW`` files.
            Defaults to ``(100, 100, 1)``.
        :type dim: tuple of int, optional
        :param noffset: where the pixel data starts in an ``E_RAW`` file, in bytes. Defaults to 8.
        :type noffset: int, optional
        :raise ~pyemaps.errors.XDPImageError: if a parameter is invalid.
        """
        self._key = next(_SCAN_KEYS)            # renewed when the source changes
        self._stack = None                      # a scan in memory or mapped (_from_stack)
        self._stack_file = None                 # the mapped scan's temporary file
        self._data = None                       # current image data
        self._npdata = None                     # numpy input image (E_NPY)
        self._source = None                     # file read by from_file
        self._scan_shape = None                 # its scan shape
        self._camera_constant = None            # its calibration
        setattr(self, 'nformat', nformat)       # image file type
        setattr(self, 'fname', imgfn)           # image file name
        setattr(self, 'noffset', noffset)       # image header offset to image data
        setattr(self, 'ndtype', ndtype)         # image data offset
        setattr(self, 'dim', dim)               # dimension of the image

    @property
    def fname(self):
        """
        Path of the image file. Ignored when the format is ``E_NPY``; ``None`` for a scan
        :py:meth:`from_file`, :py:meth:`from_array` or an analysis method holds in memory.
        """
        return self._fname

    @property
    def nformat(self):
        """
        The image format:

        - ``E_SH``: pyEMAPS' small-header format. The header is 8 bytes: the width, the height,
          the number of stacks and the data type, each a short integer.
        - ``E_RAW``: a raw file whose pixel data starts
          :py:attr:`~pyemaps.stackimg.StackImage.noffset` bytes into the file.
        - ``E_NPY``: a numpy array, set through :py:attr:`~pyemaps.stackimg.StackImage.data`.
        """
        return self._nformat

    @property
    def ndtype(self):
        """
        The pixel data type of a raw image:

        - ``E_INT`` (single image) or ``EM_INT`` (stack): 2-byte integers.
        - ``E_FLOAT`` or ``EM_FLOAT``: 4-byte floating-point numbers.
        - ``E_DOUBLE`` or ``EM_DOUBLE``: 8-byte floating-point numbers.
        """
        return self._ndtype

    @property
    def noffset(self):
        """
        Where the pixel data starts in a raw file, in bytes: usually the size of the file's
        header.
        """
        return self._noffset

    @property
    def dim(self):
        """
        The image dimensions ``(width, height, stacks)``. Width and height are 100 to 512 pixels,
        and there can be 1 to ``MAX_IMAGESTACK`` stacks (1,048,576; 5000 with emaps 2.11 and
        earlier). Loading an image replaces them with the loaded image's dimensions.
        """
        return self._dim

    @property
    def data(self):
        """
        The image data, as a numpy array.

        After :py:meth:`~pyemaps.stackimg.StackImage.loadImage`, it holds the loaded image; after
        :py:meth:`~pyemaps.stackimg.StackImage.generateBDF` or
        :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage`, the generated image.

        With the format set to ``E_NPY``, set it to a 2-D numpy array of any boolean, integer or
        floating-point type, 100 to 512 pixels per side, before calling
        :py:meth:`~pyemaps.stackimg.StackImage.loadImage`. It's converted to float32 when loaded.
        """
        return self._data

    @property
    def source(self):
        """
        The file the image was read from by :py:meth:`~pyemaps.stackimg.StackImage.from_file`,
        or ``None``.
        """
        return self._source

    @property
    def scan_shape(self):
        """
        The scan shape of an image read by :py:meth:`~pyemaps.stackimg.StackImage.from_file`:
        ``()`` for one pattern, ``(n,)`` for a series, ``(rows, columns)`` for a 2-D scan.
        ``None`` for other images.
        """
        return self._scan_shape

    @property
    def camera_constant(self):
        """
        The camera constant that the calibration in the file gives, in pixels per 1/Å, after
        *binning*; ``None`` if the file has none, or for other images.
        :py:meth:`indexImage`, :py:meth:`mapOrientation` and :py:meth:`mapPhases` use it when
        they aren't given *cc*.

        It's as good as the microscope's calibration, which can be several percent off: check it
        on a pattern of a known crystal, where it's a spot's distance from the center, in pixels,
        times its lattice spacing, in Å. The scans :py:meth:`shiftPatterns`,
        :py:meth:`centerPatterns` and :py:meth:`averageNeighbors` return keep it.
        """
        return self._camera_constant

    @fname.setter
    def fname(self, fn):
        if self._nformat != E_NPY:
            if not isinstance(fn, str) or len(fn) == 0:
                raise XDPImageError('Input image file name invalid')
        
        self._fname = fn
        self._stack = None
        self._camera_constant = None            # the last file's
        self._key = next(_SCAN_KEYS)

    @nformat.setter
    def nformat(self, fmt):
        if not isinstance(fmt, int):
            raise XDPImageError('Invalid image file type')
        
        if fmt != E_SH and fmt != E_RAW and fmt != E_NPY:
            raise XDPImageError("Unsuported image file type")

        self._nformat = fmt
        self._stack = None
        self._camera_constant = None
        self._key = next(_SCAN_KEYS)

    @ndtype.setter
    def ndtype(self, dty):
        if not isinstance(dty, int):
            raise XDPImageError('Invalid image data type')
        
        if dty != E_INT and dty != EM_INT and \
           dty != E_FLOAT and dty != EM_FLOAT and \
           dty != E_DOUBLE and dty != EM_DOUBLE:
            raise XDPImageError("Unsuported image data type")

        self._ndtype = dty
        self._key = next(_SCAN_KEYS)

    @noffset.setter
    def noffset(self, offset):
        if not isinstance(offset, int):
            raise XDPImageError('Invalid image data offset')

        self._noffset = offset
        self._key = next(_SCAN_KEYS)

    @dim.setter
    def dim(self, d):
        if not isinstance(d, tuple) or len(d) !=3 or \
            not all(isinstance(x, (int, float)) for x in d) or \
            d[0] < MIN_IMAGESIZE or d[1] < MIN_IMAGESIZE or d[2] < MIN_IMAGESTACK or \
            d[0] > MAX_IMAGESIZE or d[1] > MAX_IMAGESIZE or d[2] > MAX_IMAGESTACK:

            raise XDPImageError(f'Image dimensions must be (width, height, stacks), with width and height '
                                f'from {MIN_IMAGESIZE} to {MAX_IMAGESIZE} pixels and {MIN_IMAGESTACK} to '
                                f'{MAX_IMAGESTACK} stacks')

        self._dim = d
        self._key = next(_SCAN_KEYS)

    @data.setter
    def data(self, idata):
        if not isinstance(idata, np.ndarray):
            raise XDPImageError('Raw image data must be a numpy array')

        # loadImage reads the input from _npdata; _data is replaced by
        # whichever image is loaded or generated later
        self._npdata = idata
        self._data = idata
        self._stack = None
        self._camera_constant = None
        self._key = next(_SCAN_KEYS)

    def _use_emaps(self):
        """Make emaps' 4D-STEM memory this image's, so that deleting another image doesn't free
        it. Called before a pattern, a scan or a database is loaded for this image."""
        global _emaps_user
        _emaps_user = id(self)

    def __del__(self):
        global _loaded_scan, _emaps_user
        # free emaps' memory, unless another image is using it
        if _emaps_user == id(self):
            _emaps_user = None
            _loaded_scan = None
            # At interpreter exit, the stem4d extension module can be torn down
            # before this object, leaving freeStem4d as None. The process is ending
            # then, so there is nothing left to free.
            free = getattr(stem4d, 'freeStem4d', None)
            if callable(free):
                free()
        # a memory-mapped scan's file: unmapped first, as Windows can't remove a mapped file
        path = getattr(self, '_stack_file', None)
        if path:
            self._stack = None
            _remove_quietly(path)

    @classmethod
    def from_file(cls, path, binning=1, scan_roi=None, scan_shape=None, reader=None,
                  dataset=None, in_memory=None):
        """
        Create an image from an image file in any format that
        :py:func:`~pyemaps.expimage.read_image` reads: TIFF (``.tif``, ``.tiff``), a single
        pattern or a multi-page stack such as a 4D-STEM scan; Gatan DigitalMicrograph (``.dm3``,
        ``.dm4``); MRC; Quantum Detectors Merlin (``.mib``); PNG, BMP, JPEG and NumPy; EMD (``.emd``) from Thermo Fisher
        Velox or in the Berkeley EMD format, such as py4DSTEM's 4D-STEM datacubes (these need
        ``pip install "pyemaps[emd]"``); and pyEMAPS' own ``.im3``.

        A single pattern is analysed as a numpy image (``E_NPY``). A stack, such as a 4D-STEM
        scan, is held in memory, or, if it would take more than a quarter of the memory
        available, copied to a temporary file in the system's temporary folder
        (``tempfile.gettempdir()``), removed when the image is deleted (*in_memory* decides
        instead, if given);
        :py:attr:`~pyemaps.stackimg.StackImage.scan_shape` keeps the scan's shape, so
        :py:meth:`~pyemaps.stackimg.StackImage.generateBDF` and
        :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage` know the scan width.

        The 4D-STEM features take patterns of 100 to 512 pixels per side and up to
        ``MAX_IMAGESTACK`` patterns: 1,048,576 (5000 with emaps 2.11 and earlier), as memory
        allows. The file's patterns, or the part *scan_roi* picks, are read into memory first.
        Larger patterns need *binning*, and larger scans a *scan_roi*; pyEMAPS doesn't reduce
        them for you. See :doc:`/user_guide/stem4d/data` for the memory a scan takes.

        :param path: the file.
        :type path: str or os.PathLike
        :param binning: average *binning* x *binning* pixel blocks into one. Scale the camera
            constant and pattern center for :py:meth:`~pyemaps.stackimg.StackImage.indexImage`
            by ``1 / binning`` too.
        :type binning: int, optional
        :param scan_roi: the part of the scan to read: ``(row, column, rows, columns)``, or
            ``(first, count)`` for a series.
        :type scan_roi: tuple of int, optional
        :param scan_shape: the scan shape, ``(rows, columns)``, for a stack whose file doesn't
            record it, such as an ImageJ stack or a Merlin file. See
            :py:func:`~pyemaps.expimage.read_image`.
        :type scan_shape: tuple of int, optional
        :param reader: the reader to use whatever the file's extension, such as ``'TIFF'`` or
            ``'MRC'``; see :py:func:`~pyemaps.expimage.image_readers`.
        :type reader: str, optional
        :param dataset: for a DigitalMicrograph or EMD file with several images, the one to
            read; see :py:func:`~pyemaps.expimage.read_image`.
        :type dataset: int or str, optional
        :param in_memory: ``True`` to hold a stack in memory, ``False`` to copy it to a
            temporary file; by default, in memory if it takes at most a quarter of the memory
            available.
        :type in_memory: bool, optional
        :return: the image, ready for the analysis methods.
        :rtype: StackImage
        :raise FileNotFoundError: if the file doesn't exist.
        :raise ImportError: for an EMD file, if h5py isn't installed.
        :raise ~pyemaps.errors.XDPImageError: if the file can't be read, or its patterns are the
            wrong size or too many; the message suggests the *binning* or *scan_roi* to use.

        If the file says the image read isn't diffraction patterns (its
        :py:attr:`~pyemaps.expimage.ExperimentalImage.kind` is a real-space image or a map
        computed from a spectrum image), a ``UserWarning`` says so, and which dataset holds the
        file's diffraction patterns, if any. :py:func:`~pyemaps.expimage.image_datasets` lists
        a file's images and their kinds.
        """
        from .expimage import read_image
        from .readerbase import camera_constant

        try:
            img = read_image(path, reader=reader, binning=binning, scan_roi=scan_roi,
                             scan_shape=scan_shape, dataset=dataset)
        except ValueError as e:
            raise XDPImageError(str(e)) from e
        _warn_not_diffraction(img, path, reader)
        _check_stem4d_size(img)

        if img.npatterns == 1:
            si = cls(None, nformat=E_NPY)
            si.data = img.data[0]
        else:
            a = img.data if img.data.dtype == np.int16 else img.data.astype(np.float32, copy=False)
            si = cls._make_scan(np.ascontiguousarray(a), None, in_memory)
        si._source = img.source
        si._scan_shape = img.scan_shape
        si._camera_constant = camera_constant(img.axes, img.metadata.get('high_voltage_kV'))
        return si

    @classmethod
    def from_array(cls, data, scan_shape=None, in_memory=None):
        """
        Create an image from a numpy stack of patterns, such as the cepstra
        :py:meth:`cepstrum` returns, so the analysis methods work on it: for example
        :py:meth:`generateBDF` on cepstra makes Cepstral STEM images.

        The stack is copied: held in memory or, if it would take more than a quarter of the
        memory available, in a temporary file in the system's temporary folder
        (``tempfile.gettempdir()``), removed when the image is deleted, as :py:meth:`from_file`
        does. Changing *data* afterwards doesn't change the image.

        :param data: the patterns, ``(patterns, rows, columns)``, or a 4D scan
            ``(scan rows, scan columns, rows, columns)``. 16-bit integers are kept as such;
            any other numbers become 32-bit floats.
        :type data: numpy.ndarray
        :param scan_shape: the scan shape, ``(rows, columns)``, whose product is the number of
            patterns; by default a 4D scan's own, or none.
        :type scan_shape: tuple of int, optional
        :param in_memory: ``True`` to hold the stack in memory, ``False`` to copy it to a
            temporary file; by default, in memory if it takes at most a quarter of the memory
            available.
        :type in_memory: bool, optional
        :return: the image, ready for the analysis methods.
        :rtype: StackImage
        :raise ValueError: if *data* isn't a stack of 2 to ``MAX_IMAGESTACK`` patterns of 100 to 512 pixels
            per side, or holds values that aren't finite, or *scan_shape* doesn't fit it.
        """
        a = np.asarray(data)
        if a.ndim == 4:
            if scan_shape is None:
                scan_shape = a.shape[:2]
            a = a.reshape(-1, *a.shape[2:])
        if a.ndim != 3:
            raise ValueError(f'data must be (patterns, rows, columns) or a 4D scan, not '
                             f'{a.ndim}-D')
        n, rows, cols = a.shape
        if not MIN_IMAGESIZE <= min(rows, cols) <= max(rows, cols) <= MAX_IMAGESIZE:
            raise ValueError(f'The patterns are {cols} x {rows} pixels; the 4D-STEM features '
                             f'take {MIN_IMAGESIZE} to {MAX_IMAGESIZE} per side')
        if not 2 <= n <= MAX_IMAGESTACK:
            raise ValueError(f'data has {n} patterns; the 4D-STEM features take 2 to '
                             f'{MAX_IMAGESTACK}')
        # a copy, C-ordered: astype copies, and an int16 stack is copied explicitly
        if a.dtype != np.int16:
            a = a.astype(np.float32, order='C')
            if not np.all(np.isfinite(a)):
                raise ValueError('data must be finite')
        else:
            a = np.array(a, order='C', copy=True)
        if scan_shape is not None:
            scan_shape = tuple(int(v) for v in scan_shape)
            if len(scan_shape) != 2 or scan_shape[0] * scan_shape[1] != n:
                raise ValueError(f'scan_shape {scan_shape} does not hold the {n} patterns')
        return cls._make_scan(a, scan_shape, in_memory)

    @classmethod
    def _make_scan(cls, a, scan_shape, in_memory=None):
        """
        A scan of the C-ordered int16 or float32 stack *a*, which it takes over (the caller
        mustn't change it): held in memory, or in a temporary file removed when the image is
        deleted, memory-mapped (or, with an emaps that can't load a scan from memory, a
        small-header file). See :py:meth:`from_array`.
        """
        if _keep_in_memory(a.nbytes, in_memory):
            return cls._from_stack(a, scan_shape)
        if _memory_scans():
            # a memory-mapped temporary file, of any size, which emaps loads as it loads a scan
            # in memory
            buf = _scan_buffer(a.shape, a.dtype, in_memory=False)
            buf[:] = a
            buf.flush()
            return cls._from_stack(buf, scan_shape)
        else:
            import tempfile
            import weakref
            from .expimage import write_im3
            fd, tmp = tempfile.mkstemp(prefix='pyemaps_', suffix='.im3')
            os.close(fd)
            try:
                write_im3(tmp, a)
            except Exception:
                _remove_quietly(tmp)
                raise
            si = cls(tmp)
            weakref.finalize(si, _remove_quietly, tmp)
        si._scan_shape = scan_shape
        return si

    @classmethod
    def _from_stack(cls, a, scan_shape):
        """A scan of the C-ordered int16 or float32 stack *a*, in memory or a memory-mapped
        temporary file from _scan_buffer, which it takes over: the file is removed when the
        image is deleted."""
        si = cls(None, nformat=E_NPY)
        si._nformat = E_SH
        si._stack = a
        si._dim = (a.shape[2], a.shape[1], a.shape[0])
        if isinstance(a, np.memmap):
            import weakref
            si._stack_file = a.filename
            # if __del__ doesn't run first (at exit), when the image goes
            weakref.finalize(si, _remove_quietly, a.filename)
        si._scan_shape = scan_shape
        return si

    def _scan_width(self, ncol):
        '''The scan width: *ncol* if given, else the width of a 2-D scan read from a file.'''
        if not ncol and self._scan_shape is not None and len(self._scan_shape) == 2:
            return self._scan_shape[1]
        return ncol

    def loadImage(self, rmode= EL_ONE, stack = 1):
        """
        Read the image into the stem4d backend for analysis. The image's
        :py:attr:`~pyemaps.stackimg.StackImage.dim` and
        :py:attr:`~pyemaps.stackimg.StackImage.data` are then updated from the loaded image.

        :param rmode: ``EL_ONE`` (the default) to read one stack, or ``EL_MORE`` to read them all.
        :type rmode: int, optional
        :param stack: which stack to read with ``EL_ONE``, counting from 1.
        :type stack: int, optional
        :raise ~pyemaps.errors.XDPImageError: if the image can't be loaded, for example because the
            file is missing or invalid, a numpy image is missing or invalid, or no valid license is
            found. A license problem is also explained in a printed message.
        """
        global _loaded_scan
        self._use_emaps()
        _loaded_scan = None
        img_format = self.nformat
        if img_format != E_NPY and img_format != E_SH and img_format != E_RAW:
            raise XDPImageError("Invalid image file type")
        
        ximage = stem4d.cvar.ximg
        ret = -1
        if self._stack is not None:
            # a scan held in memory: emaps copies it as it would read it from a file
            try:
                ret = ximage.setStack_from_numpy(self._stack, rmode, stack)
            except AttributeError as e:
                raise XDPImageError('This emaps is too old to load a scan from memory: '
                                    'update it with pip install -U emaps') from e
            except (TypeError, ValueError, MemoryError) as e:
                raise XDPImageError(f"Invalid scan: {e}") from e
        elif img_format == E_NPY:
            if self._npdata is None:
                raise XDPImageError("No image data: set the data property to a 2-D numpy array before loading")
            try:
                ret = ximage.setImage_from_numpy(self._npdata)
            except (TypeError, ValueError, MemoryError) as e:
                raise XDPImageError(f"Invalid numpy image: {e}") from e

        # load proprietory small header formatted image file
        elif img_format == E_SH:
            ret = stem4d.loadXImage(self.fname, rmode = rmode, stack = stack)
                
        # load raw image file            
        elif img_format == E_RAW:
            ret = stem4d.loadRawImage(self.fname, 
                          self.noffset, self.ndtype, 
                          self.dim[0], self.dim[1], self.dim[2], 
                          rmode = rmode, stack=stack)
            
        # a license code: the same message as every advanced feature
        _check_license_code(ret, 'Loading patterns for 4D-STEM analysis')

        if ret != 0:
            raise XDPImageError("Failed to import the image into pyEMAPS")
        
        self._dim = (ximage.h.ncol,ximage.h.nrow,ximage.h.nlayer)
        self._data = ximage.getImageData(stack)

    def viewExpImage(self, peakDP = False, iStack=1, title = "", iShow = False):      
        """
        Display the loaded image. After indexing, it can also draw the indexed diffraction
        peaks on top of it.

        :param peakDP: draw the diffraction peaks found by the last peak search or indexing.
        :type peakDP: bool, optional
        :param iStack: the stack number. It's only checked against the number of stacks: the image
            shown is the one in :py:attr:`~pyemaps.stackimg.StackImage.data`.
        :type iStack: int, optional
        :param title: the figure title.
        :type title: str, optional
        :param iShow: label the peaks with their Miller indices.
        :type iShow: bool, optional
        :raise ~pyemaps.errors.XDPImageError: if the image data can't be converted for display.

        If no image is loaded, or there are no peaks to draw, it prints a message and shows
        nothing.
        """
        
        xnc, xnr, nl = self._dim[0], self._dim[1], self._dim[2]
        
        if iStack < 1 or iStack > nl:
            print(f'The stack number of the image is invalid')
            return
        
        if self._data is None:
            print(f'Experimental image is not loaded or invalid')
            return
        
        try:
            yi = np.ascontiguousarray(self._data, 
                                      dtype=np.float32).reshape(xnr, xnc)
        except Exception as e:
            print("Error converting image data to numpy array")
            raise XDPImageError from e
        else:
            xkdisk = None
            if peakDP:
                nps = ediom.getExpImagePeaks()
                
                if nps <= 0:
                    print(f'Image is not indexed or indexing data is invalid')
                    return
                
                ret, xkdisk = ediom.getXKDif(nps+1)
                
                if ret != 0:
                    print(f'Python ----Failed to get diffraction patterns for the experimental image')
                    return ret
                
            if not title:
                # the image's file, as its title, and whether its peaks are drawn
                fname = getattr(self, '_fname', None)
                name = os.path.basename(fname) if fname else 'Experimental image'
                title = f'{name}, indexed peaks' if peakDP else name
            displayXImage(yi,
                          fsize=(xnr, xnc),  
                          iShow = iShow, 
                          ds = xkdisk,
                          suptitle = title)
    @staticmethod
    def showMatchedDBDP():        
        """
        Display the database diffraction pattern that best matches the experimental pattern in
        the last :py:meth:`~pyemaps.stackimg.StackImage.indexImage` call, with its diffraction
        peaks marked. Use it to check the match. See the sample ``al_ediom.py``.

        Call it while the :py:class:`~pyemaps.stackimg.StackImage` that ran
        :py:meth:`~pyemaps.stackimg.StackImage.indexImage` still exists, such as ``image`` in
        ``image = StackImage(path)``: a deleted StackImage frees the indexing results, and this
        method then prints "Failed to get selected database image" and returns -1. So
        ``StackImage(path).indexImage(...)`` on one line, with no variable, leaves nothing to
        display.

        :return: -1 if the pattern can't be retrieved or displayed.
        """
        nr, nc = MAX_IMAGESIZE, MAX_IMAGESIZE
        
        img1d = np.ascontiguousarray(np.zeros(shape=(nr,nc)), dtype=np.float32)
       
        nPeaks = ediom.DPGetCurrentImage(img1d)
        if nPeaks <=0:
            print(f'Python ----Failed to get selected database image')
            return -1

        if not normalizeImage(img1d):
            print("Python ----Error normalizing the image for display")
            return -1
       
        knum = nPeaks+1
        ret, kdisk = ediom.getDPListKDif(knum) 
        
        if ret != 0:
            print(f'Python ----Failed to get diffraction disks list')
            return -1
        displayXImage(img1d, 
                      fsize=(nr,nc), 
                      iShow=True, 
                      ds=kdisk,
                      suptitle = 'Matching Database Diffraction Pattern')
        return 0
        
    @staticmethod
    def displayFitImage(nr, nc):
        """
        Display the fit image from peak search. Used internally for debugging.

        :param nr: number of rows in the image.
        :type nr: int
        :param nc: number of columns in the image.
        :type nc: int
        :return: 0 on success, otherwise the error code.
        :rtype: int
        """
       
        filen = nr*nc
        ret, fimg = ediom.getFitImage(filen)
        if ret != 0:
            print(f'Python ----Failed to get fit image')
            return ret
            
        displayXImage(fimg.reshape(nr, nc), fsize=(nr, nc), suptitle='Peak Search Fit')
        return 0 
    
    @staticmethod
    def displaySearchMask(nr, nc):    
        """
        Display the mask used in the peak search. Shown by
        :py:meth:`~pyemaps.stackimg.StackImage.indexImage` when *bDebug* is set.

        :param nr: number of rows in the mask.
        :type nr: int
        :param nc: number of columns in the mask.
        :type nc: int
        :return: 0.
        :rtype: int
        """
        len = nr*nc
        ret = 1


        ret, img1d = ediom.getXMask(len)

        if ret != 0 :
            print(f'Python ----Error getting current image slice')

        displayXImage(img1d.reshape((nr,nc)), fsize = (nr,nc), suptitle='Search Mask')
        return 0
    
    @staticmethod
    def displaySearchKernel(nr, nc):     
        """
        Display the kernel used in the peak search. Shown by
        :py:meth:`~pyemaps.stackimg.StackImage.indexImage` when *bDebug* is set.

        :param nr: number of rows in the kernel.
        :type nr: int
        :param nc: number of columns in the kernel.
        :type nc: int
        :return: 0 on success, -1 if the kernel can't be retrieved.
        :rtype: int
        """
        len = nr*nc
        ret = -1


        ret, img1d = ediom.getXTemplateMask(len)

        if ret != 0 :
            print(f'Python ----Error getting current image slice')
            return -1
        
        displayXImage(img1d.reshape((nr,nc)), 
                      fsize = (nr,nc), 
                      isMask=True, 
                      suptitle = 'Search Kernel')
        return 0   
        
    @staticmethod
    def showDPDBMMask(mr, mc):

        """
        Display the stereographic projection map of the loaded diffraction pattern database.
        Each point on the map is an orientation with a pattern in the database:

        .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/stereoprojectionmap.png
            :width: 75%
            :align: center

        :param mr: the map's height, from :py:meth:`~pyemaps.stackimg.StackImage.loadDPDB`.
        :type mr: int
        :param mc: the map's width, from :py:meth:`~pyemaps.stackimg.StackImage.loadDPDB`.
        :type mc: int
        :return: -1 if the map can't be retrieved.
        """
        len = mr*mc
        
        mask = np.ascontiguousarray(np.zeros(len), dtype=np.short)
        
        ret= ediom.DPGetMask(mask)
        
        if ret != 0:
            print(f'Python ----Error getting the mask data')
            return -1

        displayXImage(mask.reshape(mr,mc), 
                        fsize =(mr, mc), 
                        isMask = True,
                        suptitle="Stereo Projection Map") 
    
    @staticmethod    
    def loadDPDB(dbfn, bShowDBMap=False):
        """
        Load a diffraction pattern database file into stem4d, for peak search and indexing.

        Create the database with :py:meth:`~pyemaps.crystals.Crystal.generateDPDB`; see the sample
        ``al_dpgen.py``. A database file can be kept and reused.

        :param dbfn: path of the database file.
        :type dbfn: str
        :param bShowDBMap: display the database's stereographic projection map after loading it.
        :type bShowDBMap: bool, optional
        :return: ``(code, height, width)``: 0 on success, and the height and width of the
            stereographic projection map. On failure, the code isn't 0 and both sizes are 0.
        :rtype: tuple

        The stereographic projection map represents the database: each point is an orientation
        with a pattern in it.

        .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/stereoprojectionmap.png
           :width: 75%
           :align: center
        """
        # load DP database into stem4d and return database fitmap dimensions
        ret, mrow, mcol = ediom.readDPDB(dbfn)
        if ret != 0:            #need to replace this with stem4d return value
            print(f'Error loading image file')
            return ret, 0, 0

        print(f'Diffraction Database loaded successfully.')
        print(f'Dimension of stereo projection map: width ={mcol}, height={mrow}')
        
        if bShowDBMap:
            StackImage.showDPDBMMask(mrow, mcol)

        return ret, mrow, mcol
    
    @staticmethod
    def showMatchingIndexMap(fr, fc):
            
        """
        Display the matching index map from the last
        :py:meth:`~pyemaps.stackimg.StackImage.indexImage` call: a heat map over the database's
        stereographic projection map. Its peak marks the orientation where the experimental and
        database patterns match best.

        :param fr: the map's height, from :py:meth:`~pyemaps.stackimg.StackImage.loadDPDB`.
        :type fr: int
        :param fc: the map's width, from :py:meth:`~pyemaps.stackimg.StackImage.loadDPDB`.
        :type fc: int
        :return: the error code if the map can't be retrieved, otherwise ``None``.
        """
        
        flen = fc*fr
        
        ret, fmask = ediom.getFitMap(flen)
        if ret != 0:
            print(f'Python ----Failed to get fit map')
            return ret

        displayXImage(fmask.reshape(fr,fc), 
                      fsize =(fr, fc), 
                      isMask = True, 
                      bColor=True,
                      suptitle = 'Matching Index Map')
        
    def indexImage(self, 
                   dpdbfn,                    
                   cc                      = None,
                   sigma                   = None,
                   img_center              = None,
                   rmin                    = DEF_RMIN,
                   search_box              = DEF_BOXSIZE,
                   scaling_option          = (DEF_XSCALE, DEF_TSCALE),
                   filter_threshold        = DEF_FILTER_THRESHOLD,
                   peak_threshold          = DEF_SEARCH_THRESHOLD,
                   ssel                    = 1,
                   bDebug                  = False,
                   min_snr                 = 0.0,
                   rmax                    = None,
                   remove_beam             = True,
                   near_best               = 0.1
              ):
        """
        Find the diffraction peaks in the experimental image and index them against a diffraction
        pattern database. This is a licensed feature.

        The method loads the database and the image itself, one stack at a time. The database is
        made by :py:meth:`~pyemaps.crystals.Crystal.generateDPDB`; see the samples ``al_dpgen.py``
        and ``al_ediom.py``.

        :param dpdbfn: path of the diffraction pattern database file.
        :type dpdbfn: str
        :param cc: camera constant, in pixels per 1/Å. By default, the one the file's calibration
            gives (:py:attr:`camera_constant`), which is printed; an image without one needs *cc*.
        :type cc: float, optional
        :param sigma: width of the diffraction peaks, in pixels. pyEMAPS draws a peak as a
            Gaussian whose full width at half maximum is *sigma*: the starting kernel of the
            peak search, and the peaks of the database patterns. Set it to about half the
            measured full width at half maximum of the peaks: for *al.img*, whose peaks are
            about 6 pixels wide at half height, 3.0. Smaller values can find too few peaks (for
            *al.img*, 2.5 fails), and much larger ones index fewer. By default, the width of the
            pattern's diffraction spots is measured, and the value used is printed: a little more
            than half that width, and at least 2.
        :type sigma: float, optional
        :param img_center: center of the diffraction pattern ``(column, row)``, in pixels. By
            default, the direct beam's position in the pattern, which is measured and printed. Give
            it where the direct beam is blocked, or isn't the brightest spot, as in *al.img*.
        :type img_center: tuple of float, optional
        :param rmin: radius around the center, in pixels, excluded from the search. It removes the
            central beam and the diffuse intensity around it.
        :type rmin: float, optional
        :param search_box: size of the peak search box, in pixels. For selected area diffraction,
            3 to 4 times *sigma* is recommended.
        :type search_box: float, optional
        :param scaling_option: how the experimental and the database pattern intensities are scaled
            for matching: two integers, each 0 to 5, not both 0.
        :type scaling_option: tuple of int, optional
        :param filter_threshold: which database patterns are matched, screened by how well their
            radial intensity profiles correlate with the pattern's. 0, the default, matches every
            pattern; a value between 0 and 1, those whose correlation is above it; 1 or more, that
            many of the best (every pattern if the database has fewer). Every orientation of a
            crystal has the same ring radii, so all its profiles correlate well: a cutoff saves
            little time, and a high one can leave out the right pattern.
        :type filter_threshold: float, optional
        :param peak_threshold: how closely a peak's shape must match the search kernel, from 0.0
            to 1.0. It tests the shape only, not the brightness, so on a noisy pattern a lower value
            also picks up background ripples; use *min_snr* to drop those.
        :type peak_threshold: float, optional
        :param ssel: the stack to index, counting from 1.
        :type ssel: int, optional
        :param bDebug: also display the intermediate images: the search mask and kernel, and the
            peaks found before indexing.
        :type bDebug: bool, optional
        :param min_snr: drop the peaks less than *min_snr* times the noise above the local
            background around them. The default, 0, keeps every peak. 3 to 5 suits noisy
            experimental patterns, such as 4D-STEM scans. Needs emaps 2.2.0 or later.
        :type min_snr: float, optional
        :param rmax: the outer radius, in pixels, of the peaks matched against the database:
            those between *rmin* and *rmax* from the center. The default, None, takes two thirds
            of the distance from the center to the nearest edge of the image; a value larger
            than that distance is reduced to it. Raise it when useful peaks lie further out.
            Needs emaps 2.4.0 or later.
        :type rmax: float, optional
        :param remove_beam: take the direct beam's round background, estimated from the pattern
            itself, out of the pattern before searching it for peaks. The spots nearest the
            center sit on the beam's steep shoulder, where the search otherwise misses them, and
            without them a pattern can match a wrong orientation. Only the search uses it: the
            image itself doesn't change. False searches the pattern as it is, as pyEMAPS 2.18
            and earlier did. Needs emaps 2.16.0 or later; an earlier one searches the pattern as
            it is.
        :type remove_beam: bool, optional
        :param near_best: of the orientations whose matching score is within this fraction of the
            best one, take the one that explains the most of the peaks found. Where a few bright
            spots in a row dominate a pattern, every orientation about that row scores alike,
            and the faint spots beside the row tell which one is right. The reliability index is
            0 when the orientation taken isn't the best-scoring one; the results then also give
            how many more peaks it explains than any rival orientation, and with 2 or more it's
            usually right (with an emaps later than 2.16.0). 0 takes the best score, as
            pyEMAPS 2.18 and earlier did. Needs emaps 2.16.0 or later; an earlier one takes the
            best score.
        :type near_best: float, optional
        :return: 0 on success. -1, or the backend's error code, if the peak search or the indexing
            fails; fewer than four peaks found counts as a failure.
        :rtype: int
        :raise ~pyemaps.errors.XDPImageError: if *scaling_option* is out of range, the database or
            the image can't be loaded, *cc* isn't given and the file has no calibration, or
            *img_center* or *sigma* isn't given and can't be measured.
        :raise ValueError: if *img_center* is outside the image, *rmax* isn't larger than
            *rmin*, or *near_best* isn't from 0 to below 1.

        The image measurements, *cc* to *rmin*, need to be accurate: errors in them can spoil the
        peak search and the indexing. The remaining parameters tune the search and the indexing.

        The database must reach as far out as the peaks indexing uses: generate it with a *gmax*
        (:py:class:`~pyemaps.emcontrols.SIMControl`) of at least the outer radius divided by
        *cc*, in 1/Å. For a 128-pixel pattern with *cc* 23.75, that is about 41 / 23.75 = 1.7
        with the default outer radius; the default *gmax*, 3.5, covers most patterns. With a
        smaller *gmax*, the reflections further out are missing from the database, and tilted
        orientations index worse. *indexImage* warns (``UserWarning``) when the database's
        reflections stop short of that radius.

        A typical run displays:

        1. The stereographic projection map of the database, once it's loaded:

           .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/stereoprojmap.png
               :width: 75%
               :align: center

        2. The experimental image, once it's loaded, so you can check it:

           .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/expimagoriginal.png
               :width: 75%
               :align: center

        3. The indexing result, drawn on the experimental image:

           .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/expimgindexed.png
               :width: 75%
               :align: center

        4. The matching index map
           (:py:meth:`~pyemaps.stackimg.StackImage.showMatchingIndexMap`). The best match between
           the database patterns and the experimental pattern is in red:

           .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/matchingindexmap.png
               :width: 75%
               :align: center

           Afterwards, :py:meth:`~pyemaps.stackimg.StackImage.showMatchedDBDP` displays the best
           matching database pattern:

           .. image:: https://raw.githubusercontent.com/emlab-solutions/imagepypy/main/matchingDPDB.png
               :width: 75%
               :align: center

        5. The results, printed to standard output:

           .. code-block:: console

               Number of peaks found: 31

               -----------------Diffraction Pattern(DP) Indexing Results--------------------
               ***** DP stack loaded and indexed: 1
               ***** Best matching database DP: 1715 (its number in the database, counting from 0)
               ***** DP rotation angle: 284.14 (degrees)
               ***** Number of diffraction peaks indexed: 11
               ***** Experimental and database DP correlation maximum: 0.773332
               ***** Beam direction: 0.0575418 0.0599394 0.232559
               ***** Reliability index (> 5.0): 30.0469


               -----------------Indexed Diffraction Pattern Details------------------
               DP #   Miller Index     Distance            DP Loc          Intensity
                   1    -2     2     0   19.421818  116.341850  110.293404    8.41361
                   2     2    -2     0   20.926079   82.248833   88.715218  100.00000
                   3    -3    -1     1   22.339184   96.865669  122.047981   25.63213
                   4     1     3    -1   23.392046  119.436974   87.019676    5.15907
                   5     3     1    -1   23.658480  102.365440   76.386932   13.92610
                   6    -1    -3     1   23.841986   79.722748  112.583527   98.38065
                   7    -5     1     1   36.640697  113.244843  134.052109    1.59715
                   8     1    -5     1   36.825787   63.141747  101.729530   34.25256
                   9     5    -1    -1   36.859581   85.958885   65.806946    3.65962
                  10     4    -4     0   39.294785   67.003128   78.462944   18.77426
                  11    -4    -4     2   42.750118   76.780891  135.863617    2.02177

        A reliability index above 5.0 means the indexing succeeded. If it doesn't, try adjusting
        *peak_threshold*.

        The beam direction and the Miller indices are for electrons travelling into the image as
        displayed, x to the right and y down. The pattern is also matched with the mirror images
        of the database's patterns, which half of a crystal's orientations need (see
        :py:meth:`mapOrientation`); the output then says so. With emaps 2.16.0 or earlier, which
        doesn't try them, the indices have the opposite signs.
        """
        
        if scaling_option[0] < 0 or scaling_option[0] > 5:
            raise XDPImageError('Experimental scaling factor out of range')
        
        if scaling_option[1] < 0 or scaling_option[1] > 5:
            raise XDPImageError('Theoretical scaling factor out of range')
        
        soption = scaling_option[0] * 10 + scaling_option[1]
        if soption == 0:
             raise XDPImageError('Both scaling factors out of range')

        cc, sigma, img_center = self._calibration('indexImage', cc, sigma, img_center, rmin,
                                                  stack=ssel)

        # loading theoretical diffraction image database 
        # generated from pyemaps dpgen module
        self._use_emaps()
        ret, mr, mc = StackImage.loadDPDB(dpdbfn, bShowDBMap=True)
        if ret != 0:
            raise XDPImageError("Error loading theoretical diffraction pattern datanase")
        
        try:
            self.loadImage(rmode = 1, stack = ssel) #indexing one stack image at a time
        except Exception as e:
            raise XDPImageError(f"Error loading image for stem4d analysis: {e}") from e
        
        self.viewExpImage(title='Experimental Diffraction Image - input')

        edc = stem4d.cvar.edc
        
        # setting image control parameters
        edc.cc = cc
        edc.sigma = sigma

        # validate image center
        _check_near_best(near_best)
        if img_center[0] < 0 or img_center[0] > self.dim[0] or \
            img_center[1] < 0 or img_center[1] >self.dim[1]:
            raise ValueError('Point of interest on Experimental image invalid')
        _check_rmax(rmax, rmin)
        _check_reach(dpdbfn, cc, img_center, self.dim, rmax)

        edc.set_center(img_center[0], img_center[1])

        # load stem4d control parameters with which the image is generated
        # and search and return search kernel dimensions
        ret, kc, kr = stem4d.prepareSearch(img_center[0], img_center[1], rmin)
        if ret != 0 or kc <= 0 or kr <= 0:
            print(f'Error preparing for experimental image peak search')
            return -1
        
        if bDebug:
            StackImage.displaySearchMask(self._dim[1], self._dim[0])
            StackImage.displaySearchKernel(kr, kc) 

        # Start peaks search...
        xpeaks = _search_peaks(search_box, peak_threshold, min_snr, remove_beam)

        if xpeaks == -1:
            print(f'Peaks search failed')
            return -1
        
        if xpeaks <= 3:
            print(f'Insufficient number of peaks found for indexing')
            return -1
        
        if bDebug:
            self.viewExpImage(peakDP=True, title = 'Experimental Diffraction Image', iShow = False)
        
        ret = _index_peaks(rmin, soption, filter_threshold, rmax, near_best)

        if ret != 0:
            print(f'Error indexing experimental image for DP')
            return ret
        
        self.viewExpImage(peakDP=True, title = 'Experimental Diffraction Image - Indexed', iShow = True)

        StackImage.showMatchingIndexMap(mr,mc)
        
        print("\n")
        print("-----------------Indexed Diffraction Pattern Details------------------")

        print(f"""{'DP #':^7}{'Miller Index':^15}{'Distance':^15}{'DP Loc':^23}{'Intensity':^11}""")
    
        ediom.printIndexDetails()
        return 0

    def mapOrientation(self,
                       dpdbfn,
                       cc                      = None,
                       sigma                   = None,
                       img_center              = None,
                       rmin                    = DEF_RMIN,
                       search_box              = DEF_BOXSIZE,
                       scaling_option          = (DEF_XSCALE, DEF_TSCALE),
                       filter_threshold        = DEF_FILTER_THRESHOLD,
                       peak_threshold          = DEF_SEARCH_THRESHOLD,
                       scan_shape              = None,
                       progress                = True,
                       min_snr                 = 0.0,
                       rmax                    = None,
                       remove_beam             = True,
                       near_best               = 0.1,
                       group                   = None
                       ):
        """
        Index every pattern of a scan against a diffraction pattern database, giving the
        crystal orientation at each scan point. This is a licensed feature.

        .. note::

           **Experimental.** Orientation mapping hasn't yet been validated against an
           independent orientation map of real data, and its results depend on the peak search
           settings. Check a map against patterns you can index by hand. Its parameters,
           defaults and results may change in later releases.

        Each pattern is indexed as :py:meth:`~pyemaps.stackimg.StackImage.indexImage` indexes
        one, with the same parameters, but nothing is displayed or printed for each pattern.

        :param dpdbfn: path of the diffraction pattern database file, made by
            :py:meth:`~pyemaps.crystals.Crystal.generateDPDB`.
        :type dpdbfn: str
        :param cc: camera constant, in pixels per 1/Å. By default, the one the file's calibration
            gives (:py:attr:`camera_constant`), which is printed; a scan without one needs *cc*.
        :type cc: float, optional
        :param sigma: width of the diffraction peaks, in pixels: about half their measured
            full width at half maximum, as in *indexImage*. By default, it's measured on the
            diffraction spots of the scan, in up to 200 of its patterns, and printed.
        :type sigma: float, optional
        :param img_center: center of the diffraction patterns ``(column, row)``, in pixels. By
            default, the direct beam's position, measured in the scan's average pattern (of up
            to 1000 of its patterns) and printed. Give it where the direct beam is blocked, or
            isn't the brightest spot.
        :type img_center: tuple of float, optional
        :param rmin: radius around the center, in pixels, excluded from the search.
        :type rmin: float, optional
        :param search_box: size of the peak search box, in pixels.
        :type search_box: float, optional
        :param scaling_option: how the experimental and the database pattern intensities are
            scaled for matching: two integers, each 0 to 5, not both 0. The default is
            *indexImage*'s, ``(1, 2)``. ``(2, 2)`` compares both on a logarithmic scale and
            ``(5, 5)`` peak positions only; see below.
        :type scaling_option: tuple of int, optional
        :param filter_threshold: which database patterns are matched, as in *indexImage*: 0,
            the default, every pattern; between 0 and 1, those whose radial intensity profile
            correlates with the pattern's above it; 1 or more, that many of the best.
        :type filter_threshold: float, optional
        :param peak_threshold: how closely a peak's shape must match the search kernel, from
            0.0 to 1.0. It tests the shape only, not the brightness: a lower value finds more of
            the weak peaks, but on noisy patterns also background ripples, so pair it with
            *min_snr*.
        :type peak_threshold: float, optional
        :param scan_shape: the scan's shape ``(rows, columns)``. By default, the shape
            :py:meth:`from_file` read from the file, or one row of all the patterns.
        :type scan_shape: tuple of int, optional
        :param progress: print the progress, about 20 times in a run.
        :type progress: bool, optional
        :param min_snr: drop the peaks less than *min_snr* times the noise above the local
            background around them, as in *indexImage*. The default, 0, keeps every peak; 3 to
            5 suits noisy scans. Needs emaps 2.2.0 or later.
        :type min_snr: float, optional
        :param rmax: the outer radius, in pixels, of the peaks matched against the database, as
            in *indexImage*. The default, None, takes two thirds of the distance from the center
            to the nearest edge. Needs emaps 2.4.0 or later.
        :type rmax: float, optional
        :param remove_beam: take the direct beam's round background out of each pattern before
            searching it for peaks, as in *indexImage*, so the spots on the beam's shoulder are
            found too. Needs emaps 2.16.0 or later; an earlier one searches the patterns as they
            are.
        :type remove_beam: bool, optional
        :param near_best: of the orientations scoring within this fraction of the best one, take
            the one that explains the most peaks, as in *indexImage*; its reliability index is 0
            when another scores higher, and its *lead* in the map tells whether it's reliable. 0
            takes the best score. Needs emaps 2.16.0 or later; an earlier one takes the best
            score.
        :type near_best: float, optional
        :param group: group similar patterns first, index the average of each group, and give
            every pattern of the group its result; see below. A number between 0 and 1 is the
            correlation a pattern needs to join a group, as in :py:meth:`findSimilar`; start with
            0.5. An array is the groups themselves, one integer label per pattern, such as those
            *findSimilar* returns or regions marked by hand; patterns with a negative label
            aren't indexed. The default, None, indexes every pattern on its own.
        :type group: float or numpy.ndarray, optional
        :return: the orientation map.
        :rtype: :py:class:`~pyemaps.orientmap.OrientationMap`
        :raise ~pyemaps.errors.XDPImageError: if *scaling_option* or *scan_shape* is invalid,
            the database or the image can't be loaded, the installed emaps is too old for
            orientation mapping, *cc* isn't given and the file has no calibration, or *img_center*
            or *sigma* isn't given and can't be measured, because too few spots stand out or the beam
            moves across the scan (see :py:meth:`centerPatterns`).
        :raise ValueError: if *img_center* is outside the image, *near_best* isn't from 0 to
            below 1, or *group* isn't valid.

        Indexing takes about 0.03 seconds per pattern, so a 64 x 64 scan takes about 2 minutes.
        Try the parameters on a few patterns with
        :py:meth:`~pyemaps.stackimg.StackImage.indexImage` first, and read part of a large
        scan with *scan_roi* in :py:meth:`from_file`. Pressing Ctrl+C stops the run and
        returns the patterns done so far; the rest have the status ``OM_NOT_RUN``.

        The database covers one region of beam directions, such as the triangle [001], [011],
        [111] of a cubic crystal. Half of the directions equivalent to those by the crystal's
        symmetry have patterns that are mirror images of the database's, so each pattern is
        matched with the mirror images too. This needs an emaps later than 2.16.0. With an earlier
        one, a pattern from that half gets a wrong orientation or, near a zone axis, its twin: the
        same orientation turned 180 degrees about that axis, which fits the pattern as well.
        :py:class:`~pyemaps.orientmap.OrientationMap` tells more about twins.

        With *group*, a scan of large grains takes seconds instead of minutes: only one pattern
        per group is indexed, plus the patterns no group took, each on its own. The averages are
        less noisy than single patterns, so faint spots help too. In return, the patterns of a
        group all get the same orientation: small changes inside a grain, such as bending, are
        lost, and so is a small grain that joins a larger one's group. A lower similarity makes
        fewer, larger groups, and noisier patterns need a lower one. ``omap.show('group')`` shows
        the groups. Check it: the average of a group that mixes grains can still index with a high
        reliability index, so raise the similarity if grains are joined. The patterns are compared
        by their spots alone, between *rmin* and *rmax* (by default, out to the nearest edge): the
        mean of each ring around *img_center* is taken out first, as the background is alike in
        every grain. The scan is read into memory, with a copy in memory or a temporary file.
        Scans of small, overlapping or weakly scattering grains gain little: few of their patterns
        are alike, and the rest are indexed one by one.

        A pattern with too few peaks, or one that fails to index, has the status
        ``OM_FEW_PEAKS`` or ``OM_FAILED`` in the map. Judge the indexed ones by their
        reliability index (above 5.0, the best orientation stands out from the others), as for
        *indexImage*, or by their *lead* where that index is 0, and by the peaks indexed and the
        share of the peaks' intensity they hold (``explained``, with emaps 2.16.0 or later): see
        :py:meth:`OrientationMap.reliable <pyemaps.orientmap.OrientationMap.reliable>`.

        The best scaling depends on the data, so try more than one on a few patterns, and check
        the map against patterns you can index by hand. On simulated patterns of Aluminium and
        Silicon, with their intensities randomly changed as dynamical diffraction changes them,
        ``(2, 2)`` and ``(5, 5)`` found the right orientation for 75 to 80% of the patterns and
        ``(1, 2)`` for 25 to 30%. The reliability index depends on the settings and the data, so
        compare it only between maps made the same way.

        As for *indexImage*, the database must reach as far out as the peaks used: its *gmax*
        at least the outer radius divided by *cc*. *mapOrientation* warns once if it doesn't.

        The default *peak_threshold* suits clean patterns such as selected area diffraction.
        In a scan the spots are often smaller and fainter than the search kernel expects, and
        it misses many of them: try 0.6 to 0.7, with *min_snr* 3 to keep the background out of
        the peak list. On a precession scan of nanocrystalline copper, 0.7 indexed every pattern
        where the default left about one in five unindexed, and agreed with an independent
        indexing of the same patterns about four times as often.
        """
        cc, sigma, img_center = self._calibration('mapOrientation', cc, sigma, img_center, rmin)
        how = dict(cc=cc, sigma=sigma, img_center=img_center, rmin=rmin, search_box=search_box,
                   scaling_option=scaling_option, filter_threshold=filter_threshold,
                   peak_threshold=peak_threshold, progress=progress, min_snr=min_snr, rmax=rmax,
                   remove_beam=remove_beam, near_best=near_best)
        if group is None:
            return self._map_scan(dpdbfn, scan_shape=scan_shape, **how)
        return self._map_groups(dpdbfn, _check_group(group), scan_shape, how)

    def _check_center(self, img_center):
        if img_center[0] < 0 or img_center[0] > self.dim[0] or \
           img_center[1] < 0 or img_center[1] > self.dim[1]:
            raise ValueError('Point of interest on Experimental image invalid')

    def _calibration(self, what, cc, sigma, img_center, rmin, stack=None):
        '''
        The camera constant, peak width and pattern center for *what*: the ones given or, where
        they're None, the file's camera constant, and the width and center measured from the scan, or
        from pattern *stack* only, which are printed.
        '''
        if cc is None:
            cc = self.camera_constant
            if cc is None:
                raise XDPImageError(
                    f'{what} needs the camera constant, cc, in pixels per 1/Å: the image has no '
                    "calibration from its file. Measure it on a pattern of a known crystal: a spot's "
                    'distance from the center, in pixels, times its lattice spacing, in Å')
            print(f"{what}: camera constant {cc:.2f} pixels per 1/Å, from the file's calibration; "
                  'check it on a known crystal, or give cc', flush=True)
        img_center = self._pattern_center(what, img_center, name='img_center', stack=stack)
        if sigma is None:
            sigma = self._measure_sigma(what, img_center, rmin, stack)
        return cc, sigma, img_center

    def _measure_sigma(self, what, center, rmin, stack=None):
        # the peak search's sigma for the diffraction spots of pattern *stack*, or of the scan
        # (some of its patterns, in a large one), which is printed
        from .peakwidth import spot_width, search_sigma, TooFewSpots

        scan, npat = self._center_patterns(stack, _WIDTH_PATTERNS, _WIDTH_BYTES)
        self._check_center(center)
        patterns = scan._stack
        where = ('the pattern' if npat == 1 else f'pattern {stack}' if stack is not None else
                 f'the {npat} patterns' if len(patterns) == npat else
                 f'{len(patterns)} of the {npat} patterns')
        try:
            half, count = spot_width(patterns, center, rmin)
        except TooFewSpots as e:
            raise XDPImageError(
                f"{what} can't measure the width of the diffraction spots in {where}: {e}. Give "
                "sigma, a little more than half the spots' full width at half maximum, in pixels, "
                'and at least 2') from e
        sigma = search_sigma(half)
        print(f'{what}: sigma {sigma:.1f} pixels, for the diffraction spots, {2 * half:.1f} pixels '
              f'wide at half their height, measured on {count} spots in {where}', flush=True)
        return sigma

    def _pattern_center(self, what, center, name='center', stack=None, moving=False):
        '''
        The pattern center for *what*: *center*, its parameter *name*, or, where it's None, the one
        measured from the scan, or from pattern *stack* only, which is printed. A beam that moves
        across the scan is an error unless *moving*.
        '''
        if center is not None:
            return center
        center, where = self._measure_center(what, name, stack, moving)
        print(f'{what}: pattern center ({center[0]:.2f}, {center[1]:.2f}), measured on the direct '
              f'beam in {where}', flush=True)
        return center

    def _center_patterns(self, stack=None, count=None, size=None):
        # the patterns to measure the center on, as a scan of their own, and how many the scan has:
        # pattern *stack* (from 1), or all of them or, in a large scan, some drawn at random, the
        # same ones every time: *count* of them, or fewer to stay within *size* bytes
        npat, _ = self._load_scan(None)
        cols, rows = self._dim[:2]
        most = min(count or _CENTER_PATTERNS,
                   max(1, (size or _CENTER_BYTES) // (4 * rows * cols)))
        which = np.arange(npat)
        if stack is not None:
            if not 1 <= stack <= npat:
                raise XDPImageError(f'There is no pattern {stack}: the image has {npat}')
            which = np.array([stack - 1])
        elif npat > most:
            which = np.sort(np.random.default_rng(0).choice(npat, most, replace=False))
        out = np.empty((which.size, rows, cols), dtype=np.float32)
        for i, k in enumerate(which):
            if self._stack is not None:
                out[i] = self._stack[k]
            elif self.nformat == E_NPY:
                out[i] = self._npdata
            else:
                self.loadImage(rmode=EL_ONE, stack=int(k) + 1)
                out[i] = np.asarray(self._data, dtype=np.float32).reshape(rows, cols)
        return StackImage._make_scan(out, None, in_memory=True), npat

    def _measure_center(self, what, name='center', stack=None, moving=False):
        # the direct beam's (column, row) in pattern *stack*, or in the scan's average pattern if
        # one center fits all (or *moving*), and what it was measured in
        scan, npat = self._center_patterns(stack)
        count, _, shape = scan._scan_for(what)
        where = ('the pattern' if npat == 1 else f'pattern {stack}' if stack is not None else
                 "the scan's average pattern" if count == npat else
                 f'the average of {count} of the {npat} patterns')
        try:
            col, row, radius = _find_beam(scan.averagePattern())
        except ValueError as e:
            raise XDPImageError(f"{what} can't find the direct beam in {where}: {e}. Give the "
                                f'pattern center, {name}=(column, row), in pixels') from e
        edge = min(col, row, shape[1] - 1 - col, shape[0] - 1 - row)
        if count > 1 and not moving:
            # just around the beam: a wider circle can take in a diffraction spot, which outshines
            # the beam in some patterns, or is as bright where the detector saturates
            beams = scan.findBeamCenters((col, row), min(radius + 1, edge), rmax=radius + 1)
            off = np.hypot(beams[:, 0] - col, beams[:, 1] - row)
            off = off[np.isfinite(off)]
            if off.size and np.percentile(off, 90) > _BEAM_DRIFT:
                raise XDPImageError(
                    f'{what} needs one pattern center, but the direct beam moves across the scan: '
                    f'in one pattern of ten it is {np.percentile(off, 90):.1f} pixels or more from '
                    f'its mean position. Center the patterns first, scan, _ = scan.centerPatterns('
                    f'({col:.1f}, {row:.1f}), radius={min(2 * radius + 3, edge):.0f}), or give '
                    f'{name}=(column, row)')
        return (col, row), where

    def _load_scan(self, scan_shape):
        # load the first pattern: the number of patterns, and scan_shape or the scan's own
        try:
            self.loadImage(rmode=EL_ONE, stack=1)
        except Exception as e:
            raise XDPImageError(f"Error loading image for stem4d analysis: {e}") from e
        npat = self._dim[2] if self.nformat != E_NPY else 1

        if scan_shape is None:
            if (self._scan_shape is not None and len(self._scan_shape) == 2
                    and self._scan_shape[0] * self._scan_shape[1] == npat):
                scan_shape = tuple(self._scan_shape)
            else:
                scan_shape = (1, npat)
        scan_shape = tuple(int(n) for n in scan_shape)
        if len(scan_shape) != 2 or scan_shape[0] * scan_shape[1] != npat:
            raise XDPImageError(f'scan_shape {scan_shape} does not hold the {npat} patterns')
        return npat, scan_shape

    def _search_pattern(self, k, cc, sigma, img_center, rmin, search_box, peak_threshold, min_snr,
                        remove_beam):
        # load pattern k (the first one is loaded, by _load_scan) and search its peaks: how many
        # it has, or below 0 if the search failed
        if k > 0:
            self.loadImage(rmode=EL_ONE, stack=k + 1)
        edc = stem4d.cvar.edc
        edc.cc = cc
        edc.sigma = sigma
        edc.set_center(img_center[0], img_center[1])
        # a new kernel for every pattern: the search refines it from the pattern
        ret, kc, kr = stem4d.prepareSearch(img_center[0], img_center[1], rmin)
        if ret != 0 or kc <= 0 or kr <= 0:
            return -1
        return _search_peaks(search_box, peak_threshold, min_snr, remove_beam)

    def _map_groups(self, dpdbfn, group, scan_shape, how):
        # mapOrientation with *group*, from _check_group. how: _map_scan's other parameters
        from .orientmap import OrientationMap, OM_NOT_RUN, _blank_fields

        npat, scan_shape, shape = self._scan_for('Grouping similar patterns', scan_shape)
        center, rmin, rmax = how['img_center'], how['rmin'], how['rmax']
        self._check_center(center)
        _check_rmax(rmax, rmin)
        _check_near_best(how['near_best'])
        if isinstance(group, float) and npat < 2:
            labels = np.zeros(npat, dtype=np.int64)
        elif isinstance(group, float):
            # by their spots alone: the direct beam's shoulder and the diffuse background are alike
            # in every pattern, and would join patterns of different grains
            yy, xx = np.indices(shape)
            r = np.hypot(xx - center[0], yy - center[1])
            edge = min(center[0], center[1], shape[1] - 1 - center[0], shape[0] - 1 - center[1])
            spots = self._without_rings(center, scan_shape)
            # every pattern can start a group: a grain without a seed would be indexed one by one
            labels, _ = spots.findSimilar(threshold=group, scan_shape=scan_shape, fraction=1.0,
                                          mask=(r > rmin) & (r <= (rmax or edge)))
            labels = labels.ravel().astype(np.int64)
            del spots
        else:
            labels = group
            if labels.size != npat:
                raise ValueError(f'group has {labels.size} labels for {npat} patterns')
            if labels.max() < 0:
                raise ValueError('group has no label of 0 or more')

        given = np.flatnonzero(labels >= 0)
        values, of, counts = np.unique(labels[given], return_inverse=True, return_counts=True)
        alone = given[counts[of] == 1]              # a group of one: the pattern itself
        together = np.flatnonzero(counts > 1)       # places in values
        if how['progress']:
            print(f'Orientation map: {len(together)} groups hold {counts[together].sum()} of '
                  f'{npat} patterns, and {len(alone)} are indexed on their own', flush=True)

        fields = _blank_fields(npat)
        last, stopped = None, False

        def take(m, to, at):
            # the results of patterns *at* of map *m* for patterns *to* of this scan
            nonlocal last, stopped
            for k in fields:
                if k != 'group':
                    v = getattr(m, k)
                    fields[k][to] = v.reshape((-1,) + v.shape[2:])[at]
            last, stopped = m, bool(np.any(m.status.ravel()[at] == OM_NOT_RUN))

        # the averages, a batch at a time so that they take little memory
        batch = max(1, _GROUP_BYTES // (4 * shape[0] * shape[1]))
        for i in range(0, len(together), batch):
            part = together[i:i + batch]
            place = np.full(len(values), -1)
            place[part] = np.arange(len(part))
            to = given[place[of] >= 0]
            at = place[of][place[of] >= 0]
            lab = np.full(npat, -1, dtype=np.int64)
            lab[to] = at
            averages, _, _ = self.averageByLabel(lab, scan_shape=scan_shape)
            # from_array takes at least two patterns
            stack = StackImage.from_array(averages if len(part) > 1 else averages.repeat(2, axis=0))
            fields['group'][to] = labels[to]
            take(stack._map_scan(dpdbfn, scan_shape=None, only=np.arange(len(part)),
                                 check_reach=last is None, label='Orientation map, groups',
                                 **how), to, at)
            if stopped:
                break
        if len(alone) and not stopped:
            take(self._map_scan(dpdbfn, scan_shape=scan_shape, only=alone,
                                check_reach=last is None,
                                label='Orientation map, other patterns', **how), alone, alone)
        params = dict(last.params, group=group if isinstance(group, float) else 'labels')
        return OrientationMap(scan_shape, basis=last.basis, corners=last.corners,
                              database=dpdbfn, params=params, **fields)

    def _without_rings(self, center, scan_shape):
        # A copy of the scan, in memory or a temporary file, with the mean of each ring 1 pixel wide
        # around *center* taken out of each pattern: only what isn't round is left, such as spots
        what = 'Grouping similar patterns'
        npat, scan_shape, shape = self._scan_for(what, scan_shape)
        if self._stack is None:
            _need_routine('stackShiftPatterns', what)
        yy, xx = np.indices(shape)
        ring = np.floor(np.hypot(xx - center[0], yy - center[1]) + 0.5).astype(int).ravel()
        ring = np.unique(ring, return_inverse=True)[1].ravel()       # none empty
        order = np.argsort(ring, kind='stable')
        size = np.bincount(ring)
        start = np.cumsum(size) - size
        npix = shape[0] * shape[1]
        still = np.zeros(2 * npat, dtype=np.float32)
        out = _scan_buffer((npat, *shape), np.float32)
        for first, count in _parts(npat, npix, _SCAN_PART_VALUES):
            if self._stack is not None:
                part = self._stack[first:first + count]
            else:
                # emaps holds the scan: shifted by nothing, its patterns come as they are
                ret, part = stem4d.stackShiftPatterns(still, 0, first, count, count * npix)
                _check_scan_call(ret, what)
            part = np.asarray(part, dtype=np.float32).reshape(count, npix)
            mean = np.add.reduceat(part[:, order], start, axis=1, dtype=np.float64) / size
            out[first:first + count] = (part - mean[:, ring]).reshape(count, *shape)
        return StackImage._from_stack(out, scan_shape)

    def _map_scan(self, dpdbfn, cc, sigma, img_center, rmin, search_box, scaling_option,
                  filter_threshold, peak_threshold, scan_shape, progress, min_snr, rmax,
                  remove_beam, near_best, on_loaded=None, on_pattern=None,
                  label='Orientation map', only=None, check_reach=True):
        # mapOrientation's work, with two hooks: on_loaded() once the database is loaded, and
        # on_pattern(k, status, searched) after pattern k, searched telling whether its peak
        # search ran. only: the patterns to index, in increasing order; by default all of them.
        # check_reach: warn if the database doesn't reach far enough.
        from .orientmap import (OrientationMap, _DatabaseGeometry, _blank_fields, OM_INDEXED,
                                OM_FEW_PEAKS, OM_FAILED)

        if not hasattr(stem4d, 'getIndexResult'):
            raise XDPImageError('Orientation mapping needs a newer emaps: '
                                'pip install --upgrade emaps')

        for s in scaling_option:
            if s < 0 or s > 5:
                raise XDPImageError('Scaling factors must be 0 to 5')
        soption = scaling_option[0] * 10 + scaling_option[1]
        if soption == 0:
            raise XDPImageError('Both scaling factors out of range')

        self._use_emaps()
        ret, _, _ = StackImage.loadDPDB(dpdbfn, bShowDBMap=False)
        if ret != 0:
            raise XDPImageError("Error loading theoretical diffraction pattern database")
        geometry = _DatabaseGeometry(stem4d)
        if on_loaded is not None:
            on_loaded()

        npat, scan_shape = self._load_scan(scan_shape)
        self._check_center(img_center)
        _check_rmax(rmax, rmin)
        _check_near_best(near_best)
        if check_reach:
            _check_reach(dpdbfn, cc, img_center, self.dim, rmax)

        fields = _blank_fields(npat)
        status, dp, npeaks, nindexed, orientation, explained, lead, mirror = (
            fields[k] for k in ('status', 'dp', 'npeaks', 'nindexed', 'orientation', 'explained',
                                'lead', 'mirror'))
        searched = np.zeros(npat, dtype=bool)
        order = range(npat) if only is None else [int(k) for k in only]

        def index_one(k):
            n = self._search_pattern(k, cc, sigma, img_center, rmin, search_box, peak_threshold,
                                     min_snr, remove_beam)
            searched[k] = n >= 0
            npeaks[k] = max(n, 0)
            if n <= 3:
                return OM_FEW_PEAKS if n >= 0 else OM_FAILED
            ret = _index_peaks(rmin, soption, filter_threshold, rmax, near_best)
            r = stem4d.getIndexResult()
            if ret != 0 or r[0] != 0:
                return OM_FAILED
            (_, dp[k], fields['rotation'][k], fields['correlation'][k],
             fields['map_peak'][k], fields['rindex'][k], npeaks[k], nindexed[k]) = r[:8]
            if hasattr(stem4d, 'getIndexExplained'):        # emaps 2.16.0 and later
                ret, share = stem4d.getIndexExplained()
                if ret == 0:
                    explained[k] = share
            if hasattr(stem4d, 'getIndexLead'):             # later than emaps 2.16.0
                ret, ahead = stem4d.getIndexLead()
                if ret == 0:
                    lead[k] = ahead
            if hasattr(stem4d, 'getIndexMirror'):           # later than emaps 2.16.0
                ret, flipped = stem4d.getIndexMirror()
                if ret == 0:
                    mirror[k] = flipped
            orientation[k] = geometry.orientation(dp[k], fields['rotation'][k], mirror[k])
            return OM_INDEXED

        def one(k):
            status[k] = index_one(k)
            if on_pattern is not None:
                on_pattern(k, status[k], searched[k])

        _run_patterns(order, one, label, progress)

        params = dict(cc=cc, sigma=sigma, img_center=tuple(img_center), rmin=rmin,
                      search_box=search_box, scaling_option=tuple(scaling_option),
                      filter_threshold=filter_threshold, peak_threshold=peak_threshold,
                      min_snr=min_snr, rmax=rmax, remove_beam=remove_beam,
                      near_best=near_best)
        return OrientationMap(scan_shape, basis=geometry.basis, corners=geometry.corners,
                              database=dpdbfn, params=params, **fields)

    def mapPhases(self,
                  phases,
                  cc                      = None,
                  sigma                   = None,
                  img_center              = None,
                  rmin                    = DEF_RMIN,
                  search_box              = DEF_BOXSIZE,
                  scaling_option          = (DEF_XSCALE, DEF_TSCALE),
                  filter_threshold        = DEF_FILTER_THRESHOLD,
                  peak_threshold          = DEF_SEARCH_THRESHOLD,
                  scan_shape              = None,
                  progress                = True,
                  min_snr                 = 0.0,
                  rmax                    = None,
                  spacing_tol             = 1.0,
                  min_confidence          = 0.2,
                  min_rindex              = 5.0,
                  orientation_weight      = 0.0,
                  remove_beam             = True,
                  near_best               = 0.1,
                  spacing_score           = 'plain',
                  spacing_window          = 4.0,
                  orientations            = True
                  ):
        """
        Map which of several crystal phases each pattern of a scan belongs to, with one
        diffraction pattern database per phase. This is a licensed feature, and it is
        experimental, as :py:meth:`mapOrientation` is.

        Every pattern is indexed against each phase's database, as :py:meth:`mapOrientation`
        indexes it against one, so it takes as long as one orientation map per phase. emaps then
        scores each phase for each pattern (see :py:class:`~pyemaps.phasemap.PhaseMap`):

        - how well the distances of the pattern's peaks from its centre match the phase's
          reflection spacings, with the camera constant *cc*. This needs no orientation, and it
          tells apart phases with the same structure and different lattice constants, which the
          indexing alone can't: it matches angles and ratios, so a database also indexes the
          patterns of a similar phase;
        - where the phase's indexing is reliable (reliability index at least *min_rindex*), the
          share of the peaks it explains and the share of its predicted reflections found,
          with *orientation_weight*.

        The best-scoring phase is the pattern's phase; where it leads the second best by less
        than *min_confidence*, the pattern is ambiguous.

        **Only the phases, much faster.** Nearly all the time goes into the indexing, which by
        default (*orientation_weight* 0) doesn't change the phases. ``orientations=False`` leaves it
        out: each pattern's peaks are searched once and scored for every phase. The phases and
        their spacing scores are the same, bit for bit, but the map has no orientations and no
        scores that come from them. For the orientations of one phase, use
        :py:meth:`mapOrientation` with its database.

        On synthetic scans the spacing score alone decided best: at the default
        *min_confidence*, 78 to 98% of the patterns were decided, all of them correctly, while
        adding the indexing's score at full weight brought some errors back. So
        *orientation_weight* is 0 by default, and the indexing's scores are only reported. Raise
        it for phases whose reflection spacings coincide, which the spacing score can't tell
        apart.

        A phase with many reflection spacings, such as one with a large cell or a low symmetry,
        scores high on any pattern, because every peak is close to one of them, and the other
        phases' patterns come out ambiguous or wrong. ``spacing_score='corrected'`` takes out what
        each phase would score by chance. The map gives that chance for each phase either way
        (:py:meth:`PhaseMap.chance_level <pyemaps.phasemap.PhaseMap.chance_level>`), and a warning
        says when the plain score can't tell the others from a phase. No choice is best for every
        sample: check it where the phase is known.

        Of the parameters below, *spacing_tol* and those after it only change how the phases are
        decided. The map keeps what they need, so try other values on the finished map, with
        :py:meth:`PhaseMap.decide <pyemaps.phasemap.PhaseMap.decide>`: it takes seconds, not a new
        run.

        :param phases: the phases and their databases, ``{name: database file}``, 2 to 10 of
            them, each database made by :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` for
            that phase. Every database must reach as far out as the peaks used (see
            :py:meth:`mapOrientation`).
        :type phases: dict
        :param spacing_tol: the spacing score's tolerance, in pixels: how far a peak may be
            from a reflection spacing and still count. It depends on how precisely the camera
            constant and the pattern centre are known.
        :type spacing_tol: float, optional
        :param min_confidence: the lead over the second-best phase below which a pattern is
            ambiguous.
        :type min_confidence: float, optional
        :param min_rindex: the reliability index from which a phase's indexing adds its score.
        :type min_rindex: float, optional
        :param orientation_weight: the weight of the indexing's score against the spacing
            score; 0 decides by the spacing score alone.
        :type orientation_weight: float, optional
        :param spacing_score: the spacing score the phases are compared by: ``'plain'``, as it is,
            or ``'corrected'`` for chance. The corrected one needs an emaps newer than 2.16.0.
        :type spacing_score: str, optional
        :param spacing_window: how far, in pixels, the peaks are moved either way for the score by
            chance: a few times *spacing_tol*.
        :type spacing_window: float, optional
        :param orientations: ``False`` to map the phases without indexing the patterns, which is
            much faster. *orientation_weight* must then be 0, and *scaling_option*,
            *filter_threshold*, *near_best* and *min_rindex*, which only the indexing uses, have no
            effect.
        :type orientations: bool, optional

        The other parameters are those of :py:meth:`mapOrientation`, the same for every phase. The
        camera constant *cc* and the center *img_center* matter most here, because the spacings
        decide the phase: a few percent or 2 pixels off is enough for wrong phases. Without them,
        they're taken from the file's calibration and measured on the scan, as the peak width *sigma*
        is, or, if they can't be, *mapPhases* stops and says so.

        :return: the phase map, with each phase's orientation map unless *orientations* is False.
        :rtype: :py:class:`~pyemaps.phasemap.PhaseMap`
        :raise ~pyemaps.errors.XDPImageError: if the image or a database can't be loaded, the
            settings are invalid, *cc*, *img_center* or *sigma* isn't given and can't be found, or
            there's no valid license.

        .. note::

            Phase mapping is experimental. It has been tested on synthetic two-phase scans of
            kinematic spot patterns (aluminium with copper, and aluminium with silicon), not yet
            on measured data. The spacing score, plain or corrected, depends on an accurate
            camera constant and pattern centre.
        """
        from .phasemap import PhaseMap
        from .orientmap import OM_INDEXED

        if not hasattr(stem4d, 'phaseMapBegin'):
            raise XDPImageError('Phase mapping needs a newer emaps: '
                                'pip install --upgrade emaps')
        if not isinstance(phases, dict) or not 2 <= len(phases) <= 10:
            raise XDPImageError('phases must be a dictionary of 2 to 10 {name: database file}')
        _check_spacing(spacing_score, spacing_tol, spacing_window)
        if orientation_weight and not orientations:
            raise XDPImageError('orientation_weight needs the orientations: with '
                                'orientations=False it must be 0')
        has_chance = hasattr(stem4d, 'getPhaseMapChance')
        if spacing_score == 'corrected' and not has_chance:
            raise XDPImageError("spacing_score='corrected' needs a newer emaps: "
                                'pip install --upgrade emaps')
        names = list(phases)
        cc, sigma, img_center = self._calibration('mapPhases', cc, sigma, img_center, rmin)
        npat, scan_shape = self._load_scan(scan_shape)
        search = dict(cc=cc, sigma=sigma, img_center=img_center, rmin=rmin, search_box=search_box,
                      peak_threshold=peak_threshold, min_snr=min_snr, remove_beam=remove_beam)
        self._check_center(img_center)
        _check_rmax(rmax, rmin)
        # the radius the indexing uses bounds the scored peaks
        r_out = _outer_radius(img_center, self.dim, rmax)

        def read_phase(p):
            _check_phase_map(stem4d.phaseMapPhase(p), f'read the {names[p]} database')

        def score(k, p, indexed):
            _check_phase_map(stem4d.phaseMapScore(int(k), p, int(indexed), float(rmin),
                                                  float(r_out), float(spacing_tol)),
                             'score the pattern')

        ret = stem4d.phaseMapBegin(npat, len(names))
        _check_phase_map(ret, 'start the phase map')
        try:
            if has_chance:
                _check_phase_map(stem4d.phaseMapSpacing(int(spacing_score == 'corrected'),
                                                        float(spacing_window)),
                                 'set the spacing score')
            maps = []
            if orientations:
                for p, name in enumerate(names):
                    def on_pattern(k, status, searched, p=p):
                        if searched:
                            score(k, p, status == OM_INDEXED)

                    maps.append(self._map_scan(phases[name], scan_shape=scan_shape, rmax=rmax,
                                               scaling_option=scaling_option,
                                               filter_threshold=filter_threshold,
                                               near_best=near_best, progress=progress,
                                               on_loaded=lambda p=p: read_phase(p),
                                               on_pattern=on_pattern,
                                               label=f'Phase map, {name}', **search))
            else:
                self._score_scan(phases, npat, search, rmax, read_phase, score, progress)
            arrays, rindex, indexed = _decide_phases(npat, len(names), min_confidence,
                                                     min_rindex, orientation_weight)
            evidence = None
            if hasattr(stem4d, 'phaseMapRescore'):      # later than emaps 2.16.0
                evidence = dict(rindex=rindex, indexed=indexed, spacings=[])
                ret, evidence['peaks'], evidence['counts'] = stem4d.getPhaseMapPeaks(
                    stem4d.phaseMapPeakCount(), npat)
                _check_phase_map(ret, 'read the peaks')
                for p, name in enumerate(names):
                    ret, g = stem4d.getPhaseMapRadii(p, stem4d.phaseMapRadiusCount(p))
                    _check_phase_map(ret, f'read the reflection spacings of {name}')
                    evidence['spacings'].append(g)
        finally:
            stem4d.phaseMapEnd()

        if not orientations:
            _no_indexing(arrays)
        params = dict(maps[0].params if maps else dict(search, img_center=tuple(img_center),
                                                       rmax=rmax),
                      spacing_tol=spacing_tol, min_confidence=min_confidence,
                      min_rindex=min_rindex, orientation_weight=orientation_weight,
                      spacing_score=spacing_score, spacing_window=spacing_window,
                      orientations=bool(orientations), databases={n: phases[n] for n in names})
        pm = PhaseMap(names, maps, params=params, evidence=evidence, scan_shape=scan_shape,
                      **arrays)
        if spacing_score == 'plain' and not orientation_weight:
            _warn_chance(pm, min_confidence)
        return pm

    def _score_scan(self, phases, npat, search, rmax, read_phase, score, progress):
        # mapPhases without the orientations: read each database's reflection spacings, then score
        # each pattern's peaks for every phase
        self._use_emaps()
        for p, dpdbfn in enumerate(phases.values()):
            if StackImage.loadDPDB(dpdbfn, bShowDBMap=False)[0] != 0:
                raise XDPImageError("Error loading theoretical diffraction pattern database")
            read_phase(p)
            _check_reach(dpdbfn, search['cc'], search['img_center'], self.dim, rmax)

        def one(k):
            if self._search_pattern(k, **search) >= 0:
                for p in range(len(phases)):
                    score(k, p, False)

        _run_patterns(range(npat), one, 'Phase map', progress)

    def generateBDF(self,
                    center=None,
                    rads = None,
                    scol = 0.0,
                    bShow=False,
                    title=None):
        """
        Generate a bright field (BF), dark field (DF), annular bright field (ABF) or annular
        dark field (ADF) image from a 4D-STEM image stack, with a virtual detector. Each stack is
        the diffraction pattern at one scan position. This is a licensed feature; see the sample
        ``adf.py``.

        :param center: center of the detector ``(column, row)``, in pixels of the diffraction
            patterns; by default measured on the direct beam
            and printed (see :ref:`scan-calibration`).
        :type center: tuple of float, optional
        :param rads: inner and outer radius of the detector, in pixels; they must differ, and have
            no default. An inner
            radius of 0 gives a bright field image if the detector covers the central beam, or a
            dark field image if it doesn't. A positive inner radius gives an annular bright or dark
            field image.
        :type rads: tuple of float
        :param scol: number of scan positions per row: the width of the output image. The number of
            stacks must be a multiple of it. For a 2-D scan read by
            :py:meth:`~pyemaps.stackimg.StackImage.from_file`, it defaults to the scan's width.
        :type scol: int or float
        :param bShow: display the image.
        :type bShow: bool, optional
        :param title: the title of the displayed image, such as ``'Annular Dark Field'``. By
            default, the detector's shape, radii and center, such as
            ``'Ring Detector, Radii 50-200 px, Center (263, 263)'``: whether the image is bright
            or dark field depends on where the direct beam is, which the method doesn't know.
        :type title: str, optional
        :return: ``(code, data)``. The code is 0 on success, and *data* is the image as a numpy
            array, also stored in :py:attr:`~pyemaps.stackimg.StackImage.data`. On failure, the code
            is negative, *data* is ``None`` and a message is printed.
        :rtype: tuple

        .. note::

            The image must have more than one stack. All stacks are loaded.
        """
        scol = self._scan_width(scol)
        if not isinstance(scol, (int, float)) or scol <= 0:
            print(f'The size of the output image along column direction must be numeral and positive')
            return -1, None
        
        if center is not None and (not isinstance(center, tuple) or len(center) !=2 or \
           not all(isinstance(x, (int, float)) for x in center)):
            print(f'Invalid annular dark or bright field detector center')
            return -2, None
        
        if rads is None:
            print("generateBDF needs the detector's radii, rads=(inner, outer), in pixels")
            return -3, None

        if not isinstance(rads, tuple) or len(rads) !=2 or \
           not all(isinstance(x, (int, float)) for x in rads) or \
           rads[0] == rads[1]:
            print(f'Invalid annular dark or bright field detector inner and outer radius, it must be a pair of numerals')
            return -3, None

        try:
            center = self._pattern_center('generateBDF', center)
        except XDPImageError as e:
            print(e)
            return -2, None

        try:
            self.loadImage(rmode = EL_MORE) 
        except Exception as e:
            print(f'Error loading the experimental image with message: {e}')
            return -4, None
    
        ret = send.getBDF(center[0], center[1], 
                           rads[0], rads[1], 
                           scol)
        if ret != 0:
            print(f'Failed to generate annular dark or bright field image for experimental image {self.fname}')
            return -4, None
        
        adfimg = stem4d.cvar.ximg
        self._dim = (adfimg.h.ncol, adfimg.h.nrow, 1)
        self._data = adfimg.getImageData(1)

        if bShow:
            if title is None:
                r_in, r_out = sorted(rads)
                at = f'Center ({center[0]:g}, {center[1]:g})'
                title = (f'Ring Detector, Radii {r_in:g}-{r_out:g} px, {at}' if r_in > 0 else
                         f'Disk Detector, Radius {r_out:g} px, {at}')
            self.viewExpImage(title=title)

        return 0, self._data
    
    def generateMaskedImage(self,
                   maskfn,
                   scancol = 0.0,
                   bShow=False,
                   title=None):
        """
        Generate an image from a 4D-STEM image stack with a detector mask: each pixel of the
        output is the sum of the masked pixels in one stack. This is a licensed feature; see the
        sample ``adf.py``.

        :param maskfn: path of the mask, an image file in pyEMAPS' small-header format, with the
            same width and height as the stacks, and integer or float data. Pixels above 0.5 are
            included. To convert a raw mask file, use
            :py:meth:`~pyemaps.stackimg.StackImage.convertImage`.
        :type maskfn: str
        :param scancol: number of scan positions per row: the width of the output image. The number
            of stacks must be a multiple of it. For a 2-D scan read by
            :py:meth:`~pyemaps.stackimg.StackImage.from_file`, it defaults to the scan's width.
        :type scancol: int or float
        :param bShow: display the image.
        :type bShow: bool, optional
        :param title: the title of the displayed image. By default, ``'Masked Image'`` and the
            mask's file name, such as ``'Masked Image, Mask mask.im3'``.
        :type title: str, optional
        :return: ``(code, data)``. The code is 0 on success, and *data* is the image as a numpy
            array, also stored in :py:attr:`~pyemaps.stackimg.StackImage.data`. On failure, the code
            is negative and *data* is ``None``.
        :rtype: tuple
        """
        scancol = self._scan_width(scancol)
        if not isinstance(scancol, (int, float)) or scancol <= 0:
            print(f'The scancol input must be numeral and positive')
            return -1, None
        
        if not isinstance(maskfn, str) or not maskfn.strip():
            print(f'The mask image file name must be string and not empty ')
            return -2, None
        
        try:
            self.loadImage(rmode = EL_MORE)
        except Exception as e:
            print(f'Error loading the experimental image with message: {e}')
            return -4, None

        ret = send.getMaskedImage(maskfn, scancol)
        
        if ret != 0:
            print(f'Failed to generate masked image for experimental image {self.fname}')
            return -3, None
        
        maskedimg = stem4d.cvar.ximg
        self._dim = (maskedimg.h.ncol, maskedimg.h.nrow, 1)
        self._data = maskedimg.getImageData(1)

        if bShow:
            if title is None:
                title = f'Masked Image, Mask {os.path.basename(maskfn)}'
            self.viewExpImage(title=title)

        return 0, self._data
    

    # ------------------------------------------------------------------ scan analysis
    # Averages, correlations, similar-pattern groups, classification and polar transforms of a
    # scan, computed in emaps.

    def _scan_for(self, what, scan_shape=None):
        """Load every pattern for *what*, unless emaps holds them already: (number of patterns,
        scan shape, pattern shape)."""
        global _loaded_scan
        _need_scan_routines(what)
        key = self._scan_key()
        self._use_emaps()           # also when a copy of this image loaded the scan
        if key is None or key != _loaded_scan:
            try:
                self.loadImage(rmode=EL_MORE)
            except XDPImageError:
                raise
            except Exception as e:
                raise XDPImageError(f'Error loading the scan for {what}: {e}') from e
            _loaded_scan = key
        npat = self._dim[2] if self.nformat != E_NPY else 1
        if scan_shape is None:
            if (self._scan_shape is not None and len(self._scan_shape) == 2
                    and self._scan_shape[0] * self._scan_shape[1] == npat):
                scan_shape = tuple(self._scan_shape)
            else:
                scan_shape = (1, npat)
        scan_shape = tuple(int(n) for n in scan_shape)
        if len(scan_shape) != 2 or scan_shape[0] * scan_shape[1] != npat:
            raise XDPImageError(f'scan_shape {scan_shape} does not hold the {npat} patterns')
        return npat, scan_shape, (self._dim[1], self._dim[0])

    def _scan_key(self):
        """What identifies the patterns this image loads, for _scan_for to tell whether emaps
        holds them already: its key, and a file's name, size and time of change. None for a
        numpy image, which the caller can change in place, or a file that can't be read."""
        if self._stack is not None:
            return (self._key,)
        if self.nformat == E_NPY:
            return None
        try:
            st = os.stat(self.fname)
        except (OSError, TypeError, ValueError):
            return None
        return (self._key, os.path.abspath(self.fname), st.st_size, st.st_mtime_ns)

    def averagePattern(self):
        """
        The mean of all the scan's patterns: for example the position-averaged pattern of a
        4D-STEM scan. This is a licensed feature, computed in emaps.

        :return: the mean pattern, ``(rows, columns)``.
        :rtype: numpy.ndarray
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, or without a valid
            license.
        """
        _, _, shape = self._scan_for('averagePattern')
        ret, out = stem4d.stackImageAverage(shape[0] * shape[1])
        _check_scan_call(ret, 'Averaging the patterns')
        return out.reshape(shape)

    def averageByLabel(self, labels, scan_shape=None):
        """
        One mean pattern per label: each the mean of the patterns with that label, for example
        the groups :py:meth:`findSimilar` finds, or regions marked by hand. Averaging similar
        patterns brings out weak reflections the noise hides in each. This is a licensed
        feature, computed in emaps.

        :param labels: an integer label per pattern, in the scan's shape or flat. Patterns with a
            negative label are left out.
        :type labels: numpy.ndarray
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with, or one row.
        :type scan_shape: tuple of int, optional
        :return: ``(averages, values, counts)``: the mean patterns, ``(n, rows, columns)``, one
            per distinct label of 0 or more in increasing order, those labels, and the number of
            patterns averaged for each.
        :rtype: tuple of numpy.ndarray
        :raise ValueError: if there isn't one integer label per pattern, or none is 0 or more.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, or without a valid
            license.
        """
        npat, _, shape = self._scan_for('averageByLabel', scan_shape)
        lab = np.asarray(labels)
        if lab.size != npat:
            raise ValueError(f'labels has {lab.size} values for {npat} patterns')
        lab = lab.ravel()
        if not np.issubdtype(lab.dtype, np.integer):
            if not (np.all(np.isfinite(lab)) and np.all(lab == np.round(lab))):
                raise ValueError('labels must be integers')
        lab = lab.astype(np.int64)
        keep = lab >= 0
        values = np.unique(lab[keep])
        if values.size == 0:
            raise ValueError('no pattern has a label of 0 or more')
        compact = np.full(npat, -1, dtype=np.int32)
        compact[keep] = np.searchsorted(values, lab[keep])
        ret, out = stem4d.stackLabelAverage(compact, values.size * shape[0] * shape[1])
        _check_scan_call(ret, 'Averaging the patterns by label')
        counts = np.bincount(compact[keep], minlength=values.size)
        return out.reshape(values.size, *shape), values, counts

    def correlationMap(self, template, mask=None, scan_shape=None):
        """
        How closely each pattern matches a template: their correlation coefficient over the
        mask's pixels, from -1 to 1, arranged as the scan. 1 means the same up to brightness and
        background. Bright areas of the map are where the template's structure or orientation
        is. This is a licensed feature, computed in emaps.

        :param template: a pattern ``(rows, columns)``, such as one of the scan's or an average.
        :type template: numpy.ndarray
        :param mask: the pixels to compare: those above 0.5, or ``True``. By default all of them.
            Masking out the direct beam keeps it from dominating the correlation.
        :type mask: numpy.ndarray, optional
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with, or one row.
        :type scan_shape: tuple of int, optional
        :return: the correlation map, in the scan's shape. A pattern or template flat inside the
            mask scores 0.
        :rtype: numpy.ndarray
        :raise ValueError: if the template or mask isn't the patterns' size.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, or without a valid
            license.
        """
        npat, scan_shape, shape = self._scan_for('correlationMap', scan_shape)
        t = _pattern_like(template, shape, 'The template')
        m = _mask_like(mask, shape)
        ret, out = stem4d.stackCorrelationMap(t, m, npat)
        _check_scan_call(ret, 'The correlation map')
        return out.reshape(scan_shape)

    def findSimilar(self, threshold=0.8, mask=None, seed=1, fraction=0.2, reach=None,
                    scan_shape=None):
        """
        Groups similar patterns, without a database: for example the grains or phases of a
        scan. In a random order, a *fraction* of the patterns are tried as seeds. A seed that no
        group has taken yet starts a group, and takes the patterns that correlate with it above
        *threshold*, better than with any group so far, searching along the scan from the seed
        both ways until *reach* patterns in a row don't match. This is a licensed feature,
        computed in emaps.

        Use :py:meth:`averageByLabel` to average each group, and :py:meth:`classifyPatterns`
        with those averages to label every pattern by its closest group.

        :param threshold: the correlation a pattern needs to join a group, between 0 and 1.
        :type threshold: float, optional
        :param mask: the pixels to compare, as in :py:meth:`correlationMap`.
        :type mask: numpy.ndarray, optional
        :param seed: the random order's seed: the same seed gives the same groups.
        :type seed: int, optional
        :param fraction: the share of the patterns tried as seeds, more than 0 and up to 1.
        :type fraction: float, optional
        :param reach: how many patterns in a row may fail to match before the search from a seed
            stops; by default two scan rows.
        :type reach: int, optional
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with, or one row.
        :type scan_shape: tuple of int, optional
        :return: ``(labels, correlation)``, both in the scan's shape: each pattern's group,
            named by the index of its seed pattern (a pattern no group took is its own group),
            and its correlation with the seed: 1 for a seed, 0 for a pattern no group took.
        :rtype: tuple of numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, or without a valid
            license.
        """
        if not 0 < threshold < 1:
            raise ValueError(f'threshold must be between 0 and 1, not {threshold}')
        if not 0 < fraction <= 1:
            raise ValueError(f'fraction must be more than 0 and up to 1, not {fraction}')
        npat, scan_shape, shape = self._scan_for('findSimilar', scan_shape)
        if reach is None:
            reach = 2 * scan_shape[1]
        if int(reach) < 1:
            raise ValueError(f'reach must be at least 1, not {reach}')
        m = _mask_like(mask, shape)
        ret, labels, corr = stem4d.stackSimilarSearch(m, float(threshold), int(seed),
                                                      float(fraction), int(reach), npat, npat)
        _check_scan_call(ret, 'Finding similar patterns')
        return labels.reshape(scan_shape), corr.reshape(scan_shape)

    def classifyPatterns(self, templates, mask=None, scan_shape=None):
        """
        Labels each pattern with the template it matches best: the highest correlation over the
        mask's pixels, as in :py:meth:`correlationMap`. With templates of known phases or
        orientations, the labels map them across the scan. This is a licensed feature,
        computed in emaps.

        :param templates: the templates, ``(n, rows, columns)``, or one ``(rows, columns)``.
        :type templates: numpy.ndarray
        :param mask: the pixels to compare, as in :py:meth:`correlationMap`.
        :type mask: numpy.ndarray, optional
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with, or one row.
        :type scan_shape: tuple of int, optional
        :return: ``(labels, correlation)``, both in the scan's shape: the best template's index,
            from 0, and its correlation. A pattern flat inside the mask gets -1 and 0.
        :rtype: tuple of numpy.ndarray
        :raise ValueError: if the templates or mask aren't the patterns' size.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, or without a valid
            license.
        """
        npat, scan_shape, shape = self._scan_for('classifyPatterns', scan_shape)
        t = np.asarray(templates)
        if t.ndim == 2:
            t = t[np.newaxis]
        if t.ndim != 3 or t.shape[1:] != shape or t.shape[0] < 1:
            raise ValueError(f'templates must be (n, {shape[0]}, {shape[1]}), not {t.shape}')
        t = np.ascontiguousarray(t, dtype=np.float32).ravel()
        if not np.all(np.isfinite(t)):
            raise ValueError('The templates must be finite')
        m = _mask_like(mask, shape)
        ret, labels, corr = stem4d.stackClassify(t, m, npat, npat)
        _check_scan_call(ret, 'Classifying the patterns')
        return labels.reshape(scan_shape), corr.reshape(scan_shape)

    def polarTransform(self, center=None, dtheta=1.0, pattern=None):
        """
        The polar transform of the scan's patterns about *center*, as
        :py:func:`~pyemaps.stackimg.polar_transform` makes it for one pattern: rows are radii
        in pixels, from 0 to the pattern's nearest edge, and columns angles in steps of
        *dtheta* degrees. This is a licensed feature, computed in emaps.

        Every pattern's transform together can be large: patterns x radii x angles floats.
        Pass *pattern* for one.

        :param center: the patterns' center, ``(column, row)`` in pixels; by default measured on
            the direct beam and printed (see :ref:`scan-calibration`).
        :type center: tuple of float, optional
        :param dtheta: the angle step, degrees.
        :type dtheta: float, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(patterns, radii, angles)``, or ``(radii, angles)`` for one pattern.
        :rtype: numpy.ndarray
        :raise ValueError: if *center*, *dtheta* or *pattern* is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, or without a valid
            license.
        """
        center = self._pattern_center('polarTransform', center)
        npat, _, shape = self._scan_for('polarTransform')
        ccol, crow = _polar_center(center)
        ret, nr, nt = stem4d.polarShape(shape[1], shape[0], ccol, crow, float(dtheta))
        if ret != 0:
            raise ValueError(f'center {center} must be inside the {shape[1]} x {shape[0]} '
                             f'patterns and dtheta in (0, 360], not {dtheta}')
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        out = _all_pages(lambda pg, olen: stem4d.stackPolarTransform(ccol, crow, float(dtheta),
                                                                     pg, olen),
                         page, count, nr * nt, 'The polar transform').reshape(count, nr, nt)
        return out if pattern is None else out[0]

    def cepstrum(self, kind='power', reference=None, size=256, fft_size=1024, blur=None,
                 floor=1.0, pattern=None):
        r"""
        The cepstra of the scan's patterns, for Cepstral STEM: a 4D-STEM method that images
        lattice distortions and the fluctuating part of the scattering potential from the
        electron diffuse scattering in nanodiffraction patterns. Its peaks sit at interatomic
        distances. This is a licensed feature, computed in emaps.

        Each pattern *I* becomes the magnitude of the Fourier transform of a function of it:

        - ``'power'``: the power cepstrum, ``|FT{w log I}|``;
        - ``'differential'``: the differential cepstrum, ``|FT{w log(I / I0)}|``, the power
          cepstrum less the reference pattern *I0*'s. It is about the Patterson function of
          the distortions: what differs from the average structure;
        - ``'patterson'``: the Patterson function, ``|FT{w I}|``.

        *w* is a window: a Gaussian of width *blur* times a Hann window, which takes the
        pattern smoothly to 0 at its edges. Intensities below *floor* are raised to it first,
        so the logarithm stays finite. The windowed pattern is padded with zeros to
        *fft_size* x *fft_size* and transformed, and the central *size* x *size* is kept: its
        center is the origin, and its pixels are ``1 / fft_size`` of the reciprocal pixel. With
        the camera constant *cc*, in pixels per 1/Å, a cepstral pixel is ``cc / fft_size`` Å.

        The method is described in Y.-T. Shao et al., "Cepstral scanning transmission electron
        microscopy imaging of severe lattice distortions", Ultramicroscopy (2021) 113252.

        For Cepstral STEM images, make a :py:class:`StackImage` of the cepstra with
        :py:meth:`from_array` and use its virtual detectors, such as
        :py:meth:`generateBDF`, on them. Every pattern's cepstrum together can be large:
        patterns x *size* x *size* floats. Pass *pattern* for one.

        :param kind: ``'power'``, ``'differential'`` or ``'patterson'``.
        :type kind: str, optional
        :param reference: the differential cepstrum's reference pattern, ``(rows, columns)``;
            by default the scan's average, :py:meth:`averagePattern`. Ignored by the other
            kinds.
        :type reference: numpy.ndarray, optional
        :param size: the side of each cepstrum, in pixels: even, and at most *fft_size*.
        :type size: int, optional
        :param fft_size: the side of the padded transform: at least the patterns' larger side,
            at most 8192, with prime factors of 7 or less, such as 512, 1024 or 2048. Larger
            samples the cepstrum more finely.
        :type fft_size: int, optional
        :param blur: the Gaussian's width, in pixels; by default 1.25 times half the patterns'
            width. 0 leaves the Gaussian out.
        :type blur: float, optional
        :param floor: the least intensity used, more than 0. The default, 1, suits
            intensities in detector counts; scale it for patterns in other units.
        :type floor: float, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(patterns, size, size)``, or ``(size, size)`` for one pattern.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        code = self._cepstrum_kind(kind)
        _need_routine('stackCepstrum', 'cepstrum')
        npat, _, shape = self._scan_for('cepstrum')
        size, fft_size, blur, floor = self._cepstrum_sizes(kind, size, fft_size, blur, floor, shape)
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        ref = self._cepstrum_reference(kind, reference, shape)
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        out = _all_pages(lambda pg, olen: stem4d.stackCepstrum(code, ref, fft_size, size, blur,
                                                               floor, pg, olen),
                         page, count, size * size, 'The cepstrum').reshape(count, size, size)
        return out if pattern is None else out[0]

    @staticmethod
    def _cepstrum_kind(kind):
        """emaps' number for a kind of cepstrum."""
        kinds = {'power': 0, 'differential': 1, 'patterson': 2}
        if kind not in kinds:
            raise ValueError(f"kind must be 'power', 'differential' or 'patterson', not {kind!r}")
        return kinds[kind]

    @staticmethod
    def _cepstrum_sizes(kind, size, fft_size, blur, floor, shape):
        """A cepstrum's (size, fft_size, blur, floor), checked, for patterns of *shape*."""
        size, fft_size = int(size), int(fft_size)
        if size < 2 or size % 2 or size > fft_size:
            raise ValueError(f'size must be even, from 2 to fft_size ({fft_size}), not {size}')
        if not max(shape) <= fft_size <= 8192 or not _small_factors(fft_size):
            raise ValueError(f'fft_size must be {max(shape)} to 8192 with prime factors of 7 '
                             f'or less, not {fft_size}')
        if blur is None:
            blur = 1.25 * shape[1] / 2
        if not (np.isfinite(blur) and blur >= 0):
            raise ValueError(f'blur must be 0 or more, not {blur}')
        if kind != 'patterson' and not (np.isfinite(floor) and floor > 0):
            raise ValueError(f'floor must be more than 0, not {floor}')
        return size, fft_size, float(blur), float(floor)

    def _cepstrum_reference(self, kind, reference, shape):
        """The differential cepstrum's reference pattern, by default the scan's average, as emaps
        takes it; the other kinds have none."""
        if kind != 'differential':
            return np.zeros(1, dtype=np.float32)
        return _pattern_like(self.averagePattern() if reference is None else reference, shape,
                             'The reference')

    @staticmethod
    def _cepstral_detectors(rads, center, mask, size):
        """The detectors of cepstralImage as weights, (detectors, size, size) in float32, and
        whether there is only one."""
        if (rads is None) == (mask is None):
            raise ValueError('Give either rads, for ring detectors, or mask')
        if mask is not None:
            if center is not None:
                raise ValueError('center is for the ring detectors of rads, not for a mask')
            det = np.asarray(mask)
            if det.ndim not in (2, 3) or det.shape[-2:] != (size, size) or len(det) < 1:
                raise ValueError(f'mask must be {size} x {size} like the cepstra, or several '
                                 f'such masks, not {"x".join(str(n) for n in det.shape)}')
            det = det.astype(np.float32)
            if not np.all(np.isfinite(det)):
                raise ValueError('mask must be finite')
            return det.reshape(-1, size, size), det.ndim == 2
        try:
            r = np.asarray(rads, dtype=np.float64)
        except (TypeError, ValueError):
            r = np.empty(0)
        if r.shape[-1:] != (2,) or r.ndim > 2 or r.size < 2:
            raise ValueError(f'rads must be a pair of radii in pixels, inner and outer, or a list '
                             f'of pairs, not {rads!r}')
        ccol, crow = (size / 2, size / 2) if center is None else _polar_center(center)
        edge = min(ccol, crow, size - 1 - ccol, size - 1 - crow)
        # distances and radii in single precision, as generateBDF compares them
        y, x = np.ogrid[:size, :size]
        dist = np.sqrt((y - crow) ** 2 + (x - ccol) ** 2).astype(np.float32)
        det = np.empty((r.size // 2, size, size), dtype=np.float32)
        for d, (inner, outer) in zip(det, r.reshape(-1, 2)):
            if not 0 <= inner < outer:
                raise ValueError(f'A ring needs 0 <= inner < outer, not {inner:g} and {outer:g}')
            if not outer <= edge:
                raise ValueError(f'The ring of outer radius {outer:g} about ({ccol:g}, {crow:g}) '
                                 f'must lie inside the {size} x {size} cepstra: use a larger '
                                 f'size, or a radius of {max(edge, 0):g} or less')
            d[...] = (dist >= np.float32(inner)) & (dist <= np.float32(outer))
            if not d.any():
                raise ValueError(f'The ring from {inner:g} to {outer:g} holds no pixels')
        return det, r.ndim == 1

    def cepstralImage(self, kind='power', rads=None, center=None, mask=None, reference=None,
                      size=256, fft_size=1024, blur=None, floor=1.0, scan_shape=None,
                      device='auto'):
        r"""
        Cepstral STEM images of the scan: at each scan point, the sum of its pattern's cepstrum
        over a virtual detector. A ring about the origin, a Cepstral annular dark field image,
        integrates the cepstra over a range of interatomic distances. This is a licensed
        feature, computed in emaps.

        The images are those of :py:meth:`cepstrum`'s cepstra, with the same parameters, but the
        cepstra themselves aren't kept or returned: only the part of each under a detector is
        computed. So it takes less time, and memory for the images only, where the cepstra of a
        256 x 256 scan take 16 GB at the default *size*. An NVIDIA GPU makes the images of large
        scans faster still. To choose the detectors, look at the cepstrum of one pattern, or a
        few, first.

        .. code-block:: python

            adf = scan.cepstralImage('differential', rads=(10, 40))
            shells = scan.cepstralImage('power', rads=[(10, 20), (20, 30), (30, 40)])

        :param kind: ``'power'``, ``'differential'`` or ``'patterson'``, as for
            :py:meth:`cepstrum`.
        :type kind: str, optional
        :param rads: a ring detector's inner and outer radius, in cepstral pixels, or a list of
            such pairs for several images at once. Pixels at both radii are included, as in
            :py:meth:`generateBDF`. An inner radius of 0 makes a disk. The rings must lie inside
            the cepstra.
        :type rads: tuple of float, or list of tuple
        :param center: the rings' center in the cepstra, ``(column, row)`` in pixels; by default
            the origin, ``(size / 2, size / 2)``.
        :type center: tuple of float, optional
        :param mask: the detector as an array, in place of *rads*: ``(size, size)`` weights that
            multiply the cepstrum before it is summed, such as ``True`` where the detector is
            and ``False`` elsewhere, or ``(images, size, size)`` for several images at once.
        :type mask: numpy.ndarray, optional
        :param reference: the differential cepstrum's reference pattern, by default the scan's
            average, as for :py:meth:`cepstrum`.
        :type reference: numpy.ndarray, optional
        :param size: the side of the cepstra, in pixels, which the detectors must fit in; as for
            :py:meth:`cepstrum`.
        :type size: int, optional
        :param fft_size: the side of the padded transform, as for :py:meth:`cepstrum`: a cepstral
            pixel is ``cc / fft_size`` Å.
        :type fft_size: int, optional
        :param blur: the window's Gaussian width, in pixels, as for :py:meth:`cepstrum`.
        :type blur: float, optional
        :param floor: the least intensity used, as for :py:meth:`cepstrum`.
        :type floor: float, optional
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with.
        :type scan_shape: tuple of int, optional
        :param device: where to make the images. ``'auto'`` uses the NVIDIA GPU when there is one
            that can, and the images would take more than about 2 seconds on the CPU; ``'cpu'``
            and ``'gpu'`` ask for one. The GPU needs the ``gpu`` extra (see :ref:`install_gpu`).
            Its images differ from the CPU's in the last digits only.
        :type device: str, optional
        :return: the image, ``(scan rows, scan columns)``, or ``(images, scan rows, scan
            columns)`` for a list of rings or several masks.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old,
            without a valid license, or if the GPU, asked for with ``device='gpu'``, can't make
            the images; the message says why.
        """
        code = self._cepstrum_kind(kind)
        if device not in ('auto', 'cpu', 'gpu'):
            raise ValueError(f"device must be 'auto', 'cpu' or 'gpu', not {device!r}")
        _need_routine('stackCepstrumImage', 'cepstralImage')
        npat, scan_shape, shape = self._scan_for('cepstralImage', scan_shape)
        size, fft_size, blur, floor = self._cepstrum_sizes(kind, size, fft_size, blur, floor, shape)
        det, single = self._cepstral_detectors(rads, center, mask, size)
        ref = self._cepstrum_reference(kind, reference, shape)
        ndet, det = len(det), det.ravel()
        out = np.empty((npat, ndet), dtype=np.float32)

        def sums(routine, start, stop, per_call):
            # the sums of patterns start to stop - 1, or False if the GPU can't do them
            for f, n in _parts(stop - start, ndet, min(per_call * ndet, _MAX_CALL_VALUES)):
                ret, part = routine(code, ref, fft_size, size, blur, floor, det, start + f,
                                    n * ndet)
                if ret == stem4d.STACK_GPU_FAILED:
                    return False
                _check_scan_call(ret, 'The Cepstral STEM image')
                out[start + f:start + f + n] = part.reshape(n, ndet)
            return True

        done, gpu = 0, device == 'gpu'
        if device == 'auto':
            import time
            done = min(npat, _CEPSTRA_TIMED)
            start = time.perf_counter()
            sums(stem4d.stackCepstrumImage, 0, done, done)
            gpu = (time.perf_counter() - start) * (npat - done) / done > _GPU_SECONDS
        # the GPU makes the whole image, so all of it comes from one device
        if gpu and sums(stem4d.stackCepstrumImageGPU, 0, npat, _CEPSTRA_PER_GPU_CALL):
            done = npat
        elif device == 'gpu':
            raise XDPImageError(f"The GPU can't make Cepstral STEM images: "
                                f'{stem4d.stackGpuMessage()}')
        sums(stem4d.stackCepstrumImage, done, npat, _CEPSTRA_PER_CALL)
        images = out.T.reshape(ndet, *scan_shape)
        return images[0].copy() if single else images.copy()

    def _known_scan_shape(self, npat):
        """The scan's shape if it is known and holds *npat* patterns, else None."""
        s = self._scan_shape
        if s is not None and len(s) == 2 and s[0] * s[1] == npat:
            return tuple(int(n) for n in s)
        return None

    def _one_pattern(self, p, npat, shape):
        """Pattern *p* of the loaded scan, as float32."""
        labels = np.full(npat, -1, dtype=np.int32)
        labels[p] = 0
        ret, out = stem4d.stackLabelAverage(labels, shape[0] * shape[1])
        _check_scan_call(ret, 'Reading a pattern')
        return out.reshape(shape)

    def findBeamCenters(self, center, radius, threshold=None, fraction=0.5, rmax=None,
                        pattern=None):
        """
        Where the central beam is in each pattern: the first step in undoing the descan, the
        drift of the beam across a 4D-STEM scan, with :py:meth:`centerPatterns` or
        :py:meth:`shiftPatterns`. The beam is the pixels inside a circle about *center* that
        are brighter than a threshold, and its position is their centroid. This is a licensed
        feature, computed in emaps.

        With *rmax*, the centroid is refined: it is taken again over the beam's pixels within
        *rmax* of the last one, until it moves less than 0.05 pixels. That leaves out bright
        pixels in the circle away from the beam, such as the edge of a diffracted disk.

        :param center: the circle's center, ``(column, row)`` in pixels: where the beam is on
            average, for example in :py:meth:`averagePattern`. ``None`` measures it there, and
            prints it (see :ref:`scan-calibration`).
        :type center: tuple of float or None
        :param radius: the circle's radius, in pixels: large enough to hold the beam wherever it
            drifts to, and small enough to leave out the diffracted disks. The circle must lie
            inside the patterns.
        :type radius: float
        :param threshold: the beam's least intensity, in the patterns' units. By default
            *fraction* of the brightest pixel in the circle, pattern by pattern.
        :type threshold: float, optional
        :param fraction: the threshold as a fraction of the brightest pixel in the circle, more
            than 0 and less than 1, when *threshold* isn't given.
        :type fraction: float, optional
        :param rmax: the radius, in pixels, to refine the centroid within; by default it isn't.
        :type rmax: float, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(patterns, 2)``: each beam's ``(column, row)`` in pixels, or ``(2,)`` for one
            pattern. NaN for a pattern with no pixel above the threshold in the circle.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackBeamCenters', 'findBeamCenters')
        center = self._pattern_center('findBeamCenters', center, moving=True)
        npat, _, shape = self._scan_for('findBeamCenters')
        ccol, crow = _polar_center(center)
        radius = float(radius)
        if not (radius >= 1 and ccol - radius >= 0 and crow - radius >= 0
                and ccol + radius <= shape[1] - 1 and crow + radius <= shape[0] - 1):
            raise ValueError(f'The circle of radius {radius:g} about {center} must lie inside '
                             f'the {shape[1]} x {shape[0]} patterns, with a radius of 1 or more')
        if threshold is None:
            relative, t = 1, float(fraction)
            if not 0 < t < 1:
                raise ValueError(f'fraction must be more than 0 and less than 1, not {fraction}')
        else:
            relative, t = 0, float(threshold)
            if not np.isfinite(t):
                raise ValueError(f'threshold must be a number, not {threshold}')
        rm = 0.0 if rmax is None else float(rmax)
        if rmax is not None and not (np.isfinite(rm) and rm > 0):
            raise ValueError(f'rmax must be more than 0, not {rmax}')
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        ret, out = stem4d.stackBeamCenters(ccol, crow, radius, t, relative, rm, page, 2 * count)
        _check_scan_call(ret, 'Finding the beam centers')
        out = out.reshape(count, 2)
        return out if pattern is None else out[0]

    def findShifts(self, reference=None, mask=None, max_shift=10, pattern=None):
        """
        The shift that lines each pattern up with a reference: for centring the patterns by
        their diffracted disks, for example when the central beam is saturated. Each shift is the
        whole-pixel one, up to *max_shift* each way, at which the shifted pattern correlates
        best with the reference over the mask's pixels, refined to a fraction of a pixel by a
        parabola through it and its neighbours. Pass the shifts to :py:meth:`shiftPatterns`.
        This is a licensed feature, computed in emaps.

        :param reference: the pattern to line up with, ``(rows, columns)``; by default the
            scan's first.
        :type reference: numpy.ndarray, optional
        :param mask: the pixels to compare: those above 0.5, or ``True``, such as circles over a
            few disks. By default all of them.
        :type mask: numpy.ndarray, optional
        :param max_shift: the largest shift tried each way, in pixels: 1 to a quarter of the
            patterns' smaller side. Before emaps 2.16.0, the time grows with its
            square.
        :type max_shift: int, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(patterns, 2)``: each pattern's ``(column, row)`` shift in pixels, which moves
            it onto the reference, or ``(2,)`` for one pattern. NaN for a pattern flat inside the
            mask.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range, or the reference is flat inside the
            mask.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackAlignShifts', 'findShifts')
        npat, _, shape = self._scan_for('findShifts')
        limit = min(shape) // 4
        max_shift = int(max_shift)
        if not 1 <= max_shift <= limit:
            raise ValueError(f'max_shift must be 1 to {limit}, a quarter of the patterns, not '
                             f'{max_shift}')
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        if reference is None:
            reference = self._one_pattern(0, npat, shape)
        ref = _pattern_like(reference, shape, 'The reference')
        m = _mask_like(mask, shape)
        keep = m > 0.5
        if np.ptp(ref[keep]) == 0:
            raise ValueError('The reference is flat inside the mask')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        ret, out = stem4d.stackAlignShifts(ref, m, max_shift, page, 2 * count)
        _check_scan_call(ret, 'Finding the shifts')
        out = out.reshape(count, 2)
        return out if pattern is None else out[0]

    def shiftPatterns(self, shifts, subpixel=True):
        """
        A new image with each pattern moved by its own shift: for undoing the descan with the
        shifts :py:meth:`findShifts` gives, or ones from :py:meth:`findBeamCenters`, perhaps
        smoothed first. Pixels moved off one edge come back on the opposite one. This is a
        licensed feature, computed in emaps.

        The new image holds every pattern as 32-bit floats, in memory or in a temporary file
        as :py:meth:`from_array` decides, with the scan's
        shape if it is known.

        :param shifts: each pattern's ``(column, row)`` shift in pixels, ``(patterns, 2)`` or in
            the scan's shape, ``(scan rows, scan columns, 2)``. A pattern with a NaN shift is
            left where it is.
        :type shifts: numpy.ndarray
        :param subpixel: ``True`` to shift by fractions of a pixel, by bilinear interpolation,
            which smooths the patterns slightly; ``False`` to round each shift to whole pixels,
            which keeps the pixel values.
        :type subpixel: bool, optional
        :return: the shifted patterns, ready for the analysis methods.
        :rtype: StackImage
        :raise ValueError: if there isn't a shift for each pattern, or one is larger than the
            patterns.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackShiftPatterns', 'shiftPatterns')
        npat, _, shape = self._scan_for('shiftPatterns')
        s = np.asarray(shifts, dtype=np.float64)
        if s.ndim < 2 or s.shape[-1] != 2 or s.size != 2 * npat:
            raise ValueError(f'shifts must hold a (column, row) shift for each of the {npat} '
                             f'patterns, not {"x".join(str(n) for n in s.shape) or "a scalar"}')
        s = s.reshape(npat, 2)
        big = 4 * max(shape)
        if np.any(np.isinf(s)) or np.any(np.abs(s[np.isfinite(s)]) > big):
            raise ValueError(f'The shifts must be at most {big} pixels')
        s = np.ascontiguousarray(s, dtype=np.float32).ravel()
        npix = shape[0] * shape[1]
        out = _scan_buffer((npat, *shape), np.float32)
        for first, count in _parts(npat, npix, _SCAN_PART_VALUES):
            ret, part = stem4d.stackShiftPatterns(s, int(bool(subpixel)), first, count,
                                                  count * npix)
            _check_scan_call(ret, 'Shifting the patterns')
            out[first:first + count] = part.reshape(count, *shape)
        shifted = StackImage._from_stack(out, self._known_scan_shape(npat))
        shifted._camera_constant = self._camera_constant
        return shifted

    def centerPatterns(self, center, radius, threshold=None, fraction=0.5, rmax=None,
                       subpixel=True):
        """
        A new image with the central beam moved to *center* in every pattern, undoing the
        descan: :py:meth:`findBeamCenters` finds each beam, and :py:meth:`shiftPatterns` moves
        it. This is a licensed feature, computed in emaps.

        Patterns whose beam isn't found are left where they are, with a warning. To look at
        the beam's drift, or smooth it, before shifting, call the two methods yourself.

        :param center: the circle's center, ``(column, row)`` in pixels, as in
            :py:meth:`findBeamCenters`, and where every beam is moved to.
        :type center: tuple of float or None
        :param radius: the circle's radius, in pixels, as in :py:meth:`findBeamCenters`.
        :type radius: float
        :param threshold: as in :py:meth:`findBeamCenters`.
        :type threshold: float, optional
        :param fraction: as in :py:meth:`findBeamCenters`.
        :type fraction: float, optional
        :param rmax: as in :py:meth:`findBeamCenters`.
        :type rmax: float, optional
        :param subpixel: as in :py:meth:`shiftPatterns`.
        :type subpixel: bool, optional
        :return: ``(centered, centers)``: the centered patterns, ready for the analysis
            methods, and the beam centers found, ``(patterns, 2)``.
        :rtype: tuple
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        center = self._pattern_center('centerPatterns', center, moving=True)
        centers = self.findBeamCenters(center, radius, threshold=threshold, fraction=fraction,
                                       rmax=rmax)
        missing = int(np.count_nonzero(np.isnan(centers[:, 0])))
        if missing:
            import warnings
            from .errors import PyemapsWarning
            warnings.warn(f'No beam was found in {missing} of the {len(centers)} patterns; they '
                          f'are left where they are', PyemapsWarning, stacklevel=2)
        shifts = np.asarray(_polar_center(center), dtype=np.float64) - centers
        return self.shiftPatterns(shifts, subpixel=subpixel), centers

    def averageNeighbors(self, size=3, scan_shape=None):
        """
        A new image with each pattern replaced by the mean of the patterns around it in the
        scan, in a *size* x *size* square: less noise, for a little less resolution in the
        scan. On the scan's edges the square holds fewer patterns. This is a licensed feature,
        computed in emaps.

        The new image holds every pattern as 32-bit floats, in memory or in a temporary file
        as :py:meth:`from_array` decides, with the scan's
        shape.

        :param size: the square's side, in patterns: odd, 3 to 15.
        :type size: int, optional
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with.
        :type scan_shape: tuple of int, optional
        :return: the averaged patterns, ready for the analysis methods.
        :rtype: StackImage
        :raise ValueError: if *size* is out of range, or the scan's shape isn't known.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackNeighborAverage', 'averageNeighbors')
        size = int(size)
        if size < 3 or size > 15 or size % 2 == 0:
            raise ValueError(f'size must be odd, 3 to 15, not {size}')
        npat, scan_shape, shape = self._scan_for('averageNeighbors', scan_shape)
        if scan_shape[0] == 1 and self._known_scan_shape(npat) is None:
            raise ValueError("averageNeighbors needs the scan's shape: pass scan_shape")
        npix = shape[0] * shape[1]
        out = _scan_buffer((npat, *shape), np.float32)
        for first, count in _parts(npat, npix, _SCAN_PART_VALUES):
            ret, part = stem4d.stackNeighborAverage(scan_shape[1], size, first, count,
                                                    count * npix)
            _check_scan_call(ret, 'Averaging the neighbors')
            out[first:first + count] = part.reshape(count, *shape)
        averaged = StackImage._from_stack(out, scan_shape)
        averaged._camera_constant = self._camera_constant
        return averaged

    def _fluctuation(self, what, center, rmin, nk, width, angle, band, mask, page, count,
                     shape):
        """stackFluctuation's (variances, means), each ``(count, nk)``, after the checks."""
        ccol, crow = _polar_center(center)
        if not (0 <= ccol <= shape[1] - 1 and 0 <= crow <= shape[0] - 1):
            raise ValueError(f'center {center} must lie inside the {shape[1]} x {shape[0]} '
                             f'patterns')
        if rmin + nk - 1 + width > shape[0] + shape[1]:
            raise ValueError(f'The rings must end within {shape[0] + shape[1]} pixels of the '
                             f'center')
        angle, band = float(angle), float(band)
        if not 0 <= angle < 45:
            raise ValueError(f'angle must be 0 to less than 45 degrees, not {angle:g}')
        if not (np.isfinite(band) and band >= 0):
            raise ValueError(f'band must be 0 or more, not {band:g}')
        m = (np.zeros(0, dtype=np.float32) if mask is None
             else _pattern_like(mask, shape, 'The mask'))
        ret, out = stem4d.stackFluctuation(ccol, crow, int(rmin), int(nk), int(width), angle,
                                           band, m, page, 2 * nk * count)
        _check_scan_call(ret, what)
        out = out.reshape(count, 2, nk)
        return out[:, 0], out[:, 1]

    @staticmethod
    def _rings(center, shape, width, rmin, rmax):
        """The rings' inner radii, rmin to rmax: by default to the pattern's nearest edge."""
        width = int(width)
        if width < 1:
            raise ValueError(f'width must be 1 or more, not {width}')
        rmin = int(rmin)
        if rmin < 0:
            raise ValueError(f'rmin must be 0 or more, not {rmin}')
        if rmax is None:
            ccol, crow = _polar_center(center)
            edge = min(ccol, crow, shape[1] - 1 - ccol, shape[0] - 1 - crow)
            rmax = int(np.floor(edge)) - width
        rmax = int(rmax)
        if rmax < rmin:
            raise ValueError(f'No rings of width {width} from rmin {rmin} to rmax {rmax}: the '
                             f'last ring must start at or after the first')
        return width, rmin, rmax - rmin + 1

    def fluctuationSpectra(self, center=None, width=1, rmin=0, rmax=None, angle=0.0, band=0.0,
                           mask=None, pattern=None):
        r"""
        The fluctuation spectrum of each pattern, for fluctuation electron microscopy (FEM):
        the normalized variance of the intensity in rings about *center*,

        .. math:: V(k) = \frac{\langle I^2 \rangle}{\langle I \rangle^2} - 1,

        with the means over the pixels of the ring ``k <= r < k + width``, and the mean
        intensity :math:`\langle I \rangle` there. The variance measures medium-range order:
        it peaks where many small ordered regions diffract strongly into the ring. This is a
        licensed feature, computed in emaps.

        :py:meth:`fluctuationSpectrum` averages the spectra over the scan, or part of it, and
        :py:meth:`fluctuationImage` maps one ring's variance.

        :param center: the patterns' center, ``(column, row)`` in pixels; by default measured on
            the direct beam and printed (see :ref:`scan-calibration`).
        :type center: tuple of float, optional
        :param width: each ring's width, in whole pixels.
        :type width: int, optional
        :param rmin: the first ring's inner radius, in pixels.
        :type rmin: int, optional
        :param rmax: the last ring's inner radius; by default the last ring ends at the
            pattern's nearest edge.
        :type rmax: int, optional
        :param angle: leaves out the pixels within *angle* degrees of the axes through the
            center (0, 90, 180 and 270 degrees), such as streaks along them; 0 keeps them.
        :type angle: float, optional
        :param band: leaves out the pixels within *band* pixels of the center's row or column;
            0 keeps them.
        :type band: float, optional
        :param mask: the pixels to use, a pattern of values above 0.5 (or ``True``), for
            example to leave out a beam stop; by default all of them.
        :type mask: numpy.ndarray, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(radii, variances, means)``: the rings' inner radii, ``(rings,)``, and the
            variances and mean intensities, ``(patterns, rings)``, or ``(rings,)`` for one
            pattern. NaN where a ring has no pixels, or its mean is 0.
        :rtype: tuple of numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackFluctuation', 'fluctuationSpectra')
        center = self._pattern_center('fluctuationSpectra', center)
        npat, _, shape = self._scan_for('fluctuationSpectra')
        width, rmin, nk = self._rings(center, shape, width, rmin, rmax)
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        var, mean = self._fluctuation('The fluctuation spectra', center, rmin, nk, width, angle,
                                      band, mask, page, count, shape)
        radii = np.arange(rmin, rmin + nk)
        return (radii, var, mean) if pattern is None else (radii, var[0], mean[0])

    def fluctuationSpectrum(self, center=None, width=1, rmin=0, rmax=None, angle=0.0, band=0.0,
                            mask=None, scan_mask=None):
        """
        The fluctuation spectrum of the scan: :py:meth:`fluctuationSpectra`'s variances and
        mean intensities averaged over the scan's patterns, or over those *scan_mask* picks,
        such as the points on one phase. This is a licensed feature, computed in emaps.

        The parameters are :py:meth:`fluctuationSpectra`'s, with *scan_mask* for *pattern*.

        :param scan_mask: the patterns to average, values above 0.5 (or ``True``), with the
            scan's shape or one value for each pattern; by default all of them.
        :type scan_mask: numpy.ndarray, optional
        :return: ``(radii, variance, mean)``, each ``(rings,)``. A pattern whose ring has no
            pixels, or a mean of 0, is left out of that ring's average; NaN where none is left.
        :rtype: tuple of numpy.ndarray
        :raise ValueError: if a parameter is out of range, or *scan_mask* picks no pattern.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackFluctuation', 'fluctuationSpectrum')
        center = self._pattern_center('fluctuationSpectrum', center)
        npat, _, shape = self._scan_for('fluctuationSpectrum')
        if scan_mask is None:
            pick = np.ones(npat, dtype=bool)
        else:
            sm = np.asarray(scan_mask, dtype=np.float64)
            if sm.size != npat:
                raise ValueError(f'scan_mask must have one value for each of the {npat} '
                                 f'patterns, not {sm.size}')
            pick = sm.ravel() > 0.5
            if not pick.any():
                raise ValueError('scan_mask picks no pattern')
        width, rmin, nk = self._rings(center, shape, width, rmin, rmax)
        var, mean = self._fluctuation('The fluctuation spectrum', center, rmin, nk, width,
                                      angle, band, mask, -1, npat, shape)
        radii = np.arange(rmin, rmin + nk)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)   # rings with no value: NaN
            return radii, np.nanmean(var[pick], axis=0), np.nanmean(mean[pick], axis=0)

    def fluctuationImage(self, center, inner, outer, angle=0.0, band=0.0, mask=None,
                         scan_shape=None):
        """
        A map of the fluctuation in one ring: at each scan point, the normalized variance of
        its pattern's intensity over the ring ``inner <= r < outer`` about *center*, as
        :py:meth:`fluctuationSpectra` defines it. Regions with more medium-range order of the
        spacing the ring picks are brighter. This is a licensed feature, computed in emaps.

        :param center: the patterns' center, ``(column, row)`` in pixels; ``None`` to measure it on
            the direct beam and print it (see :ref:`scan-calibration`).
        :type center: tuple of float or None
        :param inner: the ring's inner radius, in whole pixels.
        :type inner: int
        :param outer: the ring's outer radius, in whole pixels, more than *inner*.
        :type outer: int
        :param angle: as for :py:meth:`fluctuationSpectra`.
        :type angle: float, optional
        :param band: as for :py:meth:`fluctuationSpectra`.
        :type band: float, optional
        :param mask: as for :py:meth:`fluctuationSpectra`.
        :type mask: numpy.ndarray, optional
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with.
        :type scan_shape: tuple of int, optional
        :return: the variance at each scan point, ``(scan rows, scan columns)``; NaN where the
            ring has no pixels, or its mean is 0.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackFluctuation', 'fluctuationImage')
        center = self._pattern_center('fluctuationImage', center)
        npat, scan_shape, shape = self._scan_for('fluctuationImage', scan_shape)
        inner, outer = int(inner), int(outer)
        if not 0 <= inner < outer:
            raise ValueError(f'The ring needs 0 <= inner < outer, not {inner} and {outer}')
        var, _ = self._fluctuation('The fluctuation image', center, inner, 1, outer - inner,
                                   angle, band, mask, -1, npat, shape)
        return var[:, 0].reshape(scan_shape)

    def findDiskPositions(self, disks, pattern=None):
        """
        Where each of a few diffracted disks is in each pattern, for nanobeam strain mapping
        with :py:meth:`gVectorMaps`. A disk's position is the centroid of a square box about
        it, each pixel weighted by how far it rises above the mean of the box's border, so a
        flat background drops out. This is a licensed feature, computed in emaps.

        :param disks: each disk's ``((column, row), radius)`` in pixels: where it is on average,
            for example in :py:meth:`averagePattern`, and a radius large enough to hold it
            wherever it moves. Its box is the square of side twice the radius, rounded to whole
            pixels, and must lie inside the patterns. 1 to 64 disks.
        :type disks: list
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(patterns, disks, 2)``: each disk's ``(column, row)`` in pixels, or
            ``(disks, 2)`` for one pattern. NaN where no pixel in the box rises above its
            border.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackDiskPositions', 'findDiskPositions')
        npat, _, shape = self._scan_for('findDiskPositions')
        try:
            spec = [(*_polar_center(c), float(r)) for c, r in disks]
        except (TypeError, ValueError):
            raise ValueError('disks must be a list of ((column, row), radius)') from None
        if not 1 <= len(spec) <= 64:
            raise ValueError(f'Give 1 to 64 disks, not {len(spec)}')
        for k, (c, r, rad) in enumerate(spec):
            R = int(np.floor(rad + 0.5)) if np.isfinite(rad) else 0
            c0, r0 = int(np.floor(c + 0.5)) - R, int(np.floor(r + 0.5)) - R
            if not (rad >= 1 and c0 >= 0 and r0 >= 0 and c0 + 2 * R <= shape[1]
                    and r0 + 2 * R <= shape[0]):
                raise ValueError(f'Disk {k}\'s box, radius {rad:g} about ({c:g}, {r:g}), must '
                                 f'lie inside the {shape[1]} x {shape[0]} patterns, with a '
                                 f'radius of 1 or more')
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        flat = np.ascontiguousarray(np.array(spec, dtype=np.float32).ravel())
        ret, out = stem4d.stackDiskPositions(flat, page, 2 * len(spec) * count)
        _check_scan_call(ret, 'Finding the disks')
        out = out.reshape(count, len(spec), 2)
        return out if pattern is None else out[0]

    def gVectorMaps(self, disk, origin, scan_shape=None):
        """
        Maps of the diffraction vector *g* between two disks at each scan point, for nanobeam
        strain mapping: *g* is *disk*'s position less *origin*'s, usually the central beam's,
        as :py:meth:`findDiskPositions` finds them. A lattice spacing along *g* is
        ``1 / |g|``, so its strain against a reference region is ``|g_ref| / |g| - 1``. This is
        a licensed feature, computed in emaps.

        :param disk: the diffracted disk's ``((column, row), radius)``, as for
            :py:meth:`findDiskPositions`.
        :type disk: tuple
        :param origin: the reference disk's ``((column, row), radius)``, usually the central
            beam.
        :type origin: tuple
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with.
        :type scan_shape: tuple of int, optional
        :return: ``(g, length, angle)``: *g*'s ``(column, row)`` components in pixels,
            ``(scan rows, scan columns, 2)``; its length in pixels and its angle in degrees,
            -180 to 180 counterclockwise from the +column direction as the pattern is displayed
            (rows running down), each ``(scan rows, scan columns)``. NaN where a disk isn't
            found.
        :rtype: tuple of numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackDiskPositions', 'gVectorMaps')
        npat, scan_shape, _ = self._scan_for('gVectorMaps', scan_shape)
        pos = self.findDiskPositions([disk, origin])
        g = (pos[:, 0] - pos[:, 1]).reshape(*scan_shape, 2)
        length = np.hypot(g[..., 0], g[..., 1])
        angle = np.degrees(np.arctan2(-g[..., 1], g[..., 0]))
        return g, length, angle

    def fitRings(self, center, rings, threshold=None):
        """
        Fits the rings of the scan's mean pattern, :py:meth:`averagePattern`, to find their
        center and the lenses' distortion, as :py:func:`fit_rings` does for one pattern.
        :py:meth:`radialProfiles` corrects the distortion. This is a licensed feature,
        computed in emaps.

        :param center: the center to start from, ``(column, row)`` in pixels; ``None`` to measure
            it on the direct beam and print it (see :ref:`scan-calibration`).
        :type center: tuple of float or None
        :param rings: 1 to 16 rings: each a radius in pixels, or ``(radius, width)``, the window
            reaching *width* pixels either side of the radius (5 by default).
        :type rings: list
        :param threshold: the background; by default a straight line across each ray's window.
        :type threshold: float, optional
        :return: the fit.
        :rtype: RingFit
        :raise ValueError: if a parameter is out of range, or the fit fails.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('ringFit', 'fitRings')
        center = self._pattern_center('fitRings', center)
        return fit_rings(self.averagePattern(), center, rings, threshold)

    def radialProfiles(self, center=None, fit=None, rmax=None, mask=None, pattern=None):
        """
        The radial profile of each pattern: the mean of its pixels at each whole-pixel radius
        from the center, corrected for the lenses' distortion if a *fit* is given, as
        :py:func:`radial_profile` makes it for one pattern. Profiles across a scan show where
        the rings of a polycrystalline or amorphous material change. This is a licensed
        feature, computed in emaps.

        :param center: the patterns' center, ``(column, row)`` in pixels; by default the fit's
            or, without a *fit*, measured on the direct beam and printed
            (see :ref:`scan-calibration`).
        :type center: tuple of float, optional
        :param fit: the distortion to correct, from :py:meth:`fitRings` or
            :py:func:`fit_rings`; by default none.
        :type fit: RingFit, optional
        :param rmax: the last radius, pixels; by default the patterns' nearest edge.
        :type rmax: float, optional
        :param mask: the pixels to use, a pattern of values above 0.5 (or ``True``); by default
            all of them.
        :type mask: numpy.ndarray, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(radii, profiles)``: the radii 0 to *rmax* in whole pixels, and the mean
            intensity at each, ``(patterns, radii)``, or ``(radii,)`` for one pattern; NaN at a
            radius with no pixels.
        :rtype: tuple of numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackRadialProfile', 'radialProfiles')
        if fit is None:
            center = self._pattern_center('radialProfiles', center)
        npat, _, shape = self._scan_for('radialProfiles')
        ccol, crow, dist, m, nbin = _profile_args(center, fit, shape, rmax, mask)
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        ret, out = stem4d.stackRadialProfile(ccol, crow, dist, m, nbin, page, nbin * count)
        _check_scan_call(ret, 'The radial profiles')
        out = out.reshape(count, nbin)
        return np.arange(nbin), (out if pattern is None else out[0])

    def pixelCorrelation(self, image, scan_shape=None):
        """
        Where in the patterns an image of the scan's contrast comes from: the correlation
        coefficient, from -1 to 1, between *image* and each detector pixel's intensity across
        the scan, as a map in the patterns' shape. Given a dark-field or fluctuation image, or a
        map of grains, the map lights up the reflections or rings that make it bright, and
        shows dark where they make it dark. This is a licensed feature, computed in emaps.

        :param image: one value per scan point, in the scan's shape or flat, such as an image
            from :py:meth:`generateBDF` or :py:meth:`fluctuationImage`. Scan points where it is
            NaN are left out.
        :type image: numpy.ndarray
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with, or one row.
        :type scan_shape: tuple of int, optional
        :return: the map, ``(rows, columns)`` like a pattern. A pixel whose intensity doesn't
            change over the scan points kept scores 0.
        :rtype: numpy.ndarray
        :raise ValueError: if *image* doesn't hold one value per pattern, keeps fewer than two,
            or is flat.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackPixelCorrelation', 'pixelCorrelation')
        npat, _, shape = self._scan_for('pixelCorrelation', scan_shape)
        y = np.asarray(image, dtype=np.float64)
        if y.size != npat:
            raise ValueError(f'image has {y.size} values for {npat} patterns')
        y = y.ravel()
        keep = ~np.isnan(y)
        if not np.all(np.isfinite(y[keep])):
            raise ValueError('image must be finite, or NaN at the scan points to leave out')
        if np.count_nonzero(keep) < 2:
            raise ValueError('image must keep at least two scan points')
        if np.ptp(y[keep]) == 0:
            raise ValueError('image is flat over the scan points kept: it correlates with nothing')
        ret, out = stem4d.stackPixelCorrelation(np.ascontiguousarray(y, dtype=np.float32),
                                                shape[0] * shape[1])
        _check_scan_call(ret, 'The pixel correlation')
        return out.reshape(shape)

    def _symmetry_centers(self, centers, center, npat, count, pattern, shape):
        """The per-pattern centers as emaps takes them, and a center for the default rmax."""
        if centers is None:
            return np.zeros(0, dtype=np.float32), center
        c = np.asarray(centers, dtype=np.float64)
        if c.ndim == 1 and c.size == 2:
            c = c.reshape(1, 2)
        if c.shape == (npat, 2) and pattern is not None:
            c = c[int(pattern):int(pattern) + 1]
        if c.shape != (count, 2):
            raise ValueError(f'centers must be (patterns, 2), a (column, row) for each of the '
                             f'{count} patterns, not {c.shape}')
        if center is None:
            good = c[np.all(np.isfinite(c), axis=1)]
            if len(good) == 0:
                raise ValueError('centers has no finite center')
            center = tuple(np.median(good, axis=0))
        return np.ascontiguousarray(c.ravel(), dtype=np.float32), center

    def symmetryMaps(self, center=None, operations=(2,), rmin=0.0, rmax=None, mask=None,
                     centers=None, scan_shape=None, pattern=None):
        """
        Maps of how symmetric each pattern is under each of a list of rotations and mirrors:
        at each scan point, the correlation coefficient between the pattern and its image
        under the operation, as :py:func:`pattern_symmetry` scores one pattern. In a scan of
        convergent-beam patterns, the maps show where the crystal keeps the zone's symmetry,
        and where tilt, bending, strain or defects break it. This is a licensed feature,
        computed in emaps.

        :param center: the patterns' center, ``(column, row)`` in pixels; with *centers*, used
            only for the default *rmax*. By default measured on the direct beam and printed, unless
            *centers* are given (see :ref:`scan-calibration`).
        :type center: tuple of float, optional
        :param operations: as for :py:func:`pattern_symmetry`: n-fold rotations such as ``2``
            or ``4``, rotations by an angle such as ``'r90'``, or mirror lines such as
            ``'m45'``.
        :type operations: list, optional
        :param rmin: the inner radius, in pixels.
        :type rmin: float, optional
        :param rmax: the outer radius, in pixels; by default the nearest edge from *center*, or
            from the median of *centers*.
        :type rmax: float, optional
        :param mask: the pixels to use, a pattern of values above 0.5 (or ``True``); by default
            all of them.
        :type mask: numpy.ndarray, optional
        :param centers: each pattern's own center, ``(patterns, 2)``, such as
            :py:meth:`findBeamCenters` or :py:meth:`symmetryCenters` give; NaN gives NaN
            scores.
        :type centers: numpy.ndarray, optional
        :param scan_shape: ``(rows, columns)`` of the scan; by default the shape the scan was
            read with.
        :type scan_shape: tuple of int, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: the scores, ``(operations, scan rows, scan columns)``, or ``(operations,)``
            for one pattern; NaN where fewer than 16 pixels pair up, or the pixels are flat.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackSymmetry', 'symmetryMaps')
        if centers is None:
            center = self._pattern_center('symmetryMaps', center)
        npat, scan_shape, shape = self._scan_for('symmetryMaps', scan_shape)
        ops, labels = _symmetry_ops(operations)
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        cen, center = self._symmetry_centers(centers, center, npat, count, pattern, shape)
        ccol, crow, rmin, rmax, m = _symmetry_args(center, shape, rmin, rmax, mask)
        nop = len(labels)
        ret, out = stem4d.stackSymmetry(ccol, crow, cen, ops, rmin, rmax, m, page, nop * count)
        _check_scan_call(ret, 'The symmetry maps')
        out = out.reshape(count, nop)
        if pattern is not None:
            return out[0]
        return np.ascontiguousarray(out.T.reshape(nop, *scan_shape))

    def symmetryCenters(self, center=None, operations=(2,), rmin=0.0, rmax=None, mask=None,
                        search=5.0, centers=None, pattern=None):
        """
        The center about which each pattern is most symmetric under the operations, as
        :py:func:`symmetry_center` finds it for one pattern. With a 2-fold rotation, it is each
        pattern's center of Friedel symmetry: a way to follow the descan when the central
        beam is saturated or blocked, and *centers* for :py:meth:`symmetryMaps`. This is a
        licensed feature, computed in emaps.

        :param center: the center to start from, ``(column, row)`` in pixels; with *centers*,
            used only for the default *rmax*. By default measured on the direct beam and printed,
            unless *centers* are given (see :ref:`scan-calibration`).
        :type center: tuple of float, optional
        :param operations: as for :py:func:`pattern_symmetry`.
        :type operations: list, optional
        :param rmin: the inner radius, in pixels.
        :type rmin: float, optional
        :param rmax: the outer radius, in pixels; by default the nearest edge from *center*,
            or from the median of *centers*, less *search*.
        :type rmax: float, optional
        :param mask: as for :py:meth:`symmetryMaps`.
        :type mask: numpy.ndarray, optional
        :param search: how far from its start each pattern's search may go, in pixels.
        :type search: float, optional
        :param centers: each pattern's own start, ``(patterns, 2)``, such as
            :py:meth:`findBeamCenters` gives.
        :type centers: numpy.ndarray, optional
        :param pattern: one pattern's index, from 0, or ``None`` for all of them.
        :type pattern: int, optional
        :return: ``(patterns, 3)``: each pattern's center ``(column, row)`` and the operations'
            mean score there, or ``(3,)`` for one pattern; NaN where no score can be taken at
            the start.
        :rtype: numpy.ndarray
        :raise ValueError: if a parameter is out of range.
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackSymmetryCenter', 'symmetryCenters')
        if centers is None:
            center = self._pattern_center('symmetryCenters', center, moving=True)
        npat, _, shape = self._scan_for('symmetryCenters')
        ops, labels = _symmetry_ops(operations)
        s = _search_distance(search)
        if pattern is not None and not 0 <= int(pattern) < npat:
            raise ValueError(f'pattern must be 0 to {npat - 1}, not {pattern}')
        page = -1 if pattern is None else int(pattern)
        count = npat if pattern is None else 1
        cen, center = self._symmetry_centers(centers, center, npat, count, pattern, shape)
        if rmax is None:
            ccol, crow = _inside(center, shape)
            rmax = min(ccol, crow, shape[1] - 1 - ccol, shape[0] - 1 - crow) - s
        ccol, crow, rmin, rmax, m = _symmetry_args(center, shape, rmin, rmax, mask)
        ret, out = stem4d.stackSymmetryCenter(ccol, crow, cen, ops, rmin, rmax, m, s, page,
                                              3 * count)
        _check_scan_call(ret, 'The symmetry centers')
        out = out.reshape(count, 3)
        return out if pattern is None else out[0]

    def pca(self, n_components=10, mask=None, poisson=False, method='auto', seed=0,
            scan_shape=None):
        """
        Principal component analysis of the scan: the patterns along which the scan varies
        most, with maps of where each is, and the patterns rebuilt from the first few with
        their noise left out (:py:meth:`PCAResult.reconstruct`). Each pattern is a row of the
        data and each detector pixel used a variable; the data's mean pattern is taken off
        first. This is a licensed feature, computed in emaps with Intel MKL.

        With *poisson*, each value is first divided by the square root of its pattern's mean
        and its pixel's mean, which evens out counting noise, so that the components follow the
        structure rather than the brightest pixels (M. R. Keenan and P. G. Kotula, Surface and
        Interface Analysis 36 (2004) 203-212). Pixels whose mean is 0 or less, which can't
        be scaled, are then left out.

        :param n_components: how many components to return, 1 to 256, fewer than the patterns.
        :type n_components: int, optional
        :param mask: the detector pixels to use, a pattern of values above 0.5 (or ``True``),
            for example leaving out a saturated central beam; by default all of them.
        :type mask: numpy.ndarray, optional
        :param poisson: scale for counting noise.
        :type poisson: bool, optional
        :param method: ``'exact'``, from the matrix of the patterns, for up to 2048 patterns;
            ``'randomized'``, a randomized SVD (N. Halko, P.-G. Martinsson and J. A. Tropp,
            SIAM Review 53 (2011) 217-288), for any number; or ``'auto'``, exact up to 2048
            patterns and randomized beyond.
        :type method: str, optional
        :param seed: the randomized SVD's random seed.
        :type seed: int, optional
        :param scan_shape: ``(rows, columns)`` of the scan, for the score maps; by default the
            shape the scan was read with.
        :type scan_shape: tuple of int, optional
        :return: the analysis.
        :rtype: PCAResult
        :raise ValueError: if a parameter is out of range, or the analysis fails (the reason is
            printed).
        :raise ~pyemaps.errors.XDPImageError: if the scan can't be loaded, emaps is too old, or
            without a valid license.
        """
        _need_routine('stackPCA', 'pca')
        npat, scan_shape, shape = self._scan_for('pca', scan_shape)
        k = int(n_components)
        if not 1 <= k <= min(PCA_MAXCOMP, npat - 1):
            raise ValueError(f'n_components must be 1 to {min(PCA_MAXCOMP, npat - 1)}, not '
                             f'{n_components}')
        methods = {'auto': 0, 'exact': 1, 'randomized': 2}
        if method not in methods:
            raise ValueError(f"method must be 'auto', 'exact' or 'randomized', not {method!r}")
        if method == 'exact' and npat > PCA_EXACT_MAX:
            raise ValueError(f"method='exact' takes up to {PCA_EXACT_MAX} patterns; the scan has "
                             f"{npat}: use 'randomized'")
        m = _mask_like(mask, shape) if mask is not None else np.zeros(0, dtype=np.float32)
        npix = shape[0] * shape[1]
        olen = 2 + k + k * npat + npix + k * npix + npat + npix
        ret, out = stem4d.stackPCA(k, methods[method], int(bool(poisson)), m, int(seed), olen)
        if ret == -1:
            raise ValueError('The principal component analysis failed; the reason is printed '
                             'above')
        _check_scan_call(ret, 'The principal component analysis')
        return PCAResult(out, k, npat, scan_shape, shape, poisson)

    @staticmethod
    def convertImage(
                imgfn,
                nformat=E_RAW,
                ndtype = E_FLOAT,
                dim = (MIN_IMAGESIZE,
                        MIN_IMAGESIZE,
                        MIN_IMAGESTACK),
                noffset = 8,
                binning = 1,
                scan_roi = None,
                scan_shape = None,
                reader = None,
                dataset = None):
        """
        Convert a raw image file, a numpy image, or any image file
        :py:func:`~pyemaps.expimage.read_image` reads, to pyEMAPS' small-header format (``.im3``).

        The stem4d module needs auxiliary images, such as the masks for
        :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage`, in this format. See the sample
        ``convert_image.py``.

        :param imgfn: path of the image file, or with ``nformat=E_NPY``, the image as a 2-D
            numpy array.
        :type imgfn: str or numpy.ndarray
        :param nformat: the input format: ``E_RAW`` (the default), ``E_NPY``, or ``E_FILE`` for
            any format :py:func:`~pyemaps.expimage.read_image` reads, such as TIFF or EMD. ``E_FILE``
            converts every pattern of a stack, and needs no license.
        :type nformat: int, optional
        :param ndtype: the pixel data type of a raw file. Defaults to ``E_FLOAT``. See
            :py:attr:`~pyemaps.stackimg.StackImage.ndtype`.
        :type ndtype: int, optional
        :param dim: the dimensions ``(width, height, stacks)`` of a raw file. Defaults to
            ``(100, 100, 1)``.
        :type dim: tuple of int, optional
        :param noffset: where the pixel data starts in a raw file, in bytes. Defaults to 8.
        :type noffset: int, optional
        :param binning: with ``E_FILE``, average *binning* x *binning* pixel blocks into one.
        :type binning: int, optional
        :param scan_roi: with ``E_FILE``, the part of the scan to convert:
            ``(row, column, rows, columns)``, or ``(first, count)`` for a series.
        :type scan_roi: tuple of int, optional
        :param scan_shape: with ``E_FILE``, the scan shape of a stack whose file doesn't record
            it; see :py:func:`~pyemaps.expimage.read_image`.
        :type scan_shape: tuple of int, optional
        :param reader: with ``E_FILE``, the reader to use; see
            :py:func:`~pyemaps.expimage.read_image`.
        :type reader: str, optional
        :param dataset: with ``E_FILE``, for an EMD file with several images, the one to convert.
        :type dataset: int or str, optional
        :return: the path of the converted file.
        :rtype: str
        :raise ValueError: if *nformat* isn't ``E_RAW``, ``E_NPY`` or ``E_FILE``, the file name
            is invalid, or the numpy image isn't a numpy array.
        :raise FileNotFoundError: if the file isn't found.
        :raise ~pyemaps.errors.XDPImageError: if the image can't be loaded or saved, or with
            ``E_FILE``, if the file can't be read or its patterns are the wrong size for the
            4D-STEM features.

        A file name without a folder is looked for in the folder set by the ``PYEMAPS_DATA``
        environment variable, or else in the current working directory.

        The output is saved in a ``sh_converted`` folder next to the input file, with the same name
        and the extension ``.im3``. A numpy image is saved in a ``sh_converted`` folder in the
        ``PYEMAPS_DATA`` folder, or else in the current working directory, named
        ``numpy_image_`` followed by the date and time. That folder must be writable.
        """
        import os

        if nformat != E_RAW and nformat != E_NPY and nformat != E_FILE:
            raise ValueError('pyEMAPS converts raw and numpy images, and image files read_image '
                             'reads, to its small-header format.')

        oExt = '.im3'

        if nformat == E_NPY:
            if not isinstance(imgfn, np.ndarray):
                raise ValueError('A numpy image must be given as a numpy array')

            idir = os.environ.get('PYEMAPS_DATA') or os.getcwd()
            iname = "numpy_image_" + _getDateTimeString()
            source = 'numpy image'
            img = StackImage('', nformat=E_NPY)
            img.data = imgfn

        else:
            if not isinstance(imgfn, str) or not imgfn:
                raise ValueError("Input image file error!")

            # first, split the image path
            idir, ifile = os.path.split(imgfn)

            if not ifile:
                raise ValueError("Input image file error!")

            if not idir:
                idir = os.environ.get('PYEMAPS_DATA') or os.getcwd()

            imgFile = os.path.join(idir, ifile)
            if not os.path.exists(imgFile):
                raise FileNotFoundError("Input image file not found!")

            iname, inxt = os.path.splitext(ifile)

            if not iname or not inxt:
                raise ValueError('Input file name error!')

            source = f'image file {imgFile}'
            if nformat != E_FILE:
                img = StackImage(imgFile,
                                nformat=nformat,
                                ndtype = ndtype,
                                dim = dim,
                                noffset = noffset)

        odir = os.path.join(idir, 'sh_converted')

        if nformat == E_FILE:
            # read and write in Python: every pattern, no backend, no license
            from .expimage import read_image, write_im3
            try:
                rimg = read_image(imgFile, reader=reader, binning=binning, scan_roi=scan_roi,
                                  scan_shape=scan_shape, dataset=dataset)
            except ValueError as e:
                raise XDPImageError(str(e)) from e
            _check_stem4d_size(rimg)
            os.makedirs(odir, exist_ok=True)
            oImageFn = os.path.join(odir, f"{iname}{oExt}")
            try:
                write_im3(oImageFn, rimg.data)
            except OSError as e:
                raise XDPImageError(f'Error saving the {source} as {oImageFn}: {e}') from e
            print(f"The {source} ({rimg.npatterns} pattern(s) of {rimg.pattern_shape[1]} x "
                  f"{rimg.pattern_shape[0]}) was converted to pyEMAPS image format and saved as "
                  f"{oImageFn}")
            return oImageFn

        os.makedirs(odir, exist_ok=True)
        oImageFn = os.path.join(odir, f"{iname}{oExt}")

        try:
            img.loadImage()
            ret = stem4d.saveImage(oImageFn)
        except XDPImageError:
            raise
        except Exception as e:
            raise XDPImageError(f'Error converting the {source} to pyEMAPS image format: {e}') from e

        if ret != 0:
            raise XDPImageError(f'Error saving the {source} as {oImageFn}')

        print(f"The {source} was successfully converted to pyEMAPS image format and saved as {oImageFn}")
        return oImageFn
