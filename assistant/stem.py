# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
The assistant's 4D-STEM tools: pyEMAPS' licensed scan analyses, on the sample scans and the
user's own files, and the steps and code for every 4D-STEM feature (:py:mod:`.recipes`).

Like the crystal tools (:py:mod:`.tools`), each tool returns ``(result, cell)``: a small
JSON-able result for the model and the pyEMAPS code it stands for, so that a chat saves as a
notebook that runs without the assistant. Each code cell is self-contained (it opens the scan
again), so the cells run in any order.

The sample scans are the pyEMAPS samples' own (see SCANS). Loaded scans, beam centres and
databases are kept for the rest of the process, since a chat calls several tools on the same
scan.
'''
import importlib.util
import os
import re

import numpy as np
import pyemaps
from pyemaps import EMC, StackImage, radial_profile, write_im3
from pyemaps.fileutils import sample_data
from pyemaps.orientmap import MIN_INDEXED, MIN_LEAD

from . import recipes, state_folder
from .tools import ToolError, _crystal, schema

IMPORTS = ('import importlib.util\nimport os\n\nimport numpy as np\nimport pyemaps\n'
           'from pyemaps import EMC, Crystal, StackImage, radial_profile, write_im3\n'
           'from pyemaps.fileutils import sample_data')

SAMPLES = os.path.join(os.path.dirname(pyemaps.__file__), 'samples', 'stem4d')
# al_grains, made once from the al_orientmap.py sample, is kept with the assistant's own files,
# out of the way of the user's
CACHE = state_folder()

# What the user would know about each scan from the microscope and the file. Camera constants
# and centres for the Aluminium data are the samples' (al_ediom.py, al_orientmap.py).
SCANS = {
    'adftest900': {
        'description': 'experimental 4D-STEM scan, 30 x 30 positions, one diffraction '
                       'pattern each (adftest900.im3, 472 MB, from Zenodo)',
        'scan_shape': (30, 30)},
    'al_grains': {
        'description': 'synthetic 4D-STEM scan of four Aluminium grains, 12 x 12 positions, '
                       '200 kV, camera constant 29 pixels per 1/Å, pattern centre '
                       '(99.5, 99.5), spot width (sigma) 3 pixels',
        'scan_shape': (12, 12)},
    'al_pattern': {
        'description': 'one experimental selected-area diffraction pattern of Aluminium '
                       '(al.img), camera constant 29 pixels per 1/Å, pattern centre '
                       '(99.923, 99.919), spot width (sigma) 3 pixels',
        'scan_shape': (1, 1)},
}

# indexing settings that work for each scan, from the samples
_INDEX = {
    'al_grains': dict(cc=29.0, sigma=3.0, img_center=(99.5, 99.5), rmin=10, search_box=10.0,
                      peak_threshold=0.6, min_snr=3.0),
    'al_pattern': dict(cc=29.0, sigma=3.0, img_center=(99.923, 99.919), rmin=10,
                       search_box=10.0, scaling_option=(1, 2), filter_threshold=0.0,
                       peak_threshold=0.8),
}

_loaded, _centres, _databases = {}, {}, {}

#: What the last call of a tool needs for its picture in pyEMAPS' own display, for the chat to
#: take after the call (:py:func:`.pictures.prepare`): virtual_image's image, orientation_map's
#: map, or for a single pattern, what indexes it.
PICTURES = {}


def _adf_path():
    try:
        return sample_data('adftest900.im3', download=False)
    except FileNotFoundError:
        raise ToolError('adftest900.im3 (472 MB, from Zenodo) is not on this computer yet. Tell '
                        "the user how to download it: run pyEMAPS' adf.py sample once (pyemaps "
                        '-cp samples copies the samples), or, in Python, '
                        "pyemaps.fileutils.sample_data('adftest900.im3', download=True).") from None


def _al_grains_path():
    """The al_orientmap.py sample's scan, made once with its seed and kept in CACHE."""
    path = os.path.join(CACHE, 'al_grains.im3')
    if not os.path.exists(path):
        spec = importlib.util.spec_from_file_location(
            'al_orientmap', os.path.join(SAMPLES, 'al_orientmap.py'))
        om = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(om)
        patterns, _, _ = om.make_scan(np.random.default_rng(1))
        os.makedirs(CACHE, exist_ok=True)
        write_im3(path, patterns)
    return path


# code that sets `path` to each scan's file; the user's own scans are added by open_scan
_PATH_CODE = {
    'adftest900': "path = sample_data('adftest900.im3')",
    'al_grains': "# the synthetic scan of the al_orientmap.py sample: four Aluminium grains\n"
                 "spec = importlib.util.spec_from_file_location('al_orientmap', os.path.join(\n"
                 "    os.path.dirname(pyemaps.__file__), 'samples', 'stem4d', 'al_orientmap.py'))\n"
                 "om = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(om)\n"
                 "patterns, truth, grains = om.make_scan(np.random.default_rng(1))\n"
                 "write_im3('al_grains.im3', patterns)\npath = 'al_grains.im3'",
    'al_pattern': "path = os.path.join(os.path.dirname(pyemaps.__file__), 'samples', 'stem4d', "
                  "'al.img')",
}
SAMPLE_SCANS = tuple(SCANS)
_user = {}      # the user's scans opened by open_scan: name -> file


class _OpenCode(dict):
    """_OPEN_CODE[name]: the code that opens a scan, as `scan`."""
    def __missing__(self, name):
        return (_PATH_CODE[name] + '\n'
                f"scan = StackImage.from_file(path, scan_shape={SCANS[name]['scan_shape']})")


_OPEN_CODE = _OpenCode()


def _path(name):
    if name in _user:
        return _user[name]
    if name == 'adftest900':
        return _adf_path()
    if name == 'al_grains':
        return _al_grains_path()
    return os.path.join(SAMPLES, 'al.img')


def _scan_name(scan):
    if not isinstance(scan, str) or not scan:
        raise ToolError('scan must be the name of a scan; call list_scans')
    key = scan.strip().strip('"\'').lower()
    for name, path in _user.items():      # the user's file, by its path or file name
        if key in (os.path.normcase(path).lower(), os.path.basename(path).lower()):
            return name
    for suffix in ('.im3', '.img'):
        if key.endswith(suffix):
            key = key[:-len(suffix)]
    key = {'al': 'al_pattern'}.get(key, key)
    if key not in SCANS:
        raise ToolError(f"There is no scan named '{scan}'. The scans are "
                        f"{', '.join(SCANS)}; call list_scans. For a file of the user's, "
                        'call open_scan with its path.')
    return key


def forget_user_scans():
    """Forget the scans open_scan opened (a new session starts with the samples only)."""
    for name in list(_user):
        _user.pop(name)
        SCANS.pop(name, None)
        _PATH_CODE.pop(name, None)
        for cache in (_loaded, _centres):
            for key in [k for k in cache if k == name or k.startswith(name + ':')]:
                cache.pop(key)


def open_scan(path, scan_rows=None, scan_columns=None):
    if not isinstance(path, str) or not path.strip():
        raise ToolError("path must be the scan's file, such as C:\\data\\scan.mib")
    path = os.path.abspath(os.path.expandvars(os.path.expanduser(path.strip().strip('"\''))))
    if not os.path.isfile(path):
        raise ToolError(f'There is no file {path} on this computer.')
    shape = None
    if scan_rows is not None or scan_columns is not None:
        try:
            shape = (int(scan_rows), int(scan_columns))
        except (TypeError, ValueError):
            raise ToolError('give both scan_rows and scan_columns, as whole numbers') from None
    try:
        st = StackImage.from_file(path, scan_shape=shape)
    except FileNotFoundError:
        raise ToolError(f'There is no file {path} on this computer.') from None
    except Exception as e:    # XDPImageError, ValueError, ImportError: pyEMAPS says what to do
        raise ToolError(f'pyEMAPS could not read {os.path.basename(path)}: {e}') from None
    width, height, n = (int(v) for v in st.dim)
    ss = tuple(st.scan_shape or ())
    if len(ss) != 2:
        if n > 1:
            raise ToolError(f"{os.path.basename(path)} holds {n} patterns but doesn't record "
                            'the scan shape: give scan_rows and scan_columns (their product '
                            f'must be {n})')
        ss = (1, 1)
    base = re.sub(r'\W+', '_', os.path.splitext(os.path.basename(path))[0].lower()).strip('_')
    name = base or 'my_scan'
    if name in SAMPLE_SCANS:
        name += '_file'
    forget = [k for k in _user if k == name]
    for k in forget:      # opened again, perhaps with another shape
        _user.pop(k)
        for cache in (_loaded, _centres):
            for key in [c for c in cache if c == k or c.startswith(k + ':')]:
                cache.pop(key)
    _user[name] = path
    SCANS[name] = {'description': f"the user's scan {path}: {ss[0]} x {ss[1]} positions, "
                                  f'{width} x {height} pixel patterns',
                   'scan_shape': ss}
    _PATH_CODE[name] = (f"path = r'{path}'" if "'" not in path and not path.endswith('\\')
                        else f'path = {path!r}')
    _loaded[name] = st
    res = {'scan': name, 'file': path, 'scan_rows': ss[0], 'scan_columns': ss[1],
           'patterns': n, 'pattern_rows': height, 'pattern_columns': width,
           'note': f"use scan='{name}' in the other tools"}
    code = (_OPEN_CODE[name] + '\nprint(scan.scan_shape, scan.dim)')
    return res, code


def _scan(name):
    if name not in _loaded:
        _loaded[name] = StackImage.from_file(_path(name), scan_shape=SCANS[name]['scan_shape'])
    return _loaded[name]


def _beam(name):
    """The central beam: its mean centre, radius, and the centre at each scan position."""
    if name in _centres:
        return _centres[name]
    scan = _scan(name)
    avg = np.asarray(scan.averagePattern(), float)
    rows, cols = avg.shape
    # first guess: the brightest 3 x 3 neighbourhood of the average pattern
    sm = sum(np.roll(np.roll(avg, i, 0), j, 1) for i in (-1, 0, 1) for j in (-1, 0, 1))
    r0, c0 = np.unravel_index(np.argmax(sm), sm.shape)
    # radius: where the average pattern's radial profile falls to half its central value,
    # above the background beyond the beam
    radii, prof = radial_profile(avg, center=(float(c0), float(r0)))
    prof = np.asarray(prof, float)
    bg = np.nanmedian(prof[len(prof) // 2:])
    half = bg + (prof[0] - bg) / 2
    below = np.nonzero(prof < half)[0]
    radius = float(radii[below[0]]) if below.size else 10.0
    # search a circle about 3.5 beam radii across and centroid within 1.5 radii (adftest900:
    # 25 and 10 pixels, as the centering.py sample does)
    search = round(max(3.5 * radius, 10.0), 1)
    centres = np.asarray(scan.findBeamCenters((float(c0), float(r0)), search,
                                              rmax=_rmax(radius)), float)
    _centres[name] = (centres, radius, (float(c0), float(r0)), search)
    return _centres[name]


def _rmax(radius):
    return round(max(1.5 * radius, 5.0), 1)


def _fem_rmax(name):
    """The largest ring radius for FEM: 200 pixels, or less in small patterns."""
    rows, cols = np.asarray(_scan(name).averagePattern()).shape
    return int(min(200, min(rows, cols) // 2 - 2))


def _round(v, n=3):
    return None if v is None or not np.isfinite(v) else round(float(v), n)


def list_scans():
    res = {'scans': [{'name': k, 'description': v['description']} for k, v in SCANS.items()]}
    code = '# the sample scans: adftest900.im3 (from Zenodo), al.img and al_orientmap.py\'s scan'
    return res, code


def scan_info(scan):
    name = _scan_name(scan)
    st = _scan(name)
    avg = np.asarray(st.averagePattern(), float)
    rows, cols = avg.shape
    sr, sc = SCANS[name]['scan_shape']
    res = {'scan': name, 'description': SCANS[name]['description'],
           'scan_rows': sr, 'scan_columns': sc, 'patterns': sr * sc,
           'pattern_rows': rows, 'pattern_columns': cols,
           'mean_counts_per_pixel': _round(avg.mean(), 2),
           'max_of_average_pattern': _round(avg.max(), 1)}
    code = (_OPEN_CODE[name] + '\navg = scan.averagePattern()\n'
            'print(scan.scan_shape, avg.shape, avg.mean(), avg.max())')
    return res, code


def beam_center(scan):
    name = _scan_name(scan)
    centres, radius, guess, search = _beam(name)
    found = ~np.isnan(centres[:, 0])
    if not found.any():
        raise ToolError('the central beam was not found in any pattern')
    res = {'scan': name, 'patterns': int(len(centres)), 'beam_found_in': int(found.sum()),
           'mean_center_column': _round(np.nanmean(centres[:, 0]), 2),
           'mean_center_row': _round(np.nanmean(centres[:, 1]), 2),
           'beam_radius_px': _round(radius, 1)}
    code = (_OPEN_CODE[name] + f'\ncenters = scan.findBeamCenters({guess}, {search:g}, '
            f'rmax={_rmax(radius):g})   # (patterns, 2): column, row\n'
            "print('mean centre', np.nanmean(centers, axis=0))")
    sr, sc = SCANS[name]['scan_shape']
    if found.sum() >= 3 and len(centres) >= 3:
        # How the beam moves, in two measures that don't mix. The models once took the lowest and
        # highest centre found (11.8 x 10.0 px in adftest900, from a dozen patterns at grain
        # boundaries) and the plane's largest shift from its mean (0.69 px) for the same thing,
        # and made up numbers to reconcile them.
        rr, cc = np.mgrid[0:sr, 0:sc]
        a = np.column_stack([np.ones(rr.size), cc.ravel(), rr.ravel()])
        plane = a @ np.linalg.lstsq(a[found], centres[found], rcond=None)[0]
        off = np.hypot(*(centres[found] - plane[found]).T)
        res.update(descan_px=_round(_descan(plane, sr, sc), 2),
                   median_distance_from_descan_px=_round(np.median(off), 2),
                   largest_distance_from_descan_px=_round(off.max(), 2),
                   note="How the beam moves across the scan. descan_px: how far the descan, the "
                        "beam's smooth drift that a plane fitted to the centres follows, moves "
                        'it from one corner of the scan to the opposite one. Single patterns '
                        'also sit off that plane: median_distance_from_descan_px is the typical '
                        'distance and largest_distance_from_descan_px the largest, for instance '
                        "where strong diffraction near the beam pulls its measured position. "
                        'Give these numbers as they are, each with its meaning; work out no '
                        'others from them. Centres are (column, row), in pixels of the patterns.')
        code += ('\n# the descan: a plane fitted to the centres across the scan\n'
                 f'SCAN_SHAPE = ({sr}, {sc})\n' + recipes.FIT_PLANE + recipes.DESCAN)
    elif len(centres) > 1:
        res['note'] = ('too few patterns with the beam found to say how it moves; centres are '
                       '(column, row), in pixels of the patterns')
    return res, code


def _descan(plane, sr, sc):
    """How far a plane of beam positions moves the beam across a scan: the largest distance
    between its corners (a plane's positions are farthest apart at the corners)."""
    corners = plane.reshape(sr, sc, 2)[[0, 0, -1, -1], [0, -1, 0, -1]]
    return float(max(np.hypot(*(p - q)) for p in corners for q in corners))


def virtual_image(scan, inner_radius_px, outer_radius_px, center_column=None, center_row=None):
    name = _scan_name(scan)
    try:
        r1, r2 = float(inner_radius_px), float(outer_radius_px)
    except (TypeError, ValueError):
        raise ToolError('inner_radius_px and outer_radius_px must be numbers, in pixels') \
            from None
    if r1 < 0 or r2 <= r1:
        raise ToolError('the radii must satisfy 0 <= inner_radius_px < outer_radius_px')
    centres, radius, _, _ = _beam(name)
    if center_column is None or center_row is None:
        c = (round(float(np.nanmean(centres[:, 0])), 2), round(float(np.nanmean(centres[:, 1])), 2))
        where = 'the mean beam centre'
    else:
        try:
            c = (float(center_column), float(center_row))
        except (TypeError, ValueError):
            raise ToolError('center_column and center_row must be numbers, in pixels') from None
        where = 'as given'
    st = _scan(name)
    rows, cols = np.asarray(st.averagePattern()).shape
    if not (0 <= c[0] < cols and 0 <= c[1] < rows):
        raise ToolError(f'the centre must be inside the {cols} x {rows} pattern')
    sr, sc = SCANS[name]['scan_shape']
    ret, img = st.generateBDF(center=c, rads=(r1, r2), scol=sc)
    if ret != 0 or img is None:
        raise ToolError(f'generateBDF failed with code {ret}')
    img = np.asarray(img, float).reshape(sr, sc)
    d = float(np.hypot(c[0] - np.nanmean(centres[:, 0]), c[1] - np.nanmean(centres[:, 1])))
    takes_beam = r1 <= d + radius and r2 >= max(d - radius, 0) + 0.5 * radius and r1 < radius - d
    # bright field = the central beam and little else: the outer edge within 2 beam radii (the
    # assistant's first trial called a 0 to 100 px disk "bright field", taking in the 66 px ring)
    if takes_beam and r2 <= d + 2 * radius:
        kind = 'bright field (the detector takes in the central beam)'
    elif takes_beam:
        kind = (f'not bright field: the detector takes in the central beam and also the '
                f'scattered electrons out to {r2:g} px, well past the beam radius of '
                f'{radius:.1f} px. A bright field detector stays inside the central beam')
    elif r2 < d - radius or r1 > d + radius:
        kind = 'dark field (the detector misses the central beam)'
    else:
        kind = 'mixed: the detector cuts through the central beam'
    flat = img.ravel()
    res = {'scan': name, 'detector_center': list(c), 'detector_center_from': where,
           'inner_radius_px': r1, 'outer_radius_px': r2, 'beam_radius_px': _round(radius, 1),
           'image_kind': kind, 'image_shape': list(img.shape),
           'mean': _round(flat.mean(), 4), 'min': _round(flat.min(), 4),
           'max': _round(flat.max(), 4),
           'contrast_std_over_mean': _round(flat.std() / flat.mean(), 4) if flat.mean() else None,
           'brightest_position_row_col': [int(v) for v in np.unravel_index(np.argmax(img), img.shape)],
           'darkest_position_row_col': [int(v) for v in np.unravel_index(np.argmin(img), img.shape)]}
    # titled as generateBDF titles it, with the scan's name
    detector = (f'Ring Detector, Radii {r1:g}-{r2:g} px' if r1 > 0 else
                f'Disk Detector, Radius {r2:g} px')
    PICTURES['virtual_image'] = {'kind': 'image', 'image': img,
                                 'title': f'{name}: {detector}, Center ({c[0]:g}, {c[1]:g})'}
    code = (_OPEN_CODE[name] + f'\nret, image = scan.generateBDF(center={c}, rads=({r1:g}, {r2:g}), '
            f'scol={sc}, bShow=True)\nimage = np.asarray(image, float).reshape({sr}, {sc})\n'
            'print(image.mean(), image.std() / image.mean())')
    return res, code


def _centred(name):
    """The scan with its descan undone by a plane fitted to the beam centres, and the centre."""
    key = name + ':centred'
    if key not in _loaded:
        centres, _, _, _ = _beam(name)
        sr, sc = SCANS[name]['scan_shape']
        rr, cc = np.mgrid[0:sr, 0:sc]
        a = np.column_stack([np.ones(rr.size), cc.ravel(), rr.ravel()])
        found = ~np.isnan(centres[:, 0])
        plane = a @ np.linalg.lstsq(a[found], centres[found], rcond=None)[0]
        target = plane.mean(axis=0)
        _loaded[key] = (_scan(name).shiftPatterns(target - plane),
                        (float(target[0]), float(target[1])))
    return _loaded[key]


_CENTRE_CODE = (
    "\n# undo the descan: shift each pattern by a plane fitted to the beam's centres\n"
    'centers = scan.findBeamCenters({guess}, {search:g}, rmax={rmax:g})\n'
    'rows, cols = np.mgrid[0:{sr}, 0:{sc}]\n'
    'a = np.column_stack([np.ones(rows.size), cols.ravel(), rows.ravel()])\n'
    'found = ~np.isnan(centers[:, 0])\n'
    'plane = a @ np.linalg.lstsq(a[found], centers[found], rcond=None)[0]\n'
    'target = plane.mean(axis=0)\n'
    'centered = scan.shiftPatterns(target - plane)\n'
    'center = (float(target[0]), float(target[1]))')


def _centre_code(name):
    _, radius, guess, search = _beam(name)
    sr, sc = SCANS[name]['scan_shape']
    return _CENTRE_CODE.format(guess=guess, search=search, rmax=_rmax(radius), sr=sr, sc=sc)


def _maxima(y, x, past, count, apart=10):
    """The strongest local maxima of y at x > past, strongest first, each at least *apart*
    pixels from a stronger one (a broad ring gives several small maxima)."""
    y = np.asarray(y, float)
    idx = [i for i in range(1, len(y) - 1)
           if x[i] > past and np.isfinite(y[i]) and y[i] >= y[i - 1] and y[i] > y[i + 1]]
    idx.sort(key=lambda i: -y[i])
    keep = []
    for i in idx:
        if all(abs(x[i] - x[j]) >= apart for j in keep):
            keep.append(i)
    return keep[:count]


def _not_spots(name, what):
    if name in _INDEX:
        raise ToolError(f'{what} is for scans with diffraction rings, such as adftest900; '
                        f'{name} has spot patterns. Tell the user so; do not run it on another '
                        'scan in its place unless they ask you to.')


def ring_radii(scan):
    name = _scan_name(scan)
    _not_spots(name, 'ring_radii')
    centred, c = _centred(name)
    _, radius, _, _ = _beam(name)
    avg = np.asarray(centred.averagePattern(), float)
    radii, prof = radial_profile(avg, center=c)
    radii, prof = np.asarray(radii, float), np.asarray(prof, float)
    # rings stand out against the falling background: take maxima of the profile minus a
    # smooth version of itself
    k = 31
    smooth = np.convolve(np.pad(prof, k // 2, mode='edge'), np.ones(k) / k, mode='valid')
    peaks = _maxima(prof - smooth, radii, 1.5 * radius, 5)
    top = max(prof[i] - smooth[i] for i in peaks) if peaks else 1.0
    peaks.sort(key=lambda i: radii[i])
    res = {'scan': name, 'center_used': [round(c[0], 2), round(c[1], 2)],
           'beam_radius_px': _round(radius, 1),
           'rings': [{'radius_px': int(radii[i]),
                      'height_above_background': _round(prof[i] - smooth[i], 3),
                      'height_relative_to_strongest': _round((prof[i] - smooth[i]) / top, 3)}
                     for i in peaks if (prof[i] - smooth[i]) >= 0.03 * top],
           'note': "radial profile of the average pattern after the descan is undone; ring "
                   "radii in pixels from the beam centre, beyond the central beam"}
    code = (_OPEN_CODE[name] + _centre_code(name) +
            '\nradii, profile = radial_profile(centered.averagePattern(), center=center)\n'
            'print(list(zip(radii, profile)))')
    return res, code


def fem_spectrum(scan, ring_width_px=2):
    name = _scan_name(scan)
    _not_spots(name, 'fem_spectrum')
    try:
        w = int(ring_width_px)
    except (TypeError, ValueError):
        raise ToolError('ring_width_px must be a whole number of pixels') from None
    if not 1 <= w <= 20:
        raise ToolError('ring_width_px must be between 1 and 20')
    centred, c = _centred(name)
    _, radius, _, _ = _beam(name)
    rmax = _fem_rmax(name)
    radii, var, mean = centred.fluctuationSpectrum(c, width=w, rmin=10, rmax=rmax, band=3.0)
    radii, var = np.asarray(radii, float), np.asarray(var, float)
    past = max(30.0, 1.2 * radius)
    order = _maxima(var, radii, past, 3)
    if not order:
        raise ToolError('no variance peak beyond the central beam')
    res = {'scan': name, 'center_used': [round(c[0], 2), round(c[1], 2)], 'ring_width_px': w,
           'strongest_variance_peaks': [{'radius_px': int(radii[i]),
                                         'normalized_variance': _round(var[i], 4)}
                                        for i in order],
           'searched_beyond_px': past,
           'note': 'normalized variance V(k) of the intensity in rings of the given width, '
                   'radius in pixels from the beam centre (fluctuation electron microscopy)'}
    code = (_OPEN_CODE[name] + _centre_code(name) +
            f'\nradii, variance, mean = centered.fluctuationSpectrum(center, width={w}, rmin=10, '
            f'rmax={rmax}, band=3.0)\n'
            f'past = radii >= {past:g}   # beyond the central beam\n'
            'print(radii[past][np.nanargmax(variance[past])])')
    return res, code


def pca(scan, components=8):
    name = _scan_name(scan)
    sr, sc = SCANS[name]['scan_shape']
    if sr * sc < 2:
        raise ToolError(f'{name} is a single pattern; PCA needs a scan')
    try:
        n = int(components)
    except (TypeError, ValueError):
        raise ToolError('components must be a whole number') from None
    if not 1 <= n <= 30:
        raise ToolError('components must be between 1 and 30')
    st = _scan(name)
    centres, radius, _, _ = _beam(name)
    c = (float(np.nanmean(centres[:, 0])), float(np.nanmean(centres[:, 1])))
    yy, xx = np.indices(np.asarray(st.averagePattern()).shape)
    excl = 0.8 * radius
    mask = np.hypot(xx - c[0], yy - c[1]) > excl
    r = st.pca(n, mask=mask, poisson=True)
    ex = np.asarray(r.explained, float)
    res = {'scan': name, 'components': n, 'central_beam_left_out_within_px': _round(excl, 1),
           'explained_percent': [_round(100 * v, 2) for v in ex],
           'cumulative_percent': [_round(100 * v, 2) for v in np.cumsum(ex)],
           'note': "each component's share of the total variance, Poisson-scaled, largest first"}
    code = (_OPEN_CODE[name] + '\nyy, xx = np.indices(scan.averagePattern().shape)\n'
            f'mask = np.hypot(xx - {c[0]:.2f}, yy - {c[1]:.2f}) > {excl:.1f}   # leave out the beam\n'
            f'result = scan.pca({n}, mask=mask, poisson=True)\n'
            'print(result.explained, result.explained.cumsum())')
    return res, code


def _database(crystal):
    name, cr = _crystal(crystal)
    if name not in _databases:
        ret, db = cr.generateDPDB(emc=EMC(zone=(0, 0, 1)), xa=(2, 0, 0), res=200)
        if ret != 0 or not db or not os.path.exists(db):
            raise ToolError(f'the diffraction pattern database for {name} could not be made; '
                            'the database needs a cubic crystal')
        _databases[name] = db
    return name, _databases[name]


def _nearest_zone(direction, basis, top=4):
    """The low-index zone axis [u, v, w] nearest a unit beam direction (crystal frame)."""
    best = None
    rng = range(-top, top + 1)
    for u in rng:
        for v in rng:
            for w in rng:
                if (u, v, w) == (0, 0, 0) or np.gcd.reduce([u, v, w]) != 1:
                    continue
                z = np.array([u, v, w], float) @ basis
                ang = np.degrees(np.arccos(np.clip(abs(z @ direction) / np.linalg.norm(z), -1, 1)))
                key = (round(ang, 1), abs(u) + abs(v) + abs(w))
                if best is None or key < best[0]:
                    best = (key, (u, v, w), ang)
    uvw = best[1]
    if np.dot(np.array(uvw, float) @ basis, direction) < 0:
        uvw = tuple(-x for x in uvw)
    return [int(x) for x in uvw], float(best[2])


def orientation_map(scan, crystal):
    name = _scan_name(scan)
    if name in _user:
        raise ToolError("this tool maps the sample scans only. For the user's own scan, how_to("
                        f"'orientation_map', scan='{name}') gives the steps and the code; the "
                        'user should check the settings, and a large scan takes minutes')
    if name not in _INDEX:
        raise ToolError(f'{name} has no spot patterns to index (orientation maps are for spot '
                        'patterns, such as al_grains and al_pattern). Tell the user so; do not '
                        'map another scan in its place unless they ask you to.')
    cname, db = _database(crystal)
    st = _scan(name)
    p = _INDEX[name]
    m = st.mapOrientation(db, scan_shape=SCANS[name]['scan_shape'], progress=False, **p)
    rel = m.reliable()
    dirs = m.beam_directions()
    groups = {}
    for r, c in zip(*np.nonzero(rel)):
        uvw, ang = _nearest_zone(dirs[r, c], m.basis)
        fam = tuple(sorted(abs(x) for x in uvw))
        g = groups.setdefault(fam, {'zone_family': list(fam), 'example_zone': uvw,
                                    'patterns': 0, 'angles': [], 'rindex': []})
        g['patterns'] += 1
        g['angles'].append(ang)
        g['rindex'].append(float(m.rindex[r, c]))
    out = []
    for g in sorted(groups.values(), key=lambda g: -g['patterns']):
        out.append({'beam_near_zone_family': g['zone_family'],
                    'example_zone_axis': g['example_zone'], 'patterns': g['patterns'],
                    'median_degrees_from_that_zone': _round(np.median(g['angles']), 2),
                    'median_reliability_index': _round(np.median(g['rindex']), 1)})
    res = {'scan': name, 'crystal': cname, 'patterns': int(rel.size),
           'indexed': int(np.count_nonzero(m.status == pyemaps.OM_INDEXED)),
           'reliable': int(rel.sum()),
           'orientations_found': out,
           'note': f'reliable = at least {MIN_INDEXED} peaks indexed, and a reliability index of 5 '
                   'or more or, where the orientation was chosen by the peaks it explains (its '
                   f'index is then 0), at least {MIN_LEAD} more peaks explained than by any other '
                   'orientation; beam directions grouped by the nearest low-index zone axis '
                   '(cubic families)'}
    if SCANS[name]['scan_shape'] == (1, 1):     # one pattern: indexImage shows the indexing
        PICTURES['orientation_map'] = {'kind': 'indexing', 'image': _path(name),
                                       'database': db, 'params': dict(p)}
    else:
        PICTURES['orientation_map'] = {'kind': 'orientation_map', 'map': m,
                                       'title': f'{name}: orientation map (beam direction)'}
    args = ', '.join(f'{k}={v!r}' for k, v in p.items())
    code = (_OPEN_CODE[name] +
            f"\ncr = Crystal.from_builtin('{cname}')\n"
            'ret, db = cr.generateDPDB(emc=EMC(zone=(0, 0, 1)), xa=(2, 0, 0), res=200)\n'
            f"m = scan.mapOrientation(db, scan_shape={SCANS[name]['scan_shape']}, {args})\n"
            'print(m)\nprint(m.beam_indices()[m.reliable()])')
    return res, code


_ALIASES = {'bright_field': 'virtual_image', 'dark_field': 'virtual_image', 'bf': 'virtual_image',
            'df': 'virtual_image', 'adf': 'virtual_image', 'haadf': 'virtual_image',
            'virtual_detector': 'virtual_image', 'fluctuation': 'fem', 'strain': 'strain_map',
            'cepstrum': 'cepstral_stem', 'cepstral': 'cepstral_stem', 'symmetry': 'symmetry_map',
            'orientation': 'orientation_map', 'indexing': 'index_pattern',
            'index': 'index_pattern', 'phase': 'phase_map', 'centering': 'center_patterns',
            'centre_patterns': 'center_patterns', 'descan': 'center_patterns',
            'read_scan': 'open_scan', 'load_scan': 'open_scan', 'mask': 'masked_image',
            'radial_profile': 'ring_fit', 'rings': 'ring_fit', 'neighbors': 'average_neighbors',
            'neighbours': 'average_neighbors', 'dpgen': 'database',
            'similar': 'similar_patterns', 'grain': 'similar_patterns',
            'group': 'similar_patterns', 'classif': 'similar_patterns'}


def _topic(topic):
    if not isinstance(topic, str) or not topic.strip():
        raise ToolError('topic must be one of: ' + ', '.join(recipes.FEATURES))
    key = re.sub(r'[\s-]+', '_', topic.strip().lower())
    if key in recipes.FEATURES:
        return key
    for alias, name in _ALIASES.items():
        if alias in key:
            return name
    raise ToolError(f"There is no topic '{topic}'. The topics are: "
                    + ', '.join(recipes.FEATURES))


def _calibration(name):
    """The camera constant and the pattern center for the code of a scan: a sample's are known;
    for the user's file, what its calibration gives, with a comment saying so."""
    if name in _INDEX:
        v = {'cc': f"{_INDEX[name]['cc']}       # camera constant, pixels per 1/Å"}
        if name == 'al_pattern':        # two of its spots are equally bright
            v['center'] = f"{_INDEX[name]['img_center']}   # pattern center (column, row), pixels"
        return v
    cc = _scan(name).camera_constant
    if cc:
        return {'cc': "None       # camera constant; None takes the file's calibration, "
                      f'{cc:.2f} pixels per 1/Å'}
    return {'cc': 'None       # CHANGE THIS: the file has no calibration, so give the camera '
                  'constant, pixels per 1/Å'}


def _howto_values(name, raw):
    """A scan's values for the placeholders a recipe's code uses (raw: its unfilled code)."""
    sr, sc = SCANS[name]['scan_shape']
    v = {'path_code': _PATH_CODE[name], 'pattern_code': _PATH_CODE[name], 'shape': str((sr, sc))}
    if any(f'${k}' in raw for k in ('beam', 'search', 'rmax', 'radius', 'adf_in', 'adf_out',
                                    'past', 'excl', 'mask_r')):
        _, radius, guess, search = _beam(name)
        rows, cols = np.asarray(_scan(name).averagePattern()).shape
        v.update(beam=str(tuple(round(x, 1) for x in guess)), search=f'{search:g}',
                 rmax=f'{_rmax(radius):g}', radius=f'{round(radius):g}',
                 adf_in=f'{round(3 * radius):g}', adf_out=f'{int(0.4 * min(rows, cols))}',
                 past=f'{max(30.0, 1.2 * radius):g}', excl=f'{round(3 * radius):g}',
                 mask_r=f'{round(1.5 * radius):g}')
    if '$cc' in raw:
        v.update(_calibration(name))
    if '$fem_rmax' in raw:
        v['fem_rmax'] = str(_fem_rmax(name))
    if '$rings' in raw and name not in _INDEX:
        try:
            rings = [r['radius_px'] for r in ring_radii(name)[0]['rings']
                     if r['height_relative_to_strongest'] >= 0.1]
            if rings:
                v['rings'] = str([(r, 8) for r in rings])
        except ToolError:
            pass
    return v


# how_to and list_4dstem_features return a card, {'markdown': ..., 'card': key}: the app shows
# it to the user word for word after the model's reply (agent.cards), so the code the user
# copies is the tested recipe, never the model's retelling of it. The model sees the steps
# without their code, and is asked for a short lead-in only.
_SHOWN_STEPS = ('The app shows the user these steps, with their tested code, word for word right '
                "after your reply. Don't repeat the steps and don't write any code yourself: "
                'write two or three sentences to lead in to them, such as what the analysis '
                'gives and what the user should check or change before running it.')
_SHOWN_LIST = ('The app shows the user this list, with what each feature does, word for word '
               "right after your reply. Don't repeat it: write one or two sentences to lead in "
               "to it, and offer the steps and code (how_to) for any feature.")


def how_to(topic, scan=None, scan_rows=None, scan_columns=None):
    key = _topic(topic)
    f = recipes.FEATURES[key]
    name, note = None, None
    if scan:
        try:
            name = _scan_name(scan)
        except ToolError:
            path = str(scan).strip().strip('"\'')
            if os.path.isfile(os.path.expandvars(os.path.expanduser(path))):   # the user's file
                name = open_scan(path, scan_rows, scan_columns)[0]['scan']
            else:      # a placeholder such as 'user_scan': the generic recipe
                note = (f"There is no open scan or file named '{scan}', so the code has "
                        'placeholders for the user to change. For a file of the user\'s, call '
                        'how_to again with its full path as the scan.')
    raw = '\n'.join(c for _, c in recipes.STEPS[key])
    values = _howto_values(name, raw) if name else None
    steps, imports = recipes.render(key, values)
    kind = 'notebook' if f['sample'].endswith('.ipynb') else 'sample'
    sample = (f"pyEMAPS' {kind} {f['sample']} (the command pyemaps -cp {kind}s copies the "
              f'{kind}s)')
    res = {'topic': key, 'title': f['title'], 'what_it_does': f['what'],
           'steps': [{'step': i, 'do': text} for i, (text, _) in enumerate(steps, 1)],
           'full_example': sample,
           'assistant_tool_that_runs_it': f['runs'] or 'none',
           'needs': 'an activated pyEMAPS license',
           'shown_to_user': _SHOWN_STEPS}
    if name:
        res['for_scan'] = name + (f" (the user's file {_user[name]})" if name in _user else '')
        res['values_in_the_code'] = {k: v for k, v in values.items()
                                     if k not in ('path_code', 'pattern_code') and f'${k}' in raw}
    else:
        res['for_scan'] = ('none: the code has placeholders (the file, the scan shape and the '
                           'numbers) for the user to change')
    if note:
        res['note'] = note
    head = f"**How to: {f['title']}**"
    head += (f' (for {name})' if name else
             "\n\nChange the file, the scan shape and the numbers marked # to your scan's.")
    md = [head, f"```python\n{imports}\n```"]
    md += [f'{i}. {text}\n\n```python\n{code}\n```' for i, (text, code) in enumerate(steps, 1)]
    md.append(f'The full example: {sample}. 4D-STEM needs an activated pyEMAPS license.')
    return res, {'markdown': '\n\n'.join(md), 'card': f'how_to:{key}'}


def list_4dstem_features():
    feats = [{'topic': k, 'feature': f['title'], 'what': f['what'],
              'assistant_tool_that_runs_it': f['runs'] or 'none: how_to gives the steps and code'}
             for k, f in recipes.FEATURES.items()]
    # the count is given, since the model once counted the list itself and said 18
    res = {'features': feats, 'number_of_features': len(feats),
           'note': f"pyEMAPS' {len(feats)} 4D-STEM features; all need an activated pyEMAPS "
                   "license. how_to gives each one's steps and code.",
           'shown_to_user': _SHOWN_LIST}
    md = ('**pyEMAPS 4D-STEM features** (all need an activated pyEMAPS license; ask "how do '
          'I ..." for the steps and the code of any of them)\n\n' + '\n'.join(
              f"- **{f['title']}**: {f['what']}" + (' (the assistant can run this)' if f['runs']
                                                    else '')
              for f in recipes.FEATURES.values()))
    return res, {'markdown': md, 'card': 'features'}


_SCAN = {'type': 'string', 'description': "a scan's name from list_scans or open_scan, such as "
                                           "'adftest900'"}
_CR = {'type': 'string', 'description': "a built-in crystal name, such as 'Aluminium'"}

_TOPIC_HINTS = {
    'virtual_image': ' (every bright field, dark field or ADF image)',
    'masked_image': (' (only for a detector a disk or ring cannot make; not for bright field, '
                     'dark field or ADF)')}

SCHEMAS = [
    schema('list_4dstem_features', 'List all of pyEMAPS\' 4D-STEM features, and which of them '
        'your tools can run.'),
    schema('how_to', "The steps and the pyEMAPS code for a 4D-STEM task, for a 'how do I' "
        'question; the app shows them to the user after your reply. With a scan (a sample, one '
        "opened with open_scan, or the path of the user's file) the code uses its file and beam "
        'position; without one, placeholders the user changes.',
        # each topic with its title: given the bare names, a model once took masked_image for
        # an annular dark field image, and with the titles alone it still did once in 3
        {'topic': {'type': 'string', 'enum': list(recipes.FEATURES),
                   'description': 'the task, one of: ' + '; '.join(
                       f"{k} = {f['title']}{_TOPIC_HINTS.get(k, '')}"
                       for k, f in recipes.FEATURES.items())},
         'scan': {'type': 'string', 'description': "optional: a scan's name, or the full path "
                                                   "of the user's file"},
         'scan_rows': {'type': 'integer', 'description': "optional: scan rows, for a file that "
                                                         "doesn't record the scan shape"},
         'scan_columns': {'type': 'integer', 'description': 'optional: scan columns, likewise'}},
        ['topic']),
    schema('open_scan', "Open the user's own 4D-STEM scan from a file on this computer (TIFF, "
        'DM3/DM4, MRC, Merlin .mib, EMD, PNG, NumPy .npy, .im3), so the other tools can use '
        'it. Returns the name to use as the scan.',
        {'path': {'type': 'string', 'description': "the file's full path"},
         'scan_rows': {'type': 'integer', 'description': "scan rows, if the file doesn't "
                                                         'record the scan shape'},
         'scan_columns': {'type': 'integer', 'description': "scan columns, if the file doesn't "
                                                            'record the scan shape'}},
        ['path']),
    schema('list_scans', 'List the 4D-STEM scans available: the pyEMAPS sample scans and any the '
        'user opened with open_scan, with what is known about each.'),
    schema('scan_info', 'Size of a 4D-STEM scan: scan positions, pattern size in pixels, and the '
        'counts in its average pattern.', {'scan': _SCAN}, ['scan']),
    schema('beam_center', 'Find the central (direct) beam in every pattern of a scan: its mean '
        'centre (column, row), its radius, how far the descan moves it across the scan, and '
        'how far single patterns sit off the descan.',
        {'scan': _SCAN}, ['scan']),
    schema('virtual_image', 'Make a virtual detector image of a scan, one pixel per scan position: '
        'bright field, dark field or annular dark field, from a ring detector with inner and '
        'outer radii in pixels. The detector is centred on the mean beam centre unless a centre '
        'is given. Returns statistics of the image and whether it is bright or dark field.',
        {'scan': _SCAN,
         'inner_radius_px': {'type': 'number', 'description': 'inner radius, pixels (0 for a '
                             'disk detector)'},
         'outer_radius_px': {'type': 'number', 'description': 'outer radius, pixels'},
         'center_column': {'type': 'number', 'description': 'detector centre column, pixels '
                           '(optional)'},
         'center_row': {'type': 'number', 'description': 'detector centre row, pixels '
                        '(optional)'}},
        ['scan', 'inner_radius_px', 'outer_radius_px']),
    schema('ring_radii', "Radii of the diffraction rings in a scan's average pattern, in pixels "
        'from the beam centre, after the descan is undone.', {'scan': _SCAN}, ['scan']),
    schema('fem_spectrum', 'Fluctuation electron microscopy: the normalized variance of the '
        'intensity in rings, against ring radius, and the radii where it peaks.',
        {'scan': _SCAN, 'ring_width_px': {'type': 'integer',
                                          'description': 'ring width, pixels (default 2)'}},
        ['scan']),
    schema('pca', 'Principal component analysis of the patterns of a scan, central beam left '
        "out: each component's share of the variance.",
        {'scan': _SCAN, 'components': {'type': 'integer',
                                       'description': 'how many components (default 8)'}},
        ['scan']),
    schema('orientation_map', 'Index every spot pattern of a scan against a diffraction pattern '
        'database of a cubic crystal and map the crystal orientation: how many patterns index '
        'reliably, and the beam directions (zone axes) found.',
        {'scan': _SCAN, 'crystal': _CR}, ['scan', 'crystal']),
]

TOOLS = {'list_4dstem_features': list_4dstem_features, 'how_to': how_to, 'open_scan': open_scan,
         'list_scans': list_scans, 'scan_info': scan_info, 'beam_center': beam_center,
         'virtual_image': virtual_image, 'ring_radii': ring_radii,
         'fem_spectrum': fem_spectrum, 'pca': pca, 'orientation_map': orientation_map}

SYSTEM_EXTRA = (
    '\n- For 4D-STEM, the scans are the pyEMAPS sample scans (list_scans) and any file the user '
    'opens: for a file of theirs, call open_scan with its path, and the scan rows and columns '
    'if they give them, then use the name it returns. Positions in a pattern are (column, row) '
    'in pixels.\n'
    "- When asked what pyEMAPS can do in 4D-STEM, call list_4dstem_features: the app shows the "
    'user the whole list after your reply. Your tools run only some; never present your tools '
    'as all of pyEMAPS.\n'
    '- When the user asks how to do something ("how do I", "how can I"), call how_to with the '
    'topic, and with the scan, or the path of their file and its scan rows and columns, if '
    'they gave them. The app shows the user its steps and tested code after your reply: write '
    "only a short lead-in, never code of your own, and don't run the analysis unless the user "
    'asks you to.\n'
    '- A bright field image needs a detector inside the central beam; a dark field one must '
    'leave the central beam out. Find the beam with beam_center first, and choose the radii '
    "from the beam's radius yourself rather than asking the user for them.\n"
    '- Work only on the scan the user names. If it is not available, or the analysis does not '
    'suit it, say so and stop: never run the analysis on another scan in its place.')
