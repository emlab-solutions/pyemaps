# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
4D-STEM (stem4d) checks for full builds: image loading, dpgen and indexing.

    python run_stem4d.py -bc     # run every check, compare indexing with the baseline
    python run_stem4d.py -bg     # regenerate the indexing baseline (only when a change is intended)

-bc exits 1 if any check fails, 0 if all pass. A free build has no stem4d, so the script
says so and exits 0.

What it checks:
- image loading: numpy images of every supported dtype, shape and memory layout load
  through StackImage(nformat=E_NPY) and read back from the backend pixel for pixel;
  invalid images raise XDPImageError (pyemaps#89). Small-header (.im3) files with several
  stacks, 16-bit integer and float32, read back pixel for pixel, every stack, both one stack
  at a time and with all stacks loaded. emaps 2.0.0 and earlier read 16-bit pixels as
  32-bit, and crash loading one stack; fixed in the next emaps release.
- dpgen: generating the Aluminium diffraction pattern database succeeds.
- indexing: al.img indexed from its file and from numpy (float32, float64, Fortran
  order) gives the same result lines, and those match baseline/stem4d/al_index.txt
  (pyemaps#87).
- license: on a full build, importing pyemaps.stem4d succeeds.
- TIFF files (tiffdata/, written by tifffile): al.tif opened with StackImage.from_file indexes
  like al.img; a 6 x 5 scan gives the same bright field image from its .im3 and its TIFF (scan
  width from the file); and a TIFF mask converted by convertImage(E_FILE) gives the same
  masked image as an .im3 mask.
- orientation map: StackImage.mapOrientation on a 2 x 3 scan of four synthetic Aluminium
  patterns at known orientations (zones [111], [112], [114], [012], made from the crystal
  lattice, not the database), al.img and a blank pattern. The synthetic ones must come back
  within 1 degree of their orientation, al.img within 0.5 degrees of the baseline, and with
  the same result as indexImage (the baseline) when searched as it is, the blank one
  unindexed, and nothing printed for each pattern.
- tilted patterns: synthetic Aluminium patterns 2 to 4 degrees off their zone axes come back within
  1.5 degrees of their orientation, with no allowance for a turn, in both of the orientation region's
  mirror halves; the spots drawn for a match and their indices agree with its orientation. The
  zone axis patterns above can't test that: a turn of 180 degrees about the beam leaves them alike.
  With emaps 2.16.0 or earlier, which matches one half only, the other half is skipped.
- grouped: mapOrientation's group option finds the grains of a noisy synthetic scan, gives every
  pattern of a grain the result of indexing the grain's average, and indexes a pattern unlike the
  others on its own, exactly as without the option; the same from a file, from memory and in small
  batches, and with the groups given as labels.
- explained: the share of the found peaks' intensity a match indexes agrees with the engine's own
  peak list, on al.img and on two overlapping grains, and indexing the same peaks again leaves no
  marks from the first match. emaps 2.15.0 and earlier don't have it, so the check is skipped there.
- remove_beam: in noisy Aluminium patterns, the spots on the direct beam's shoulder are found with
  the beam's background out, and missed without; the peaks are those of the pattern less the same
  background worked out with NumPy; a pattern with the beam blocked is searched as before; and the
  orientations come out right. Skipped on emaps 2.15.0 and earlier.
- near_best: noisy Aluminium [012] patterns, whose bright row of spots several orientations match
  alike, come out right by the peaks explained, with a reliability index of 0, and wrong by the
  best score alone; [111] and al.img don't change. Skipped on emaps 2.15.0 and earlier.
- phase map: StackImage.mapPhases on a 3 x 3 scan of synthetic Aluminium and Copper
  patterns (both FCC, 4.05 and 3.61 A) and a blank one, against both phases' databases: at
  least 3 in 4 of the Al and Cu patterns decided, every decided one right, the blank one without
  a phase, nothing printed for each pattern, and PhaseMap save and load agreeing. Without a
  license (LOCALAPPDATA and PROGRAMDATA at an empty folder), phaseMapBegin returns the
  no-license code.
- only the phases: mapPhases with orientations=False gives, bit for bit, the full run's phases and
  spacing scores at several settings, from one peak search per pattern and no indexing; it has no
  orientations and says so when asked for them; decide, save and load work on it, and stopping it
  keeps the patterns done.
- measured center: every other function that takes a pattern center gives the same result, bit for
  bit, without one as with the measured one given, prints it, and stops on patterns without a
  direct beam and, where one center must fit the whole scan, on a beam that moves.
- calibration: without cc and img_center, mapPhases, mapOrientation and indexImage use the file's camera
  constant and the center measured on the scan, print both, and give the same map, bit for bit, as
  with those values given, without loading the whole scan; they stop, saying why, on a scan without a calibration, one whose beam
  moves (until centerPatterns has centered it), and al.img, with two spots as bright.
- peak width: without sigma, the same three measure the diffraction spots, print it and give the
  same map or index, bit for bit, as with that value given; without spots, they stop and say what
  to give.
- rmax and database reach: al.img indexes the same with rmax=None and with the automatic
  radius given explicitly (on an emaps without rmax, setting it says a newer emaps is needed);
  rmax must exceed rmin; no reach warning for al.img with its database, a warning when the
  camera constant makes the pattern reach beyond the database's reflections.
- filter_threshold: on a scan of synthetic aluminium patterns and wrong-lattice FCC patterns, 0
  (the default) maps the same as a count of every database pattern and as twice that count, and
  on the aluminium patterns as a cutoff of 0.05, which they all pass; a cutoff of 0.1 must
  differ for some wrong-lattice pattern. emaps 2.14.0 and earlier took 0 as a cutoff of 0.1
  and failed counts above the database size, so the check is skipped there.
- rmin: the peak search leaves out the spots within rmin of the center, and finds those beyond
  it, in every direction. emaps 2.15.0 and earlier had the circle half a search kernel off,
  toward the pattern's top left, so the check is skipped there.

Each case runs in its own process, so a crash in the native code fails that case instead
of the whole run. indexImage always shows its plots; the indexing cases draw them off screen,
so the run needs no windows closed and can run unattended.
'''
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALIMG = HERE.parent / 'samples' / 'stem4d' / 'al.img'
BASELINE = HERE / 'baseline' / 'stem4d' / 'al_index.txt'

# Indexing parameters for al.img, as in the pyemaps 4D-STEM samples.
INDEX_PARAMS = dict(cc=29.0, sigma=3.0, img_center=(99.923, 99.919), rmin=10,
                    search_box=10.0, scaling_option=(1, 2), filter_threshold=0.0,
                    peak_threshold=0.8)
# The stored baseline is of the pattern searched as it is, with the direct beam in.
BASELINE_PARAMS = dict(INDEX_PARAMS, remove_beam=False)

# name: (shape, dtype, layout); layout C, F (Fortran order) or T (transposed view)
LOAD_CASES = {
    'square_f32':     ((128, 128), 'float32', 'C'),
    'wide_f32':       ((120, 300), 'float32', 'C'),
    'tall_f32':       ((300, 120), 'float32', 'C'),
    'square_f64':     ((128, 128), 'float64', 'C'),
    'square_u8':      ((128, 128), 'uint8',   'C'),
    'square_u16':     ((128, 128), 'uint16',  'C'),
    'square_u32':     ((128, 128), 'uint32',  'C'),
    'square_i32':     ((128, 128), 'int32',   'C'),
    'square_i64':     ((128, 128), 'int64',   'C'),
    'square_bool':    ((128, 128), 'bool',    'C'),
    'fortran_f32':    ((120, 300), 'float32', 'F'),
    'transposed_f32': ((300, 120), 'float32', 'T'),
    'tall_f64':       ((300, 120), 'float64', 'C'),
    'transposed_f64': ((300, 120), 'float64', 'T'),
}
# Invalid images, which must raise XDPImageError.
ERROR_CASES = ['err_complex', 'err_1d', 'err_small', 'err_list']
# Small-header files with several stacks. name: (dtype, rmode); rmode 1 (EL_ONE) loads one
# stack at a time, rmode 2 (EL_MORE) all of them.
SH_CASES = {
    'sh_int16_one':   ('int16',   1),
    'sh_int16_all':   ('int16',   2),
    'sh_float32_one': ('float32', 1),
    'sh_float32_all': ('float32', 2),
}
SH_DIMS = (128, 120, 3)          # width, height, stacks
SH_TYPES = {'int16': 11, 'float32': 12}   # header data type: 10 + E_INT or E_FLOAT, multi-stack
INDEX_MODES = ['file', 'npy32', 'npy64', 'npyF', 'tif']
TIFFDATA = HERE / 'tiffdata'
# Synthetic orientation map patterns: zone axis and in-plane angle (degrees)
MAP_ZONES = [((1, 1, 1), 17.0), ((1, 1, 2), 141.0), ((1, 1, 4), 233.0), ((0, 1, 2), 302.0)]


def make_image(shape, dtype, layout):
    import numpy as np
    rng = np.random.default_rng(18)
    base = shape if layout != 'T' else shape[::-1]
    a = (rng.random(base) * 200).astype(dtype)
    if layout == 'F':
        a = np.asfortranarray(a)
    elif layout == 'T':
        a = a.T
    return a


# ------------------------------------------------------------------ child cases

def case_load(name):
    import numpy as np
    from pyemaps import StackImage, E_NPY

    a = make_image(*LOAD_CASES[name])
    si = StackImage(None, nformat=E_NPY)
    si.data = a
    si.loadImage()
    ncol, nrow, _ = si.dim
    back = np.array(si.data, dtype=np.float64)
    if (nrow, ncol) != a.shape or back.size != a.size:
        print(f'RESULT FAIL dims {nrow}x{ncol}, expected {a.shape[0]}x{a.shape[1]}')
        return
    expected = a.astype(np.float32).astype(np.float64)
    ndiff = int(np.count_nonzero(back.reshape(nrow, ncol) != expected))
    print(f'RESULT {"PASS" if ndiff == 0 else "FAIL"} {nrow}x{ncol}, {ndiff} pixels differ')


def case_error(name):
    import numpy as np
    from pyemaps import StackImage, XDPImageError, E_NPY

    si = StackImage(None, nformat=E_NPY)
    try:
        if name == 'err_complex':
            si.data = np.zeros((128, 128), dtype=np.complex64)
        elif name == 'err_1d':
            si.data = np.zeros(16384, dtype=np.float32)
        elif name == 'err_small':
            si.data = np.zeros((50, 50), dtype=np.float32)
        elif name == 'err_list':
            si.data = [[1.0] * 128] * 128
        si.loadImage()
    except XDPImageError as e:
        print(f'RESULT PASS XDPImageError: {e.message}')
        return
    except Exception as e:
        print(f'RESULT FAIL raised {type(e).__name__}, not XDPImageError: {e}')
        return
    print('RESULT FAIL no error raised')


def make_sh_file(path, dtype):
    '''
    Write a small-header file with SH_DIMS stacks of *dtype* pixels: an 8-byte header of four
    little-endian shorts (width, height, stacks, data type), then the stacks, row by row.
    Returns the stacks as an array.
    '''
    import numpy as np
    width, height, nstacks = SH_DIMS
    rng = np.random.default_rng(23)
    stacks = (rng.random((nstacks, height, width)) * 2000 - 500).astype(dtype)
    with open(path, 'wb') as f:
        f.write(np.array([width, height, nstacks, SH_TYPES[dtype]], dtype='<i2').tobytes())
        f.write(stacks.astype(np.dtype(dtype).newbyteorder('<')).tobytes())
    return stacks


def case_sh(name):
    import tempfile
    import numpy as np
    from pyemaps import StackImage

    dtype, rmode = SH_CASES[name]
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, f'{name}.im3')
        stacks = make_sh_file(path, dtype)
        bad = []
        for i, expected in enumerate(stacks, start=1):
            si = StackImage(path)
            si.loadImage(rmode=rmode, stack=i)
            back = np.array(si.data, dtype=np.float64)
            if not np.array_equal(back, expected.astype(np.float64).ravel()):
                bad.append(i)
        ncol, nrow, nl = si.dim
    if (ncol, nrow, nl) != SH_DIMS:
        print(f'RESULT FAIL dims {(ncol, nrow, nl)}, expected {SH_DIMS}')
    elif bad:
        print(f'RESULT FAIL stacks {bad} of {len(stacks)} differ from the file')
    else:
        print(f'RESULT PASS {len(stacks)} stacks of {nrow}x{ncol} {dtype} read back exactly')


def headless_plots():
    '''
    Draw plots off screen. indexImage always shows its plots, and pyemaps' display.py
    selects TkAgg on Windows when it's imported, so each plot opened a window that had to
    be closed by hand. Switch to Agg after that import, and make plt.show close the figures.
    '''
    import pyemaps.display  # noqa: F401  (selects TkAgg on Windows)
    import matplotlib.pyplot as plt
    plt.switch_backend('Agg')
    plt.show = lambda *args, **kwargs: plt.close('all')


def case_index(mode, dbfn, npyfile):
    import numpy as np
    from pyemaps import StackImage, E_NPY

    headless_plots()

    if mode == 'file':
        si = StackImage(str(ALIMG))
    elif mode == 'tif':
        si = StackImage.from_file(TIFFDATA / 'al.tif')
    else:
        arr = np.load(npyfile)
        if mode == 'npy64':
            arr = arr.astype(np.float64)
        elif mode == 'npyF':
            arr = np.asfortranarray(arr)
        si = StackImage(None, nformat=E_NPY)
        si.data = arr
    sys.stdout.flush()
    ret = si.indexImage(dbfn, **BASELINE_PARAMS)
    sys.stdout.flush()
    print(f'INDEXRET {ret}', flush=True)
    if mode == 'file':
        # Save the loaded pixels for the numpy runs.
        ncol, nrow, _ = si.dim
        np.save(npyfile, np.array(si.data, dtype=np.float32).reshape(nrow, ncol))


# ------------------------------------------------------------------ parent

def case_files(tmp):
    '''Bright field and masked images from a TIFF scan and its .im3, and a converted mask.'''
    import numpy as np
    from pyemaps import StackImage, E_FILE, write_im3

    expected = np.load(TIFFDATA / 'expected.npz')
    flat = expected['stem4d_scan']                           # 30 patterns: a 6 x 5 scan
    im3 = os.path.join(tmp, 'scan.im3')
    write_im3(im3, flat)
    tif = str(TIFFDATA / 'stem4d_scan.tif')

    bdf = dict(center=(64.0, 60.0), rads=(0.0, 12.0))
    _, ref = StackImage(im3).generateBDF(scol=5, **bdf)
    ref = np.array(ref)
    _, from_tif = StackImage.from_file(tif).generateBDF(**bdf)       # scol from the file
    bad = [] if np.array_equal(np.array(from_tif), ref) else ['bright field']

    mask_im3 = os.path.join(tmp, 'mask.im3')
    write_im3(mask_im3, expected['stem4d_mask'][0])
    mask_tif = os.path.join(tmp, 'mask.tif')
    with open(TIFFDATA / 'stem4d_mask.tif', 'rb') as src, open(mask_tif, 'wb') as dst:
        dst.write(src.read())
    converted = StackImage.convertImage(mask_tif, nformat=E_FILE)
    _, m1 = StackImage(im3).generateMaskedImage(mask_im3, scancol=5)
    _, m2 = StackImage(im3).generateMaskedImage(converted, scancol=5)
    if m1 is None or not np.array_equal(np.array(m1), np.array(m2)):
        bad.append('mask')
    if bad:
        print(f'RESULT FAIL differs from the .im3 results: {bad}')
    else:
        print(f'RESULT PASS bright field from .im3 and TIFF identical ({ref.size} pixels, '
              f'sum {ref.sum():.6g}); TIFF mask converted, masked image identical')


def synth_pattern(U, recip, size=200, cc=29.0, center=(99.923, 99.919), sigma=3.0):
    '''
    A kinematic FCC spot pattern for orientation U (crystal frame to the image frame: column,
    row, beam), 200 kV, with reflections near the Ewald sphere. *recip* has a*, b*, c* as rows.
    '''
    import numpy as np
    h = np.arange(-8, 9)
    H = np.array(np.meshgrid(h, h, h, indexing='ij')).reshape(3, -1).T
    odd = (H % 2).sum(1)
    H = H[((odd == 0) | (odd == 3)) & np.any(H != 0, axis=1)]      # FCC reflections
    g = H @ recip @ U.T
    gl = np.linalg.norm(g, axis=1)
    k, sg_tol = 1 / 0.0251, 0.02
    s = -(2 * k * g[:, 2] + gl ** 2) / (2 * k)                      # excitation error
    keep = (gl < 1.6) & (np.abs(s) < sg_tol)
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    img = 3.0 * np.exp(-((xx - center[0]) ** 2 + (yy - center[1]) ** 2) / (2 * (2 * sigma) ** 2))
    for (gx, gy, _), gg, ss in zip(g[keep], gl[keep], s[keep]):
        amp = np.exp(-0.6 * gg ** 2) * np.exp(-(ss / (sg_tol / 2)) ** 2)
        img += amp * np.exp(-((xx - center[0] - cc * gx) ** 2 + (yy - center[1] - cc * gy) ** 2)
                            / (2 * sigma ** 2))
    return (img * 1000).astype(np.float32)


def zone_orientation(zone, angle, basis):
    '''The orientation with the beam along *zone* [uvw], turned *angle* degrees about it.'''
    import numpy as np
    b = np.asarray(zone, float) @ basis
    b /= np.linalg.norm(b)
    x = np.cross(b, [0.3, 0.5, 0.8])
    x /= np.linalg.norm(x)
    y = np.cross(b, x)
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    return np.array([c * x + s * y, -s * x + c * y, b])


def cubic_misorientation(U1, U2, turn=True):
    '''
    Smallest rotation angle (degrees) between two orientations, over the cubic rotations and,
    with *turn*, a 180 degree turn about the beam: it leaves a pattern with a zone axis along the
    beam as it is. A tilted pattern does change, so test those with turn=False.
    '''
    import itertools
    import numpy as np
    best = 180.0
    for p in itertools.permutations(range(3)):
        for sg in itertools.product([1, -1], repeat=3):
            S = np.zeros((3, 3))
            S[range(3), p] = sg
            if np.linalg.det(S) < 0:
                continue
            for E in (np.eye(3), np.diag([-1.0, -1.0, 1.0]))[:2 if turn else 1]:
                M = E @ U1 @ S @ U2.T
                best = min(best, np.degrees(np.arccos(np.clip((np.trace(M) - 1) / 2, -1, 1))))
    return best


def case_orientmap(dbfn, tmp):
    '''Orientation map of synthetic patterns, al.img and a blank pattern.'''
    import numpy as np
    from pyemaps import StackImage, write_im3, OM_INDEXED, OM_FEW_PEAKS, OM_FAILED
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d

    headless_plots()
    if not hasattr(stem4d, 'getIndexResult'):
        print('RESULT FAIL this emaps has no orientation mapping (getIndexResult)')
        return
    StackImage.loadDPDB(dbfn)
    ret, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)

    al = StackImage(str(ALIMG))
    al.loadImage()
    alimg = np.array(al.data, dtype=np.float32).reshape(200, 200)
    truth = [zone_orientation(z, a, A) for z, a in MAP_ZONES]
    patterns = [synth_pattern(U, B) for U in truth] + [alimg, np.zeros((200, 200), np.float32)]
    scan = os.path.join(tmp, 'map_scan.im3')
    write_im3(scan, np.array(patterns))

    sys.stdout.flush()
    m = StackImage(scan).mapOrientation(dbfn, scan_shape=(2, 3), progress=False, **INDEX_PARAMS)
    # al.img searched as it is, as for the baseline
    base = StackImage(str(ALIMG)).mapOrientation(dbfn, progress=False, **BASELINE_PARAMS)
    sys.stdout.flush()
    print(m)

    def flat(a):
        return a.reshape((-1,) + a.shape[2:])

    status, U = flat(m.status), flat(m.orientation)
    has_near_best = backend_has_near_best()
    bad = []
    for i, (zone, angle) in enumerate(MAP_ZONES):
        if status[i] != OM_INDEXED:
            bad.append(f'{zone} not indexed (status {status[i]})')
            continue
        mis = cubic_misorientation(truth[i], U[i])
        print(f'MAP {zone}: misorientation {mis:.3f} deg, reliability {flat(m.rindex)[i]:.2f}, '
              f'{flat(m.nindexed)[i]} indexed')
        # [012]: a bright row of spots, so other orientations about it score a little higher; the
        # right one is taken for the peaks it explains, with a reliability index of 0 (near_best),
        # and is reliable by its lead with an emaps that gives it
        ok = flat(m.reliable())[i]
        if zone == (0, 1, 2) and has_near_best:
            ok = flat(m.rindex)[i] == 0 and (ok or not backend_has_lead())
        if mis > 1.0 or not ok:
            bad.append(f'{zone}: {mis:.2f} deg, reliability {flat(m.rindex)[i]:.2f}')
    print(f'MAPAL {base.dp[0, 0]} {base.rotation[0, 0]:.3f} {base.rindex[0, 0]:.4f} '
          f'{base.nindexed[0, 0]}')
    mis = cubic_misorientation(base.orientation[0, 0], U[4])
    if not (status[4] == OM_INDEXED and mis < 0.5 and flat(m.rindex)[4] > 20):
        bad.append(f'al.img, beam taken out: {mis:.2f} deg from the baseline, reliability '
                   f'{flat(m.rindex)[4]:.2f}')
    if status[5] not in (OM_FEW_PEAKS, OM_FAILED):
        bad.append(f'blank pattern has status {status[5]}')
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS {len(MAP_ZONES)} synthetic orientations within 1 degree; '
              f'blank pattern not indexed')


# Tilted patterns: zone axis, tilt in degrees and its direction in steps of 45 degrees. Each has
# one answer: either half a turn about its zone axis is a symmetry of the crystal, or the reflections
# of other zones tell the two apart. The first ones match their database pattern as it is, the
# others its mirror image.
TILTED = [((0, 0, 1), 2.0, 2), ((0, 0, 1), 4.0, 7), ((0, 1, 1), 2.0, 4), ((1, 1, 2), 2.0, 1),
          ((0, 1, 2), 4.0, 1), ((1, 1, 4), 4.0, 2)]
TILTED_MIRRORED = [((0, 0, 1), 3.0, 0), ((0, 0, 1), 4.0, 1), ((0, 1, 2), 4.0, 3), ((1, 1, 4), 4.0, 0)]


def tilted_orientation(zone, tilt, step, basis):
    '''*zone* along the beam, then turned *tilt* degrees about an axis across the beam.'''
    import numpy as np
    a, t = np.radians(45.0 * step + 20.0), np.radians(tilt)
    x, y = np.cos(a), np.sin(a)
    K = np.array([[0, 0, y], [0, 0, -x], [-y, x, 0]])
    turn = np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K
    return turn @ zone_orientation(zone, 37.0 * step + 10.0 * tilt, basis)


def case_tilted(dbfn):
    '''The orientations of tilted patterns, strictly, in both mirror halves of the region.'''
    import numpy as np
    from pyemaps import StackImage, write_im3, OM_INDEXED
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d, ediom, MAX_IMAGESIZE

    headless_plots()
    StackImage.loadDPDB(dbfn)
    _, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    mirrors = hasattr(stem4d, 'getIndexMirror')
    kinds = TILTED + (TILTED_MIRRORED if mirrors else [])
    truth = [tilted_orientation(*k, A) for k in kinds]
    # also the other way round, to check the drawing of a match of each kind, the last one
    runs, bad, drawn = (list(range(len(kinds))), list(range(len(kinds)))[::-1]), [], []
    for order in runs:
        scan = os.path.join(os.path.dirname(dbfn), f'tilted_{os.getpid()}.im3')
        write_im3(scan, np.array([synth_pattern(truth[i], B) for i in order]))
        try:
            si = StackImage(scan)
            m = si.mapOrientation(dbfn, scan_shape=(1, len(order)), progress=False, **INDEX_PARAMS)
        finally:
            os.remove(scan)
        for j, i in enumerate(order):
            mis = (cubic_misorientation(truth[i], m.orientation[0, j], turn=False)
                   if m.status[0, j] == OM_INDEXED else 180.0)
            # pyEMAPS 2.19.0's were 4 degrees off or more
            if mis > 1.5 or not m.reliable()[0, j]:
                bad.append(f'{kinds[i]}: {mis:.1f} degrees, reliability index {m.rindex[0, j]:.1f}')
            if bool(m.mirror[0, j]) != (i >= len(TILTED)):
                bad.append(f'{kinds[i]}: mirror image {bool(m.mirror[0, j])}')
        # the matched pattern as drawn, 100 pixels per 1/Angstrom, x to the right and y down
        img = np.zeros((MAX_IMAGESIZE, MAX_IMAGESIZE), np.float32)
        n = ediom.DPGetCurrentImage(img)
        _, disks = ediom.getDPListKDif(n + 1)
        U = m.orientation[0, -1]
        for d in disks[1:]:
            p = MAX_IMAGESIZE / 2 + 100.0 * (U @ (np.array(d[3], float) @ B))[:2]
            drawn.append(np.hypot(d[0] - p[0], d[1] - p[1]))
        if n < 4 or (mirrors and max(drawn) > 5.0):
            bad.append(f'{n} reflections drawn, up to {max(drawn):.1f} pixels from where the '
                       f'orientation puts them')
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS {len(kinds)} orientations 2 to 4 degrees off a zone axis within 1.5 degrees, '
          + (f'{len(TILTED_MIRRORED)} of them mirror images; {len(drawn)} reflections drawn where '
             f'their orientation puts them' if mirrors else 'in the half this emaps matches'))


def check_tilted(dbfn):
    code, out, err = run_child('tilted', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('tilted patterns', ok, line[7:] if line else child_failure(code, err))]


# A 4 x 9 scan of three grains, three columns each; one point is of another orientation.
GROUP_GRAINS = [((0, 0, 1), 3.0, 2), ((1, 1, 1), 0.0, 1), ((0, 1, 1), 2.0, 4)]
GROUP_ODD = (2, 4), ((1, 1, 2), 0.0, 3)


def case_grouped(dbfn):
    '''mapOrientation with similar patterns grouped first.'''
    import numpy as np
    from pyemaps import StackImage, write_im3, OM_INDEXED, OM_NOT_RUN, stackimg
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d

    headless_plots()
    StackImage.loadDPDB(dbfn)
    _, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    shape = (4, 9)
    grain = np.tile(np.arange(9) // 3, (4, 1))
    odd, kind = GROUP_ODD
    grain[odd] = 3
    clean = [synth_pattern(tilted_orientation(*k, A), B) for k in GROUP_GRAINS + [kind]]
    truth = [tilted_orientation(*k, A) for k in GROUP_GRAINS + [kind]]
    rng = np.random.default_rng(5)
    pats = np.array([rng.poisson(clean[g] * 0.4 + 5.0) for g in grain.ravel()], np.float32)
    how = dict(INDEX_PARAMS, peak_threshold=0.6, min_snr=3.0, progress=False)
    fields = ('status', 'dp', 'rotation', 'correlation', 'map_peak', 'rindex', 'npeaks',
              'nindexed', 'orientation', 'explained', 'lead', 'mirror')
    bad = []

    def same(m, n, where=slice(None), at=slice(None), names=fields):
        return [f for f in names
                if not np.array_equal(getattr(m, f)[where], getattr(n, f)[at],
                                      equal_nan=f in ('orientation', 'explained'))]

    scan = StackImage.from_array(pats, scan_shape=shape)
    one = scan.mapOrientation(dbfn, **how)
    # the direct beam's shoulder reaches the innermost spots here; compared with it, all the
    # patterns are alike at this similarity
    m = scan.mapOrientation(dbfn, group=0.4, **how)
    if (one.group != -1).any():
        bad.append('a map without group has groups')
    for g in range(3):
        w = grain == g
        if len(np.unique(m.group[w])) != 1 or (m.group[~w] == m.group[w][0]).any() or m.group[w][0] < 0:
            bad.append(f'grain {g} is not one group: {m.group.tolist()}')
            continue
        if any(len(np.unique(getattr(m, f)[w].reshape(w.sum(), -1), axis=0)) != 1 for f in fields):
            bad.append(f'grain {g}: its patterns have different results')
        mis = cubic_misorientation(truth[g], m.orientation[w][0])
        if not (m.status[w] == OM_INDEXED).all() or mis > 1.5:
            bad.append(f'grain {g}: {mis:.1f} degrees off')
    if m.group[odd] != -1 or same(m, one, odd, odd):
        bad.append(f'the odd pattern: group {m.group[odd]}, differs in {same(m, one, odd, odd)}')
    if m.params.get('group') != 0.4 or 'group' in one.params:
        bad.append('the parameters recorded')

    # from a file, which emaps reads, and in batches of one average
    fn = os.path.join(os.path.dirname(dbfn), f'grouped_{os.getpid()}.im3')
    write_im3(fn, pats)
    limit = stackimg._GROUP_BYTES
    try:
        f = StackImage(fn).mapOrientation(dbfn, scan_shape=shape, group=0.4, **how)
        stackimg._GROUP_BYTES = 1
        b = scan.mapOrientation(dbfn, group=0.4, **how)
    finally:
        stackimg._GROUP_BYTES = limit
        os.remove(fn)
    for name, n in (('from a file', f), ('in batches', b)):
        if same(m, n, names=fields + ('group',)):
            bad.append(f'{name}: differs in {same(m, n, names=fields + ("group",))}')

    # groups given as labels, one left out: the results are those of the averages
    labels = np.where(grain == 3, -5, grain * 10 + 7)
    n = scan.mapOrientation(dbfn, group=labels, **how)
    averages, values, _ = scan.averageByLabel(labels)
    a = StackImage.from_array(averages).mapOrientation(dbfn, **how)
    for g in range(3):
        if same(n, a, grain == g, (0, [g] * 11 if g == 1 else [g] * 12)):
            bad.append(f'labels: grain {g} differs from its average')
    if n.status[odd] != OM_NOT_RUN or n.group[odd] != -1 or not np.isnan(n.orientation[odd]).all():
        bad.append('labels: a negative label was indexed')
    if not np.array_equal(n.group[grain < 3], labels[grain < 3]) or n.params['group'] != 'labels':
        bad.append('labels: not kept')

    for g in (0, 1, 1.5, -0.2, True, '0.5', labels[:2], labels + 0.5, np.full(36, -1),
              np.full(36, np.nan)):
        try:
            scan.mapOrientation(dbfn, group=g, **how)
            bad.append(f'group {np.asarray(g).ravel()[:3]} was accepted')
        except ValueError:
            pass
    print(f'RESULT FAIL {bad}' if bad else
          'RESULT PASS 3 grains of a noisy scan grouped and indexed as one each, 1 pattern on its own '
          'as without groups; from a file, in batches and with given labels alike')


def check_grouped(dbfn):
    code, out, err = run_child('grouped', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('similar patterns grouped', ok, line[7:] if line else child_failure(code, err))]


def case_cleanup(dbfn, tmp):
    '''
    Another image deleted halfway through a method changes nothing. emaps holds one scan and one
    database for the process, and deleting any image freed them (up to pyEMAPS 2.19.0): the
    patterns after that weren't indexed, without an error. Python's garbage collector can delete
    an unused image at any moment; here it goes at the third pattern.
    '''
    import numpy as np
    from pyemaps import StackImage, stackimg
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d

    headless_plots()
    StackImage.loadDPDB(dbfn)
    ret, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    pats = np.array([synth_pattern(zone_orientation(z, a, A), B) for z, a in MAP_ZONES] * 2)
    scan = StackImage.from_array(pats, (2, 4))
    shifts = np.tile([1.25, -0.5], (len(pats), 1))
    held, state = {}, {}

    def hook(real):
        def wrapper(*args, **kwargs):
            state['calls'] = state.get('calls', 0) + 1
            if state['calls'] == state.get('at'):
                held.clear()                        # the old image is deleted here
            return real(*args, **kwargs)
        return wrapper

    def arrays(m, names):
        return [np.asarray(getattr(m, n)) for n in names]

    indexing = dict(progress=False, **INDEX_PARAMS)
    scoring = {k: v for k, v in indexing.items() if k not in ('scaling_option', 'filter_threshold')}
    calls = {
        'mapOrientation': (3, lambda: arrays(scan.mapOrientation(dbfn, **indexing),
                                             ('status', 'dp', 'rotation', 'rindex', 'nindexed'))),
        'mapPhases': (3, lambda: arrays(scan.mapPhases({'a': dbfn, 'b': dbfn}, orientations=False,
                                                       **scoring), ('phase', 'best', 'spacing'))),
        'shiftPatterns': (1, lambda: [scan.shiftPatterns(shifts)._stack]),
    }
    search, buffer = StackImage._search_pattern, stackimg._scan_buffer
    bad = []
    try:
        StackImage._search_pattern = hook(search)
        stackimg._scan_buffer = hook(buffer)
        for name, (at, call) in calls.items():
            state.clear()
            want = call()
            old = StackImage.from_array(pats[:4] * 0.5, (2, 2))
            old.averagePattern()                    # it has used emaps' memory
            held['old'] = old
            del old
            state.update(calls=0, at=at)
            try:
                got = call()
            except Exception as e:
                bad.append(f'{name}: {type(e).__name__}: {e}')
                continue
            if held:
                bad.append(f'{name}: the old image wasn\'t deleted')
            if not all(np.array_equal(g, w, equal_nan=True) for g, w in zip(got, want)):
                bad.append(f'{name}: the results changed')
            if name == 'mapOrientation' and (want[0] != 0).any():
                bad.append(f'{name}: statuses {want[0].ravel()}')
    finally:
        StackImage._search_pattern, stackimg._scan_buffer = search, buffer
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS {", ".join(calls)}: the same results when another image is deleted halfway')


def check_cleanup(dbfn):
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('cleanup', dbfn, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('another image deleted halfway', ok, line[7:] if line else child_failure(code, err))]


def case_peaksnr():
    '''
    Peak search on a lattice of spots over a noisy background: without min_snr a low
    threshold also picks up the noise; with it, the spots and little else.
    '''
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, E_NPY
    from pyemaps.errors import XDPImageError
    from pyemaps.stackimg import stem4d, ediom, _search_peaks

    size, c, sigma = 200, (99.5, 100.5), 3.0
    a = np.radians(17.0)
    u, v = 22.0 * np.array([np.cos(a), np.sin(a)]), 22.0 * np.array([-np.sin(a), np.cos(a)])
    spots = [c + i * u + j * v for i in range(-5, 6) for j in range(-5, 6)]
    spots = np.array([p for p in spots if 15 < np.hypot(*(p - c)) < 90])
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    img = 10.0 + 200.0 * np.exp(-((xx - c[0]) ** 2 + (yy - c[1]) ** 2) / (2 * 6.0 ** 2))
    for x, y in spots:
        img += 20.0 * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sigma ** 2))
    # spatially correlated noise, like the smooth ripples of a real (median-filtered) detector
    # background: white noise alone seldom looks like a spot, so it wouldn't test min_snr
    noise = np.random.default_rng(7).normal(0.0, 1.0, img.shape)
    f = np.fft.fftfreq(size)
    kernel = np.exp(-2 * (np.pi * 2.5) ** 2 * (f[:, None] ** 2 + f[None, :] ** 2))
    noise = np.real(np.fft.ifft2(np.fft.fft2(noise) * kernel))
    img += noise / noise.std()

    si = StackImage(None, nformat=E_NPY)
    si.data = img.astype(np.float32)
    with redirect_stdout(StringIO()):
        si.loadImage()
    edc = stem4d.cvar.edc
    stem4d.setVerbose(0)

    def search(snr):
        edc.sigma = sigma
        edc.set_center(*c)
        stem4d.prepareSearch(c[0], c[1], 10.0)
        n = _search_peaks(10.0, 0.5, snr)
        if n is None or n <= 0:
            return np.zeros((0, 2))
        ret, kd = ediom.getXKDif(n + 1)
        pk = np.array([(k[0], k[1]) for k in kd], float)
        return pk[np.hypot(pk[:, 0] - c[0], pk[:, 1] - c[1]) > 12]

    def score(pk):
        if len(pk) == 0:
            return 0.0, 0
        d = np.hypot(pk[:, None, 0] - spots[None, :, 0], pk[:, None, 1] - spots[None, :, 1])
        return np.mean(d.min(0) <= 2.0), int(np.sum(d.min(1) > 2.0))

    try:
        loose = search(0.0)
        strict = search(5.0)
    except XDPImageError as e:
        print(f'RESULT FAIL {e}')
        return
    try:
        _search_peaks(10.0, 0.5, -1.0)
        neg = False
    except ValueError:
        neg = True
    rec0, false0 = score(loose)
    rec5, false5 = score(strict)
    print(f'PEAKSNR {len(spots)} spots; min_snr 0: {len(loose)} peaks, recall {rec0:.2f}, '
          f'{false0} false; min_snr 5: {len(strict)} peaks, recall {rec5:.2f}, {false5} false')
    bad = []
    if len(loose) < 2 * len(spots):
        bad.append(f'without min_snr only {len(loose)} peaks: the noise case no longer tests it')
    if rec5 < 0.9 or false5 > 0.1 * len(spots):
        bad.append(f'min_snr 5: recall {rec5:.2f}, {false5} false peaks')
    if not neg:
        bad.append('a negative min_snr was accepted')
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS min_snr 5 finds {rec5:.0%} of {len(spots)} spots with {false5} false '
              f'peaks; without it, {len(loose)} peaks')


def case_rmincircle():
    '''
    rmin's circle is centered on the pattern: of single spots in 16 directions, the peak search
    leaves out those within rmin and finds those beyond, close to the circle on both sides. The
    pattern isn't square and its center lies between pixels, off the middle, so swapped rows and
    columns show too.
    '''
    from importlib.metadata import version
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, E_NPY
    from pyemaps.stackimg import stem4d, ediom, _search_peaks

    emaps_version = version('emaps')
    if tuple(int(x) for x in re.findall(r'\d+', emaps_version)[:3]) <= (2, 15, 0):
        print(f"RESULT SKIP emaps {emaps_version} has rmin's circle off the center")
        return

    (rows, cols), (cc, cr), rmin = (220, 250), (131.3, 104.6), 40.0
    yy, xx = np.mgrid[0:rows, 0:cols].astype(float)

    def spot(col, row, height):                        # 6 pixels wide at half its height
        return height * np.exp(-4 * np.log(2) * ((xx - col) ** 2 + (yy - row) ** 2) / 36)

    # spots far from the circle, so that every pattern has peaks to find
    far = 10.0 + sum(spot(cc + 80 * np.cos(a), cr + 80 * np.sin(a), 1000.0)
                     for a in np.radians((20, 110, 200, 290)))
    stem4d.setVerbose(0)
    edc = stem4d.cvar.edc

    def found(radius, angle):
        col, row = cc + radius * np.cos(angle), cr + radius * np.sin(angle)
        si = StackImage(None, nformat=E_NPY)
        si.data = (far + spot(col, row, 900.0)).astype(np.float32)
        with redirect_stdout(StringIO()):
            si.loadImage()
        edc.sigma = 3.0
        edc.set_center(cc, cr)
        stem4d.prepareSearch(cc, cr, rmin)
        n = _search_peaks(10.0, 0.8, 0)
        if n is None or n < 4:
            raise RuntimeError(f'the search found {n} peaks, fewer than the 4 far spots')
        pk = np.array([(k[0], k[1]) for k in ediom.getXKDif(n + 1)[1]], float)
        return bool(np.any(np.hypot(pk[:, 0] - col, pk[:, 1] - row) < 2))

    directions = np.arange(0, 360, 22.5).tolist()
    bad = []
    for radius in (36.0, 38.5, 41.5, 44.0):
        wrong = [d for d in directions if found(radius, np.radians(d)) != (radius > rmin)]
        if wrong:
            what = 'missed' if radius > rmin else 'not left out'
            bad.append(f'spots {radius} pixels out {what} at {wrong} degrees (0 right, 90 down)')
    print(f'RESULT FAIL rmin {rmin}: {bad}' if bad else
          f'RESULT PASS rmin {rmin}: spots 36 and 38.5 pixels out are left out, those at 41.5 and '
          f'44 found, in {len(directions)} directions')


def scan_groups(rng, rows=12, cols=12, size=128):
    """
    A synthetic scan of three groups of patterns, in vertical bands of the scan: square
    lattices at 0 and 30 degrees and a hexagonal one. Each pattern has its own brightness,
    background and counting noise. Returns (patterns, truth labels 0-2, flat).
    """
    import numpy as np
    yy, xx = np.mgrid[0:size, 0:size].astype(float)
    c = (size - 1) / 2

    def lattice(a, angle, gamma):
        th, g = np.radians(angle), np.radians(gamma)
        u = a * np.array([np.cos(th), np.sin(th)])
        v = a * np.array([np.cos(th + g), np.sin(th + g)])
        img = 6.0 * np.exp(-((xx - c) ** 2 + (yy - c) ** 2) / (2 * 3.0 ** 2))
        for h in range(-6, 7):
            for k in range(-6, 7):
                if h == 0 and k == 0:
                    continue
                x, y = c + h * u[0] + k * v[0], c + h * u[1] + k * v[1]
                if abs(x - c) < c - 4 and abs(y - c) < c - 4:
                    img += np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * 2.0 ** 2))
        return img

    kinds = [lattice(14, 0, 90), lattice(14, 30, 90), lattice(15, 10, 60)]
    truth = np.repeat(np.arange(cols) * 3 // cols, 1)[np.newaxis].repeat(rows, 0)
    pats = []
    for g in truth.ravel():
        img = kinds[g] * rng.uniform(150, 300) + rng.uniform(5, 50)
        pats.append(rng.poisson(img).astype(np.float32))
    return np.array(pats), truth, (rows, cols)


def masked_pearson(a, b, m):
    import numpy as np
    x, y = a[m].astype(float), b[m].astype(float)
    x, y = x - x.mean(), y - y.mean()
    d = np.sqrt((x * x).sum() * (y * y).sum())
    return 0.0 if d == 0 else float((x * y).sum() / d)


def bilinear_polar(img, ccol, crow, dtheta):
    """The polar transform in numpy, as the docs describe it."""
    import numpy as np
    rows, cols = img.shape
    nr = int(np.floor(min(ccol, crow, cols - 1 - ccol, rows - 1 - crow))) + 1
    nt = int(np.floor(360.0 / dtheta + 1e-6))
    r = np.arange(nr)[:, None]
    th = np.radians(np.arange(nt) * dtheta)[None, :]
    x, y = ccol + r * np.cos(th), crow - r * np.sin(th)
    i = np.clip(np.floor(x).astype(int), 0, cols - 2)
    j = np.clip(np.floor(y).astype(int), 0, rows - 2)
    du, dv = x - i, y - j
    a = img.astype(float)
    return ((1 - dv) * (1 - du) * a[j, i] + dv * (1 - du) * a[j + 1, i] + dv * du * a[j + 1, i + 1]
            + (1 - dv) * du * a[j, i + 1])


def case_scananalysis(tmp):
    """
    The scan-analysis routines (computed in emaps) on a synthetic scan of three known groups,
    against numpy: averages,
    averages by label, the correlation map, similar-pattern groups, classification and polar
    transforms, for float and 16-bit scans.
    """
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, write_im3, polar_transform

    rng = np.random.default_rng(7)
    pats, truth, scan = scan_groups(rng)
    npat, size = len(pats), pats.shape[1]
    yy, xx = np.mgrid[0:size, 0:size]
    c = (size - 1) / 2
    mask = np.hypot(xx - c, yy - c) > 8                 # leave the direct beam out
    bad = []
    out = StringIO()
    with redirect_stdout(out):
        f32 = os.path.join(tmp, 'groups.im3')
        write_im3(f32, pats)
        si = StackImage(f32)

        # the average, and averages by label
        avg = si.averagePattern()
        d = np.abs(avg - pats.astype(float).mean(0)).max() / pats.max()
        if d > 1e-6:
            bad.append(f'averagePattern differs from numpy by {d:.2g}')
        lab = truth.copy()
        lab[0, 0] = -1                                  # left out
        lab[lab == 2] = 7                               # labels needn't be consecutive
        means, values, counts = si.averageByLabel(lab)
        flat = lab.ravel()
        if list(values) != [0, 1, 7] or list(counts) != [np.sum(flat == v) for v in (0, 1, 7)]:
            bad.append(f'averageByLabel labels {list(values)}, counts {list(counts)}')
        else:
            for m, v in zip(means, values):
                d = np.abs(m - pats[flat == v].astype(float).mean(0)).max() / pats.max()
                if d > 1e-6:
                    bad.append(f'averageByLabel mean of {v} differs from numpy by {d:.2g}')

        # the correlation map: a Pearson coefficient over the mask, so a constant added to the
        # template changes nothing
        k0 = 5
        cmap = si.correlationMap(pats[k0] + 1000.0, mask=mask, scan_shape=scan)
        ref = np.array([masked_pearson(p, pats[k0], mask) for p in pats]).reshape(scan)
        d = np.abs(cmap - ref).max()
        if cmap.shape != scan or d > 1e-5:
            bad.append(f'correlationMap {cmap.shape} differs from numpy by {d:.2g}')
        if abs(cmap.flat[k0] - 1) > 1e-5:
            bad.append(f'a pattern correlates {cmap.flat[k0]:.6f} with itself plus a constant')

        # similar-pattern groups: each group must hold one kind of pattern
        g1, c1 = si.findSimilar(threshold=0.5, mask=mask, seed=3, scan_shape=scan)
        g2, _ = si.findSimilar(threshold=0.5, mask=mask, seed=3, scan_shape=scan)
        g3, _ = si.findSimilar(threshold=0.5, mask=mask, seed=11, scan_shape=scan)
        if not np.array_equal(g1, g2):
            bad.append('findSimilar gave different groups for the same seed')
        for name, g in (('seed 3', g1), ('seed 11', g3)):
            impure = [int(v) for v in np.unique(g) if len(np.unique(truth[g == v])) > 1]
            grouped = np.mean([np.sum(g == v) > 1 for v in g.ravel()])
            if impure:
                bad.append(f'findSimilar {name}: groups {impure} mix kinds of pattern')
            if grouped < 0.9:
                bad.append(f'findSimilar {name}: only {grouped:.0%} of the patterns grouped')
        seeds = g1.ravel() == np.arange(npat)
        if not np.allclose(c1.ravel()[seeds & (np.bincount(g1.ravel(), minlength=npat) > 1)], 1):
            bad.append('a seed does not correlate 1 with itself')

        # classification by the averages of the true groups
        means, _, _ = si.averageByLabel(truth)
        cl, cc = si.classifyPatterns(means, mask=mask, scan_shape=scan)
        if not np.array_equal(cl, truth):
            bad.append(f'classifyPatterns got {np.sum(cl != truth)} patterns wrong')
        ref = np.array([[masked_pearson(p, m, mask) for m in means] for p in pats])
        d = np.abs(cc.ravel() - ref.max(1)).max()
        if d > 1e-5:
            bad.append(f'classifyPatterns correlations differ from numpy by {d:.2g}')

        # polar transforms: numpy's bilinear interpolation, the shape to the nearest edge, the
        # single-pattern call, and a ring pattern turning into constant rows
        ccol, crow, dth = 60.3, 70.7, 2.0
        pol = si.polarTransform((ccol, crow), dth)
        one = si.polarTransform((ccol, crow), dth, pattern=9)
        ref = bilinear_polar(pats[9], ccol, crow, dth)
        nr = int(np.floor(min(ccol, crow, size - 1 - ccol, size - 1 - crow))) + 1
        if pol.shape != (npat, nr, 180) or one.shape != ref.shape:
            bad.append(f'polar shapes {pol.shape}, {one.shape}; expected ({npat}, {nr}, 180)')
        else:
            d = np.abs(one - ref).max() / ref.max()
            if d > 1e-5 or not np.array_equal(pol[9], one):
                bad.append(f'polarTransform differs from numpy by {d:.2g}')
            single = polar_transform(pats[9], (ccol, crow), dth)
            if not np.allclose(single, one, rtol=0, atol=1e-3):
                bad.append('polar_transform differs from polarTransform')
        ring = np.cos(np.hypot(xx - 63.5, yy - 63.5) / 3.0)
        rp = polar_transform(ring, (63.5, 63.5), 1.0)
        spread = rp[1:].std(axis=1).max()
        if spread > 0.05:
            bad.append(f'a ring pattern varies by {spread:.3f} along its rows')

        # a 16-bit scan gives the same results
        i16 = os.path.join(tmp, 'groups16.im3')
        write_im3(i16, pats.astype(np.int16))
        si16 = StackImage(i16)
        d1 = np.abs(si16.averagePattern() - avg).max() / pats.max()
        d2 = np.abs(si16.correlationMap(pats[k0], mask=mask, scan_shape=scan) - cmap).max()
        if d1 > 1e-6 or d2 > 1e-5:
            bad.append(f'the 16-bit scan differs: average {d1:.2g}, correlation {d2:.2g}')

        # wrong sizes are refused
        for what, call in (('template', lambda: si.correlationMap(pats[0][:-1])),
                           ('centre', lambda: si.polarTransform((size + 5, 10))),
                           ('labels', lambda: si.averageByLabel(truth.ravel()[:-1]))):
            try:
                call()
                bad.append(f'a wrong {what} was accepted')
            except ValueError:
                pass
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS {npat} patterns of 3 kinds: averages, correlations and polar '
              f'transforms match numpy; findSimilar groups are pure ({len(np.unique(g1))} '
              f'groups), classifyPatterns gets all {npat} right; 16-bit scans agree')


def write_im3_double(path, pats):
    """A stack of doubles in pyEMAPS' small-header format (type 14), which write_im3 doesn't
    write."""
    import numpy as np
    n, rows, cols = pats.shape
    with open(path, 'wb') as f:
        f.write(np.array([cols, rows, n, 14], dtype='<i2').tobytes())
        f.write(np.ascontiguousarray(pats, dtype='<f8').tobytes())


def scan_results(si, scan, mask, pats):
    """Every scan-analysis result for the scan_groups scan, by name."""
    import numpy as np
    from pyemaps import polar_transform
    truth = np.repeat(np.arange(scan[1]) * 3 // scan[1], 1)[np.newaxis].repeat(scan[0], 0)
    r = {'average': si.averagePattern()}
    means, _, _ = si.averageByLabel(truth)
    r['by_label'] = means
    r['correlation'] = si.correlationMap(pats[5], mask=mask, scan_shape=scan)
    r['groups'], r['group_corr'] = si.findSimilar(threshold=0.5, mask=mask, seed=3,
                                                  scan_shape=scan)
    r['classes'], r['class_corr'] = si.classifyPatterns(means, mask=mask, scan_shape=scan)
    r['polar'] = si.polarTransform((60.3, 70.7), 2.0)
    r['polar_one'] = polar_transform(pats[9], (60.3, 70.7), 2.0)
    return r


def group_problems(name, g, truth, rows_only=False):
    """What's wrong with findSimilar's groups g: mixed kinds of pattern, a label that isn't a
    seed of its own group, or (rows_only) a group spanning scan rows."""
    import numpy as np
    bad = []
    flat = g.ravel()
    if not np.array_equal(flat[flat], flat):
        bad.append(f'{name}: a group is named after a pattern outside it')
    impure = [int(v) for v in np.unique(g) if len(np.unique(truth[g == v])) > 1]
    if impure:
        bad.append(f'{name}: groups {impure[:5]} mix kinds of pattern')
    if rows_only:
        spread = [int(v) for v in np.unique(g) if len(np.unique(np.nonzero(g == v)[0])) > 1]
        if spread:
            bad.append(f'{name}: groups {spread[:5]} span scan rows')
    return bad


def case_scanmore(tmp):
    """
    More scan-analysis checks: a scan of doubles gives exactly the results of the same scan in
    floats, and findSimilar's reach and fraction behave as documented.
    """
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, write_im3

    pats, truth, scan = scan_groups(np.random.default_rng(7))
    size = pats.shape[1]
    yy, xx = np.mgrid[0:size, 0:size]
    mask = np.hypot(xx - (size - 1) / 2, yy - (size - 1) / 2) > 8
    bad = []
    with redirect_stdout(StringIO()):
        f32, f64 = os.path.join(tmp, 'groups.im3'), os.path.join(tmp, 'groups64.im3')
        write_im3(f32, pats)
        write_im3_double(f64, pats)
        si, si64 = StackImage(f32), StackImage(f64)
        r32 = scan_results(si, scan, mask, pats)
        r64 = scan_results(si64, scan, mask, pats)
        from emaps.stem4d import stem4d
        dtype = stem4d.cvar.ximg.h.type
        differ = [k for k in r32 if not np.array_equal(r32[k], r64[k])]
        if dtype != 14:
            bad.append(f'the double scan loaded as type {dtype}, not 14')
        if differ:
            bad.append(f'the double scan differs from the float one in {differ}')

        # reach 1: a search stops after two misses, so with the kinds in vertical bands of
        # the scan, no group reaches past its band in its own scan row
        default = r32['groups']
        short, _ = si.findSimilar(threshold=0.5, mask=mask, seed=3, reach=1, scan_shape=scan)
        bad += group_problems('reach 1', short, truth, rows_only=True)
        if len(np.unique(short)) <= len(np.unique(default)):
            bad.append(f'reach 1 gave {len(np.unique(short))} groups, the default '
                       f'{len(np.unique(default))}: it should split them')
        # fraction 1: every pattern a group hasn't taken is tried as a seed
        every, _ = si.findSimilar(threshold=0.5, mask=mask, seed=3, fraction=1.0,
                                  scan_shape=scan)
        bad += group_problems('fraction 1', every, truth)
        bad += group_problems('the default', default, truth)
        # a threshold no pattern reaches leaves every pattern alone
        alone, corr = si.findSimilar(threshold=0.9999, mask=mask, seed=3, scan_shape=scan)
        if not np.array_equal(alone.ravel(), np.arange(alone.size)) or np.any(corr > 1):
            bad.append('threshold 0.9999 still grouped patterns')
        for what, kw in (('threshold 0', {'threshold': 0}), ('threshold 1', {'threshold': 1}),
                         ('fraction 0', {'fraction': 0}), ('reach 0', {'reach': 0})):
            try:
                si.findSimilar(mask=mask, scan_shape=scan, **kw)
                bad.append(f'{what} was accepted')
            except ValueError:
                pass
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS a scan of doubles gives results identical to floats; findSimilar: '
              f'reach 1 splits the {len(np.unique(default))} groups into '
              f'{len(np.unique(short))} within scan rows, fraction 1 gives '
              f'{len(np.unique(every))} pure groups, threshold 0.9999 none; bad settings refused')


def case_scanresults(tmp, out):
    """Every scan-analysis result, saved to *out* (.npz), for the thread-count comparison."""
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, write_im3

    pats, _, scan = scan_groups(np.random.default_rng(7))
    size = pats.shape[1]
    yy, xx = np.mgrid[0:size, 0:size]
    mask = np.hypot(xx - (size - 1) / 2, yy - (size - 1) / 2) > 8
    with redirect_stdout(StringIO()):
        f = os.path.join(tmp, f'groups_{os.environ.get("OMP_NUM_THREADS", "all")}.im3')
        write_im3(f, pats)
        r = scan_results(StackImage(f), scan, mask, pats)
    np.savez(out, **r)
    print(f'RESULT PASS {len(r)} results saved')


def case_scanlicense(tmp):
    """Without a license the scan-analysis routines refuse, with a license message."""
    import numpy as np
    from pyemaps import XDPImageError, polar_transform
    try:
        polar_transform(np.ones((64, 64)), (31.5, 31.5))
        print('RESULT FAIL polar_transform ran without a license')
    except XDPImageError as e:
        if 'license' in str(e).lower():
            print('RESULT PASS without a license, polar_transform raises XDPImageError: '
                  f'{str(e)[:60]}...')
        else:
            print(f'RESULT FAIL the error does not mention the license: {e}')


def numpy_cepstrum(pats, kind, ref=None, size=256, fft_size=1024, blur=None, floor=1.0):
    """
    The cepstra in numpy, step for step as emaps computes them: floor, logarithm (of the ratio to
    the reference for the differential cepstrum), Gaussian times Hann window, the pattern
    centred in a zero frame of fft_size, the centred FFT's magnitude cropped to size.
    """
    import numpy as np
    n, rows, cols = pats.shape
    if blur is None:
        blur = cols / 2 * 10.0 / 8
    r, c = np.mgrid[0:rows, 0:cols].astype(float)
    w = np.exp(-((r - rows / 2) ** 2 + (c - cols / 2) ** 2) / blur ** 2) if blur > 0 else 1.0
    w = w * (1 - np.cos(2 * np.pi * c / cols)) * (1 - np.cos(2 * np.pi * r / rows))
    top, left = fft_size // 2 - rows // 2, fft_size // 2 - cols // 2
    t0 = fft_size // 2 - size // 2
    out = np.empty((n, size, size))
    for i in range(n):
        v = pats[i].astype(float)
        if kind != 'patterson':
            v = np.log(np.maximum(v, floor))
            if kind == 'differential':
                v = v - np.log(np.maximum(ref.astype(float), floor))
        frame = np.zeros((fft_size, fft_size))
        frame[top:top + rows, left:left + cols] = v * w
        ft = np.fft.fftshift(np.fft.fft2(frame))
        out[i] = np.abs(ft[t0:t0 + size, t0:t0 + size])
    return out


def case_cepstrum(tmp, out_file=None):
    """
    StackImage.cepstrum (stackCepstrum in stem4d's StackDP.cpp) against numpy_cepstrum, for the
    three kinds, other sizes and settings, one pattern, 16-bit scans and refused arguments; and
    StackImage.from_array on the cepstra. With out_file, saves the cepstra for the thread-count
    comparison.
    """
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, write_im3

    rng = np.random.default_rng(11)
    pats, truth, scan = scan_groups(rng, rows=4, cols=6)
    bad, worst = [], 0.0
    out = StringIO()
    with redirect_stdout(out):
        f32 = os.path.join(tmp, 'cep.im3')
        write_im3(f32, pats)
        si = StackImage(f32)
        avg = pats.astype(float).mean(0)
        got = {}
        for kind in ('power', 'differential', 'patterson'):
            for kw in ({}, {'size': 128, 'fft_size': 512, 'blur': 0},
                       {'size': 100, 'fft_size': 735, 'floor': 20.0, 'blur': 40.0}):
                c = si.cepstrum(kind, **kw)
                ref = numpy_cepstrum(pats, kind, ref=avg, **kw)
                if c.shape != ref.shape:
                    bad.append(f'{kind} {kw}: shape {c.shape}, not {ref.shape}')
                    continue
                err = np.abs(c - ref).max() / ref.max()
                worst = max(worst, err)
                if err > 1e-5:
                    bad.append(f'{kind} {kw} differs from numpy by {err:.2g}')
                if not kw:
                    got[kind] = c
        if out_file:
            np.savez(out_file, **got)
        # one pattern is its slice of all; the default reference is the scan's average
        one = si.cepstrum('differential', pattern=7)
        if not np.array_equal(one, got['differential'][7]):
            bad.append('one pattern\'s cepstrum differs from its slice of all')
        if not np.array_equal(si.cepstrum('differential', reference=si.averagePattern()),
                              got['differential']):
            bad.append('the default reference is not the average pattern')
        # a 16-bit scan of the same counts gives the same cepstra
        i16 = os.path.join(tmp, 'cep16.im3')
        write_im3(i16, pats.astype(np.int16))
        s16 = StackImage(i16)
        if not np.array_equal(s16.cepstrum('power'), got['power']):
            bad.append('a 16-bit scan gives different cepstra')
        # wrong arguments are refused
        for what, call in (('kind', lambda: si.cepstrum('mean')),
                           ('odd size', lambda: si.cepstrum(size=255)),
                           ('fft_size with a factor 73', lambda: si.cepstrum(fft_size=1022)),
                           ('fft_size below the pattern', lambda: si.cepstrum(size=64, fft_size=64)),
                           ('floor 0', lambda: si.cepstrum(floor=0)),
                           ('reference size', lambda: si.cepstrum('differential',
                                                                  reference=avg[:-1])),
                           ('pattern', lambda: si.cepstrum(pattern=len(pats)))):
            try:
                call()
                bad.append(f'a wrong {what} was accepted')
            except ValueError:
                pass
        # the cepstra as a scan: from_array keeps them and the scan shape, and its virtual
        # detectors work on them (Cepstral STEM images)
        cs = StackImage.from_array(got['power'].reshape(*scan, 256, 256))
        if cs.scan_shape != scan:
            bad.append(f'from_array scan shape {cs.scan_shape}, not {scan}')
        d = np.abs(cs.averagePattern() - got['power'].mean(0)).max() / got['power'].max()
        if d > 1e-6:
            bad.append(f'from_array average differs by {d:.2g}')
        code, img = cs.generateBDF(center=(128.0, 128.0), rads=(5.0, 40.0))
        yy, xx = np.mgrid[0:256, 0:256]
        r = np.hypot(xx - 128.0, yy - 128.0)
        want = got['power'][:, (r >= 5.0) & (r <= 40.0)].sum(axis=1).reshape(scan)
        img = None if code != 0 else np.array(img, dtype=np.float64).reshape(scan)
        if img is None or not np.allclose(img, want, rtol=1e-5):
            bad.append(f'the Cepstral ADF image (code {code}) differs from numpy\'s annulus sums')
        for what, call in (('one pattern', lambda: StackImage.from_array(pats[0])),
                           ('small patterns', lambda: StackImage.from_array(pats[:, :64, :64])),
                           ('scan shape', lambda: StackImage.from_array(pats, scan_shape=(5, 5)))):
            try:
                call()
                bad.append(f'from_array accepted {what}')
            except ValueError:
                pass
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS {len(pats)} patterns: power and differential cepstra and Patterson '
              f'functions match numpy (worst {worst:.1g} of the peak) at 3 settings; one '
              f'pattern, the default reference, 16-bit scans, 7 refusals and from_array '
              f'with a Cepstral ADF image all right')


def case_cepstrumlicense(tmp):
    """Without a license the cepstra are refused, with a license message."""
    import numpy as np
    from pyemaps import StackImage, XDPImageError
    try:
        StackImage.from_array(np.ones((4, 128, 128), dtype=np.float32)).cepstrum()
        print('RESULT FAIL cepstrum ran without a license')
    except XDPImageError as e:
        if 'license' in str(e).lower():
            print(f'RESULT PASS without a license, cepstrum raises XDPImageError: '
                  f'{str(e)[:60]}...')
        else:
            print(f'RESULT FAIL the error does not mention the license: {e}')


def case_cepstralimage(tmp, out_file=None):
    """
    StackImage.cepstralImage (stackCepstrumImage in stem4d's StackDP.cpp) against the detector
    sums of StackImage.cepstrum's cepstra and of numpy_cepstrum's: the three kinds, rings,
    disks, weighted masks, off-centre rings, other sizes (the whole transform among them),
    patterns that aren't square or have an odd number of rows, several calls to emaps, and
    refused arguments. With out_file, saves the images for the thread-count comparison.
    """
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, stackimg

    rng = np.random.default_rng(12)
    pats, truth, scan = scan_groups(rng, rows=4, cols=6)
    bad, worst, worst_np, got, nimg = [], 0.0, 0.0, {}, 0

    def ring(size, inner, outer, center=None):
        y, x = np.mgrid[0:size, 0:size]
        col, row = center or (size / 2, size / 2)
        d = np.hypot(x - col, y - row)
        return ((d >= inner) & (d <= outer)).astype(np.float64)

    out = StringIO()
    with redirect_stdout(out):
        si = StackImage.from_array(pats, scan_shape=scan)
        rings = [(0, 3), (5, 20), (10.5, 40.25)]
        weights = rng.normal(size=(2, 100, 100))
        settings = [({}, {'rads': rings}, [ring(256, *r) for r in rings]),
                    ({'size': 128, 'fft_size': 512, 'blur': 0}, {'rads': rings},
                     [ring(128, *r) for r in rings]),
                    ({'size': 100, 'fft_size': 735, 'floor': 20.0, 'blur': 40.0},
                     {'mask': weights}, weights),
                    ({'size': 100, 'fft_size': 512}, {'rads': [(2, 9)], 'center': (30.5, 71)},
                     [ring(100, 2, 9, (30.5, 71))]),
                    ({'size': 144, 'fft_size': 144}, {'mask': np.ones((144, 144), dtype=bool)},
                     [np.ones((144, 144))])]
        for kind in ('power', 'differential', 'patterson'):
            for k, (kw, detector, dets) in enumerate(settings):
                img = si.cepstralImage(kind, **detector, **kw)
                single = 'mask' in detector and np.ndim(detector['mask']) == 2
                if img.shape != (scan if single else (len(dets), *scan)) or img.dtype != np.float32:
                    bad.append(f'{kind} {kw}: shape {img.shape}, {img.dtype}')
                    continue
                img = img.reshape(len(dets), -1).astype(np.float64)
                cep = si.cepstrum(kind, **kw).astype(np.float64)
                exact = numpy_cepstrum(pats, kind, ref=pats.astype(float).mean(0), **kw)
                for d, im in zip(dets, img):
                    # against the sum of the weights' magnitudes, as weighted sums can cancel
                    scale = np.einsum('ij,pij->p', np.abs(d), exact)
                    e = np.abs(im - np.einsum('ij,pij->p', d, cep)) / scale
                    e_np = np.abs(im - np.einsum('ij,pij->p', d, exact)) / scale
                    worst, worst_np = max(worst, e.max()), max(worst_np, e_np.max())
                    nimg += 1
                    if e.max() > 1e-6 or e_np.max() > 1e-5:
                        bad.append(f'{kind} {kw} {list(detector)}: differs from the cepstra by '
                                   f'{e.max():.2g} and from numpy by {e_np.max():.2g}')
                got[f'{kind}{k}'] = img
        if out_file:
            np.savez(out_file, **got)

        # patterns with an odd number of rows, not square
        odd = pats[:, :127, :131].copy()
        so = StackImage.from_array(odd, scan_shape=scan)
        img = so.cepstralImage('power', rads=(5, 20), size=64, fft_size=256)
        want = (so.cepstrum('power', size=64, fft_size=256) * ring(64, 5, 20)).sum(axis=(1, 2))
        if img.shape != scan or not np.allclose(img.ravel(), want, rtol=1e-5):
            bad.append('patterns of 127 x 131 pixels: the image differs from the cepstra')

        # one ring's image is generateBDF's on a scan of the cepstra
        kw = {'size': 128, 'fft_size': 512}
        one = si.cepstralImage('power', rads=(5, 40), **kw)
        cs = StackImage.from_array(si.cepstrum('power', **kw), scan_shape=scan)
        code, adf = cs.generateBDF(center=(64.0, 64.0), rads=(5.0, 40.0))
        if code != 0 or not np.allclose(one, np.array(adf).reshape(scan), rtol=1e-5):
            bad.append(f'the image differs from generateBDF of the cepstra (code {code})')

        # the image is the same whatever the number of patterns in each call to emaps
        per_call = stackimg._CEPSTRA_PER_CALL
        try:
            stackimg._CEPSTRA_PER_CALL = 5
            if not np.array_equal(si.cepstralImage('power', rads=(5, 40), **kw), one):
                bad.append('the image depends on the number of patterns in each call')
        finally:
            stackimg._CEPSTRA_PER_CALL = per_call
        # so is one given as the default reference, and another scan shape
        avg = si.averagePattern()
        if not np.array_equal(si.cepstralImage('differential', rads=rings, reference=avg)
                              .reshape(3, -1), got['differential0'].astype(np.float32)):
            bad.append('the default reference is not the average pattern')
        if not np.array_equal(si.cepstralImage('power', rads=(5, 40), scan_shape=(3, 8), **kw),
                              one.reshape(3, 8)):
            bad.append('scan_shape does not only reshape the image')

        refusals = (('kind', lambda: si.cepstralImage('mean', rads=(5, 40))),
                    ('detector: none', lambda: si.cepstralImage()),
                    ('detector: two', lambda: si.cepstralImage(rads=(5, 40),
                                                               mask=np.ones((256, 256)))),
                    ('ring', lambda: si.cepstralImage(rads=(40, 5))),
                    ('list of rings', lambda: si.cepstralImage(rads=(5, 10, 20))),
                    ('ring past the edge', lambda: si.cepstralImage(rads=(5, 128))),
                    ('ring without pixels', lambda: si.cepstralImage(rads=(0.2, 0.4))),
                    ('ring of NaN', lambda: si.cepstralImage(rads=(5, float('nan')))),
                    ('center', lambda: si.cepstralImage(rads=(5, 40), center=(20, 128))),
                    ('mask size', lambda: si.cepstralImage(mask=np.ones((128, 128)))),
                    ('mask of NaN', lambda: si.cepstralImage(mask=np.full((256, 256), np.nan))),
                    ('mask with a center', lambda: si.cepstralImage(mask=np.ones((256, 256)),
                                                                    center=(128, 128))),
                    ('odd size', lambda: si.cepstralImage(rads=(5, 40), size=255)),
                    ('fft_size', lambda: si.cepstralImage(rads=(5, 40), fft_size=1022)),
                    ('floor', lambda: si.cepstralImage(rads=(5, 40), floor=0)),
                    ('reference', lambda: si.cepstralImage('differential', rads=(5, 40),
                                                           reference=avg[:-1])))
        for what, call in refusals:
            try:
                call()
                bad.append(f'a wrong {what} was accepted')
            except ValueError:
                pass
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS {nimg} images of {len(pats)} patterns match the sums of their cepstra '
              f'(worst {worst:.1g}) and numpy ({worst_np:.1g}): 3 kinds at 5 settings, rings, '
              f'disks and masks; generateBDF, odd patterns, blocks, scan_shape and '
              f'{len(refusals)} refusals all right')


def case_cepstralgpu(tmp, hidden=''):
    """
    StackImage.cepstralImage on the GPU against the CPU: the three kinds, rings and weighted
    masks, sizes with other prime factors, patterns that aren't square or have an odd number of
    rows, 16-bit scans, several calls to emaps, batches of any size (EMAPS_STEM4D_GPU_MEM), and
    repeat runs; and with too little GPU memory, 'gpu' says so and 'auto' uses the CPU. Passes,
    saying why, if the GPU can't be used. With *hidden*, CUDA_VISIBLE_DEVICES hides the GPU: it
    mustn't be used then.
    """
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, XDPImageError, stackimg

    rng = np.random.default_rng(13)
    pats, truth, scan = scan_groups(rng, rows=16, cols=25)
    bad, worst, nimg = [], 0.0, 0
    kw = {'size': 128, 'fft_size': 512}
    out = StringIO()
    with redirect_stdout(out):
        si = StackImage.from_array(pats, scan_shape=scan)
        cpu = si.cepstralImage('power', rads=(5, 40), device='cpu', **kw)
        # 'auto' as it is for a scan that takes long on the CPU: the GPU if it can
        stackimg._GPU_SECONDS = 0.0
        auto = si.cepstralImage('power', rads=(5, 40), **kw)
        try:
            gpu = si.cepstralImage('power', rads=(5, 40), device='gpu', **kw)
        except XDPImageError as e:
            why = str(e)
            gpu = None
    if gpu is None or hidden:
        if gpu is not None:
            print('RESULT FAIL the GPU was used though it is hidden')
        elif not np.array_equal(auto, cpu):
            print("RESULT FAIL without a GPU, 'auto' differs from the CPU")
        elif "can't make Cepstral STEM images: " not in why or why.endswith(': '):
            print(f'RESULT FAIL without a GPU, the message gives no reason: {why}')
        else:
            print(f"RESULT PASS 'auto' uses the CPU, and 'gpu' says: {why}")
        return
    with redirect_stdout(out):
        if not np.array_equal(auto, gpu):
            bad.append("'auto' differs from 'gpu'")
        if np.array_equal(gpu, cpu):
            bad.append('the GPU image is the CPU image, digit for digit: was the GPU used?')
        odd = StackImage.from_array(pats[:, :127, :131].copy(), scan_shape=scan)
        i16 = StackImage.from_array(np.round(pats).astype(np.int16), scan_shape=scan)
        rings = [(0, 3), (5, 20), (10.5, 40.25)]
        weights = rng.normal(size=(2, 100, 100))
        settings = [(si, {'rads': rings}, kw), (si, {'rads': rings}, {}),
                    (odd, {'mask': weights},
                     {'size': 100, 'fft_size': 735, 'floor': 20.0, 'blur': 40.0}),
                    (i16, {'mask': np.ones((144, 144))}, {'size': 144, 'fft_size': 144, 'blur': 0})]
        for kind in ('power', 'differential', 'patterson'):
            for k, (s, detector, kws) in enumerate(settings):
                a, b = (s.cepstralImage(kind, device=d, **detector, **kws).astype(np.float64)
                        for d in ('cpu', 'gpu'))
                # against the sum of the weights' magnitudes, as weighted sums can cancel
                scale = a
                if 'mask' in detector:
                    scale = s.cepstralImage(kind, device='cpu', mask=np.abs(detector['mask']), **kws)
                e = (np.abs(a - b) / scale).max()
                worst, nimg = max(worst, e), nimg + (len(a) if a.ndim == 3 else 1)
                if a.shape != b.shape or not e < 1e-5:
                    bad.append(f'{kind}, setting {k}: the GPU differs from the CPU by {e:.2g}')
        # the same, bit for bit, however the patterns are divided
        def same(what):
            if not np.array_equal(si.cepstralImage('power', rads=(5, 40), device='gpu', **kw), gpu):
                bad.append(f'the GPU image depends on {what}')
        same('the run')
        per_call, stackimg._CEPSTRA_PER_GPU_CALL = stackimg._CEPSTRA_PER_GPU_CALL, 150
        same('the number of patterns in each call')
        stackimg._CEPSTRA_PER_GPU_CALL = per_call
        os.environ['EMAPS_STEM4D_GPU_MEM'] = '20'
        same('the memory')
        # too little memory for one pattern
        os.environ['EMAPS_STEM4D_GPU_MEM'] = '1'
        try:
            si.cepstralImage('power', rads=(5, 40), device='gpu', **kw)
            bad.append('the GPU made the image in 1 MB')
        except XDPImageError as e:
            if 'too little GPU memory' not in str(e):
                bad.append(f'1 MB of GPU memory gives: {e}')
        if not np.array_equal(si.cepstralImage('power', rads=(5, 40), **kw), cpu):
            bad.append("'auto' with 1 MB of GPU memory differs from the CPU")
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS {nimg} images of {len(pats)} patterns on the GPU match the CPU '
              f'(worst {worst:.1g}): 3 kinds at 4 settings; the same bit for bit in repeat runs, '
              f"several calls and small batches; without memory for it, 'auto' uses the CPU")


def case_cepstralimagelicense(tmp):
    """Without a license the Cepstral STEM images are refused, with a license message."""
    import numpy as np
    from pyemaps import StackImage, XDPImageError
    try:
        si = StackImage.from_array(np.ones((4, 128, 128), dtype=np.float32))
        si.cepstralImage(rads=(5, 40))
        print('RESULT FAIL cepstralImage ran without a license')
    except XDPImageError as e:
        if 'license' in str(e).lower():
            print(f'RESULT PASS without a license, cepstralImage raises XDPImageError: '
                  f'{str(e)[:60]}...')
        else:
            print(f'RESULT FAIL the error does not mention the license: {e}')


def centering_scan(rows=5, cols=6, h=128, w=136):
    """A synthetic scan whose central beam drifts by a known sub-pixel amount: (patterns, true
    beam (column, row) per pattern)."""
    import numpy as np
    rng = np.random.default_rng(7)
    n = rows * cols
    yy, xx = np.mgrid[0:h, 0:w]
    true = np.column_stack([68 + rng.uniform(-4, 4, n), 64 + rng.uniform(-4, 4, n)])

    def disk(c, r, rad, amp):
        return amp * np.clip(rad + 0.5 - np.hypot(xx - c, yy - r), 0, 1)

    pats = np.empty((n, h, w), np.float32)
    for p in range(n):
        c, r = true[p]
        img = disk(c, r, 6, 1000) + 30 * np.exp(-((xx - c) ** 2 + (yy - r) ** 2) / 900)
        for gc, gr in ((25, 0), (-25, 0), (0, 25), (0, -25), (25, 25)):
            img += disk(c + gc, r + gr, 5, 200)
        pats[p] = img + rng.normal(0, 3, img.shape)
    return pats, true


def numpy_beam_centers(pats, ccol, crow, rad, t, relative, rmax):
    """The beam centers in numpy, step for step as emaps finds them."""
    import numpy as np
    out = np.full((len(pats), 2), np.nan)
    cc, cr = np.meshgrid(np.arange(int(np.floor(ccol - rad)), int(np.ceil(ccol + rad)) + 1),
                         np.arange(int(np.floor(crow - rad)), int(np.ceil(crow + rad)) + 1))
    inside = (cc - ccol) ** 2 + (cr - crow) ** 2 < rad * rad
    cc, cr = cc[inside], cr[inside]
    for p, img in enumerate(pats):
        v = img[cr, cc]
        on = v > (t * v.max() if relative else t)
        if not on.any():
            continue

        def centroid(x, y, near):
            k = on & ((cc - x) ** 2 + (cr - y) ** 2 < rmax * rmax) if near else on
            return (cc[k].mean(), cr[k].mean()) if k.any() else None

        if rmax <= 0:
            out[p] = centroid(0, 0, False)
            continue
        x, y, settled, found = ccol, crow, False, False
        for _ in range(10):
            nxt = centroid(x, y, True)
            if nxt is None:
                break
            found = True
            moved = abs(nxt[0] - x) + abs(nxt[1] - y)
            x, y = nxt
            if moved < 0.05:
                settled = True
                break
        if settled:
            out[p] = (x, y)
        elif found:
            out[p] = centroid(ccol, crow, True)
    return out


def numpy_shift(pats, shifts, subpixel):
    """Each pattern moved by its (column, row) shift, wrapping around the edges."""
    import numpy as np
    out = np.empty(pats.shape, np.float64)
    for p, img in enumerate(pats.astype(np.float64)):
        sc, sr = shifts[p]
        if np.isnan(sc):
            out[p] = img
        elif not subpixel:
            # rounded half away from 0, as C's lround
            ic, ir = (int(np.sign(v) * np.floor(abs(v) + 0.5)) for v in (sc, sr))
            out[p] = np.roll(img, (ir, ic), (0, 1))
        else:
            ic, ir = int(np.floor(sc)), int(np.floor(sr))
            fc, fr = sc - ic, sr - ir
            out[p] = ((1 - fr) * ((1 - fc) * np.roll(img, (ir, ic), (0, 1))
                                  + fc * np.roll(img, (ir, ic + 1), (0, 1)))
                      + fr * ((1 - fc) * np.roll(img, (ir + 1, ic), (0, 1))
                              + fc * np.roll(img, (ir + 1, ic + 1), (0, 1))))
    return out


def numpy_align_shifts(pats, ref, mask, m):
    """The shifts that line each pattern up with ref over the mask: the best whole-pixel shift
    by correlation, refined by a parabola along each axis; NaN for a pattern flat at every shift."""
    import numpy as np
    idx = np.flatnonzero(mask > 0.5)
    mr, mc = np.divmod(idx, pats.shape[2])
    z = ref.ravel()[idx].astype(np.float64)
    z = (z - z.mean()) / np.linalg.norm(z - z.mean())
    out = np.full((len(pats), 2), np.nan)

    def vertex(cm, c0, cp):
        den = cm - 2 * c0 + cp
        return 0.0 if den >= 0 else float(np.clip(0.5 * (cm - cp) / den, -0.5, 0.5))

    for p, img in enumerate(pats):
        corr = np.full((2 * m + 1, 2 * m + 1), -2.0)
        for dr in range(-m, m + 1):
            for dc in range(-m, m + 1):
                v = img[(mr + dr) % pats.shape[1], (mc + dc) % pats.shape[2]].astype(np.float64)
                n = np.linalg.norm(v - v.mean())
                if n > 0:
                    corr[dr + m, dc + m] = z @ (v - v.mean()) / n
        if corr.max() <= -2:
            continue
        bi, bj = np.unravel_index(np.argmax(corr), corr.shape)
        fc = vertex(*corr[bi, bj - 1:bj + 2]) if 0 < bj < 2 * m else 0.0
        fr = vertex(*corr[bi - 1:bi + 2, bj]) if 0 < bi < 2 * m else 0.0
        out[p] = (-((bj - m) + fc), -((bi - m) + fr))
    return out


def numpy_neighbor_average(pats, rows, cols, size):
    import numpy as np
    h = size // 2
    a = pats.reshape(rows, cols, *pats.shape[1:]).astype(np.float64)
    return np.stack([a[max(0, i - h):i + h + 1, max(0, j - h):j + h + 1].mean((0, 1))
                     for i in range(rows) for j in range(cols)])


def case_centering(tmp, out_file=None):
    """findBeamCenters, findShifts, shiftPatterns, centerPatterns and averageNeighbors against
    numpy transcriptions, and against the known drift of a synthetic scan."""
    import numpy as np
    from pyemaps import StackImage
    from pyemaps.expimage import read_image

    def patterns(img):
        # held in memory, or in a temporary file if memory is short
        data = img._stack if img._stack is not None else read_image(img.fname).data
        return np.asarray(data, dtype=np.float64).reshape(pats.shape)

    pats, true = centering_scan()
    n, h, w = pats.shape
    si = StackImage.from_array(pats, scan_shape=(5, 6))
    fails, notes, saved = [], [], {}
    peak = float(pats.max())

    # beam centers: the three ways of thresholding and refining
    for kw in ({'threshold': 500.0}, {'fraction': 0.5}, {'fraction': 0.5, 'rmax': 8.0}):
        got = si.findBeamCenters((68, 64), 14, **kw)
        ref = numpy_beam_centers(pats, 68, 64, 14, kw.get('threshold', kw.get('fraction')),
                                 'threshold' not in kw, kw.get('rmax', 0.0))
        d, off = np.max(np.abs(got - ref)), np.max(np.abs(got - true))
        if not (d < 1e-4 and off < 0.3):
            fails.append(f'findBeamCenters {kw}: {d:.1e} px from numpy, {off:.2f} from the truth')
        saved['centers_' + '_'.join(kw)] = got
    one = si.findBeamCenters((68, 64), 14, pattern=7)
    if not np.array_equal(one, si.findBeamCenters((68, 64), 14)[7]):
        fails.append('findBeamCenters(pattern=7) differs from its row of all of them')
    if not np.all(np.isnan(si.findBeamCenters((68, 64), 14, threshold=1e6))):
        fails.append('a threshold above every pixel did not give NaN')

    # shifts: rounded and sub-pixel, with a NaN pattern and a half-pixel one
    shifts = np.array((68.0, 64.0)) - true
    shifts[3] = np.nan
    shifts[4] = (2.5, -1.5)
    for sub in (False, True):
        moved = si.shiftPatterns(shifts.reshape(5, 6, 2), subpixel=sub)
        got = patterns(moved)
        d = np.max(np.abs(got - numpy_shift(pats, shifts, sub)))
        if not d < 1e-5 * peak:
            fails.append(f'shiftPatterns(subpixel={sub}): {d:.2g} from numpy')
        if moved.scan_shape != (5, 6):
            fails.append(f'shiftPatterns lost the scan shape: {moved.scan_shape}')
        saved[f'shifted_{sub}'] = got.astype(np.float32)

    # lining up with a reference over three disks
    yy, xx = np.mgrid[0:h, 0:w]
    mask = ((np.hypot(xx - 93, yy - 64) < 9) | (np.hypot(xx - 43, yy - 64) < 9)
            | (np.hypot(xx - 68, yy - 89) < 9)).astype(np.float32)
    got = si.findShifts(mask=mask, max_shift=10)
    d = np.max(np.abs(got - numpy_align_shifts(pats, pats[0], mask, 10)))
    off = np.max(np.abs(got - (true[0] - true)))
    if not (d < 1e-4 and off < 0.2):
        fails.append(f'findShifts: {d:.1e} px from numpy, {off:.2f} from the truth')
    if not np.array_equal(got, si.findShifts(reference=pats[0], mask=mask, max_shift=10)):
        fails.append('findShifts: the default reference is not the first pattern')
    saved['align'] = got

    # the same with every pixel, with all but a saturated beam's, and with the disks, also for a flat
    # pattern and a blank one (not flat where the shift brings the beam into the mask)
    some = pats[:8].astype(np.float32)
    some[5], some[6] = 7.0, 0.0
    hot = some.copy()
    hot[:, np.hypot(xx - 68, yy - 64) < 5] = 1e6
    for name, data, m, none in (
            ('every pixel', some, np.ones((h, w)), [5, 6]),
            ('all but the beam', hot, np.hypot(xx - 68, yy - 64) > 9, []),
            ('disks', some, mask, [5, 6])):
        got = StackImage.from_array(data).findShifts(mask=m, max_shift=6)
        ref = numpy_align_shifts(data, data[0], np.asarray(m, dtype=np.float32), 6)
        bad = np.flatnonzero(np.isnan(got[:, 0])).tolist()
        if bad != none or not np.allclose(got, ref, rtol=0, atol=1e-4, equal_nan=True):
            fails.append(f'findShifts, {name}: {np.nanmax(np.abs(got - ref)):.1e} px from numpy, '
                         f'NaN for patterns {bad}, not {none}')
        saved[f'align {name}'] = got
    # centering, then averaging neighbors
    centered, centers = si.centerPatterns((68, 64), 14, rmax=8.0)
    spread = np.ptp(centered.findBeamCenters((68, 64), 14, rmax=8.0), axis=0).max()
    if not spread < 1.0:
        fails.append(f'centerPatterns left the beams spread over {spread:.2f} pixels')
    for size in (3, 5):
        avg = si.averageNeighbors(size)
        got = patterns(avg)
        d = np.max(np.abs(got - numpy_neighbor_average(pats, 5, 6, size)))
        if not d < 1e-5 * peak:
            fails.append(f'averageNeighbors({size}): {d:.2g} from numpy')
        if avg.scan_shape != (5, 6):
            fails.append(f'averageNeighbors lost the scan shape: {avg.scan_shape}')
        saved[f'neighbors_{size}'] = got.astype(np.float32)

    refusals = [
        ('circle outside', lambda: si.findBeamCenters((10, 64), 14)),
        ('fraction 1', lambda: si.findBeamCenters((68, 64), 14, fraction=1.0)),
        ('rmax 0', lambda: si.findBeamCenters((68, 64), 14, rmax=0)),
        ('pattern out of range', lambda: si.findBeamCenters((68, 64), 14, pattern=n)),
        ('max_shift 0', lambda: si.findShifts(max_shift=0)),
        ('max_shift too large', lambda: si.findShifts(max_shift=40)),
        ('flat reference', lambda: si.findShifts(reference=np.ones((h, w)))),
        ('shifts too few', lambda: si.shiftPatterns(np.zeros((n - 1, 2)))),
        ('shift too large', lambda: si.shiftPatterns(np.full((n, 2), 1e4))),
        ('size 4', lambda: si.averageNeighbors(4)),
        ('size 17', lambda: si.averageNeighbors(17)),
        ('no scan shape', lambda: StackImage.from_array(pats).averageNeighbors()),
    ]
    for name, call in refusals:
        try:
            call()
            fails.append(f'not refused: {name}')
        except ValueError:
            pass
    if out_file:
        np.savez(out_file, **saved)
    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
    else:
        print(f'RESULT PASS {n} patterns: beam centers (3 ways) and shifts to align match numpy '
              f'and the known drift; whole-pixel and sub-pixel shifts and 3 x 3 and 5 x 5 '
              f'neighbor averages match numpy; centering leaves {spread:.2f} px of drift; '
              f'{len(refusals)} refusals')


def case_centeringlicense(tmp):
    """Without a license, centering and neighbor averages are refused with a license message."""
    import numpy as np
    from pyemaps import StackImage, XDPImageError
    calls = {'findBeamCenters': lambda s: s.findBeamCenters((64, 64), 10),
             'findShifts': lambda s: s.findShifts(),
             'shiftPatterns': lambda s: s.shiftPatterns(np.zeros((4, 2))),
             'centerPatterns': lambda s: s.centerPatterns((64, 64), 10),
             'averageNeighbors': lambda s: s.averageNeighbors()}
    bad = []
    for name, call in calls.items():
        si = StackImage.from_array(np.ones((4, 128, 128), dtype=np.float32), scan_shape=(2, 2))
        try:
            call(si)
            bad.append(f'{name} ran')
        except XDPImageError as e:
            if 'license' not in str(e).lower():
                bad.append(f'{name}: {e}')
    if bad:
        print('RESULT FAIL without a license: ' + '; '.join(bad))
    else:
        print(f'RESULT PASS without a license, all {len(calls)} methods raise XDPImageError '
              f'with a license message')

def fem_scan(rows=4, cols=5, h=128, w=136, center=(68.3, 63.7)):
    """A synthetic scan for FEM: speckle under a smooth halo, with a speckled ring at radius 30
    in the first half of the scan's patterns, as if ordered there, and a constant ring at radius
    45 in every pattern."""
    import numpy as np
    rng = np.random.default_rng(11)
    n = rows * cols
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.hypot(xx - center[0], yy - center[1])
    halo = 200 * np.exp(-r / 40) + 20
    pats = np.empty((n, h, w), np.float32)
    for p in range(n):
        img = halo * rng.exponential(1.0, (h, w)) ** 0.3
        if p < n // 2:
            ring = (r >= 28) & (r < 33)
            img[ring] *= rng.exponential(1.0, ring.sum()) * 2
        img[(r >= 45) & (r < 47)] = 500.0
        pats[p] = img
    return pats


def numpy_fluctuation(pats, ccol, crow, rmin, nk, width, angle=0.0, band=0.0, mask=None):
    """stackFluctuation in numpy, ring by ring: (variances, means), each (patterns, rings)."""
    import numpy as np
    n, h, w = pats.shape
    yy, xx = np.mgrid[0:h, 0:w]
    dc, dr = xx - ccol, yy - crow
    r = np.hypot(dc, dr)
    keep = np.ones((h, w), bool)
    if mask is not None:
        keep &= mask > 0.5
    if band > 0:
        keep &= (np.abs(dr) > band) & (np.abs(dc) > band)
    if angle > 0:
        th = np.where(r > 0, np.degrees(np.arctan2(-dr, dc)), 0.0) % 360
        d = th % 90
        keep &= np.minimum(d, 90 - d) > angle
    b = np.floor(r).astype(int)
    a = pats.reshape(n, -1).astype(np.float64)
    var = np.full((n, nk), np.nan)
    mean = np.full((n, nk), np.nan)
    for k in range(nk):
        sel = (keep & (b >= rmin + k) & (b < rmin + k + width)).ravel()
        m = sel.sum()
        if m == 0:
            continue
        s1, s2 = a[:, sel].sum(1), (a[:, sel] ** 2).sum(1)
        ok = s1 != 0
        var[ok, k] = s2[ok] * m / s1[ok] ** 2 - 1
        mean[:, k] = s1 / m
    return var, mean


def disk_scan(rows=4, cols=5, h=128, w=136):
    """A synthetic scan for g vectors: a central beam and two diffracted disks that drift with
    it, the first at a known, varying spacing: (patterns, true beam (column, row), true g of
    the first disk (column, row))."""
    import numpy as np
    rng = np.random.default_rng(13)
    n = rows * cols
    yy, xx = np.mgrid[0:h, 0:w]
    beam = np.column_stack([68 + rng.uniform(-2, 2, n), 64 + rng.uniform(-2, 2, n)])
    strain = np.linspace(-0.02, 0.02, n)
    g1 = np.column_stack([30 * (1 + strain), -12 * (1 + strain)])   # up and to the right

    def disk(c, r, rad, amp):
        return amp * np.clip(rad + 0.5 - np.hypot(xx - c, yy - r), 0, 1)

    pats = np.empty((n, h, w), np.float32)
    for p in range(n):
        c, r = beam[p]
        img = (disk(c, r, 6, 1000) + disk(c + g1[p, 0], r + g1[p, 1], 5, 300)
               + disk(c - 25, r + 20, 5, 300) + 40)
        pats[p] = img + rng.normal(0, 2, img.shape)
    return pats, beam, g1


def numpy_disk_positions(pats, disks):
    """stackDiskPositions in numpy: (patterns, disks, 2)."""
    import numpy as np
    out = np.full((len(pats), len(disks), 2), np.nan)
    for d, ((c, r), rad) in enumerate(disks):
        R = int(np.floor(rad + 0.5))
        c0, r0 = int(np.floor(c + 0.5)) - R, int(np.floor(r + 0.5)) - R
        s = 2 * R
        for p, img in enumerate(pats):
            box = img[r0:r0 + s, c0:c0 + s].astype(np.float64)
            border = np.concatenate([box[0], box[-1], box[1:-1, 0], box[1:-1, -1]])
            y = box - border.mean()
            y[y <= 0] = 0
            if y.sum() > 0:
                ii, jj = np.mgrid[0:s, 0:s]
                out[p, d] = (c0 + (jj * y).sum() / y.sum(), r0 + (ii * y).sum() / y.sum())
    return out


def case_fem(tmp, out_file=None):
    """fluctuationSpectra, fluctuationSpectrum, fluctuationImage, findDiskPositions and
    gVectorMaps against numpy transcriptions, and the g vectors against a known strain."""
    import numpy as np
    from pyemaps import StackImage

    pats = fem_scan()
    n, h, w = pats.shape
    c = (68.3, 63.7)
    si = StackImage.from_array(pats, scan_shape=(4, 5))
    fails, saved = [], {}

    def close(a, b, rel=2e-5):
        same_nan = np.array_equal(np.isnan(a), np.isnan(b))
        d = np.nanmax(np.abs(a - b) / np.maximum(np.abs(b), 1e-3)) if np.any(~np.isnan(b)) else 0
        return same_nan and d < rel, d

    # spectra: default rings, then with each cut-off and a mask, and wider rings
    yy, xx = np.mgrid[0:h, 0:w]
    stop = (np.abs(xx - 100) > 6) | (np.abs(yy - 63) > 6)       # a beam stop to leave out
    settings = [dict(), dict(angle=10.0), dict(band=3.0), dict(mask=stop),
                dict(width=4, rmin=5, rmax=50, angle=5.0, band=2.0)]
    for kw in settings:
        radii, var, mean = si.fluctuationSpectra(c, **kw)
        width = kw.get('width', 1)
        rv, rm = numpy_fluctuation(pats, *c, int(radii[0]), len(radii), width,
                                   kw.get('angle', 0.0), kw.get('band', 0.0), kw.get('mask'))
        okv, dv = close(var, rv)
        okm, dm = close(mean, rm)
        name = ', '.join(k for k in kw) or 'defaults'
        if not (okv and okm):
            fails.append(f'fluctuationSpectra({name}): variance {dv:.1e}, mean {dm:.1e} from '
                         f'numpy')
        saved['spectra_' + name.replace(', ', '_')] = var
    radii, var, mean = si.fluctuationSpectra(c)
    if radii[0] != 0 or radii[-1] + 1 > min(c[0], c[1], w - 1 - c[0], h - 1 - c[1]):
        fails.append(f'default rings {radii[0]} to {radii[-1]} do not end at the nearest edge')
    # the constant ring has no fluctuation; the ordered half fluctuates more at radius 30
    if not np.all(np.abs(var[:, 45]) < 1e-6):
        fails.append(f'the constant ring at 45 has variance {np.abs(var[:, 45]).max():.1e}')
    if not var[:n // 2, 30].min() > 2 * var[n // 2:, 30].max():
        fails.append('the ordered half does not stand out at radius 30')
    one = si.fluctuationSpectra(c, pattern=7)
    if not (np.array_equal(one[1], var[7], equal_nan=True)
            and np.array_equal(one[2], mean[7], equal_nan=True)):
        fails.append('fluctuationSpectra(pattern=7) differs from its row of all of them')
    masked = np.zeros(h * w, bool).reshape(h, w)
    nv = si.fluctuationSpectra(c, mask=masked, pattern=0)[1]
    if not np.all(np.isnan(nv)):
        fails.append('a mask leaving out every pixel did not give NaN')

    # the scan's spectrum: the mean over the patterns scan_mask picks
    pick = np.zeros((4, 5), bool)
    pick[:2] = True
    r2, v2, m2 = si.fluctuationSpectrum(c, scan_mask=pick)
    if not (np.allclose(v2, np.nanmean(var[:n // 2], 0), rtol=1e-6, equal_nan=True)
            and np.allclose(m2, np.nanmean(mean[:n // 2], 0), rtol=1e-6, equal_nan=True)):
        fails.append('fluctuationSpectrum(scan_mask) is not the mean of the picked spectra')
    rall = si.fluctuationSpectrum(c)[1]
    if not np.allclose(rall, np.nanmean(var, 0), rtol=1e-6, equal_nan=True):
        fails.append('fluctuationSpectrum is not the mean of all the spectra')
    saved['spectrum'] = v2

    # one ring's map
    img = si.fluctuationImage(c, 28, 33, angle=4.0)
    ref = numpy_fluctuation(pats, *c, 28, 1, 5, 4.0)[0][:, 0].reshape(4, 5)
    ok, d = close(img, ref)
    if not ok or img.shape != (4, 5):
        fails.append(f'fluctuationImage: {d:.1e} from numpy, shape {img.shape}')
    saved['image'] = img

    # disks and g vectors
    dpats, beam, g1 = disk_scan()
    ds = StackImage.from_array(dpats, scan_shape=(4, 5))
    disks = [((98, 52), 11), ((68, 64), 10), ((43, 84), 11)]
    pos = ds.findDiskPositions(disks)
    d = np.max(np.abs(pos - numpy_disk_positions(dpats, disks)))
    off = np.max(np.abs(pos[:, 1] - beam))
    if not (d < 1e-3 and off < 0.3):
        fails.append(f'findDiskPositions: {d:.1e} px from numpy, beam {off:.2f} from the truth')
    if not np.array_equal(ds.findDiskPositions(disks, pattern=5), pos[5]):
        fails.append('findDiskPositions(pattern=5) differs from its row of all of them')
    g, length, angle = ds.gVectorMaps(disks[0], disks[1])
    gerr = np.max(np.abs(g.reshape(-1, 2) - g1))
    true_len = np.hypot(g1[:, 0], g1[:, 1]).reshape(4, 5)
    strain = length[0, 0] / length - 1           # against the first scan point
    true_strain = true_len[0, 0] / true_len - 1
    serr = np.max(np.abs(strain - true_strain))
    aerr = np.max(np.abs(angle - np.degrees(np.arctan2(12, 30))))
    if not (gerr < 0.3 and serr < 0.005 and aerr < 0.5 and g.shape == (4, 5, 2)):
        fails.append(f'gVectorMaps: g {gerr:.2f} px, strain {serr:.4f}, angle {aerr:.2f} deg '
                     f'from the truth')
    # the opposite disk, down and to the left: the angle's quadrant
    a3 = ds.gVectorMaps(disks[2], disks[1])[2]
    if not np.max(np.abs(a3 - np.degrees(np.arctan2(-20, -25)))) < 0.5:
        fails.append(f'gVectorMaps: the angle {a3.mean():.1f} is not in the third quadrant')
    flat = StackImage.from_array(np.full((4, 128, 128), 5.0, np.float32), scan_shape=(2, 2))
    if not np.all(np.isnan(flat.findDiskPositions([((64, 64), 8)]))):
        fails.append('a flat box did not give NaN')
    saved['positions'] = pos

    refusals = [
        ('center outside', lambda: si.fluctuationSpectra((w + 5, 10))),
        ('width 0', lambda: si.fluctuationSpectra(c, width=0)),
        ('rmin negative', lambda: si.fluctuationSpectra(c, rmin=-1)),
        ('rmax below rmin', lambda: si.fluctuationSpectra(c, rmin=20, rmax=10)),
        ('rings too far', lambda: si.fluctuationSpectra(c, rmax=1000)),
        ('angle 45', lambda: si.fluctuationSpectra(c, angle=45.0)),
        ('band negative', lambda: si.fluctuationSpectra(c, band=-1)),
        ('mask wrong size', lambda: si.fluctuationSpectra(c, mask=np.ones((5, 5)))),
        ('pattern out of range', lambda: si.fluctuationSpectra(c, pattern=n)),
        ('scan_mask wrong size', lambda: si.fluctuationSpectrum(c, scan_mask=np.ones(3))),
        ('scan_mask picks none', lambda: si.fluctuationSpectrum(c, scan_mask=np.zeros(n))),
        ('ring inner >= outer', lambda: si.fluctuationImage(c, 30, 30)),
        ('no disks', lambda: ds.findDiskPositions([])),
        ('disk box outside', lambda: ds.findDiskPositions([((5, 64), 9)])),
        ('disk radius 0.4', lambda: ds.findDiskPositions([((64, 64), 0.4)])),
        ('disk not a pair', lambda: ds.findDiskPositions([(64, 64, 9)])),
    ]
    for name, call in refusals:
        try:
            call()
            fails.append(f'not refused: {name}')
        except ValueError:
            pass
    if out_file:
        np.savez(out_file, **saved)
    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
    else:
        print(f'RESULT PASS {n} patterns: fluctuation spectra ({len(settings)} settings), the '
              f'scan spectrum and a ring map match numpy; disk positions match numpy and the '
              f'drifting beam; g vectors recover a 2% strain within {serr:.4f} and the angle '
              f'within {aerr:.2f} deg; {len(refusals)} refusals')


def case_femlicense(tmp):
    """Without a license, the FEM and g-vector methods are refused with a license message."""
    import numpy as np
    from pyemaps import StackImage, XDPImageError
    calls = {'fluctuationSpectra': lambda s: s.fluctuationSpectra((64, 64)),
             'fluctuationSpectrum': lambda s: s.fluctuationSpectrum((64, 64)),
             'fluctuationImage': lambda s: s.fluctuationImage((64, 64), 10, 20),
             'findDiskPositions': lambda s: s.findDiskPositions([((64, 64), 8)]),
             'gVectorMaps': lambda s: s.gVectorMaps(((80, 64), 8), ((64, 64), 8))}
    bad = []
    for name, call in calls.items():
        si = StackImage.from_array(np.ones((4, 128, 128), dtype=np.float32), scan_shape=(2, 2))
        try:
            call(si)
            bad.append(f'{name} ran')
        except XDPImageError as e:
            if 'license' not in str(e).lower():
                bad.append(f'{name}: {e}')
    if bad:
        print('RESULT FAIL without a license: ' + '; '.join(bad))
    else:
        print(f'RESULT PASS without a license, all {len(calls)} methods raise XDPImageError '
              f'with a license message')


def ring_pattern(rng, h=128, w=136, center=(70.4, 61.7), eps2=0.03, phi2=25.0, eps3=0.004,
                 phi3=10.0, rings=((22, 300.0), (36, 200.0), (52, 120.0)), scale=1.0):
    """A ring pattern with a known center and lens distortion, with Poisson noise: each ring at
    its radius R / (1 + e2 cos 2(a - phi2) + e3 cos 3(a - phi3)), on a falling background."""
    import numpy as np
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    dx, dy = xx - center[0], yy - center[1]
    rho, al = np.hypot(dx, dy), np.arctan2(-dy, dx)
    f = (1 + eps2 * np.cos(2 * (al - np.radians(phi2))) +
         eps3 * np.cos(3 * (al - np.radians(phi3))))
    rt = rho / f
    img = 150 * np.exp(-rho / 40)
    for R, a in rings:
        img += scale * a * np.exp(-0.5 * ((rt - R) / 1.2) ** 2)
    return rng.poisson(img).astype(np.float32)


def numpy_radial_profile(img, ccol, crow, terms, nbin, mask=None):
    """A numpy transcription of radialProfile: each pixel's radius divided by 1 + e(a), e the
    rings' 2- and 3-fold terms over their radii, interpolated between the rings, and binned to the
    nearest whole pixel."""
    import numpy as np
    h, w = img.shape
    ccol, crow = float(np.float32(ccol)), float(np.float32(crow))
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    dc, dr = xx - ccol, yy - crow
    rho = np.sqrt(dc * dc + dr * dr)
    t = np.asarray(terms, dtype=np.float32).astype(float).reshape(-1, 5)
    keep = np.ones((h, w), bool) if mask is None else np.asarray(mask) > 0.5
    if len(t):
        t = t[np.argsort(t[:, 0], kind='stable')]
        rel = t[:, 1:] / t[:, :1]
        e = np.stack([np.interp(rho, t[:, 0], rel[:, j]) for j in range(4)])
        al = np.arctan2(-dr, dc)
        s = 1 + e[0] * np.cos(2 * al) + e[1] * np.sin(2 * al) + e[2] * np.cos(3 * al) + \
            e[3] * np.sin(3 * al)
        s = np.where(rho > 0, s, 1.0)
        keep &= s > 0.5
        rho = rho / s
    b = np.floor(rho + 0.5).astype(int)
    keep &= b < nbin
    sums = np.bincount(b[keep], weights=img[keep].astype(float), minlength=nbin)[:nbin]
    cnt = np.bincount(b[keep], minlength=nbin)[:nbin]
    with np.errstate(invalid='ignore', divide='ignore'):
        return np.where(cnt > 0, sums / cnt, np.nan)


def numpy_pixel_correlation(pats, image):
    """Each pixel's correlation coefficient with the image over the scan points it keeps."""
    import numpy as np
    y = np.asarray(image, float).ravel()
    keep = ~np.isnan(y)
    x = pats[keep].reshape(np.count_nonzero(keep), -1).astype(float)
    yc = y[keep] - y[keep].mean()
    xc = x - x.mean(axis=0)
    sxx = (xc * xc).sum(axis=0)
    r = (xc * yc[:, None]).sum(axis=0) / np.sqrt(np.where(sxx > 0, sxx, 1) * (yc * yc).sum())
    return np.where(sxx > 0, r, 0.0).reshape(pats.shape[1:])


def case_rings(tmp, out_file=None):
    """fit_rings and fitRings against a known center and distortion; radial_profile and
    radialProfiles against a numpy transcription; pixelCorrelation against numpy and a known
    source of contrast."""
    import numpy as np
    from pyemaps import StackImage, fit_rings, radial_profile, RingFit

    rng = np.random.default_rng(7)
    fails, saved = [], {}
    c0 = (70.4, 61.7)
    img = ring_pattern(rng)
    h, w = img.shape
    fit = fit_rings(img, (68, 64), [(22, 5), (36, 5), (52, 5)])
    cerr = np.hypot(fit.center[0] - c0[0], fit.center[1] - c0[1])
    eerr = np.max(np.abs(fit.ellipticity - 0.03))
    aerr = np.max(np.abs(fit.ellipse_angle - 25.0))
    rerr = np.max(np.abs(fit.radii - [22, 36, 52]))
    if not (isinstance(fit, RingFit) and cerr < 0.1 and eerr < 0.002 and aerr < 1.0 and
            rerr < 0.15 and np.all(fit.npeaks >= 350)):
        fails.append(f'fit_rings: center {cerr:.3f} px, ellipticity {eerr:.4f}, angle '
                     f'{aerr:.2f} deg, radii {rerr:.3f} px from the truth; peaks {fit.npeaks}')
    # the peaks lie on the fitted rings, and ring() draws them
    for k in range(3):
        p = fit.peaks[k]
        ok = ~np.isnan(p[:, 0])
        a = np.arange(360.0)[ok]
        d = np.hypot(*(p[ok] - fit.ring(k, a)).T)
        if not np.sqrt(np.mean(d ** 2)) < 2 * fit.rms[k] + 0.05:
            fails.append(f'ring {k}: its peaks are {np.sqrt(np.mean(d ** 2)):.2f} px from ring()')
    # a fixed background, and plain radii (width 5)
    fit2 = fit_rings(img, (68, 64), [22, 36, 52], threshold=float(np.median(img)))
    if not np.hypot(fit2.center[0] - c0[0], fit2.center[1] - c0[1]) < 0.3:
        fails.append(f'fit_rings with a threshold: center {fit2.center}')
    saved['fit_terms'] = fit.terms
    saved['fit_center'] = np.array(fit.center)

    # the profile, corrected and not, against numpy; correcting sharpens the rings
    yy, xx = np.mgrid[0:h, 0:w]
    stop = (np.abs(xx - 100) > 6) | (np.abs(yy - 60) > 6)
    for name, kw, terms in (('plain', dict(center=fit.center), np.zeros((0, 5))),
                            ('corrected', dict(fit=fit), fit.terms),
                            ('masked', dict(fit=fit, mask=stop, rmax=80), fit.terms)):
        radii, prof = radial_profile(img, **kw)
        ref = numpy_radial_profile(img, *fit.center, terms, len(radii), kw.get('mask'))
        same_nan = np.array_equal(np.isnan(prof), np.isnan(ref))
        d = np.nanmax(np.abs(prof - ref) / np.maximum(np.abs(ref), 1e-3))
        if not (same_nan and d < 2e-5):
            fails.append(f'radial_profile ({name}): {d:.1e} from numpy')
        saved['profile_' + name] = prof
    if radii[-1] != 80:
        fails.append(f'rmax=80 gave radii to {radii[-1]}')

    def height(p, R):
        q = p[R - 7:R + 8]
        return float(np.nanmax(q) - np.nanmin(q))
    plain, corr = saved['profile_plain'], saved['profile_corrected']
    gain = [height(corr, R) / height(plain, R) for R in (22, 36, 52)]
    if not (all(g > 1.02 for g in gain) and gain[2] > gain[0]):
        fails.append(f'correcting did not sharpen the rings: peak heights x{gain}')

    # a scan of such patterns, the rings brightening across it
    n = 12
    pats = np.stack([ring_pattern(rng, scale=0.5 + q / n) for q in range(n)])
    si = StackImage.from_array(pats, scan_shape=(3, 4))
    sfit = si.fitRings((68, 64), [(22, 5), (36, 5), (52, 5)])
    afit = fit_rings(si.averagePattern(), (68, 64), [(22, 5), (36, 5), (52, 5)])
    if not (np.array_equal(sfit.terms, afit.terms) and sfit.center == afit.center):
        fails.append('fitRings differs from fit_rings of the mean pattern')
    radii, profs = si.radialProfiles(fit=sfit)
    ref = np.stack([numpy_radial_profile(p, *sfit.center, sfit.terms, len(radii)) for p in pats])
    d = np.nanmax(np.abs(profs - ref) / np.maximum(np.abs(ref), 1e-3))
    if not d < 2e-5:
        fails.append(f'radialProfiles: {d:.1e} from numpy')
    if not np.array_equal(si.radialProfiles(fit=sfit, pattern=5)[1], profs[5]):
        fails.append('radialProfiles(pattern=5) differs from its row of all of them')
    if not np.array_equal(radial_profile(pats[5], fit=sfit)[1], profs[5]):
        fails.append('radial_profile of pattern 5 differs from radialProfiles')
    saved['profiles'] = profs

    # pixel correlation: half the scan has a disk at (100, 40), the other half one at (40, 90)
    ds = rng.poisson(20.0, size=(n, h, w)).astype(np.float32)
    lit = np.arange(n) % 2 == 0
    ds[np.ix_(lit, range(36, 45), range(96, 105))] += 200
    ds[np.ix_(~lit, range(86, 95), range(36, 45))] += 200
    dsi = StackImage.from_array(ds, scan_shape=(3, 4))
    image = lit.astype(float).reshape(3, 4)
    cmap = dsi.pixelCorrelation(image)
    d = np.max(np.abs(cmap - numpy_pixel_correlation(ds, image)))
    hot, cold = cmap[36:45, 96:105].min(), cmap[86:95, 36:45].max()
    if not (d < 2e-5 and cmap.shape == (h, w) and hot > 0.99 and cold < -0.99):
        fails.append(f'pixelCorrelation: {d:.1e} from numpy, lit disk {hot:.3f}, other '
                     f'{cold:.3f}')
    part = image.copy()
    part[0, :2] = np.nan
    d2 = np.max(np.abs(dsi.pixelCorrelation(part) - numpy_pixel_correlation(ds, part)))
    if not d2 < 2e-5:
        fails.append(f'pixelCorrelation with NaN points: {d2:.1e} from numpy')
    const = StackImage.from_array(np.full((4, 128, 128), 3.0, np.float32), scan_shape=(2, 2))
    if not np.all(const.pixelCorrelation(np.arange(4.0)) == 0):
        fails.append('pixels that never change did not score 0')
    saved['pixel_correlation'] = cmap

    refusals = [
        ('center outside', lambda: fit_rings(img, (w + 3, 10), [22])),
        ('no rings', lambda: fit_rings(img, c0, [])),
        ('17 rings', lambda: fit_rings(img, c0, [30] * 17)),
        ('width 0', lambda: fit_rings(img, c0, [(22, 0)])),
        ('radius below width', lambda: fit_rings(img, c0, [(4, 5)])),
        ('ring not there', lambda: fit_rings(np.full((128, 128), 7.0), (64, 64), [30])),
        ('threshold inf', lambda: fit_rings(img, c0, [22], threshold=np.inf)),
        ('image 1-D', lambda: fit_rings(img[0], c0, [22])),
        ('image NaN', lambda: fit_rings(np.where(xx == 3, np.nan, img), c0, [22])),
        ('profile fit not a RingFit', lambda: radial_profile(img, fit=(1, 2))),
        ('profile rmax negative', lambda: radial_profile(img, c0, rmax=-1)),
        ('profile mask wrong size', lambda: radial_profile(img, c0, mask=np.ones((5, 5)))),
        ('profiles pattern out of range', lambda: si.radialProfiles(c0, pattern=n)),
        ('correlation wrong size', lambda: dsi.pixelCorrelation(np.ones(5))),
        ('correlation flat', lambda: dsi.pixelCorrelation(np.ones(n))),
        ('correlation one point', lambda: dsi.pixelCorrelation(
            np.r_[1.0, np.full(n - 1, np.nan)])),
        ('correlation inf', lambda: dsi.pixelCorrelation(np.r_[np.inf, np.arange(n - 1.0)])),
    ]
    for name, call in refusals:
        try:
            call()
            fails.append(f'not refused: {name}')
        except ValueError:
            pass
    if out_file:
        np.savez(out_file, **saved)
    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
    else:
        print(f'RESULT PASS ring fit recovers the center within {cerr:.3f} px, the ellipticity '
              f'within {eerr:.4f} and its angle within {aerr:.2f} deg; radial profiles (one '
              f'pattern, {n} patterns, masked) match numpy and correcting raises the rings\' '
              f'peaks x{gain[0]:.2f}, x{gain[1]:.2f} and x{gain[2]:.2f}; pixel correlation matches numpy and finds the disk; '
              f'{len(refusals)} refusals')


def case_ringslicense(tmp):
    """Without a license, the ring fit, profiles and pixel correlation are refused with a
    license message."""
    import numpy as np
    from pyemaps import StackImage, XDPImageError, fit_rings, radial_profile
    img = np.ones((128, 128), dtype=np.float32)
    calls = {'fit_rings': lambda s: fit_rings(img, (64, 64), [30]),
             'radial_profile': lambda s: radial_profile(img, (64, 64)),
             'fitRings': lambda s: s.fitRings((64, 64), [30]),
             'radialProfiles': lambda s: s.radialProfiles((64, 64)),
             'pixelCorrelation': lambda s: s.pixelCorrelation(np.arange(4.0))}
    bad = []
    for name, call in calls.items():
        si = StackImage.from_array(np.ones((4, 128, 128), dtype=np.float32), scan_shape=(2, 2))
        try:
            call(si)
            bad.append(f'{name} ran')
        except XDPImageError as e:
            if 'license' not in str(e).lower():
                bad.append(f'{name}: {e}')
        except ValueError as e:
            bad.append(f'{name}: ValueError {e}')
    if bad:
        print('RESULT FAIL without a license: ' + '; '.join(bad))
    else:
        print(f'RESULT PASS without a license, all {len(calls)} functions and methods raise '
              f'XDPImageError with a license message')


def symmetry_pattern(cc, cr, tilt=0.0, n=128, noise=0.5, rng=None):
    """Gaussian spots on a square lattice about (cc, cr), with 4mm symmetry; tilt brightens the
    +column side, keeping only the mirror across the row through the center."""
    import numpy as np
    rows, cols = np.mgrid[0:n, 0:n].astype(float)
    img = 30.0 * np.exp(-((cols - cc) ** 2 + (rows - cr) ** 2) / (2 * 25.0 ** 2))
    for h in range(-3, 4):
        for k in range(-3, 4):
            amp = 100.0 * np.exp(-(h * h + k * k) / 12.0) * (1 + tilt * h / 3.0)
            img += amp * np.exp(-((cols - cc - 15.0 * h) ** 2 + (rows - cr + 15.0 * k) ** 2) / 8.0)
    if rng is not None:
        img += rng.normal(0, noise, img.shape)
    return img.astype(np.float32)


def numpy_symmetry(img, cc, cr, kind, ang, rmin, rmax, mask=None):
    """A numpy transcription of emaps' symmetry score: the correlation of each pixel between
    rmin and rmax with the pattern, interpolated bilinearly, at its image under the operation."""
    import numpy as np
    nrow, ncol = img.shape
    rows, cols = np.mgrid[0:nrow, 0:ncol].astype(float)
    x, y = cols - cc, cr - rows
    d2 = x * x + y * y
    keep = (d2 >= rmin * rmin) & (d2 <= rmax * rmax)
    if mask is not None:
        keep &= mask > 0.5
    t = np.radians(ang) * (2 if kind == 1 else 1)
    c, s = np.cos(t), np.sin(t)
    xp, yp = (x * c + y * s, x * s - y * c) if kind == 1 else (x * c - y * s, x * s + y * c)
    col, row = cc + xp, cr - yp
    keep &= (col >= 0) & (col <= ncol - 1) & (row >= 0) & (row <= nrow - 1)
    if mask is not None:
        ic = np.clip(np.rint(col), 0, ncol - 1).astype(int)
        ir = np.clip(np.rint(row), 0, nrow - 1).astype(int)
        keep &= mask[ir, ic] > 0.5
    col, row = col[keep], row[keep]
    ip = np.minimum(np.floor(col).astype(int), ncol - 2)
    jp = np.minimum(np.floor(row).astype(int), nrow - 2)
    du, dv = col - ip, row - jp
    a = img.astype(np.float64)
    b = ((1 - dv) * ((1 - du) * a[jp, ip] + du * a[jp, ip + 1])
         + dv * ((1 - du) * a[jp + 1, ip] + du * a[jp + 1, ip + 1]))
    return np.corrcoef(a[keep], b)[0, 1]


def case_symmetry(tmp, out_file=None):
    """pattern_symmetry against numpy; symmetry_center against a known center; symmetryMaps and
    symmetryCenters on a synthetic scan whose center drifts and whose tilt grows."""
    import numpy as np
    from pyemaps import StackImage, pattern_symmetry, symmetry_center

    rng = np.random.default_rng(11)
    fails, saved = [], {}
    ops = [2, 3, 4, 6, 'm0', 'm45', 'm90', 'm30', 'r90', 'r37']
    spec = [(0, 180), (0, 120), (0, 90), (0, 60), (1, 0), (1, 45), (1, 90), (1, 30), (0, 90),
            (0, 37)]
    c0 = (64.3, 63.6)
    yy, xx = np.mgrid[0:128, 0:128]
    stop = (np.abs(yy - 64) > 5) | (xx > 64)          # a beam stop to the center's left
    worst = 0.0
    for tilt in (0.0, 0.5):
        img = symmetry_pattern(*c0, tilt=tilt, rng=rng)
        for kw in (dict(rmin=5, rmax=55), dict(rmin=5, rmax=55, mask=stop)):
            got = pattern_symmetry(img, c0, ops, **kw)
            want = np.array([numpy_symmetry(img, *c0, k, a, kw['rmin'], kw['rmax'],
                                            kw.get('mask')) for k, a in spec])
            worst = max(worst, float(np.max(np.abs(got - want))))
        if tilt == 0.0:
            flat = got
    if not worst < 1e-5:
        fails.append(f'pattern_symmetry: {worst:.1e} from numpy')
    held = [o for o, v in zip(ops, flat) if v > 0.99]
    if held != [2, 4, 'm0', 'm45', 'm90', 'r90']:
        fails.append(f'the 4mm pattern scores above 0.99 for {held}')
    # the center, from 2.5 px off
    img = symmetry_pattern(*c0, rng=rng)
    cerr = 0.0
    for o in ([2], [4], [2, 'm0', 'm90']):
        c = symmetry_center(img, (c0[0] + 2.0, c0[1] - 1.5), o, rmin=5)
        cerr = max(cerr, float(np.hypot(c[0] - c0[0], c[1] - c0[1])))
        if not c[2] > 0.99:
            fails.append(f'symmetry_center {o}: score {c[2]:.4f}')
    if not cerr < 0.05:
        fails.append(f'symmetry_center: {cerr:.3f} px from the true center')

    # a 5 x 6 scan: the center drifts, the tilt grows along the scan's columns
    sr, sc = 5, 6
    true = np.array([(62.0 + 0.6 * j + 0.2 * i, 63.0 + 0.3 * i - 0.1 * j)
                     for i in range(sr) for j in range(sc)])
    tilts = np.array([0.12 * j for i in range(sr) for j in range(sc)])
    pats = np.stack([symmetry_pattern(*true[p], tilt=tilts[p], rng=rng) for p in range(sr * sc)])
    si = StackImage.from_array(pats, scan_shape=(sr, sc))
    maps = si.symmetryMaps(operations=[2, 'm0', 'm90'], rmin=5, rmax=50, centers=true)
    if maps.shape != (3, sr, sc):
        fails.append(f'symmetryMaps shape {maps.shape}')
    one = np.array([pattern_symmetry(pats[p], tuple(true[p]), [2, 'm0', 'm90'], rmin=5, rmax=50)
                    for p in range(sr * sc)])
    if not np.array_equal(maps.reshape(3, -1).T, one):
        fails.append('symmetryMaps differs from pattern_symmetry pattern by pattern')
    if not np.array_equal(si.symmetryMaps(operations=[2, 'm0', 'm90'], rmin=5, rmax=50,
                                          centers=true, pattern=13), one[13]):
        fails.append('symmetryMaps(pattern=13) differs')
    two = maps[0]
    if not (np.all(np.diff(two, axis=1) < 0) and np.all(maps[1] > 0.99)):
        fails.append(f'the 2-fold score must fall as the tilt grows, and m0 stay above 0.99: '
                     f'{np.round(two[0], 3)}, m0 min {maps[1].min():.4f}')
    fixed = si.symmetryMaps((63.0, 63.5), [2], rmin=5, rmax=50)
    if fixed.shape != (1, sr, sc) or not np.all(fixed[0] < maps[0] + 1e-6):
        fails.append('about a fixed center, the drifting patterns must score no higher than '
                     'about their own')
    nanc = true.copy()
    nanc[4] = np.nan
    if not np.all(np.isnan(si.symmetryMaps(operations=[2], rmin=5, rmax=50,
                                           centers=nanc)[0].ravel()[4])):
        fails.append('a NaN center must give NaN')
    start = true + np.array([1.5, -1.0])
    found = si.symmetryCenters(operations=[2, 'm0'], rmin=5, rmax=45, centers=start)
    serr = float(np.max(np.hypot(*(found[:, :2] - true).T)))
    if found.shape != (sr * sc, 3) or not serr < 0.1:
        fails.append(f'symmetryCenters: {serr:.3f} px from the true centers')
    if not np.array_equal(si.symmetryCenters(operations=[2, 'm0'], rmin=5, rmax=45,
                                             centers=start, pattern=7), found[7]):
        fails.append('symmetryCenters(pattern=7) differs')
    saved['maps'] = maps
    saved['found'] = found
    saved['fixed'] = fixed

    refusals = [
        ('rotation 1-fold', lambda: pattern_symmetry(img, c0, [1])),
        ('operation text', lambda: pattern_symmetry(img, c0, ['x'])),
        ('mirror without angle', lambda: pattern_symmetry(img, c0, ['m'])),
        ('angle inf', lambda: pattern_symmetry(img, c0, ['rinf'])),
        ('361 operations', lambda: pattern_symmetry(img, c0, ['r1'] * 361)),
        ('no operations', lambda: pattern_symmetry(img, c0, [])),
        ('rmin above rmax', lambda: pattern_symmetry(img, c0, rmin=40, rmax=30)),
        ('center outside', lambda: pattern_symmetry(img, (200, 60))),
        ('mask wrong size', lambda: pattern_symmetry(img, c0, mask=np.ones((5, 5)))),
        ('image 1-D', lambda: pattern_symmetry(img[0], c0)),
        ('image NaN', lambda: pattern_symmetry(np.where(xx == 3, np.nan, img), c0)),
        ('search 0', lambda: symmetry_center(img, c0, search=0)),
        ('maps centers wrong shape', lambda: si.symmetryMaps(centers=np.ones((4, 2)))),
        ('maps pattern out of range', lambda: si.symmetryMaps(c0, pattern=sr * sc)),
        ('centers search negative', lambda: si.symmetryCenters(c0, search=-1)),
    ]
    for name, call in refusals:
        try:
            call()
            fails.append(f'not refused: {name}')
        except ValueError:
            pass
    if out_file:
        np.savez(out_file, **saved)
    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
    else:
        print(f'RESULT PASS symmetry scores match numpy within {worst:.0e} for 10 operations, '
              f'with and without a mask; the 4mm pattern keeps exactly its 6 operations; '
              f'symmetry_center within {cerr:.3f} px and symmetryCenters within {serr:.3f} px '
              f'of the truth; the 2-fold map falls with tilt as the m0 map stays above 0.99; '
              f'{len(refusals)} refusals')


def case_symmetrylicense(tmp):
    """Without a license, the symmetry functions and methods are refused with a license
    message."""
    import numpy as np
    from pyemaps import StackImage, XDPImageError, pattern_symmetry, symmetry_center
    img = np.ones((128, 128), dtype=np.float32)
    calls = {'pattern_symmetry': lambda s: pattern_symmetry(img, (64, 64)),
             'symmetry_center': lambda s: symmetry_center(img, (64, 64)),
             'symmetryMaps': lambda s: s.symmetryMaps((64, 64)),
             'symmetryCenters': lambda s: s.symmetryCenters((64, 64))}
    bad = []
    for name, call in calls.items():
        si = StackImage.from_array(np.ones((4, 128, 128), dtype=np.float32), scan_shape=(2, 2))
        try:
            call(si)
            bad.append(f'{name} ran')
        except XDPImageError as e:
            if 'license' not in str(e).lower():
                bad.append(f'{name}: {e}')
        except ValueError as e:
            bad.append(f'{name}: ValueError {e}')
    if bad:
        print('RESULT FAIL without a license: ' + '; '.join(bad))
    else:
        print(f'RESULT PASS without a license, all {len(calls)} functions and methods raise '
              f'XDPImageError with a license message')

def pca_scan(rng, rows=8, cols=9, h=104, w=112, nk=4):
    """A scan of four Gaussian spots whose amounts vary from pattern to pattern, with counting
    noise: four real components, the rest noise."""
    import numpy as np
    yy, xx = np.mgrid[0:h, 0:w]
    basis = np.array([np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / 120.0)
                      for cx, cy in ((25, 30), (75, 38), (50, 75), (30, 70))[:nk]])
    amp = rng.gamma(2.0, 1.0, (rows * cols, nk))
    clean = 50 + 400 * np.einsum('nk,khw->nhw', amp, basis)
    return rng.poisson(clean).astype(np.float32), clean


def numpy_pca(pats, k, poisson=False, mask=None):
    """The analysis pyEMAPS runs, by numpy's SVD of the centred (and scaled) data: total
    variance, variances, scores, components and the pixels used, each component's largest
    value positive."""
    import numpy as np
    x = pats.reshape(pats.shape[0], -1).astype(np.float64)
    cols = np.arange(x.shape[1]) if mask is None else np.flatnonzero(np.ravel(mask) > 0.5)
    xs = x[:, cols]
    if poisson:
        good = xs.sum(0) > 0
        cols, xs = cols[good], xs[:, good]
        xs = xs / np.sqrt(xs.mean(1))[:, None] / np.sqrt(xs.mean(0))[None, :]
    a = xs - xs.mean(0)
    u, s, vt = np.linalg.svd(a, full_matrices=False)
    for c in range(k):
        if vt[c, np.argmax(np.abs(vt[c]))] < 0:
            vt[c] *= -1
            u[:, c] *= -1
    n = x.shape[0]
    return dict(total=(a ** 2).sum() / (n - 1), var=s[:k] ** 2 / (n - 1),
                scores=(u[:, :k] * s[:k]).T, comps=vt[:k], cols=cols)


def case_pca(tmp, out_file=None):
    """StackImage.pca against numpy's SVD, by both methods, with and without the Poisson
    scaling and a mask; PCAResult.reconstruct against its formula; method='auto' beyond 2048
    patterns; the refusals."""
    import numpy as np
    from pyemaps import StackImage
    rng = np.random.default_rng(4)
    sr, sc = 8, 9
    pats, clean = pca_scan(rng, sr, sc)
    si = StackImage.from_array(pats, scan_shape=(sr, sc))
    h, w = pats.shape[1:]
    yy, xx = np.mgrid[0:h, 0:w]
    mask = np.hypot(xx - 56, yy - 52) > 10
    fails, saved, worst = [], {}, 0.0
    k = 6
    for kw in (dict(), dict(poisson=True), dict(mask=mask), dict(poisson=True, mask=mask)):
        ref = numpy_pca(pats, k, kw.get('poisson', False), kw.get('mask'))
        for method in ('exact', 'randomized'):
            r = si.pca(k, method=method, **kw)
            name = f"{method} {'+'.join(kw) or 'plain'}"
            if r.method != method:
                fails.append(f'{name}: method {r.method}')
            # the randomized SVD is checked on the four real components; the noise
            # components are approximate by design
            nc = k if method == 'exact' else 4
            comps = r.components.reshape(k, -1)
            left_out = np.setdiff1d(np.arange(h * w), ref['cols'])
            if not np.all(np.isnan(comps[:, left_out])) or np.isnan(comps[:, ref['cols']]).any():
                fails.append(f'{name}: NaN not exactly at the pixels left out')
            errs = [np.max(np.abs(r.variances[:nc] - ref['var'][:nc]) / ref['var'][:nc]),
                    np.max(np.abs(comps[:nc, ref['cols']] - ref['comps'][:nc])),
                    np.max(np.abs(r.scores.reshape(k, -1)[:nc] - ref['scores'][:nc]))
                    / np.abs(ref['scores'][0]).max(),
                    abs(r.total_variance - ref['total']) / ref['total']]
            worst = max(worst, max(errs))
            if max(errs) > 2e-5:
                fails.append(f'{name}: {max(errs):.1e} from numpy')
            if r.scores.shape != (k, sr, sc) or r.components.shape != (k, h, w):
                fails.append(f'{name}: shapes {r.scores.shape} {r.components.shape}')
            if not np.allclose(r.explained, r.variances / r.total_variance):
                fails.append(f'{name}: explained')
            for key in ('variances', 'scores', 'components', 'mean'):
                saved[f'{name}_{key}'] = getattr(r, key)

    # reconstruct: factor_p factor_j (mean_j + sum_c scores_cp comp_cj)
    r = si.pca(4, poisson=True)
    rec = r.reconstruct(patterns=[0, 5])
    sc_ = r.scores.reshape(4, -1)[:, [0, 5]].T
    want = ((r.mean.ravel() + sc_ @ r.components.reshape(4, -1))
            * r.pattern_factors[[0, 5], None] * r.pixel_factors.ravel()).reshape(2, h, w)
    if not np.allclose(rec, want, rtol=1e-5, atol=1e-3):
        fails.append('reconstruct differs from its formula')
    if not np.allclose(r.reconstruct(4, patterns=5), rec[1]):
        fails.append('reconstruct(patterns=5) differs')
    if r.reconstruct().shape != (sr * sc, h, w):
        fails.append(f'reconstruct() shape {r.reconstruct().shape}')
    if not np.allclose(r.reconstruct(0, patterns=3),
                       r.mean * r.pattern_factors[3] * r.pixel_factors, rtol=1e-6):
        fails.append('reconstruct(0) is not the mean')
    denoise = np.abs(rec - clean[[0, 5]]).mean()
    noise = np.abs(pats[[0, 5]] - clean[[0, 5]]).mean()
    if not denoise < 0.5 * noise:
        fails.append(f'4 components left {denoise:.2f} of noise {noise:.2f}')
    # same seed, same result; another seed, nearly the same for the real components
    a = si.pca(4, method='randomized', seed=7)
    b = si.pca(4, method='randomized', seed=7)
    c = si.pca(4, method='randomized', seed=8)
    if not np.array_equal(a.components, b.components, equal_nan=True):
        fails.append('randomized: the same seed gave different results')
    if not np.allclose(a.variances, c.variances, rtol=1e-5):
        fails.append('randomized: seeds 7 and 8 differ in the real components')

    # beyond 2048 patterns, 'auto' is randomized
    big = rng.poisson(20 + 200 * rng.random((2050, 1, 1)) * np.exp(
        -((np.mgrid[0:100, 0:100][1] - 50) ** 2 + (np.mgrid[0:100, 0:100][0] - 40) ** 2) / 80.0)
    ).astype(np.float32)
    sb = StackImage.from_array(big, scan_shape=(41, 50))
    rb = sb.pca(3)
    refb = numpy_pca(big, 1)
    if rb.method != 'randomized':
        fails.append(f'2050 patterns: method {rb.method}')
    elif abs(rb.variances[0] - refb['var'][0]) / refb['var'][0] > 2e-5:
        fails.append('2050 patterns: first variance differs from numpy')

    refusals = [
        ('0 components', lambda: si.pca(0)),
        ('components = patterns', lambda: si.pca(sr * sc)),
        ('257 components', lambda: sb.pca(257)),
        ('method text', lambda: si.pca(2, method='svd')),
        ('exact beyond 2048', lambda: sb.pca(2, method='exact')),
        ('mask wrong size', lambda: si.pca(2, mask=np.ones((5, 5)))),
        ('mask keeps 1 pixel', lambda: si.pca(2, mask=(xx == 3) & (yy == 3))),
        ('poisson with an empty pattern',
         lambda: StackImage.from_array(np.concatenate([pats[:5], np.zeros((1, h, w), np.float32)]),
                                       scan_shape=(2, 3)).pca(2, poisson=True)),
        ('reconstruct n too large', lambda: r.reconstruct(5)),
        ('reconstruct pattern out of range', lambda: r.reconstruct(2, patterns=sr * sc)),
    ]
    for name, call in refusals:
        try:
            call()
            fails.append(f'not refused: {name}')
        except ValueError:
            pass
    if out_file:
        np.savez(out_file, **saved)
    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
    else:
        print(f'RESULT PASS PCA matches numpy\'s SVD within {worst:.0e} by both methods, with and '
              f'without the Poisson scaling and a mask; 4 components cut the noise from '
              f'{noise:.1f} to {denoise:.1f} counts; 2050 patterns run randomized; '
              f'{len(refusals)} refusals')


def case_pcalicense(tmp):
    """Without a license, pca is refused with a license message."""
    import numpy as np
    from pyemaps import StackImage, XDPImageError
    si = StackImage.from_array(np.random.default_rng(0).random((6, 128, 128)).astype(np.float32),
                               scan_shape=(2, 3))
    try:
        si.pca(2)
        print('RESULT FAIL without a license: pca ran')
    except XDPImageError as e:
        if 'license' in str(e).lower():
            print('RESULT PASS without a license, pca raises XDPImageError with a license message')
        else:
            print(f'RESULT FAIL without a license: {e}')
    except ValueError as e:
        print(f'RESULT FAIL without a license: ValueError {e}')

def case_scanmemory(tmp):
    """Scans held in memory against the same scans in temporary files, emaps' loaded scan
    reused only while it is the right one, and the fallback to a file."""
    import numpy as np
    from pyemaps import StackImage, EL_ONE, stackimg, stem4d
    from pyemaps.expimage import write_im3
    pats = fem_scan()
    n, h, w = pats.shape
    sh = (4, 5)
    fails = []
    mem = StackImage.from_array(pats, sh, in_memory=True)
    fil = StackImage.from_array(pats, sh, in_memory=False)
    if mem.fname is not None or mem._stack is None:
        fails.append('in_memory=True made a file')
    if not (isinstance(fil._stack, np.memmap) and fil._stack_file
            and os.path.exists(fil._stack_file)):
        fails.append('in_memory=False made no memory-mapped file')
    c = (68.3, 63.7)
    shifts = np.tile([1.25, -0.5], (n, 1))
    calls = {
        'averagePattern': lambda s: s.averagePattern(),
        'fluctuationSpectrum': lambda s: s.fluctuationSpectrum(c, rmax=50)[1],
        'polarTransform': lambda s: s.polarTransform(c),
        'pca': lambda s: s.pca(3).components,
        'shiftPatterns': lambda s: s.shiftPatterns(shifts).averagePattern(),
        'averageNeighbors': lambda s: s.averageNeighbors(3).averagePattern(),
        'generateBDF': lambda s: np.asarray(s.generateBDF(c, (10.0, 40.0), sh[1])[1], dtype=float),
    }
    first = {}
    for name, call in calls.items():
        a, b = call(mem), call(fil)
        first[name] = a
        if not np.array_equal(a, b, equal_nan=True):
            fails.append(f'{name}: in memory and in a file differ')
    # the scans that shiftPatterns and averageNeighbors return are in memory here
    if mem.shiftPatterns(shifts)._stack is None:
        fails.append('shiftPatterns returned a file with memory to spare')

    # emaps' loaded scan: reused for the same scan, reloaded after anything else
    base = mem.averagePattern()
    other = StackImage.from_array(pats * 0.5, sh, in_memory=True)
    half = other.averagePattern()
    if not np.array_equal(mem.averagePattern(), base):
        fails.append('another scan in between changed the average')
    mem.generateBDF(c, (10.0, 40.0), sh[1])          # replaces emaps' loaded scan
    if not np.array_equal(mem.averagePattern(), base):
        fails.append('generateBDF in between changed the average')
    tmp_img = StackImage.from_array(pats[:4], (2, 2), in_memory=True)
    tmp_img.averagePattern()
    del tmp_img                                       # frees emaps' loaded scan
    if not np.array_equal(mem.averagePattern(), base):
        fails.append('deleting another image in between changed the average')
    mem.loadImage(rmode=EL_ONE, stack=3)              # one pattern, from memory
    one = np.asarray(mem.data, dtype=np.float32).reshape(h, w)
    if not np.array_equal(one, pats[2]):
        fails.append('loadImage(EL_ONE) from memory isn\'t pattern 3')
    if not np.array_equal(mem.averagePattern(), base):
        fails.append('loadImage(EL_ONE) in between changed the average')
    if not np.allclose(half, base * 0.5, rtol=1e-6):
        fails.append('the other scan\'s average is wrong')

    # a copy: changing the array afterwards changes nothing
    data = pats.copy()
    snap = StackImage.from_array(data, sh, in_memory=True)
    data *= 2.0
    if not np.array_equal(snap.averagePattern(), base):
        fails.append('changing the array after from_array changed the image')
    ints = np.round(pats).astype(np.int16)
    i_mem = StackImage.from_array(ints, sh, in_memory=True)
    i_fil = StackImage.from_array(ints, sh, in_memory=False)
    if i_mem._stack.dtype != np.int16:
        fails.append(f'an int16 scan is held as {i_mem._stack.dtype}')
    if not np.array_equal(i_mem.averagePattern(), i_fil.averagePattern()):
        fails.append('int16: in memory and in a file differ')

    # a file that changes is read again
    path = os.path.join(tmp, 'changing.im3')
    write_im3(path, pats)
    f_img = StackImage(path)
    a1 = f_img.averagePattern()
    write_im3(path, pats * 2.0)
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
    a2 = f_img.averagePattern()
    if not np.allclose(a2, 2 * a1, rtol=1e-6):
        fails.append('a changed file wasn\'t read again')
    # from_file, in memory and not
    r_mem = StackImage.from_file(path, scan_shape=sh, in_memory=True)
    r_fil = StackImage.from_file(path, scan_shape=sh, in_memory=False)
    if isinstance(r_mem._stack, np.memmap) or not isinstance(r_fil._stack, np.memmap):
        fails.append('from_file ignored in_memory')
    elif not np.array_equal(r_mem.averagePattern(), r_fil.averagePattern()):
        fails.append('from_file: in memory and in a file differ')

    # the automatic choice: a file when memory is short, memory when it's unknown
    real, real_scans = stackimg._available_memory, stackimg._memory_scans
    try:
        stackimg._available_memory = lambda: 1
        low = StackImage.from_array(pats, sh)
        stackimg._available_memory = lambda: None
        unknown = StackImage.from_array(pats, sh)
        stackimg._memory_scans = lambda: False        # an emaps that can't load from memory
        old = StackImage.from_array(pats, sh, in_memory=True)
    finally:
        stackimg._available_memory, stackimg._memory_scans = real, real_scans
    if old._stack is not None or not old.fname:
        fails.append('with an older emaps, the scan stayed in memory')
    elif not np.array_equal(old.averagePattern(), base):
        fails.append('the older-emaps file\'s average differs')
    if not isinstance(low._stack, np.memmap):
        fails.append('with no memory to spare, the scan stayed in memory')
    elif not np.array_equal(low.averagePattern(), base):
        fails.append('the file fallback\'s average differs')
    if unknown._stack is None or isinstance(unknown._stack, np.memmap):
        fails.append('with the memory unknown, the scan went to a file')
    # the mapped file goes with its image
    mapped = low._stack_file
    del low
    import gc
    gc.collect()
    if os.path.exists(mapped):
        fails.append('a memory-mapped scan\'s file outlived its image')

    # results larger than one emaps call returns, or than a part of a new scan, come in parts:
    # the same results with tiny limits
    parts = {
        'shiftPatterns': lambda s: s.shiftPatterns(shifts, subpixel=True)._stack,
        'averageNeighbors': lambda s: s.averageNeighbors(3)._stack,
        'polarTransform': lambda s: s.polarTransform(c),
        'cepstrum': lambda s: s.cepstrum(size=32, fft_size=256),
    }
    whole = {k: np.array(f(mem)) for k, f in parts.items()}
    lim = stackimg._MAX_CALL_VALUES, stackimg._SCAN_PART_VALUES
    try:
        stackimg._MAX_CALL_VALUES = 5000                # less than one pattern
        stackimg._SCAN_PART_VALUES = 3 * h * w          # three patterns a part
        for k, f in parts.items():
            if not np.array_equal(np.array(f(mem)), whole[k]):
                fails.append(f'{k}: in parts differs')
    finally:
        stackimg._MAX_CALL_VALUES, stackimg._SCAN_PART_VALUES = lim

    # the small-header file: patterns past 32767 (its 16 bits are unsigned), at most 65535
    from pyemaps.expimage import _sh_layout
    big = os.path.join(tmp, 'n40000.im3')
    with open(big, 'wb') as f:
        f.write(np.array([1, 1, 40000, 11], '<u2').tobytes())
        f.write(np.zeros(40000, '<i2').tobytes())
    lay = _sh_layout(big)
    if lay is None or lay[:3] != (1, 1, 40000):
        fails.append(f'a small-header file of 40000 patterns reads as {lay}')
    try:
        write_im3(os.path.join(tmp, 'too_many.im3'), np.broadcast_to(np.int16(0), (65536, 100, 100)))
        fails.append('not refused: an .im3 file of 65536 patterns')
    except ValueError:
        pass
    if stem4d.MAX_IMAGESTACK < 65536:
        fails.append(f'emaps takes only {stem4d.MAX_IMAGESTACK} patterns')
    if real() is None or real() <= 0:
        fails.append(f'the memory available is {real()}')
    refusals = [('a 2-D array', lambda: StackImage.from_array(pats[0])),
                ('one pattern', lambda: StackImage.from_array(pats[:1]))]
    for name, call in refusals:
        try:
            call()
            fails.append(f'not refused: {name}')
        except ValueError:
            pass
    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
    else:
        print(f'RESULT PASS {len(calls)} methods give identical results in memory and from a '
              f'file; the loaded scan is reused only while it is the right one (after another '
              f'scan, generateBDF, a deleted image and a one-pattern load); copies, int16, a '
              f'changed file, from_file, the fallback to a memory-mapped file, results in '
              f'parts and the 16-bit file header all check out')


def case_scanblocks():
    """Results larger than one emaps call returns come in blocks of patterns (emaps 2.16.0;
    earlier, one pattern a call): identical to one call's, whatever the size of the blocks, and
    emaps refuses a block that the scan or the output doesn't hold."""
    import numpy as np
    from pyemaps import StackImage, stackimg, stem4d
    pats = fem_scan()
    n, h, w = pats.shape
    c = (68.3, 63.7)
    scan = StackImage.from_array(pats, (4, 5))
    methods = {
        'cepstrum, power': ('stackCepstrum', lambda: scan.cepstrum(size=32, fft_size=256)),
        'cepstrum, differential': ('stackCepstrum',
                                   lambda: scan.cepstrum('differential', size=64, fft_size=256)),
        'polarTransform': ('stackPolarTransform', lambda: scan.polarTransform(c)),
    }
    blocks = hasattr(stem4d, 'STACK_BLOCKS')
    flag = getattr(stem4d, 'STACK_BLOCKS', None)
    lim = stackimg._MAX_CALL_VALUES, stackimg._SCAN_PART_VALUES
    fails, made = [], []
    for name, (routine, call) in methods.items():
        whole = call()
        per = whole[0].size
        real = getattr(stem4d, routine)

        def spy(*args):
            made.append((args[-2], args[-1] / per))      # the first pattern, and how many
            return real(*args)

        def expect(step, what):
            made.clear()
            got = call()
            want = [(f, min(step, n - f)) for f in range(0, n, step)]
            if made != want:
                fails.append(f'{name}, {what}: the calls were {made}, not {want}')
            if not np.array_equal(got, whole):
                fails.append(f'{name}, {what}: differs from one call')

        try:
            setattr(stem4d, routine, spy)
            stackimg._MAX_CALL_VALUES = n * per - 1      # one value too many for one call
            for step in (1, 3, 7, n - 1) if blocks else ():
                stackimg._SCAN_PART_VALUES = step * per + per // 2     # a part-filled block
                expect(step, f'blocks of {step}')
            stackimg._SCAN_PART_VALUES = lim[1]
            if blocks:
                del stem4d.STACK_BLOCKS
            expect(1, 'an emaps without blocks')
            stackimg._MAX_CALL_VALUES = n * per          # just fits in one call
            made.clear()
            if not np.array_equal(call(), whole) or made != [(-1, n)]:
                fails.append(f'{name}: results that fit in one call took {made}')
        finally:
            setattr(stem4d, routine, real)
            stackimg._MAX_CALL_VALUES, stackimg._SCAN_PART_VALUES = lim
            if blocks:
                stem4d.STACK_BLOCKS = flag
        # the routine itself: (first pattern, output values), refused
        args = ((0, np.zeros(1, np.float32), 256, whole.shape[1], 80.0, 1.0)
                if routine == 'stackCepstrum' else (*c, 360.0 / whole.shape[2]))
        ok = [(-1, n * per), (0, per), (n - 1, per)]
        bad = [(n, per), (n - 1, 2 * per), (0, (n + 1) * per), (0, per - 1), (0, per + 1),
               (-1, per), (-1, (n + 1) * per)]
        if blocks:
            ok += [(0, n * per), (4, 9 * per), (n - 2, 2 * per)]
            bad += [(3, 2 * per + 1)]
        for page, olen in ok + bad:
            code = real(*args, page, olen)[0]
            if (code == 0) != ((page, olen) in ok):
                fails.append(f'{routine} for {olen / per:g} patterns from {page}: code {code}')
    if fails:
        print('RESULT FAIL ' + '; '.join(fails))
    else:
        print(f'RESULT PASS {len(methods)} results of {n} patterns are identical '
              + ('in blocks of 1, 3, 7 and 19 patterns, ' if blocks else '')
              + 'one pattern a call and in one call; blocks past the end of the scan or of part '
                'of a pattern are refused')


def run_child(*args):
    p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case', *args],
                       capture_output=True, text=True, cwd=HERE)
    return p.returncode, p.stdout, p.stderr


def child_failure(code, err):
    last = err.strip().splitlines()[-1] if err.strip() else 'no output'
    return f'process exited with {code & 0xFFFFFFFF:#x}: {last}'


def index_result_lines(out):
    '''
    The indexing result lines, without timings, file names or the license banner.
    Python and the C++ engine print through separate buffers, so the order of their lines
    can shift; comparisons sort the lines first. Any changed value still shows up.
    '''
    keep = []
    for line in out.splitlines():
        s = line.rstrip()
        if not s.strip() or s.startswith('INDEXRET'):
            continue
        if re.search(r'time|elapsed|\bsec\b|saved|\.dat|\.bin|license', s, re.I):
            continue
        keep.append(s)
    return keep


def check_license():
    try:
        from pyemaps import stem4d  # noqa: F401
    except Exception as e:
        return False, f'importing pyemaps.stem4d failed: {type(e).__name__}: {e}'
    return True, 'pyemaps.stem4d imported'


def check_loading():
    results = []
    for name in LOAD_CASES:
        code, out, err = run_child('load', name)
        line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
        ok = code == 0 and line is not None and line.startswith('RESULT PASS')
        results.append((f'load {name}', ok, line[7:] if line else child_failure(code, err)))
    for name in ERROR_CASES:
        code, out, err = run_child('error', name)
        line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
        ok = code == 0 and line is not None and line.startswith('RESULT PASS')
        results.append((f'load {name}', ok, line[7:] if line else child_failure(code, err)))
    for name in SH_CASES:
        code, out, err = run_child('sh', name)
        line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
        ok = code == 0 and line is not None and line.startswith('RESULT PASS')
        results.append((f'load {name}', ok, line[7:] if line else child_failure(code, err)))
    return results


# al.img (200 x 200) placed in larger canvases: (rows, columns) and its top-left (row, column).
NONSQUARE_CASES = {
    'wide':     ((200, 300), (0, 50)),
    'tall':     ((300, 200), (50, 0)),
    'wide_off': ((220, 330), (13, 71)),
    'tall_off': ((330, 220), (71, 13)),
    'square300_wide': ((300, 300), (0, 50)),     # the 'wide' pattern on a square canvas
}
RESULT_KEYS = ('Best matching database DP', 'DP rotation angle', 'Reliability index',
               'Number of diffraction peaks indexed', 'correlation maximum')


def case_nonsquare(name, dbfn):
    '''Index al.img placed in a larger canvas, with the pattern center moved to match.'''
    import numpy as np
    from pyemaps import StackImage, E_NPY

    headless_plots()
    al = StackImage(str(ALIMG))
    al.loadImage()
    ncol, nrow, _ = al.dim
    a = np.array(al.data, dtype=np.float32).reshape(nrow, ncol)
    (rows, cols), (r0, c0) = NONSQUARE_CASES[name]
    img = np.full((rows, cols), np.median(np.r_[a[0], a[-1], a[:, 0], a[:, -1]]), np.float32)
    img[r0:r0 + nrow, c0:c0 + ncol] = a
    si = StackImage(None, nformat=E_NPY)
    si.data = img
    params = dict(BASELINE_PARAMS)
    params['img_center'] = (params['img_center'][0] + c0, params['img_center'][1] + r0)
    sys.stdout.flush()
    ret = si.indexImage(dbfn, **params)
    sys.stdout.flush()
    print(f'INDEXRET {ret}', flush=True)


def result_values(lines):
    '''The values of RESULT_KEYS in indexing output lines, as strings (None if missing).'''
    return [next((l.split(':')[-1].split()[0] for l in lines if k in l), None) for k in RESULT_KEYS]


def check_nonsquare(dbfn, ref):
    '''
    Non-square patterns used to overrun the indexing buffers (heap corruption) or index a
    cut-short pattern. Placed in a non-square canvas, al.img must index as it does alone: same
    pattern and peaks, rotation within 0.05 degree. The wide canvas must also give exactly the
    result of the same pattern on a square canvas of the same width.
    '''
    results, got = [], {}
    for name in NONSQUARE_CASES:
        code, out, err = run_child('nonsquare', name, dbfn)
        ret_line = next((l for l in out.splitlines() if l.startswith('INDEXRET')), None)
        if code == 0 and ret_line == 'INDEXRET 0':
            got[name] = result_values(index_result_lines(out))
        else:
            results.append((f'non-square {name}', False, ret_line or child_failure(code, err)))
    base = result_values(ref) if ref is not None else None
    for name, v in got.items():
        if name.startswith('square') or base is None:
            continue
        (rows, cols), _ = NONSQUARE_CASES[name]
        ok = (v[0] == base[0] and v[3] == base[3] and abs(float(v[1]) - float(base[1])) < 0.05
              and float(v[2]) >= 5.0)
        msg = (f'{rows} x {cols}: pattern {v[0]}, rotation {v[1]}, reliability {v[2]}, {v[3]} indexed'
               + ('' if ok else f'; al.img alone: {base[:4]}'))
        results.append((f'non-square {name}', ok, msg))
    if 'wide' in got and 'square300_wide' in got:
        same = got['wide'] == got['square300_wide']
        results.append(('non-square wide == square canvas', same, 'identical' if same else
                        f"{got['wide']} vs {got['square300_wide']}"))
    return results


def run_indexing():
    '''Generate the Aluminium database and index al.img every way. Returns (results, lines).'''
    import tempfile
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import Crystal, EMC

    results = []
    with redirect_stdout(StringIO()):
        ret, dbfn = Crystal.from_builtin('Aluminium').generateDPDB(
            emc=EMC(zone=(0, 0, 1)), res=200, xa=(2, 0, 0))
    ok = ret == 0 and dbfn and os.path.exists(dbfn)
    results.append(('dpgen Aluminium database', ok, os.path.basename(dbfn) if ok else f'returned {ret}'))
    if not ok:
        return results, None

    lines = {}
    with tempfile.TemporaryDirectory() as tmp:
        npyfile = os.path.join(tmp, 'al.npy')
        for mode in INDEX_MODES:
            code, out, err = run_child('index', mode, dbfn, npyfile)
            ret_line = next((l for l in out.splitlines() if l.startswith('INDEXRET')), None)
            ok = code == 0 and ret_line == 'INDEXRET 0'
            if ok:
                lines[mode] = index_result_lines(out)
            msg = (f'{len(lines[mode])} result lines' if ok else
                   ret_line or child_failure(code, err))
            results.append((f'index al.img ({mode})', ok, msg))
            if mode == 'file' and not ok:
                break
    ref = lines.get('file')
    results += check_nonsquare(dbfn, ref)
    results += check_orientmap(dbfn, ref)
    results += check_tilted(dbfn)
    results += check_grouped(dbfn)
    results += check_cleanup(dbfn)
    results += check_phasemap(dbfn)
    results += check_firstpass(dbfn)
    results += check_rmaxreach(dbfn)
    results += check_filter(dbfn)
    results += check_explained(dbfn)
    results += check_beam(dbfn)
    results += check_nearbest(dbfn)
    try:
        os.remove(dbfn)
    except OSError:
        pass

    for mode in INDEX_MODES[1:]:
        if mode in lines and ref is not None:
            same = sorted(lines[mode]) == sorted(ref)
            results.append((f'index {mode} == file', same,
                            'identical' if same else 'result lines differ from the file run'))
    return results, ref


def case_rowcol(tmp):
    '''
    Bright/dark field and masked images of a non-square scan (3 x 5) of non-square patterns
    (120 x 170), against the same sums in numpy. Every pattern is different and asymmetric, so
    swapped rows and columns, in the scan or in a pattern, give a different image.
    '''
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from pyemaps import StackImage, write_im3

    headless_plots()
    sr, sc, pr, pc = 3, 5, 120, 170
    yy, xx = np.mgrid[0:pr, 0:pc]
    rng = np.random.default_rng(5)
    spot = np.hypot(xx - 100, yy - 40) < 12
    pats = np.array([10.0 + rng.random((pr, pc)) + (k + 1) * 50.0 * spot + 7.0 * (xx > 150)
                     for k in range(sr * sc)], dtype=np.float32)
    scan = os.path.join(tmp, 'rowcol.im3')
    write_im3(scan, pats)
    bad = []

    # whole-pixel and fractional detectors: the centre and radii used to be cut to whole pixels
    for (cx, cy), (r1, r2) in (((100.0, 40.0), (5.0, 15.0)), ((100.4, 39.6), (5.5, 14.7))):
        si = StackImage.from_file(scan, scan_shape=(sr, sc))
        with redirect_stdout(StringIO()):
            ret, data = si.generateBDF(center=(cx, cy), rads=(r1, r2), bShow=False)
        r = np.hypot(xx - cx, yy - cy)
        want = pats[:, (r >= r1) & (r <= r2)].sum(axis=1).reshape(sr, sc)
        got = np.array(data, dtype=np.float64).reshape(si.dim[1], si.dim[0]) if ret == 0 else None
        if got is None or got.shape != (sr, sc) or not np.allclose(got, want, rtol=1e-5):
            bad.append(f'generateBDF centre {(cx, cy)} radii {(r1, r2)}: '
                       f'{None if got is None else got.shape}')

    # float and 16-bit integer masks: integer masks used to be read as floats
    mask = (xx > 120) & (yy < 30)
    want = pats[:, mask].sum(axis=1).reshape(sr, sc)
    for dtype in (np.float32, np.int16):
        mfile = os.path.join(tmp, f'rowcol_mask_{np.dtype(dtype).name}.im3')
        write_im3(mfile, mask.astype(dtype))
        si = StackImage.from_file(scan, scan_shape=(sr, sc))
        with redirect_stdout(StringIO()):
            ret, data = si.generateMaskedImage(mfile, bShow=False)
        got = np.array(data, dtype=np.float64).reshape(si.dim[1], si.dim[0]) if ret == 0 else None
        if got is None or got.shape != (sr, sc) or not np.allclose(got, want, rtol=1e-5):
            bad.append(f'generateMaskedImage, {np.dtype(dtype).name} mask: '
                       f'{None if got is None else got.shape}')

    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS bright/dark field (whole-pixel and fractional detector) and masked '
              f'images (float and int16 mask) of a {sr} x {sc} scan of {pr} x {pc} patterns '
              f'match numpy')


def check_rowcol():
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('rowcol', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('non-square scan images', ok, line[7:] if line else child_failure(code, err))]
def baseline_values(lines):
    '''Best matching pattern, rotation, reliability index and peaks indexed from result lines.'''
    def number(key):
        line = summary_line(lines, key)
        return float(line.split(':')[-1].split()[0]) if line else None
    return (number('Best matching database DP'), number('DP rotation angle'),
            number('Reliability index'), number('Number of diffraction peaks indexed'))


def case_firstpass(dbfn):
    '''
    Noisy [111] patterns whose spots are wider than the starting search kernel: no spot reaches
    the default peak threshold with that kernel, so the search's first pass (which picks the spot
    the kernel is refined from) finds nothing. It must retry looser, and the patterns must map.
    '''
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    from pyemaps import StackImage, write_im3, OM_INDEXED
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d

    headless_plots()
    StackImage.loadDPDB(dbfn)
    ret, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    rng = np.random.default_rng(3)
    truth = [zone_orientation((1, 1, 1), 17.0 + 7.0 * i, A) for i in range(12)]
    pats = np.array([rng.poisson(synth_pattern(U, B) / 1000.0 * 200.0 + 5.0) for U in truth],
                    dtype=np.float32)

    # the starting kernel: a Gaussian whose full width at half maximum is sigma
    sigma = INDEX_PARAMS['sigma']
    n = 2 * int(sigma * 3 / 2) + 1
    yy, xx = np.mgrid[0:n, 0:n] - n // 2
    K = np.exp(-4 * np.log(2) * (xx ** 2 + yy ** 2) / sigma ** 2)
    Kc = K - K.mean()
    best = []
    for p in pats:
        w = sliding_window_view(p.astype(float), (n, n))
        wc = w - w.mean(axis=(2, 3), keepdims=True)
        den = np.sqrt((wc ** 2).sum(axis=(2, 3))) * np.sqrt((Kc ** 2).sum())
        c = (wc * Kc).sum(axis=(2, 3)) / np.maximum(den, 1e-12)
        best.append(c.max())
    # keep the patterns where no spot reaches the threshold with the starting kernel: without
    # the fallback their search fails outright
    thr = INDEX_PARAMS['peak_threshold']
    keep = [i for i in range(len(pats)) if best[i] < thr]
    if len(keep) < 4:
        print(f'RESULT FAIL the case no longer tests the fallback: only {len(keep)} patterns have '
              f'no spot matching the starting kernel at {thr}')
        return
    pats, truth, best = pats[keep], [truth[i] for i in keep], [best[i] for i in keep]

    scan = os.path.join(os.path.dirname(dbfn), f'firstpass_{os.getpid()}.im3')
    write_im3(scan, pats)
    try:
        m = StackImage(scan).mapOrientation(dbfn, scan_shape=(1, len(pats)), progress=False,
                                            **INDEX_PARAMS)
    finally:
        os.remove(scan)
    errs = [cubic_misorientation(truth[i], m.orientation[0, i])
            if m.status[0, i] == OM_INDEXED else 180.0 for i in range(len(pats))]
    if max(errs) > 1.0:
        print(f'RESULT FAIL errors {np.round(errs, 2).tolist()} deg (best starting-kernel '
              f'match {max(best):.2f})')
    else:
        print(f'RESULT PASS {len(pats)} noisy [111] patterns within 1 degree at peak_threshold '
              f'{thr}, though no spot matches the starting kernel above {max(best):.2f}')


def case_rmaxreach(dbfn):
    '''
    rmax: None (the automatic outer radius) and the same radius given explicitly index al.img
    the same, and rmax must exceed rmin; an emaps without rmax says it needs a newer one. The
    database-reach check: quiet for al.img with this database, a warning when the camera
    constant makes the pattern reach beyond the database's reflections.
    '''
    import warnings
    import numpy as np
    from pyemaps import StackImage
    from pyemaps.errors import XDPImageError
    from pyemaps.stackimg import _check_reach, _outer_radius

    headless_plots()
    si = StackImage(str(ALIMG))
    kw = dict(INDEX_PARAMS, scan_shape=(1, 1), progress=False)
    bad = []
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter('always')
        m0 = si.mapOrientation(dbfn, **kw)
    if any(issubclass(x.category, UserWarning) for x in w):
        bad.append(f'unexpected warning for al.img: {w[0].message}')
    auto = _outer_radius(INDEX_PARAMS['img_center'], si.dim, None)
    try:
        m1 = si.mapOrientation(dbfn, rmax=auto, **kw)
        same = all(np.array_equal(getattr(m0, f), getattr(m1, f))
                   for f in ('dp', 'rotation', 'rindex', 'nindexed'))
        if not same:
            bad.append(f'rmax={auto:.2f} (the automatic radius) indexes differently from rmax=None')
        if m1.params.get('rmax') != auto:
            bad.append(f'params record rmax {m1.params.get("rmax")}')
        rmax_note = f'rmax=None and rmax={auto:.1f} index alike'
    except XDPImageError as e:
        if 'newer emaps' not in str(e):
            bad.append(f'rmax: {e}')
        rmax_note = 'this emaps has no rmax, and says so'
    try:
        si.mapOrientation(dbfn, rmax=INDEX_PARAMS['rmin'], **kw)
        bad.append('rmax equal to rmin was accepted')
    except ValueError:
        pass
    StackImage.loadDPDB(dbfn)
    quiet = _check_reach(dbfn, INDEX_PARAMS['cc'], INDEX_PARAMS['img_center'], si.dim, None)
    with warnings.catch_warnings(record=True):
        warnings.simplefilter('always')
        loud = _check_reach(dbfn, 10.0, INDEX_PARAMS['img_center'], si.dim, None)
    if quiet is not None:
        bad.append(f'reach warning for al.img: {quiet}')
    if loud is None or 'gmax' not in loud:
        bad.append('no reach warning with cc 10, which needs 6.7 1/Å')
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS {rmax_note}; reach warning only when the database falls short')


def case_filter(dbfn):
    '''
    filter_threshold: 0, the default, matches every database pattern, the same as a count of
    all of them, and a larger count is the same again; a cutoff that every pattern passes is the
    same too. Wrong-lattice patterns (FCC at 1.35, 1.12, 0.8 and 0.75 times aluminium's
    reciprocal lattice) have database patterns whose radial correlation falls below 0.1, the
    cutoff emaps 2.14.0 and earlier took 0 for, so there a cutoff of 0.1 must differ from 0.
    '''
    from importlib.metadata import version
    import numpy as np
    from pyemaps import StackImage, write_im3, OM_INDEXED
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d

    emaps_version = version('emaps')
    if tuple(int(x) for x in re.findall(r'\d+', emaps_version)[:3]) <= (2, 14, 0):
        print(f'RESULT SKIP emaps {emaps_version} takes filter_threshold 0 as a cutoff of 0.1')
        return
    headless_plots()
    StackImage.loadDPDB(dbfn)
    _, ndp = stem4d.getDPDBSize()
    _, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    pats = [synth_pattern(zone_orientation(z, a, A), B) for z, a in MAP_ZONES]
    nal = len(pats)
    for scale in (1.35, 4.05 / 3.61, 0.8, 4.05 / 5.43):
        for z, a in [((1, 1, 1), 17.0), ((1, 1, 2), 141.0), ((0, 1, 2), 302.0)]:
            pats.append(synth_pattern(zone_orientation(z, a, A), B * scale))
    scan = os.path.join(os.path.dirname(dbfn), f'filter_{os.getpid()}.im3')
    write_im3(scan, np.array(pats))
    fields = ('status', 'dp', 'rotation', 'rindex', 'nindexed', 'correlation', 'map_peak')
    maps = {}
    try:
        for value in (0.0, float(ndp), float(2 * ndp), 0.05, 0.1):
            m = StackImage(scan).mapOrientation(dbfn, scan_shape=(1, len(pats)), progress=False,
                                                **dict(INDEX_PARAMS, filter_threshold=value))
            maps[value] = np.array([getattr(m, f).ravel() for f in fields], dtype=float)
    finally:
        os.remove(scan)

    def differ(a, b, cols=slice(None)):
        return [i for i in range(len(pats))[cols]
                if not np.array_equal(maps[a][:, i], maps[b][:, i])]

    bad = []
    if np.any(maps[0.0][0, :nal] != OM_INDEXED):
        bad.append(f'aluminium patterns not indexed: statuses '
                   f'{maps[0.0][0, :nal].astype(int).tolist()}')
    for value, cols, what in ((float(ndp), slice(None), f'a count of {ndp}, every pattern'),
                              (float(2 * ndp), slice(None), f'a count of {2 * ndp}'),
                              (0.05, slice(nal), 'a cutoff of 0.05 on the aluminium patterns')):
        d = differ(0.0, value, cols)
        if d:
            bad.append(f'0 differs from {what} for patterns {d}')
    old = differ(0.0, 0.1, slice(nal, None))
    if not old:
        bad.append('the case no longer tests 0 against a cutoff of 0.1: no pattern differs')
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS 0 matches all {ndp} patterns, as counts of {ndp} and {2 * ndp} do; '
          f'a cutoff of 0.1 differs for {len(old)} of {len(pats) - nal} wrong-lattice patterns')


def case_explained(dbfn):
    '''
    getIndexExplained, the share of the peaks' intensity a match indexes, against the same share
    worked out from the engine's peak list: on al.img, a sound match that indexes under half of
    the peaks found but most of their intensity, and on two overlapping grains. Then the same
    peaks indexed again at a wrong camera constant: no peak may stay marked from the first match.
    '''
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from importlib.metadata import version
    from pyemaps import StackImage, E_NPY
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d, ediom, _index_peaks, _outer_radius, _search_peaks

    headless_plots()
    if not hasattr(stem4d, 'getIndexExplained'):
        print(f'RESULT SKIP emaps {version("emaps")} has no getIndexExplained')
        return
    StackImage.loadDPDB(dbfn)
    _, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    al = StackImage(str(ALIMG))
    al.loadImage()
    pats = {'al.img': np.array(al.data, dtype=np.float32).reshape(200, 200),
            'two grains': (synth_pattern(zone_orientation((1, 1, 2), 141.0, A), B)
                           + 0.7 * synth_pattern(zone_orientation((1, 1, 1), 17.0, A), B))}
    p, sigma = INDEX_PARAMS, INDEX_PARAMS['sigma']
    rmin, rmax = p['rmin'], _outer_radius(p['img_center'], (200, 200), None)
    soption = p['scaling_option'][0] * 10 + p['scaling_option'][1]
    edc = stem4d.cvar.edc

    def index(cc):
        '''Index the peaks found; return the marked peaks, the result and both shares.'''
        edc.cc = cc
        ret = _index_peaks(rmin, soption, p['filter_threshold'], None)
        r = stem4d.getIndexResult()
        code, share = stem4d.getIndexExplained()
        if ret != 0 or r[0] != 0 or code != 0:
            raise RuntimeError(f'indexing at cc {cc} failed: {ret}, {r[0]}, {code}')
        peaks = ediom.getXKDif(ediom.getExpImagePeaks() + 1)[1]
        c0, r0 = peaks[0][:2]
        # a peak's drawn radius is sigma times the log of its intensity, and at least 0.3 sigma
        x = np.array([(np.hypot(k[0] - c0, k[1] - r0), 10 ** (k[2] / sigma), k[-1] == 2)
                      for k in peaks[1:]])
        x[x[:, 1] < 2.01, 1] = 1.0          # drawn at the smallest radius: anything up to 2
        used = (x[:, 0] >= rmin) & (x[:, 0] <= rmax)
        marked = x[:, 2] == 1
        # the unknown faint intensities add at most this to the share's error
        slack = np.sum(x[used, 1] == 1.0) / x[used, 1].sum()
        return marked.sum(), r, share, x[used & marked, 1].sum() / x[used, 1].sum(), slack

    bad, said = [], []
    for name, pat in pats.items():
        si = StackImage(None, nformat=E_NPY)
        si.data = pat
        with redirect_stdout(StringIO()):
            si.loadImage()
            # after the image: the StackImage it replaces frees the database when it goes
            StackImage.loadDPDB(dbfn)
        stem4d.setVerbose(0)
        edc.cc, edc.sigma = p['cc'], sigma
        edc.set_center(*p['img_center'])
        stem4d.prepareSearch(*p['img_center'], rmin)
        n = _search_peaks(p['search_box'], p['peak_threshold'], 0)
        marked, r, share, expect, slack = index(p['cc'])
        said.append(f'{name} {share:.2f} with {r[7]} of {n} peaks')
        if abs(share - expect) > slack + 0.002 or not 0.0 < share < 1.0:
            bad.append(f'{name}: share {share:.4f}, {expect:.4f} from the peak list')
        if name == 'al.img' and not (share > 0.9 and r[7] < n / 2):
            bad.append(f'al.img: {r[7]} of {n} peaks hold {share:.2f} of the intensity')
        if marked != r[7]:
            bad.append(f'{name}: {marked} peaks marked, {r[7]} indexed')
        marked2, r2, share2, expect2, slack = index(1.31 * p['cc'])
        if marked2 != r2[7] or abs(share2 - expect2) > slack + 0.002:
            bad.append(f'{name} indexed again: {marked2} peaks marked, {r2[7]} indexed; share '
                       f'{share2:.4f}, {expect2:.4f} from the peak list')
        if share2 >= share:
            bad.append(f'{name}: a wrong camera constant explains {share2:.2f}, the right one '
                       f'{share:.2f}')
    stem4d.setVerbose(1)
    print(f'RESULT FAIL {bad}' if bad else f'RESULT PASS {"; ".join(said)}; indexed again, no '
                                           f'peak keeps an old mark')


def backend_has_near_best():
    '''Whether the installed emaps can choose by the peaks explained (emaps 2.16.0 and later).'''
    from pyemaps.stackimg import ediom
    try:
        # a wrong type for it, so nothing runs: an emaps without it counts the arguments instead
        ediom.indexXPeaks(10.0, 12, 0.0, 1, 0, 0, 0, -1, 1, 0.0, 'x')
    except TypeError as e:
        return 'at most' not in str(e)
    return True


def backend_has_lead():
    '''Whether the installed emaps gives a match's lead in peaks (later than emaps 2.16.0).'''
    from pyemaps.stackimg import stem4d
    return hasattr(stem4d, 'getIndexLead')


def case_nearbest(dbfn):
    '''
    near_best: noisy Aluminium [012] patterns, a bright row of spots and four faint ones beside
    it. By the best score alone they match another orientation about the row; among the
    orientations within 10% of it, the right one explains the most peaks and must be taken, with
    a reliability index of 0. Where nothing else scores within 10%, as on al.img and [111], and
    where nothing explains more peaks, near_best changes nothing. Values outside 0 to 1 are
    refused.
    With an emaps that gives it, the lead in peaks over any rival makes those [012] matches
    reliable; it's -1 for a match with the best score.
    '''
    import numpy as np
    from importlib.metadata import version
    from pyemaps import StackImage, write_im3, OM_INDEXED
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d

    headless_plots()
    if not backend_has_near_best():
        print(f'RESULT SKIP emaps {version("emaps")} takes the best score')
        return
    StackImage.loadDPDB(dbfn)
    _, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    rng = np.random.default_rng(12)
    truth = [zone_orientation((0, 1, 2), a, A) for a in (20.0, 95.0, 170.0, 245.0, 320.0)]
    truth += [zone_orientation((1, 1, 1), 17.0, A)]
    n12 = len(truth) - 1
    pats = np.array([rng.poisson(synth_pattern(U, B) * 0.4 + 5.0) for U in truth], np.float32)
    al = StackImage(str(ALIMG))
    al.loadImage()
    pats = np.concatenate([pats, np.array(al.data, np.float32).reshape(1, 200, 200)])
    p = dict(INDEX_PARAMS, peak_threshold=0.6, min_snr=3.0, progress=False,
             scan_shape=(1, len(pats)))
    scan = os.path.join(os.path.dirname(dbfn), f'nearbest_{os.getpid()}.im3')
    write_im3(scan, pats)
    bad = []
    try:
        best, near = (StackImage(scan).mapOrientation(dbfn, near_best=v, **p) for v in (0, 0.1))
        for v in (-0.1, 1.0):
            try:
                StackImage(scan).mapOrientation(dbfn, near_best=v, **p)
                bad.append(f'near_best {v} was accepted')
            except ValueError:
                pass
    finally:
        os.remove(scan)
    if np.any(near.status != OM_INDEXED) or np.any(best.status != OM_INDEXED):
        print(f'RESULT FAIL not indexed: {best.status.tolist()}, {near.status.tolist()}')
        return

    def err(m):
        return np.array([cubic_misorientation(truth[i], m.orientation[0, i]) for i in range(n12)])

    if err(near).max() > 1.0 or np.any(near.rindex[0, :n12] != 0):
        bad.append(f'[012] errors {np.round(err(near), 1).tolist()} deg, reliability indexes '
                   f'{np.round(near.rindex[0, :n12], 1).tolist()}')
    if err(best).min() < 5.0:
        bad.append(f'the best score alone is right for a [012] pattern: the case no longer tests '
                   f'near_best ({np.round(err(best), 1).tolist()} deg)')
    if np.any(near.nindexed[0, :n12] <= best.nindexed[0, :n12]):
        bad.append(f'[012]: {near.nindexed[0, :n12].tolist()} peaks indexed, '
                   f'{best.nindexed[0, :n12].tolist()} by the best score')
    for f in ('dp', 'rotation', 'rindex', 'nindexed', 'map_peak', 'correlation'):
        a, c = getattr(best, f)[0, n12:], getattr(near, f)[0, n12:]
        if not np.array_equal(a, c):
            bad.append(f'{f} changed for [111] or al.img: {a.tolist()} to {c.tolist()}')
    led = near.lead[0, :n12]
    if backend_has_lead():
        if led.min() < 2 or not near.reliable()[0, :n12].all():
            bad.append(f'[012]: leads of {led.tolist()} peaks, not all reliable')
        if np.any(near.reliable(min_lead=None)[0, :n12]):
            bad.append('[012]: reliable without the lead')
    elif np.any(led != -1):
        bad.append(f'a lead from an emaps without one: {led.tolist()}')
    if np.any(best.lead != -1) or np.any(near.lead[0, n12:] != -1):
        bad.append(f'a lead for the best score: {best.lead.tolist()}, {near.lead[0, n12:].tolist()}')
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS {n12} noisy [012] patterns within {err(near).max():.1f} degrees, '
          f'{err(best).min():.0f} or more off by the best score alone; al.img and [111] unchanged')


def check_nearbest(dbfn):
    code, out, err = run_child('nearbest', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    if line is not None and line.startswith('RESULT SKIP'):
        print(f'  near_best: skipped, {line[12:]}')
        return []
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('orientation by the peaks explained', ok, line[7:] if line else child_failure(code, err))]


def ring_background(img, center):
    '''
    The direct beam's round background as emaps takes it out before the peak search, worked out
    here with NumPy: the lower quartile of each ring 1 pixel wide around *center*, never rising
    outwards, interpolated between the rings.
    '''
    import numpy as np
    yy, xx = np.mgrid[0:img.shape[0], 0:img.shape[1]]
    r = np.hypot(xx - center[0], yy - center[1])
    ring = np.floor(r + 0.5).astype(int)
    rings = np.unique(ring)
    low = np.minimum.accumulate([np.quantile(img[ring == k], 0.25) for k in rings])
    return np.interp(r, rings, low)


def case_beam(dbfn):
    '''
    The peak search with the direct beam's background taken out (remove_beam). Noisy Aluminium
    zone patterns whose innermost spots sit on the beam's shoulder: the search of the pattern as
    it is misses those spots, and with remove_beam it finds every one. The peaks are the ones
    found in the pattern less the background worked out here, and a pattern with the beam blocked
    is searched as before. In a map of the [011] and [001] patterns, all the orientations come
    out right and reliable, and without remove_beam at least one is wrong; the [123] patterns
    match several orientations equally well either way, so they aren't mapped.
    '''
    import numpy as np
    from io import StringIO
    from contextlib import redirect_stdout
    from importlib.metadata import version
    from pyemaps import StackImage, E_NPY, write_im3, OM_INDEXED
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    from pyemaps.stackimg import stem4d, ediom, _search_peaks

    headless_plots()
    try:
        ediom.searchXPeaks(10.0, 0.6, 3.0, 1)       # no image yet: an error, but the option is there
    except TypeError:
        print(f'RESULT SKIP emaps {version("emaps")} searches the pattern as it is')
        return
    StackImage.loadDPDB(dbfn)
    _, gmx = stem4d.getDPDBMetric(9)
    A = direct_basis(gmx)
    B = reciprocal_basis(A)
    p = dict(INDEX_PARAMS, peak_threshold=0.6, min_snr=3.0)
    center, cc = p['img_center'], p['cc']
    # zone axis, in-plane angle and the shortest reflections in the zone, up to sign
    zones = [((0, 1, 1), 40.0, [(1, 1, -1), (1, -1, 1), (2, 0, 0)]),
             ((0, 1, 1), 100.0, [(1, 1, -1), (1, -1, 1), (2, 0, 0)]),
             ((0, 0, 1), 15.0, [(2, 0, 0), (0, 2, 0)]),
             ((1, 2, 3), 75.0, [(1, 1, -1)]),
             ((1, 2, 3), 160.0, [(1, 1, -1)])]
    rng = np.random.default_rng(28)
    truth = [zone_orientation(z, a, A) for z, a, _ in zones]
    pats = np.array([rng.poisson(synth_pattern(U, B) * 0.4 + 5.0) for U in truth], np.float32)

    def search(img, remove_beam):
        si = StackImage(None, nformat=E_NPY)
        si.data = np.ascontiguousarray(img, dtype=np.float32)
        with redirect_stdout(StringIO()):
            si.loadImage()
        stem4d.setVerbose(0)
        edc = stem4d.cvar.edc
        edc.cc, edc.sigma = cc, p['sigma']
        edc.set_center(*center)
        stem4d.prepareSearch(*center, p['rmin'])
        n = _search_peaks(p['search_box'], p['peak_threshold'], p['min_snr'], remove_beam)
        stem4d.setVerbose(1)
        return np.array([k[:3] for k in ediom.getXKDif(n + 1)[1][1:]], float).reshape(-1, 3)

    bad = []
    missed, total, found = 0, 0, 0
    for (zone, _, inner), U, img in zip(zones, truth, pats):
        g = np.array(inner + [tuple(-h for h in hkl) for hkl in inner]) @ B @ U.T
        spots = np.array(center) + cc * g[:, :2]
        old, new = search(img, False), search(img, True)
        d_old = np.hypot(*(spots[:, None] - old[None, :, :2]).transpose(2, 0, 1)).min(1)
        d_new = np.hypot(*(spots[:, None] - new[None, :, :2]).transpose(2, 0, 1)).min(1)
        total += len(spots)
        missed += int(np.sum(d_old > 2.0))
        found += int(np.sum(d_new <= 1.0))
        same = search(img - ring_background(img.astype(float), center), False)
        if new.shape != same.shape or np.abs(new - same).max() > 0.01:
            bad.append(f'{zone}: not the peaks of the pattern less its background')
    if found != total:
        bad.append(f'{total - found} of {total} spots on the shoulder missed or over 1 pixel off')
    if missed < total / 2:
        bad.append(f'the search of the patterns as they are misses only {missed} of {total}: the '
                   f'case no longer tests remove_beam')

    yy, xx = np.mgrid[0:200, 0:200]
    blocked = np.where(np.hypot(xx - center[0], yy - center[1]) < 9, 0, pats[0])
    if not np.array_equal(search(blocked, False), search(blocked, True)):
        bad.append('a blocked beam is searched differently')

    scan = os.path.join(os.path.dirname(dbfn), f'beam_{os.getpid()}.im3')
    keep = [i for i, z in enumerate(zones) if z[0] != (1, 2, 3)]
    pats, truth = pats[keep], [truth[i] for i in keep]
    write_im3(scan, pats)
    err = {}
    try:
        for remove_beam in (False, True):
            m = StackImage(scan).mapOrientation(dbfn, scan_shape=(1, len(pats)), progress=False,
                                                remove_beam=remove_beam, **p)
            err[remove_beam] = [cubic_misorientation(truth[i], m.orientation[0, i])
                                if m.status[0, i] == OM_INDEXED else 180.0
                                for i in range(len(pats))]
    finally:
        os.remove(scan)
    if max(err[True]) > 1.0 or not m.reliable().all():
        bad.append(f'errors {np.round(err[True], 1).tolist()} deg, reliability indexes '
                   f'{np.round(m.rindex[0], 1).tolist()}')
    if max(err[False]) < 10.0:
        bad.append('no wrong orientation without remove_beam: the case no longer tests it')
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS all {total} spots on the beam\'s shoulder found, {missed} of them missed '
          f'without remove_beam; {len(pats)} orientations within {max(err[True]):.1f} degrees, '
          f'{sum(e > 10 for e in err[False])} wrong without it')


def check_beam(dbfn):
    code, out, err = run_child('beam', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    if line is not None and line.startswith('RESULT SKIP'):
        print(f'  remove_beam: skipped, {line[12:]}')
        return []
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [("spots on the direct beam's shoulder", ok,
             line[7:] if line else child_failure(code, err))]


def check_explained(dbfn):
    code, out, err = run_child('explained', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    if line is not None and line.startswith('RESULT SKIP'):
        print(f'  explained share: skipped, {line[12:]}')
        return []
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [("share of the peaks' intensity explained", ok,
             line[7:] if line else child_failure(code, err))]


def check_filter(dbfn):
    code, out, err = run_child('filter', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    if line is not None and line.startswith('RESULT SKIP'):
        print(f'  filter_threshold: skipped, {line[12:]}')
        return []
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('filter_threshold', ok, line[7:] if line else child_failure(code, err))]


def check_rmaxreach(dbfn):
    code, out, err = run_child('rmaxreach', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('rmax and database reach', ok, line[7:] if line else child_failure(code, err))]


def check_firstpass(dbfn):
    code, out, err = run_child('firstpass', dbfn)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('peak search first-pass fallback', ok, line[7:] if line else child_failure(code, err))]


def check_orientmap(dbfn, ref):
    '''The orientation map case; al.img in the map must match the indexImage result.'''
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('orientmap', dbfn, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results = [('orientation map', ok, line[7:] if line else child_failure(code, err))]
    al = next((l.split()[1:] for l in out.splitlines() if l.startswith('MAPAL')), None)
    if ref is not None and al is not None:
        dp, rot, rindex, nidx = baseline_values(ref)
        got = (int(al[0]), float(al[1]), float(al[2]), int(al[3]))
        same = (got[0] == dp and abs(got[1] - rot) < 0.01 and abs(got[2] - rindex) < 0.01
                and got[3] == nidx)
        msg = f'pattern {got[0]}, rotation {got[1]:.3f}, reliability {got[2]:.4f}, {got[3]} indexed'
        if not same:
            msg += f'; indexImage: {dp}, {rot}, {rindex}, {nidx}'
        results.append(('orientation map: al.img as indexImage', same, msg))
    noisy = [l for l in out.splitlines()
             if l.startswith('*****') or 'Number of peaks found' in l or 'No diffraction peaks' in l
             or 'Error while searching' in l]
    results.append(('orientation map: quiet', not noisy,
                    'no per-pattern output' if not noisy else f'{len(noisy)} lines printed: {noisy[0]}'))
    return results


def case_phasemap(dbfn, tmp):
    '''Phase map of a synthetic Aluminium and Copper scan (both FCC, 4.05 and 3.61 A).'''
    import numpy as np
    from pyemaps import Crystal, EMC, StackImage, write_im3, PhaseMap
    from pyemaps.stackimg import stem4d

    headless_plots()
    if not hasattr(stem4d, 'phaseMapBegin'):
        print('RESULT SKIP this emaps has no phase mapping')
        return
    from io import StringIO
    from contextlib import redirect_stdout
    with redirect_stdout(StringIO()):
        ret, cudb = Crystal.from_builtin('Copper_FCC').generateDPDB(
            emc=EMC(zone=(0, 0, 1)), res=200, xa=(2, 0, 0))
    if ret != 0:
        print(f'RESULT FAIL dpgen Copper_FCC returned {ret}')
        return
    # a 3 x 3 scan: Al and Cu patterns at known zones, and a blank one
    lattice = {'Al': 4.0493, 'Cu': 3.6149}
    grains = [('Al', (1, 1, 1), 17.0), ('Cu', (1, 1, 2), 141.0), ('Al', (0, 1, 2), 302.0),
              ('Cu', (1, 1, 1), 64.0), ('Al', (1, 1, 2), 200.0), ('Cu', (0, 1, 2), 12.0),
              ('Al', (1, 1, 4), 233.0), ('Cu', (1, 1, 4), 101.0)]
    truth, patterns = [], []
    for name, zone, angle in grains:
        basis = np.eye(3) * lattice[name]
        U = zone_orientation(zone, angle, basis)
        patterns.append(synth_pattern(U, np.linalg.inv(basis).T))
        truth.append(name)
    patterns.append(np.zeros((200, 200), np.float32))
    scan = os.path.join(tmp, 'phase_scan.im3')
    write_im3(scan, np.array(patterns))

    sys.stdout.flush()
    pm = StackImage(scan).mapPhases({'Al': dbfn, 'Cu': cudb}, scan_shape=(3, 3),
                                    progress=False, **INDEX_PARAMS)
    sys.stdout.flush()
    print(pm)
    names = np.array(pm.names)
    phase, decided = pm.phase.ravel(), pm.decided().ravel()
    bad = []
    for i, name in enumerate(truth):
        got = names[phase[i]] if phase[i] >= 0 else '-'
        print(f'PHASE {name} {grains[i][1]}: {got}, confidence {pm.confidence.ravel()[i]:.3f}, '
              f'spacing {np.round(pm.spacing.reshape(-1, 2)[i], 3)}')
        if decided[i] and got != name:
            bad.append(f'{name} {grains[i][1]} decided as {got}')
    n_decided = int(np.count_nonzero(decided[:len(truth)]))
    if n_decided < 0.75 * len(truth):
        bad.append(f'only {n_decided} of {len(truth)} decided')
    if decided[-1]:
        bad.append('the blank pattern has a phase')
    # save and load
    path = os.path.join(tmp, 'phases.npz')
    pm.save(path)
    back = PhaseMap.load(path)
    same = (back.names == pm.names and np.array_equal(back.phase, pm.phase)
            and np.array_equal(back.spacing, pm.spacing)
            and np.array_equal(back.maps[1].rotation, pm.maps[1].rotation))
    if not same:
        bad.append('save and load differ')
    try:
        os.remove(cudb)
    except OSError:
        pass
    if bad:
        print(f'RESULT FAIL {bad}')
    else:
        print(f'RESULT PASS {n_decided} of {len(truth)} Al and Cu patterns decided, all '
              f'correctly; the blank one has no phase; save and load agree')


def case_phasechance(dbfn, tmp):
    '''
    The spacing score by chance, and corrected for it. A corundum database has so many spacings
    that Aluminium patterns score high on it too: the plain score leaves them undecided, and
    the corrected one must not. The scores by chance are checked against numerical means, from
    spots at known distances and the spacings worked out here.
    '''
    import warnings
    from contextlib import redirect_stdout
    from io import StringIO

    import numpy as np
    from pyemaps import Crystal, EMC, StackImage
    from pyemaps.stackimg import stem4d

    if not hasattr(stem4d, 'getPhaseMapChance'):
        print("RESULT SKIP this emaps has no score by chance")
        return
    crystal = Crystal.from_builtin('AluminiumOxide')
    with redirect_stdout(StringIO()):
        ret, oxide = crystal.generateDPDB(emc=EMC(zone=(0, 0, 1)), res=100,
                                          vertices=[[0, 0, 1], [2, 1, 0], [1, 1, 0]])
    if ret != 0:
        print(f'RESULT FAIL dpgen AluminiumOxide returned {ret}')
        return
    cc, center = INDEX_PARAMS['cc'], INDEX_PARAMS['img_center']

    # the spacings: FCC for Aluminium, R-3c for corundum
    h = np.arange(-20, 21)
    H = np.array(np.meshgrid(h, h, h, indexing='ij')).reshape(3, -1).T
    H = H[np.any(H != 0, axis=1)]
    odd = (H % 2).sum(1)
    al = np.linalg.norm(H[(odd == 0) | (odd == 3)], axis=1) / 4.0493
    h, k, l = H.T
    ok = (-h + k + l) % 3 == 0
    ok &= ~((h + k == 0) | (h == 0) | (k == 0)) | (l % 2 == 0)      # the c glide
    a, c = float(crystal.cell.a), float(crystal.cell.c)
    g = np.sqrt(4 / 3 * (h ** 2 + h * k + k ** 2) / a ** 2 + l ** 2 / c ** 2)[ok]
    spacings = {'Al': np.unique(al.round(6)) * cc, 'oxide': np.unique(g.round(6)) * cc}

    # patterns of six spots well apart: random distances, then Aluminium's own
    rng = np.random.default_rng(3)
    fcc = spacings['Al'][(spacings['Al'] > 12) & (spacings['Al'] < 60)]
    radii = [rng.uniform(16, 60, 6) for _ in range(6)] + [rng.choice(fcc, 6) for _ in range(6)]
    yy, xx = np.mgrid[0:200, 0:200].astype(float)
    patterns = []
    for r in radii:
        t = np.arange(6) * np.pi / 3 + rng.uniform(0, 6)
        x, y = center[0] + r * np.cos(t), center[1] + r * np.sin(t)
        patterns.append(sum(1000 * np.exp(-((xx - p) ** 2 + (yy - q) ** 2) / 18)
                            for p, q in zip(x, y)))
    scan = StackImage.from_array(np.array(patterns, np.float32))

    maps, warned = {}, {}
    for kind, more in (('plain', {}), ('corrected', {}), ('wide', dict(spacing_window=8.0))):
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter('always')
            maps[kind] = scan.mapPhases({'Al': dbfn, 'oxide': oxide}, progress=False,
                                        spacing_score='plain' if kind == 'plain' else 'corrected',
                                        **dict(INDEX_PARAMS, peak_threshold=0.5), **more)
        warned[kind] = [str(m.message) for m in w if 'by chance' in str(m.message)]
    bad = []
    for kind, window in (('plain', 4.0), ('wide', 8.0)):
        pm = maps[kind]
        if (pm.maps[0].npeaks != 6).any():
            bad.append(f'peaks found: {pm.maps[0].npeaks.ravel()}, not 6 each')
        shift = np.linspace(-window, window, 2001)
        for p, name in enumerate(pm.names):
            want = [np.exp(-np.abs((q + shift)[:, None] - spacings[name]).min(1) ** 2).mean()
                    for r in radii for q in r]
            want = np.reshape(want, (len(radii), 6)).mean(1)
            off = np.abs(pm.chance.reshape(-1, 2)[:, p] - want).max()
            print(f'CHANCE {name}, window {window:g}: {want.min():.3f} to {want.max():.3f}, '
                  f'off by at most {off:.4f}')
            if not off < 0.02:       # the peaks are found to about 0.1 pixel
                bad.append(f'{name}, window {window:g}: chance off by {off:.3f}')
    plain, corr = maps['plain'], maps['corrected']
    for f in ('spacing', 'chance', 'corrected'):
        if not np.array_equal(getattr(plain, f), getattr(corr, f)):
            bad.append(f'{f} depends on spacing_score')
    want = (plain.spacing - plain.chance) / (1 - plain.chance)
    if not np.allclose(plain.corrected, want, atol=1e-4):
        bad.append("corrected isn't (spacing - chance) / (1 - chance)")
    mine = np.s_[0, 6:]          # Aluminium's patterns
    if plain.decided()[mine].any():
        bad.append('the plain score decides Aluminium patterns: the test shows nothing')
    if not (corr.decided()[mine] & (corr.phase[mine] == 0)).all():
        bad.append(f'corrected, Aluminium patterns: phases {corr.phase[mine]}, '
                   f'decided {corr.decided()[mine]}')
    if len(warned['plain']) != 1 or 'oxide' not in warned['plain'][0] or warned['corrected']:
        bad.append(f'warnings: {warned}')
    for kw in (dict(spacing_score='other'), dict(spacing_window=0)):
        try:
            scan.mapPhases({'Al': dbfn, 'oxide': oxide}, progress=False, **INDEX_PARAMS, **kw)
        except Exception as e:
            if type(e).__name__ != 'XDPImageError':
                bad.append(f'{kw} raised {type(e).__name__}')
        else:
            bad.append(f'{kw} is accepted')
    try:
        os.remove(oxide)
    except OSError:
        pass
    level = plain.chance_level()
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS by chance Al {level["Al"]:.2f}, corundum {level["oxide"]:.2f}, as worked out '
          f'numerically; 6 Al patterns undecided by the plain score, all right by the corrected one')


def al_cu_scan():
    '''
    A scan of 8 patterns for the phase map cases, and a new Copper database (None if dpgen fails):
    Al and Cu patterns and two at a lattice constant in between, so that the settings matter; a
    blank one, and one of noise.
    '''
    from contextlib import redirect_stdout
    from io import StringIO

    import numpy as np
    from pyemaps import Crystal, EMC, StackImage

    with redirect_stdout(StringIO()):
        ret, cudb = Crystal.from_builtin('Copper_FCC').generateDPDB(
            emc=EMC(zone=(0, 0, 1)), res=200, xa=(2, 0, 0))
    if ret != 0:
        print(f'RESULT FAIL dpgen Copper_FCC returned {ret}')
        return None, None
    grains = [(4.0493, (1, 1, 1), 17.0), (3.6149, (1, 1, 2), 141.0), (3.83, (0, 1, 2), 302.0),
              (3.6149, (1, 1, 1), 64.0), (4.0493, (1, 1, 2), 200.0), (3.75, (0, 1, 2), 12.0)]
    patterns = [synth_pattern(zone_orientation(z, t, np.eye(3) * a), np.eye(3) / a)
                for a, z, t in grains]
    patterns += [np.zeros((200, 200), np.float32),
                 np.random.default_rng(1).random((200, 200), np.float32) * 100]
    return StackImage.from_array(np.array(patterns, np.float32)), cudb


def case_phaseonly(dbfn, tmp):
    '''
    Phases without the orientations (orientations=False): the phases and spacing scores must be, bit
    for bit, those of the full run, from one peak search per pattern and no indexing.
    '''
    import warnings
    from contextlib import redirect_stdout
    from io import StringIO

    import numpy as np
    from pyemaps import PhaseMap, StackImage, stackimg, write_im3
    from pyemaps.stackimg import stem4d

    if not hasattr(stem4d, 'phaseMapBegin'):
        print('RESULT SKIP this emaps has no phase mapping')
        return
    warnings.simplefilter('ignore')
    scan, cudb = al_cu_scan()
    if scan is None:
        return
    has_chance = hasattr(stem4d, 'getPhaseMapChance')

    def run(**kw):
        return scan.mapPhases({'Al': dbfn, 'Cu': cudb}, scan_shape=(2, 4),
                              **{**INDEX_PARAMS, 'progress': False, **kw})

    def without_indexing(**kw):
        # the map, how many peak searches it took and how many times it indexed
        search, index, count = stackimg._search_peaks, stackimg._index_peaks, [0, 0]

        def counted(i, fn):
            def call(*args, **kwargs):
                count[i] += 1
                return fn(*args, **kwargs)
            return call
        stackimg._search_peaks, stackimg._index_peaks = counted(0, search), counted(1, index)
        try:
            return run(orientations=False, **kw), count
        finally:
            stackimg._search_peaks, stackimg._index_peaks = search, index

    def differ(a, b, sel=np.s_[:]):
        return [f for f in ('phase', 'ambiguous', 'confidence', 'best', 'spacing', 'chance',
                            'corrected')
                if not np.array_equal(getattr(a, f)[sel], getattr(b, f)[sel],
                                      equal_nan=f in ('chance', 'corrected'))]

    settings = [{}, dict(min_confidence=0.6), dict(spacing_tol=2.5), dict(rmax=22.0)]
    if has_chance:
        settings += [dict(spacing_score='corrected'),
                     dict(spacing_score='corrected', spacing_tol=0.5, spacing_window=2.0)]
    bad, fulls, onlys = [], [], []
    for kw in settings:
        full = run(**kw)
        only, (searches, indexed) = without_indexing(**kw)
        fulls.append(full)
        onlys.append(only)
        off = differ(only, full)
        if off:
            bad.append(f'{kw}: {off} differ from the full run')
        if (searches, indexed) != (8, 0):
            bad.append(f'{kw}: {searches} peak searches and {indexed} indexings of 8 patterns')
        if only.maps or not (np.isnan(only.explained).all() and np.isnan(only.predicted).all()):
            bad.append(f'{kw}: it has orientations or their scores')
        if np.isnan(full.explained).any() or len(full.maps) != 2:
            bad.append(f'{kw}: the full run has no orientations')
        # a setting that doesn't take part says nothing about the orientations either
        want = {k: v for k, v in full.params.items() if k in only.params and k != 'orientations'}
        got = {k: v for k, v in only.params.items() if k != 'orientations'}
        if got != want or only.params['orientations'] or not full.params['orientations']:
            bad.append(f'{kw}: params {only.params}')
    for kw, full in zip(settings[1:], fulls[1:]):
        if not differ(full, fulls[0]):
            bad.append(f'{kw} changes nothing: the test shows nothing')
    full, only = fulls[0], onlys[0]
    if not full.decided().any() or full.decided().all():
        bad.append(f'{np.count_nonzero(full.decided())} of 8 patterns decided: too easy')

    # the same scan read from its file, pattern by pattern
    path = os.path.join(tmp, 'only.im3')
    write_im3(path, np.array(scan._stack, np.float32).reshape(8, 200, 200))
    from_file = StackImage(path).mapPhases({'Al': dbfn, 'Cu': cudb}, scan_shape=(2, 4), progress=False,
                                           orientations=False, **INDEX_PARAMS)
    if differ(from_file, only):
        bad.append('from a file: {} differ'.format(differ(from_file, only)))

    # deciding it again, and saving and loading it
    path = os.path.join(tmp, 'only.npz')
    only.save(path)
    loaded = PhaseMap.load(path)
    if differ(loaded, only) or loaded.maps or loaded.scan_shape != (2, 4) \
            or loaded.params != only.params:
        bad.append('save and load differ')
    if has_chance:
        for how, pm in (('the map', only), ('a saved one', loaded)):
            for kw, want in zip(settings, onlys):
                if 'rmax' in kw:
                    continue
                got = pm.decide(**kw)
                if differ(got, want) or got.params != want.params or got.maps \
                        or not np.isnan(got.explained).all():
                    bad.append(f'deciding {how} again with {kw} differs from a new run')

    # what it can't give
    ask = [('orientation', only.orientation, 'ValueError'),
           ('ipf_colors', only.ipf_colors, 'ValueError'),
           ('mapPhases with a weight',
            lambda: run(orientations=False, orientation_weight=1.0), 'XDPImageError')]
    ask += [(f'show {kind}', lambda kind=kind: only.show(kind, show=False), 'ValueError')
            for kind in ('ipf', 'explained', 'predicted')]
    if has_chance:
        ask += [('decide with a weight', lambda: only.decide(orientation_weight=1.0),
                 'XDPImageError')]
    for what, fn, error in ask:
        try:
            fn()
        except Exception as e:
            if type(e).__name__ != error or 'orientations=False' not in str(e):
                bad.append(f'{what} raised {type(e).__name__}: {e}')
        else:
            bad.append(f'{what} is accepted')

    # Ctrl+C at the fifth pattern
    load = scan.loadImage

    def stop(rmode, stack):
        if stack == 5:
            raise KeyboardInterrupt
        return load(rmode=rmode, stack=stack)
    scan.loadImage, out = stop, StringIO()
    try:
        with redirect_stdout(out):
            part = run(orientations=False, progress=True)
    finally:
        del scan.loadImage
    if differ(part, only, np.s_[0]) or (part.phase[1] >= 0).any() \
            or '4 of 8 patterns done' not in out.getvalue():
        bad.append(f'stopped at pattern 5: phases {part.phase.tolist()}, printed {out.getvalue()!r}')
    try:
        os.remove(cudb)
    except OSError:
        pass
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS {len(settings)} groups of settings, each the same phases and spacing scores '
          'bit for bit as the full run, from one peak search per pattern')


def case_calibration(dbfn, tmp):
    '''
    mapPhases and mapOrientation without cc or img_center: the file's camera constant and the
    center measured on the scan, printed, or an error that says what to give. The center must not
    need the whole scan in memory: mapping reads it pattern by pattern.
    '''
    import warnings
    from contextlib import redirect_stdout
    from io import StringIO

    import numpy as np
    from pyemaps import StackImage, stackimg, write_im3
    from pyemaps.stackimg import EL_MORE, stem4d

    if not hasattr(stem4d, 'phaseMapBegin'):
        print('RESULT SKIP this emaps has no phase mapping')
        return
    warnings.simplefilter('ignore')
    scan, cudb = al_cu_scan()
    if scan is None:
        return
    # 10 rows off the top, so that the center's column and row differ
    patterns = np.array(scan._stack, np.float32).reshape(8, 200, 200)[:6, 10:]
    settings = {k: v for k, v in INDEX_PARAMS.items() if k not in ('cc', 'img_center')}
    col, row = INDEX_PARAMS['img_center']
    given = dict(cc=INDEX_PARAMS['cc'], img_center=(col, row - 10))

    def phases(si, **kw):
        return si.mapPhases({'Al': dbfn, 'Cu': cudb}, progress=False, **settings, **kw)

    def orientations(si, **kw):
        return si.mapOrientation(dbfn, progress=False, **settings, **kw)

    def printed(fn, *args, **kw):
        out = StringIO()
        with redirect_stdout(out):
            m = fn(*args, **kw)
        return m, [l for l in out.getvalue().splitlines() if l.startswith('map')]

    def arrays(m):
        if hasattr(m, 'maps'):
            return [m.phase, m.ambiguous, m.confidence, m.best, m.spacing, m.explained] \
                + [a for one in m.maps for a in arrays(one)]
        return [m.status, m.dp, m.rotation, m.correlation, m.map_peak, m.rindex, m.npeaks,
                m.nindexed, m.orientation, m.explained]

    def differ(a, b):
        a, b = arrays(a), arrays(b)
        return len(a) != len(b) or any(not np.array_equal(x, y, equal_nan=x.dtype.kind == 'f')
                                       for x, y in zip(a, b))

    bad = []
    unknown = StackImage.from_array(patterns, scan_shape=(2, 3))
    known = StackImage.from_array(patterns, scan_shape=(2, 3))
    known._camera_constant = given['cc']                 # as from_file sets it
    moving = StackImage.from_array(np.array([np.roll(p, 3 * i - 7, axis=1)
                                             for i, p in enumerate(patterns)]), scan_shape=(2, 3))
    moving._camera_constant = given['cc']
    for name, run in (('mapPhases', phases), ('mapOrientation', orientations)):
        want, lines = printed(run, known, **given)
        if lines:
            bad.append(f'{name} with both given printed {lines}')
        # neither given, then one of them
        got, lines = printed(run, known)
        center = got.params['img_center']
        off = np.hypot(*np.subtract(center, given['img_center']))
        if got.params['cc'] != given['cc'] or not off < 0.1:
            bad.append(f"{name} used cc {got.params['cc']} and the center {center}")
        if len(lines) != 2 or f'{name}: camera constant 29.00 pixels per 1/' not in lines[0] \
                or f'{name}: pattern center ({center[0]:.2f}, {center[1]:.2f})' not in lines[1]:
            bad.append(f'{name} printed {lines}')
        if differ(got, run(known, cc=given['cc'], img_center=center)):
            bad.append(f'{name}: not the map with the same values given')
        if not differ(got, run(known, cc=0.9 * given['cc'], img_center=center)):
            bad.append(f'{name}: cc changes nothing, so the test shows nothing')
        for kw, line in ((dict(cc=given['cc']), 'pattern center'),
                         (dict(img_center=given['img_center']), 'camera constant')):
            m, lines = printed(run, known, **kw)
            if len(lines) != 1 or line not in lines[0]:
                bad.append(f'{name} with {list(kw)} printed {lines}')
            if differ(m, want if 'img_center' in kw else got):
                bad.append(f'{name} with {list(kw)} gives another map')
        # what it can't find
        for what, si, kw, words in (
                ('no calibration', unknown, {}, ('camera constant, cc', 'known crystal')),
                ('a moving beam', moving, {}, ('moves across the scan', 'scan.centerPatterns(')),
                ('two bright spots', StackImage(str(ALIMG)), dict(cc=given['cc']),
                 ('bright spots at both', 'img_center=(column, row)'))):
            try:
                printed(run, si, **kw)
            except Exception as e:
                if type(e).__name__ != 'XDPImageError' or name not in str(e) \
                        or any(w not in str(e) for w in words):
                    bad.append(f'{name}, {what}: {type(e).__name__}: {e}')
            else:
                bad.append(f'{name}, {what}: accepted')
        printed(run, moving, img_center=given['img_center'])        # given, it isn't checked

    # a still beam that saturates the detector, with a diffraction spot next to it, as bright, in
    # one pattern of five: one center fits all; and the same with the beam moved in those
    rng = np.random.default_rng(0)
    yy, xx = np.indices((120, 126)).astype(float)

    def spot(x, y, height, width):
        return height * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * width ** 2))
    crowded = []
    for k in range(40):
        p = spot(62.3, 58.6, 3000, 3.2)
        turn = rng.uniform(0, np.pi)
        for j in range(6):
            a, height = turn + j * np.pi / 3, rng.uniform(20, 300)
            if k % 5 == 0 and j == 0:
                height = 1500
            p += spot(62.3 + 12 * np.cos(a), 58.6 + 12 * np.sin(a), height, 2.5)
        crowded.append(rng.poisson(np.minimum(p, 600) + 5))
    crowded = np.array(crowded, np.float32)
    beam = StackImage.from_array(crowded)._measure_center('x')[0]
    if not np.hypot(beam[0] - 62.3, beam[1] - 58.6) < 0.1:
        bad.append(f'a bright spot next to the beam: center {beam}')
    crowded[::5] = np.roll(crowded[::5], 4, axis=2)
    try:
        beam = StackImage.from_array(crowded)._measure_center('x')[0]
        bad.append(f'a beam moved in one pattern of five: accepted, {beam}')
    except Exception as e:
        if 'moves across the scan' not in str(e):
            bad.append(f'a beam moved in one pattern of five: {e}')

    # indexImage: pattern 2's own center, also where the beam moves
    headless_plots()

    def index(si, **kw):
        out, error = StringIO(), ''
        with redirect_stdout(out):
            try:
                ret = si.indexImage(dbfn, **settings, **kw)
                error = f'code {ret}' if ret else ''
            except Exception as e:
                error = f'{type(e).__name__}: {e}'
        lines = out.getvalue().splitlines()
        said = [l for l in lines if l.startswith('indexImage: ')]
        return [l for l in lines if l not in said], said, error
    for what, si, x in (('a still scan', known, 0), ('a moving beam', moving, -4)):
        own = index(si, ssel=2)
        beam = si._measure_center('x', stack=2)[0]
        same = index(si, ssel=2, cc=given['cc'], img_center=beam)
        if own[2] or same[2] or same[1] or own[0] != same[0] or len(own[1]) != 2 \
                or not own[1][1].endswith('measured on the direct beam in pattern 2') \
                or not any('Miller' in l for l in own[0]):
            bad.append(f'indexImage, {what}: printed {own[1]}, {own[2]}, {same[2]}, '
                       f'{len(own[0])} and {len(same[0])} lines')
        if not np.hypot(beam[0] - given['img_center'][0] - x, beam[1] - given['img_center'][1]) < 0.1:
            bad.append(f'indexImage, {what}: center {beam}')
    for what, si, kw, words in (
            ('no calibration', unknown, {}, ('indexImage needs the camera constant, cc',)),
            ('two bright spots', StackImage(str(ALIMG)), dict(cc=given['cc']),
             ("can't find the direct beam in the pattern", 'img_center=(column, row)')),
            ('no such pattern', known, dict(ssel=7), ('no pattern 7',))):
        error = index(si, **kw)[2]
        if 'XDPImageError' not in error or any(w not in error for w in words):
            bad.append(f'indexImage, {what}: {error or "accepted"}')

    # the same scan read from its file, and from a few of its patterns
    path = os.path.join(tmp, 'calibration.im3')
    write_im3(path, patterns)
    limits = stackimg._CENTER_PATTERNS, stackimg._CENTER_BYTES
    for what, si in (('memory', StackImage.from_array(patterns)), ('a file', StackImage(path))):
        modes, load = [], si.loadImage

        def counted(rmode, stack=1, load=load, modes=modes):
            modes.append(rmode)
            return load(rmode=rmode, stack=stack)
        si.loadImage = counted
        for limit, count in ((limits, 6), ((4, limits[1]), 4), ((1000, 4 * 190 * 200 * 3), 3)):
            stackimg._CENTER_PATTERNS, stackimg._CENTER_BYTES = limit
            try:
                (*_, got), lines = printed(si._calibration, 'map', given['cc'], 3.0, None, 10)
            finally:
                stackimg._CENTER_PATTERNS, stackimg._CENTER_BYTES = limits
            said = "the scan's average" if count == 6 else f'the average of {count} of the 6'
            if not np.hypot(*np.subtract(got, given['img_center'])) < 0.1 or said not in lines[0] \
                    or (count == 6 and got != center):
                bad.append(f'from {what}, {count} patterns: {got}, printed {lines}')
        if EL_MORE in modes or not modes:
            bad.append(f'from {what}: the whole scan was loaded for its center')
        del si.loadImage

    # centered as the message says, it works, and the phases are those of the still scan
    centered, _ = moving.centerPatterns((99.9, 89.9), radius=16)
    m, _ = printed(phases, centered)
    want, _ = printed(phases, known)
    if not np.array_equal(m.phase, want.phase) or not (want.phase >= 0).any():
        bad.append(f'centered: phases {m.phase.tolist()}, not {want.phase.tolist()}')
    for what, si, cc in (('centerPatterns', centered, given['cc']),
                         ('averageNeighbors', known.averageNeighbors(), given['cc']),
                         ('from_array', unknown, None)):
        if si.camera_constant != cc:
            bad.append(f'{what}: camera constant {si.camera_constant}, not {cc}')
    try:
        os.remove(cudb)
    except OSError:
        pass
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS the center within {off:.3f} pixels, the same maps bit for bit as with both '
          'given, and an error without a calibration, with a moving beam and with two bright spots')


def case_peakwidth(dbfn, tmp):
    '''
    mapPhases, mapOrientation and indexImage without sigma: the width measured on the diffraction
    spots, printed, or an error that says what to give, without loading the whole scan.
    '''
    import re
    import warnings
    from contextlib import redirect_stdout
    from io import StringIO

    import numpy as np
    from pyemaps import StackImage, stackimg, write_im3
    from pyemaps.stackimg import EL_MORE, stem4d

    if not hasattr(stem4d, 'phaseMapBegin'):
        print('RESULT SKIP this emaps has no phase mapping')
        return
    warnings.simplefilter('ignore')
    headless_plots()
    scan, cudb = al_cu_scan()
    if scan is None:
        return
    patterns = np.array(scan._stack, np.float32).reshape(8, 200, 200)[:6, 10:]
    col, row = INDEX_PARAMS['img_center']
    settings = {k: v for k, v in INDEX_PARAMS.items() if k != 'sigma'}
    settings['img_center'] = (col, row - 10)
    known = StackImage.from_array(patterns, scan_shape=(2, 3))
    said = re.compile(r'(\w+): sigma ([\d.]+) pixels, for the diffraction spots, ([\d.]+) pixels wide '
                      r'at half their height, measured on (\d+) spots in (.*)')

    def printed(fn, *args, **kw):
        out = StringIO()
        with redirect_stdout(out):
            m = fn(*args, **kw)
        lines = out.getvalue().splitlines()
        return m, [said.fullmatch(l) for l in lines if 'sigma' in l], lines

    def differ(a, b):
        def arrays(m):
            if hasattr(m, 'maps'):
                return [m.phase, m.confidence, m.spacing] + [a for one in m.maps for a in arrays(one)]
            return [m.status, m.dp, m.rotation, m.correlation, m.rindex, m.npeaks, m.orientation]
        return any(not np.array_equal(x, y, equal_nan=x.dtype.kind == 'f')
                   for x, y in zip(arrays(a), arrays(b)))

    bad, sigma = [], None
    empty = np.random.default_rng(3).poisson(50, (6, 190, 200)).astype(np.float32)
    for name, first in (('mapPhases', {'Al': dbfn, 'Cu': cudb}), ('mapOrientation', dbfn)):
        def run(si, **kw):
            return getattr(si, name)(first, progress=False, **dict(settings, **kw))
        got, lines, _ = printed(run, known)
        sigma = got.params['sigma']
        # the spots' standard deviation is 3 pixels: 7.1 wide at half their height
        if len(lines) != 1 or not lines[0] or lines[0][1] != name or float(lines[0][2]) != sigma \
                or not 6.0 < float(lines[0][3]) < 7.5 or lines[0][5] != 'the 6 patterns' \
                or not 3.5 <= sigma <= 4.0:
            bad.append(f'{name}: sigma {sigma}, printed {[l and l[0] for l in lines]}')
        want, lines, _ = printed(run, known, sigma=sigma)
        if lines or differ(got, want):
            bad.append(f'{name}: not the map with sigma {sigma} given, or that printed {lines}')
        if not differ(got, run(known, sigma=2.0)):
            bad.append(f'{name}: sigma changes nothing, so the test shows nothing')
        if name == 'mapPhases' and np.any(got.phase != run(known, sigma=3.0).phase):
            bad.append(f'phases {got.phase.tolist()}')
        for what, si, kw, error, words in (
                ('no spots', StackImage.from_array(empty), {}, 'XDPImageError',
                 (name, 'width of the diffraction spots in the 6 patterns', 'Give sigma')),
                ('a center outside', StackImage.from_array(empty), dict(img_center=(500, 20)),
                 'ValueError', ('Point of interest',))):
            try:
                printed(run, si, **kw)
            except Exception as e:
                if type(e).__name__ != error or any(w not in str(e) for w in words):
                    bad.append(f'{name}, {what}: {type(e).__name__}: {e}')
            else:
                bad.append(f'{name}, {what}: accepted')

    # indexImage: al.img, whose spots are about 6 pixels wide, and one pattern of a scan
    for what, si, kw, where, value in (
            ('al.img', StackImage(str(ALIMG)), dict(img_center=INDEX_PARAMS['img_center']),
             'the pattern', 3.5),
            ('pattern 2', known, dict(ssel=2), 'pattern 2', None)):
        kw = dict(settings, **kw)
        ret, lines, text = printed(si.indexImage, dbfn, **kw)
        if ret or len(lines) != 1 or not lines[0] or lines[0][5] != where \
                or value not in (None, float(lines[0][2])):
            bad.append(f'indexImage, {what}: code {ret}, printed {[l and l[0] for l in lines]}')
            continue
        same, none, again = printed(si.indexImage, dbfn, sigma=float(lines[0][2]), **kw)
        if same or none or [l for l in text if 'sigma' not in l] != again \
                or not any('Miller' in l for l in again):
            bad.append(f'indexImage, {what}: not the index with that sigma given')

    # from a file as from memory, from some of the patterns, never loading the whole scan
    path = os.path.join(tmp, 'peakwidth.im3')
    write_im3(path, patterns)
    limits = stackimg._WIDTH_PATTERNS, stackimg._WIDTH_BYTES
    for what, si in (('memory', StackImage.from_array(patterns)), ('a file', StackImage(path))):
        modes, load = [], si.loadImage

        def counted(rmode, stack=1, load=load, modes=modes):
            modes.append(rmode)
            return load(rmode=rmode, stack=stack)
        si.loadImage = counted
        for limit, count in ((limits, 6), ((4, limits[1]), 4), ((200, 4 * 190 * 200 * 3), 3)):
            stackimg._WIDTH_PATTERNS, stackimg._WIDTH_BYTES = limit
            try:
                got, lines, _ = printed(si._measure_sigma, 'map', settings['img_center'], 10)
            finally:
                stackimg._WIDTH_PATTERNS, stackimg._WIDTH_BYTES = limits
            if lines[0][5] != ('the 6 patterns' if count == 6 else f'{count} of the 6 patterns') \
                    or not abs(got - sigma) <= (0.5 if count < 6 else 0):
                bad.append(f'from {what}, {count} patterns: {lines[0][0]}, not {sigma}')
        if EL_MORE in modes or not modes:
            bad.append(f'from {what}: the whole scan was loaded for the width')
        del si.loadImage
    try:
        os.remove(cudb)
    except OSError:
        pass
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS sigma {sigma:g} for spots with a standard deviation of 3 pixels and 3.5 for '
          'al.img, the same maps and index bit for bit as with it given, and an error without spots')


def case_phasedecide(dbfn, tmp):
    '''
    Deciding a finished phase map again (PhaseMap.decide): with each group of settings it must be,
    bit for bit, the map mapPhases makes with them, also from a saved map and after deciding it
    once already, and the map it starts from mustn't change.
    '''
    import warnings

    import numpy as np
    from pyemaps import PhaseMap
    from pyemaps.stackimg import stem4d

    if not hasattr(stem4d, 'phaseMapRescore'):
        print("RESULT SKIP this emaps can't decide a phase map again")
        return
    warnings.simplefilter('ignore')
    scan, cudb = al_cu_scan()
    if scan is None:
        return
    dbs = {'Al': dbfn, 'Cu': cudb}

    def run(**kw):
        return scan.mapPhases(dbs, scan_shape=(2, 4), progress=False, **INDEX_PARAMS, **kw)

    arrays = ('phase', 'ambiguous', 'confidence', 'best', 'spacing', 'explained', 'predicted',
              'chance', 'corrected')

    def differ(a, b):
        return [f for f in arrays
                if not np.array_equal(getattr(a, f), getattr(b, f), equal_nan=f == 'chance')]

    settings = [{}, dict(spacing_score='corrected'), dict(min_confidence=0.6),
                dict(spacing_tol=2.5), dict(spacing_window=9.0),
                dict(orientation_weight=1.0, min_rindex=0.0),
                dict(spacing_score='corrected', spacing_tol=0.5, spacing_window=2.0,
                     min_confidence=0.05, orientation_weight=0.5, min_rindex=20.0)]
    first = run()
    path = os.path.join(tmp, 'decide.npz')
    first.save(path)
    loaded = PhaseMap.load(path)
    before = {f: getattr(first, f).copy() for f in arrays}
    bad, seen = [], []
    last = first.decide(**settings[-1])
    for kw in settings:
        want = run(**kw)
        seen.append(want.best)
        # from the last map every setting has to be put back
        back = dict({k: first.params[k] for k in settings[-1]}, **kw)
        for how, got in (('the map', first.decide(**kw)), ('a saved one', loaded.decide(**kw)),
                         ('one decided before', last.decide(**back))):
            off = differ(got, want)
            if off:
                bad.append(f'{kw} from {how}: {off} differ from a new run')
            if got.params != want.params:
                bad.append(f'{kw} from {how}: params {got.params}, not {want.params}')
            if any(a is not b for a, b in zip(got.maps, last.maps)) and how != 'a saved one':
                bad.append(f"{kw} from {how}: other orientation maps")
    for i, kw in enumerate(settings[1:], 1):
        if kw != dict(min_confidence=0.6) and kw != dict(spacing_window=9.0) \
                and np.array_equal(seen[i], seen[0]):
            bad.append(f'{kw} changes nothing: the test shows nothing')
    if any(not np.array_equal(before[f], getattr(first, f), equal_nan=f == 'chance')
           for f in arrays) or first.params['spacing_tol'] != 1.0:
        bad.append('decide changed the map it started from')
    npeaks = first._evidence['counts']
    if npeaks[6] != 0 or (npeaks[:6] < 4).any() or npeaks.sum() != first._evidence['peaks'].size:
        bad.append(f'peaks kept: {npeaks}')

    # what must be refused
    first_ev, first._evidence = first._evidence, None
    first.save(path)
    old = PhaseMap.load(path)
    first._evidence = first_ev
    for what, fn in (('a map without peaks', old.decide),
                     ('another score', lambda: first.decide(spacing_score='other')),
                     ('no tolerance', lambda: first.decide(spacing_tol=0)),
                     ('no window', lambda: first.decide(spacing_window=-1))):
        try:
            fn()
        except Exception as e:
            if type(e).__name__ != 'XDPImageError':
                bad.append(f'{what} raised {type(e).__name__}: {e}')
        else:
            bad.append(f'{what} is accepted')
    first.save(path)                # for the case without a license
    try:
        os.remove(cudb)
    except OSError:
        pass
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS {len(settings)} groups of settings, each the same bit for bit as a new run, '
          'also from a saved map and one decided before')


def case_phasedecidelicense(path):
    '''Without a license, deciding a saved phase map again refuses.'''
    from pyemaps import PhaseMap
    pm = PhaseMap.load(path)
    try:
        pm.decide(min_confidence=0.1)
    except Exception as e:
        ok = type(e).__name__ == 'XDPImageError' and 'license' in str(e).lower()
        print(f'RESULT {"PASS" if ok else "FAIL"} without a license: {type(e).__name__}')
    else:
        print('RESULT FAIL decide works without a license')


def case_phaselicense():
    '''Without a license (LOCALAPPDATA and PROGRAMDATA empty), phase mapping refuses.'''
    import numpy as np
    from pyemaps import StackImage
    from pyemaps.stackimg import stem4d
    if not hasattr(stem4d, 'phaseMapBegin'):
        print('RESULT SKIP this emaps has no phase mapping')
        return
    code = stem4d.phaseMapBegin(4, 2)
    said = 'nothing'
    try:
        StackImage.from_array(np.ones((4, 200, 200), np.float32)).mapPhases(
            {'a': 'a.bin', 'b': 'b.bin'}, cc=29.0, img_center=(100, 100), orientations=False)
    except Exception as e:
        said = f'{type(e).__name__}: {e}'
    ok = code == stem4d.LICENSE_NONEXISTENT and 'XDPImageError' in said and 'license' in said.lower()
    print(f'RESULT {"PASS" if ok else "FAIL"} phaseMapBegin without a license returned {code}, '
          f'and mapPhases without orientations said {said}')


def check_phasemap(dbfn):
    '''The phase map cases, and phase mapping without a license.'''
    import tempfile
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('phasemap', dbfn, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    if line is not None and line.startswith('RESULT SKIP'):
        return results
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('phase map', ok, line[7:] if line else child_failure(code, err)))
    noisy = [l for l in out.splitlines()
             if l.startswith('*****') or 'Number of peaks found' in l or 'No diffraction peaks' in l]
    results.append(('phase map: quiet', not noisy,
                    'no per-pattern output' if not noisy else f'{len(noisy)} lines printed: {noisy[0]}'))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('phasechance', dbfn, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    if line is None or not line.startswith('RESULT SKIP'):
        ok = code == 0 and line is not None and line.startswith('RESULT PASS')
        results.append(('phase map: spacing score by chance', ok,
                        line[7:] if line else child_failure(code, err)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('phaseonly', dbfn, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('phase map: only the phases', ok, line[7:] if line else child_failure(code, err)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('calibration', dbfn, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('phase map: calibration', ok, line[7:] if line else child_failure(code, err)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('peakwidth', dbfn, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('phase map: peak width', ok, line[7:] if line else child_failure(code, err)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('phasedecide', dbfn, tmp)
        line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
        if line is None or not line.startswith('RESULT SKIP'):
            ok = code == 0 and line is not None and line.startswith('RESULT PASS')
            results.append(('phase map: deciding again', ok,
                            line[7:] if line else child_failure(code, err)))
            empty = os.path.join(tmp, 'nolicense')
            os.makedirs(empty)
            env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'phasedecidelicense', os.path.join(tmp, 'decide.npz')],
                               capture_output=True, text=True, cwd=HERE, env=env)
            line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
            results.append(('phase map: deciding again without a license',
                            line is not None and line.startswith('RESULT PASS'),
                            line[7:] if line else child_failure(p.returncode, p.stderr)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            'phaselicense'], capture_output=True, text=True, cwd=HERE, env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    results.append(('phase map without a license', line is not None and
                    line.startswith('RESULT PASS'),
                    line[7:] if line else child_failure(p.returncode, p.stderr)))
    return results


def check_files():
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('files', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('TIFF files', ok, line[7:] if line else child_failure(code, err))]


def check_peak_snr():
    code, out, err = run_child('peaksnr')
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('peak search min_snr', ok, line[7:] if line else child_failure(code, err))]


def check_rmin_circle():
    code, out, err = run_child('rmincircle')
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    if line is not None and line.startswith('RESULT SKIP'):
        print(f'  peak search rmin: skipped, {line[12:]}')
        return []
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    return [('peak search rmin', ok, line[7:] if line else child_failure(code, err))]


def check_scananalysis():
    import tempfile
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('scananalysis', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('scan analysis', ok, line[7:] if line else child_failure(code, err)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        empty = os.path.join(tmp, 'nolicense')
        os.makedirs(empty)
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            'scanlicense', tmp], capture_output=True, text=True, cwd=HERE,
                           env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('scan analysis without a license', ok,
                    line[7:] if line else child_failure(p.returncode, p.stderr)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('scanmore', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('scan analysis: doubles and findSimilar settings', ok,
                    line[7:] if line else child_failure(code, err)))

    # the results mustn't depend on the number of threads
    import numpy as np
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saved, ok = {}, False
        for n in ('1', '4'):
            out_file = os.path.join(tmp, f'threads{n}.npz')
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'scanresults', tmp, out_file], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, OMP_NUM_THREADS=n))
            if p.returncode != 0 or not os.path.exists(out_file):
                msg = f'{n} threads: {child_failure(p.returncode, p.stderr)}'
                break
            with np.load(out_file) as z:
                saved[n] = {k: z[k] for k in z.files}
        else:
            differ = [k for k in saved['1'] if not np.array_equal(saved['1'][k], saved['4'][k])]
            ok = not differ
            msg = (f'{len(saved["1"])} results identical with OMP_NUM_THREADS 1 and 4' if ok
                   else f'1 and 4 threads differ in {differ}')
    results.append(('scan analysis: thread count', ok, msg))
    return results


def check_cepstrum(case='cepstrum', name='cepstrum'):
    """The checks of *case*: the case itself, without a license (*case* + 'license'), and that
    what it saves doesn't depend on the number of threads."""
    import tempfile
    import numpy as np
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child(case, tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append((name, ok, line[7:] if line else child_failure(code, err)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        empty = os.path.join(tmp, 'nolicense')
        os.makedirs(empty)
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            f'{case}license', tmp], capture_output=True, text=True, cwd=HERE,
                           env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
    results.append((f'{name} without a license', ok,
                    line[7:] if line else child_failure(p.returncode, p.stderr)))

    # the results mustn't depend on the number of threads
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saved, ok = {}, False
        for n in ('1', '4'):
            out_file = os.path.join(tmp, f'cep{n}.npz')
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                case, tmp, out_file], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, OMP_NUM_THREADS=n))
            if p.returncode != 0 or not os.path.exists(out_file):
                msg = f'{n} threads: {child_failure(p.returncode, p.stderr)}'
                break
            with np.load(out_file) as z:
                saved[n] = {k: z[k] for k in z.files}
        else:
            differ = [k for k in saved['1'] if not np.array_equal(saved['1'][k], saved['4'][k])]
            ok = not differ
            msg = (f'{len(saved["1"])} arrays identical with OMP_NUM_THREADS 1 and 4' if ok
                   else f'1 and 4 threads differ in {differ}')
    results.append((f'{name}: thread count', ok, msg))
    return results


def check_cepstralimage():
    import tempfile
    results = check_cepstrum('cepstralimage', 'Cepstral STEM images')
    # on the GPU, and with the GPU hidden
    for name, args, env in (('Cepstral STEM images on the GPU', [], {}),
                            ('Cepstral STEM images: no GPU', ['hidden'],
                             {'CUDA_VISIBLE_DEVICES': '-1'})):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'cepstralgpu', tmp, *args], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, **env))
        line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
        ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
        results.append((name, ok, line[7:] if line else child_failure(p.returncode, p.stderr)))
    return results


def case_nocenter():
    '''The functions that take a pattern center, without one: measured on the direct beam.'''
    from contextlib import redirect_stdout
    from io import StringIO

    import numpy as np
    from pyemaps import (StackImage, fit_rings, pattern_symmetry, polar_transform, radial_profile,
                         symmetry_center)

    rows, cols, true = 128, 140, (66.3, 61.8)
    yy, xx = np.indices((rows, cols)).astype(float)
    r = np.hypot(xx - true[0], yy - true[1])
    ring = 15 * np.exp(-(r - 40) ** 2 / 8)
    rng = np.random.default_rng(3)
    noise = rng.normal(0, 1, (12, rows, cols))
    still = (10 + ring * (1 + rng.random((12, 1, 1))) + 200 * np.exp(-r ** 2 / 18) + noise)
    still = still.astype(np.float32)
    moving = np.array([np.roll(p, i - 6, axis=1) for i, p in enumerate(still)])
    blocked = (10 + ring + noise).astype(np.float32)

    def flat(x):
        # what a function returned, as one list of arrays
        if isinstance(x, StackImage):
            return [np.array(x._stack)]
        if hasattr(x, 'terms'):
            return [np.array(x.center), np.array(x.radii), np.array(x.terms)]
        if isinstance(x, (tuple, list)) and any(np.ndim(v) or isinstance(v, StackImage) for v in x):
            return [a for v in x for a in flat(v)]
        return [np.array(x, dtype=float)]

    rings = [(40, 8)]
    scans = {
        'generateBDF': lambda s, c: s.generateBDF(center=c, rads=(30.0, 50.0)),
        'polarTransform': lambda s, c: s.polarTransform(c),
        'fluctuationSpectra': lambda s, c: s.fluctuationSpectra(c, rmin=10),
        'fluctuationSpectrum': lambda s, c: s.fluctuationSpectrum(c, rmin=10),
        'fluctuationImage': lambda s, c: s.fluctuationImage(c, 36, 44),
        'fitRings': lambda s, c: s.fitRings(c, rings),
        'radialProfiles': lambda s, c: s.radialProfiles(c),
        'symmetryMaps': lambda s, c: s.symmetryMaps(c),
        'symmetryCenters': lambda s, c: s.symmetryCenters(c),
        'findBeamCenters': lambda s, c: s.findBeamCenters(c, 16),
        'centerPatterns': lambda s, c: s.centerPatterns(c, 16)}
    for_moving = ('symmetryCenters', 'findBeamCenters', 'centerPatterns')
    images = {
        'polar_transform': lambda a, c: polar_transform(a, c),
        'fit_rings': lambda a, c: fit_rings(a, c, rings),
        'radial_profile': lambda a, c: radial_profile(a, c),
        'pattern_symmetry': lambda a, c: pattern_symmetry(a, c),
        'symmetry_center': lambda a, c: symmetry_center(a, c)}

    def call(name, fn, data, c):
        # its results, the center it printed and the error it gave
        out, got, error = StringIO(), None, ''
        with redirect_stdout(out):
            try:
                got = fn(data, c)
            except Exception as e:
                error = f'{type(e).__name__}: {e}'
        lines = out.getvalue().splitlines()
        if name == 'generateBDF' and got[0] != 0:       # it prints its errors
            got, error = None, f'code {got[0]}: {lines[-1]}'
        return got, [l for l in lines if l.startswith(f'{name}: pattern center (')], error

    bad = []
    for data, fns, where in ((StackImage.from_array(still, scan_shape=(3, 4)), scans,
                              "the scan's average pattern"), (still[0], images, 'the pattern')):
        for name, fn in fns.items():
            got, lines, error = call(name, fn, data, None)
            if error or len(lines) != 1 or not lines[0].endswith(f'direct beam in {where}'):
                bad.append(f'{name} printed {lines}, {error}')
                continue
            col, row = (float(v) for v in lines[0].split('(')[1].split(')')[0].split(','))
            if np.hypot(col - true[0], row - true[1]) > 0.1:
                bad.append(f'{name} found ({col}, {row}), not {true}')
            c = data._measure_center('x')[0] if fns is scans else None
            if c is None:
                from pyemaps.stackimg import _find_beam
                c = _find_beam(data)[:2]
            want, lines, error = call(name, fn, data, c)
            if error or lines or len(flat(got)) != len(flat(want)) \
                    or not all(np.array_equal(x, y, equal_nan=True)
                               for x, y in zip(flat(got), flat(want))):
                bad.append(f'{name}: not the result with {c} given; printed {lines}, {error}')
            off, _, error = call(name, fn, data, (c[0] + 3, c[1]))
            if name not in ('fitRings', 'fit_rings', 'symmetry_center', 'symmetryCenters',
                            'findBeamCenters') and all(np.array_equal(x, y, equal_nan=True) for x, y
                                                       in zip(flat(got), flat(off))):
                bad.append(f'{name}: the center changes nothing, so the test shows nothing')
            _, _, error = call(name, fn, blocked[0] if fns is images else
                               StackImage.from_array(blocked, scan_shape=(3, 4)), None)
            if f"{name} can't find the direct beam in {where}" not in error \
                    or 'center=(column, row)' not in error:
                bad.append(f'{name} without a beam: {error}')
    for name, fn in scans.items():
        got, lines, error = call(name, fn, StackImage.from_array(moving, scan_shape=(3, 4)), None)
        if name in for_moving:
            if error or len(lines) != 1:
                bad.append(f'{name}, moving beam: printed {lines}, {error}')
        elif 'moves across the scan' not in error or 'or give center=(column, row)' not in error:
            bad.append(f'{name}, moving beam: {error or "accepted"}')

    # a fit or the patterns' own centers take its place, and a detector needs its radii
    scan = StackImage.from_array(still, scan_shape=(3, 4))
    with redirect_stdout(StringIO()):
        fit, beams = scan.fitRings(true, rings), scan.findBeamCenters(true, 16)
    for name, fn in (('radialProfiles', lambda s, c: s.radialProfiles(fit=fit)),
                     ('symmetryMaps', lambda s, c: s.symmetryMaps(centers=beams)),
                     ('symmetryCenters', lambda s, c: s.symmetryCenters(centers=beams))):
        got, lines, error = call(name, fn, scan, None)
        if error or lines:
            bad.append(f'{name} with its own centers printed {lines}, {error}')
    got, lines, error = call('generateBDF', lambda s, c: s.generateBDF(), scan, None)
    if 'code -3' not in error or 'rads=(inner, outer)' not in error or lines:
        bad.append(f'generateBDF without rads: {error}, printed {lines}')
    print(f'RESULT FAIL {bad}' if bad else
          f'RESULT PASS {len(scans) + len(images)} functions measure the center when none is given, '
          'with the same results bit for bit as with it given, and refuse patterns without a beam')


def check_centering():
    import tempfile
    import numpy as np
    results = []
    code, out, err = run_child('nocenter')
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('measured center', ok, line[7:] if line else child_failure(code, err)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('centering', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('centering', ok, line[7:] if line else child_failure(code, err)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        empty = os.path.join(tmp, 'nolicense')
        os.makedirs(empty)
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            'centeringlicense', tmp], capture_output=True, text=True, cwd=HERE,
                           env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('centering without a license', ok,
                    line[7:] if line else child_failure(p.returncode, p.stderr)))

    # the results mustn't depend on the number of threads
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saved, ok = {}, False
        for n in ('1', '4'):
            out_file = os.path.join(tmp, f'center{n}.npz')
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'centering', tmp, out_file], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, OMP_NUM_THREADS=n))
            if p.returncode != 0 or not os.path.exists(out_file):
                msg = f'{n} threads: {child_failure(p.returncode, p.stderr)}'
                break
            with np.load(out_file) as z:
                saved[n] = {k: z[k] for k in z.files}
        else:
            differ = [k for k in saved['1']
                      if not np.array_equal(saved['1'][k], saved['4'][k], equal_nan=True)]
            ok = not differ
            msg = (f'{len(saved["1"])} results identical with OMP_NUM_THREADS 1 and 4' if ok
                   else f'1 and 4 threads differ in {differ}')
    results.append(('centering: thread count', ok, msg))
    return results


def check_fem():
    import tempfile
    import numpy as np
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('fem', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('FEM and g vectors', ok, line[7:] if line else child_failure(code, err)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        empty = os.path.join(tmp, 'nolicense')
        os.makedirs(empty)
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            'femlicense', tmp], capture_output=True, text=True, cwd=HERE,
                           env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('FEM and g vectors without a license', ok,
                    line[7:] if line else child_failure(p.returncode, p.stderr)))

    # the results mustn't depend on the number of threads
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saved, ok = {}, False
        for n in ('1', '4'):
            out_file = os.path.join(tmp, f'fem{n}.npz')
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'fem', tmp, out_file], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, OMP_NUM_THREADS=n))
            if p.returncode != 0 or not os.path.exists(out_file):
                msg = f'{n} threads: {child_failure(p.returncode, p.stderr)}'
                break
            with np.load(out_file) as z:
                saved[n] = {k: z[k] for k in z.files}
        else:
            differ = [k for k in saved['1']
                      if not np.array_equal(saved['1'][k], saved['4'][k], equal_nan=True)]
            ok = not differ
            msg = (f'{len(saved["1"])} results identical with OMP_NUM_THREADS 1 and 4' if ok
                   else f'1 and 4 threads differ in {differ}')
    results.append(('FEM and g vectors: thread count', ok, msg))
    return results



def check_rings():
    import tempfile
    import numpy as np
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('rings', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('Ring fit, profiles and pixel correlation', ok, line[7:] if line else child_failure(code, err)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        empty = os.path.join(tmp, 'nolicense')
        os.makedirs(empty)
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            'ringslicense', tmp], capture_output=True, text=True, cwd=HERE,
                           env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('Ring fit, profiles and pixel correlation without a license', ok,
                    line[7:] if line else child_failure(p.returncode, p.stderr)))

    # the results mustn't depend on the number of threads
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saved, ok = {}, False
        for n in ('1', '4'):
            out_file = os.path.join(tmp, f'rings{n}.npz')
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'rings', tmp, out_file], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, OMP_NUM_THREADS=n))
            if p.returncode != 0 or not os.path.exists(out_file):
                msg = f'{n} threads: {child_failure(p.returncode, p.stderr)}'
                break
            with np.load(out_file) as z:
                saved[n] = {k: z[k] for k in z.files}
        else:
            differ = [k for k in saved['1']
                      if not np.array_equal(saved['1'][k], saved['4'][k], equal_nan=True)]
            ok = not differ
            msg = (f'{len(saved["1"])} results identical with OMP_NUM_THREADS 1 and 4' if ok
                   else f'1 and 4 threads differ in {differ}')
    results.append(('Ring fit, profiles and pixel correlation: thread count', ok, msg))
    return results


def check_symmetry():
    import tempfile
    import numpy as np
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('symmetry', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('Pattern symmetry', ok, line[7:] if line else child_failure(code, err)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        empty = os.path.join(tmp, 'nolicense')
        os.makedirs(empty)
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            'symmetrylicense', tmp], capture_output=True, text=True, cwd=HERE,
                           env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('Pattern symmetry without a license', ok,
                    line[7:] if line else child_failure(p.returncode, p.stderr)))

    # the results mustn't depend on the number of threads
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saved, ok = {}, False
        for n in ('1', '4'):
            out_file = os.path.join(tmp, f'symmetry{n}.npz')
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'symmetry', tmp, out_file], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, OMP_NUM_THREADS=n))
            if p.returncode != 0 or not os.path.exists(out_file):
                msg = f'{n} threads: {child_failure(p.returncode, p.stderr)}'
                break
            with np.load(out_file) as z:
                saved[n] = {k: z[k] for k in z.files}
        else:
            differ = [k for k in saved['1']
                      if not np.array_equal(saved['1'][k], saved['4'][k], equal_nan=True)]
            ok = not differ
            msg = (f'{len(saved["1"])} results identical with OMP_NUM_THREADS 1 and 4' if ok
                   else f'1 and 4 threads differ in {differ}')
    results.append(('Pattern symmetry: thread count', ok, msg))
    return results


def check_pca():
    import tempfile
    import numpy as np
    results = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        code, out, err = run_child('pca', tmp)
    line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
    ok = code == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('Principal component analysis', ok, line[7:] if line else child_failure(code, err)))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        empty = os.path.join(tmp, 'nolicense')
        os.makedirs(empty)
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty)
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                            'pcalicense', tmp], capture_output=True, text=True, cwd=HERE,
                           env=env)
    line = next((l for l in p.stdout.splitlines() if l.startswith('RESULT')), None)
    ok = p.returncode == 0 and line is not None and line.startswith('RESULT PASS')
    results.append(('Principal component analysis without a license', ok,
                    line[7:] if line else child_failure(p.returncode, p.stderr)))

    # the results mustn't depend on the number of threads
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        saved, ok = {}, False
        for n in ('1', '4'):
            out_file = os.path.join(tmp, f'pca{n}.npz')
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--case',
                                'pca', tmp, out_file], capture_output=True, text=True,
                               cwd=HERE, env=dict(os.environ, OMP_NUM_THREADS=n))
            if p.returncode != 0 or not os.path.exists(out_file):
                msg = f'{n} threads: {child_failure(p.returncode, p.stderr)}'
                break
            with np.load(out_file) as z:
                saved[n] = {k: z[k] for k in z.files}
        else:
            differ = [k for k in saved['1']
                      if not np.array_equal(saved['1'][k], saved['4'][k], equal_nan=True)]
            ok = not differ
            msg = (f'{len(saved["1"])} results identical with OMP_NUM_THREADS 1 and 4' if ok
                   else f'1 and 4 threads differ in {differ}')
    results.append(('Principal component analysis: thread count', ok, msg))
    return results


def check_scanmemory():
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        runs = [('Scans in memory', run_child('scanmemory', tmp)),
                ('Results in blocks', run_child('scanblocks'))]
    results = []
    for name, (code, out, err) in runs:
        line = next((l for l in out.splitlines() if l.startswith('RESULT')), None)
        ok = code == 0 and line is not None and line.startswith('RESULT PASS')
        results.append((name, ok, line[7:] if line else child_failure(code, err)))
    return results


def summary_line(lines, key):
    return next((l.strip() for l in lines if key in l), '')


def main():
    import argparse
    parser = argparse.ArgumentParser(description='4D-STEM (stem4d) checks for full builds')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('-bc', '--baseline_comparison', action='store_true',
                       help='run every check and compare indexing with the baseline')
    group.add_argument('-bg', '--baseline_generation', action='store_true',
                       help='regenerate the indexing baseline')
    args = parser.parse_args()

    from pyemaps import PKG_TYPE, TYPE_FREE
    if PKG_TYPE == TYPE_FREE:
        print('stem4d is not in the free package; nothing to check.')
        return 0

    results = [('license', *check_license())]
    if results[0][1]:
        results += check_loading()
        index_results, ref = run_indexing()
        results += index_results
        results += check_files()
        results += check_rowcol()
        results += check_peak_snr()
        results += check_rmin_circle()
        results += check_scananalysis()
        results += check_cepstrum()
        results += check_cepstralimage()
        results += check_centering()
        results += check_fem()
        results += check_rings()
        results += check_symmetry()
        results += check_pca()
        results += check_scanmemory()
    else:
        ref = None

    if args.baseline_generation:
        if ref is None or not all(ok for _, ok, _ in results):
            for name, ok, msg in results:
                print(f'{"PASS" if ok else "FAIL"}  {name}: {msg}')
            print('++++++ stem4d baseline NOT generated: a check failed +++++++')
            return 1
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        BASELINE.write_text('\n'.join(ref) + '\n', encoding='utf-8')
        print(f'++++++ stem4d baseline written: {BASELINE} +++++++')
        return 0

    if ref is not None:
        if not BASELINE.exists():
            results.append(('index matches baseline', False, f'no baseline at {BASELINE}'))
        else:
            base = BASELINE.read_text(encoding='utf-8').splitlines()
            same = sorted(ref) == sorted(base)
            msg = 'identical' if same else 'differs:\n' + '\n'.join(
                __import__('difflib').unified_diff(base, ref, 'baseline', 'this run', lineterm=''))
            results.append(('index matches baseline', same, msg))
        for key in ('Number of diffraction peaks indexed', 'correlation maximum', 'Reliability index'):
            print(f'  {summary_line(ref, key)}')

    for name, ok, msg in results:
        print(f'{"PASS" if ok else "FAIL"}  {name}: {msg}')
    failed = [name for name, ok, _ in results if not ok]
    if failed:
        print(f'++++++ stem4d checks FAILED: {len(failed)} of {len(results)} +++++++')
        return 1
    print(f'++++++ stem4d checks SUCCEEDED: {len(results)} checks +++++++')
    return 0


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    if len(sys.argv) > 2 and sys.argv[1] == '--case':
        kind, rest = sys.argv[2], sys.argv[3:]
        if kind == 'load':
            case_load(*rest)
        elif kind == 'error':
            case_error(*rest)
        elif kind == 'sh':
            case_sh(*rest)
        elif kind == 'index':
            case_index(*rest)
        elif kind == 'files':
            case_files(*rest)
        elif kind == 'nonsquare':
            case_nonsquare(*rest)
        elif kind == 'rowcol':
            case_rowcol(*rest)
        elif kind == 'firstpass':
            case_firstpass(*rest)
        elif kind == 'orientmap':
            case_orientmap(*rest)
        elif kind == 'tilted':
            case_tilted(*rest)
        elif kind == 'grouped':
            case_grouped(*rest)
        elif kind == 'cleanup':
            case_cleanup(*rest)
        elif kind == 'phasemap':
            case_phasemap(*rest)
        elif kind == 'phasechance':
            case_phasechance(*rest)
        elif kind == 'phaseonly':
            case_phaseonly(*rest)
        elif kind == 'calibration':
            case_calibration(*rest)
        elif kind == 'peakwidth':
            case_peakwidth(*rest)
        elif kind == 'phasedecide':
            case_phasedecide(*rest)
        elif kind == 'phasedecidelicense':
            case_phasedecidelicense(*rest)
        elif kind == 'phaselicense':
            case_phaselicense()
        elif kind == 'peaksnr':
            case_peaksnr()
        elif kind == 'rmincircle':
            case_rmincircle()
        elif kind == 'rmaxreach':
            case_rmaxreach(*rest)
        elif kind == 'filter':
            case_filter(*rest)
        elif kind == 'explained':
            case_explained(*rest)
        elif kind == 'beam':
            case_beam(*rest)
        elif kind == 'nearbest':
            case_nearbest(*rest)
        elif kind == 'scananalysis':
            case_scananalysis(*rest)
        elif kind == 'scanlicense':
            case_scanlicense(*rest)
        elif kind == 'scanmore':
            case_scanmore(*rest)
        elif kind == 'scanresults':
            case_scanresults(*rest)
        elif kind == 'cepstrum':
            case_cepstrum(*rest)
        elif kind == 'cepstrumlicense':
            case_cepstrumlicense(*rest)
        elif kind == 'cepstralimage':
            case_cepstralimage(*rest)
        elif kind == 'cepstralgpu':
            case_cepstralgpu(*rest)
        elif kind == 'cepstralimagelicense':
            case_cepstralimagelicense(*rest)
        elif kind == 'nocenter':
            case_nocenter()
        elif kind == 'centering':
            case_centering(*rest)
        elif kind == 'centeringlicense':
            case_centeringlicense(*rest)
        elif kind == 'fem':
            case_fem(*rest)
        elif kind == 'femlicense':
            case_femlicense(*rest)
        elif kind == 'rings':
            case_rings(*rest)
        elif kind == 'ringslicense':
            case_ringslicense(*rest)
        elif kind == 'symmetry':
            case_symmetry(*rest)
        elif kind == 'symmetrylicense':
            case_symmetrylicense(*rest)
        elif kind == 'pca':
            case_pca(*rest)
        elif kind == 'pcalicense':
            case_pcalicense(*rest)
        elif kind == 'scanmemory':
            case_scanmemory(*rest)
        elif kind == 'scanblocks':
            case_scanblocks(*rest)
        sys.exit(0)
    sys.exit(main())
