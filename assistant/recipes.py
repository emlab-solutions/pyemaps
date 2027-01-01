# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
How-to recipes for pyEMAPS' 4D-STEM features: the steps and the code the assistant gives for a
"how do I ..." question, with list_4dstem_features' list of what pyEMAPS can do.

The code follows pyEMAPS' own samples (pyemaps/samples/stem4d, copied by ``pyemaps -cp
samples``), so the model never writes pyEMAPS calls from memory. ``$names`` in the code are
filled in by :py:func:`render`: the values of a scan the user named (its file, scan shape and
beam), or generic ones with a comment saying what to change. test/run_assistant.py runs every
recipe on a sample scan.
'''
import re
from string import Template

# what each feature is; 'runs' names the assistant's tool that does it, if any
FEATURES = {
    'open_scan': dict(
        title='Read a 4D-STEM scan from a file',
        what='TIFF stacks, Gatan DigitalMicrograph (.dm3, .dm4), MRC, Quantum Detectors Merlin '
             '(.mib), EMD (Velox or Berkeley, with pip install "pyemaps[emd]"), PNG, BMP, JPEG, '
             "NumPy (.npy) and pyEMAPS' own .im3; patterns of 100 to 512 pixels a side",
        runs='open_scan', sample='convert_image.py'),
    'beam_center': dict(
        title='Find the central beam and how far it moves (the descan)',
        what='the central beam position in every pattern', runs='beam_center',
        sample='centering.py'),
    'center_patterns': dict(
        title='Center the patterns (undo the descan)',
        what='shifts every pattern so the central beam is in the same place, by a plane fitted '
             'to its position across the scan', runs=None, sample='centering.py'),
    'average_neighbors': dict(
        title='Average each pattern with its neighbors',
        what='less noise, from the 3 x 3 (or larger) block of scan positions around each one',
        runs=None, sample='centering.py'),
    'virtual_image': dict(
        title='Virtual detector images: bright field, dark field, annular dark field',
        what='one pixel per scan position, from a disk or ring detector', runs='virtual_image',
        sample='adf.py'),
    'masked_image': dict(
        title='Virtual images with a detector of any shape (a mask)',
        what='a detector drawn as a mask image the size of a pattern', runs=None,
        sample='adf.py'),
    'ring_fit': dict(
        title='Ring radii, ring fit and distortion-corrected radial profiles',
        what="fits the rings' center, radii and ellipticity, then corrects every pattern's "
             'radial profile for the lenses\' distortion', runs='ring_radii (radii only)',
        sample='ring_fit.py'),
    'fem': dict(
        title='Fluctuation electron microscopy (FEM)',
        what='the variance spectrum V(k) of the rings, and a map of the variance in one ring',
        runs='fem_spectrum (the spectrum)', sample='fem.py'),
    'pca': dict(
        title='Principal component analysis (PCA)',
        what='the components, their share of the variance, score maps, and denoised patterns',
        runs='pca (the shares)', sample='pca_map.py'),
    'cepstral_stem': dict(
        title='Cepstral STEM',
        what="images made from the patterns' cepstra, straight from the scan, which show lattice "
             'distortions', runs=None, sample='cepstral_stem.py'),
    'similar_patterns': dict(
        title='Grain maps: groups of similar patterns',
        what='groups the patterns that look alike, such as those of one grain, without a database, '
             'then averages and labels them', runs=None, sample='adf.ipynb'),
    'strain_map': dict(
        title='Strain and rotation maps from diffracted disks',
        what="the g vector from the central beam to a disk in every pattern, and the lattice's "
             'strain and rotation from it', runs=None, sample='strain_map.py'),
    'symmetry_map': dict(
        title='Symmetry maps of convergent-beam (CBED) patterns',
        what='how far each pattern keeps a rotation or mirror symmetry, which maps tilt and bending',
        runs=None, sample='symmetry_map.py'),
    'pixel_correlation': dict(
        title='Pixel correlation: where an image\'s contrast comes from',
        what='correlates an image of the scan with every detector pixel', runs=None,
        sample='fem.py'),
    'database': dict(
        title='Generate a diffraction pattern database for a crystal',
        what='the patterns that indexing and orientation and phase maps search', runs=None,
        sample='al_dpgen.py'),
    'index_pattern': dict(
        title='Index one diffraction pattern',
        what='the zone axis and orientation of a spot pattern, against a database',
        runs='orientation_map (on one pattern)', sample='al_ediom.py'),
    'orientation_map': dict(
        title='Orientation maps',
        what='indexes every spot pattern of a scan and maps the crystal orientation',
        runs='orientation_map', sample='al_orientmap.py'),
    'phase_map': dict(
        title='Phase maps',
        what='which of several crystals each pattern matches best, with a confidence',
        runs=None, sample='al_cu_phasemap.py'),
}

GENERIC = {
    'path_code': "path = r'C:\\data\\my_scan.mib'     # your scan's file",
    'pattern_code': "path = r'C:\\data\\my_pattern.tif'  # your pattern's file",
    'shape': '(64, 64)                 # scan rows and columns, if the file doesn\'t record them',
    'beam': '(256.0, 256.0)           # roughly where the central beam is: (column, row), pixels',
    'search': '25', 'rmax': '10', 'radius': '8', 'adf_in': '50', 'adf_out': '200',
    'past': '30', 'fem_rmax': '200', 'excl': '20', 'mask_r': '12',
    'cc': "None       # camera constant, pixels per 1/Å; None takes the file's calibration",
    'center': 'None   # pattern center (column, row), pixels; None measures the direct beam',
    'rings': '[(64, 8), (113, 7)]   # each ring: its radius and a window either side, pixels',
}

OPEN = ('$path_code\nSCAN_SHAPE = $shape\n'
        'scan = StackImage.from_file(path, scan_shape=SCAN_SHAPE)')
OPEN_ONE = '$pattern_code\nscan = StackImage.from_file(path)'
FIND_BEAM = ('BEAM = $beam\n'
             'centers = scan.findBeamCenters(BEAM, $search, rmax=$rmax)   # (patterns, 2): column, '
             'row; search $search px around BEAM, centroid within $rmax px')
FIT_PLANE = ('rows, cols = np.mgrid[0:SCAN_SHAPE[0], 0:SCAN_SHAPE[1]]\n'
             'a = np.column_stack([np.ones(rows.size), cols.ravel(), rows.ravel()])\n'
             'found = ~np.isnan(centers[:, 0])\n'
             'plane = a @ np.linalg.lstsq(a[found], centers[found], rcond=None)[0]\n')
PLANE = (FIT_PLANE +
         'target = plane.mean(axis=0)                     # where every beam goes\n'
         'centered = scan.shiftPatterns(target - plane)\n'
         'center = (float(target[0]), float(target[1]))')
# after FIT_PLANE: how far the descan moves the beam (a plane's positions are farthest apart at
# the scan's corners), and how far each pattern's beam sits off it (also beam_center's cell)
DESCAN = ('corners = plane.reshape(*SCAN_SHAPE, 2)[[0, 0, -1, -1], [0, -1, 0, -1]]\n'
          'descan = max(np.hypot(*(p - q)) for p in corners for q in corners)\n'
          "print('descan, corner to corner:', descan)\n"
          'off = np.hypot(*(centers[found] - plane[found]).T)   # each beam from the plane\n'
          "print('distance from the descan: median', np.median(off), 'largest', off.max())")
ONE_PATTERN = ('def one_pattern(scan, p):\n'
               '    labels = np.full(SCAN_SHAPE[0] * SCAN_SHAPE[1], -1)\n'
               '    labels[p] = 0\n'
               '    return scan.averageByLabel(labels)[0][0]')
DATABASE = ("cr = Crystal.from_builtin('Aluminium')     # or Crystal.from_cif(r'C:\\data\\my_crystal.cif')\n"
            '# for 200 kV; for another voltage, such as 300 kV, EMC(zone=(0, 0, 1), vt=300)\n'
            'ret, db = cr.generateDPDB(emc=EMC(zone=(0, 0, 1)), xa=(2, 0, 0), res=200)\n'
            'print(db)                                   # the database file')
# what belongs to the user's microscope session: pyEMAPS takes the camera constant from the file's
# calibration and measures the pattern center and the spots' width (sigma), and says so, or stops
# and says which to give
CALIBRATION = 'CC = $cc\nCENTER = $center'
# the peak search settings are the al_orientmap.py sample's, for noisy scans
SEARCH = 'cc=CC, img_center=CENTER, rmin=10, peak_threshold=0.6, min_snr=3.0'

S_OPEN = 'Open the scan; give its shape if the file doesn\'t record it.'
S_BEAM = ('Find the central beam in every pattern: a point near it, a search radius, and the '
          'radius to centroid within.')
S_CALIBRATION = ("Give the camera constant (pixels per 1/Å) if the file's calibration doesn't, and the "
                 "pattern center if the direct beam is blocked. pyEMAPS finds what is None, and the "
                 "spots' width, and prints them: check the camera constant on a known crystal.")
S_PLANE = ('Undo the descan: fit a plane to the beam positions across the scan and shift every '
           'pattern so the beam is in the same place.')

STEPS = {
    'open_scan': [
        (S_OPEN, OPEN),
        ('Look at its size and its average pattern.',
         'avg = scan.averagePattern()\nprint(scan.scan_shape, scan.dim, avg.mean(), avg.max())'),
        ('Patterns larger than 512 pixels need binning (blocks of pixels averaged); for a very '
         'large scan, read part of it.',
         'scan = StackImage.from_file(path, scan_shape=SCAN_SHAPE, binning=2)\n'
         'part = StackImage.from_file(path, scan_shape=SCAN_SHAPE, scan_roi=(0, 0, 10, 10))   '
         '# rows 0-9, columns 0-9')],
    'beam_center': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM),
        ('See how far it moves across the scan: the descan, a plane fitted to the centres, '
         'from one corner of the scan to the other; and how far single patterns sit off it, '
         'such as where strong diffraction near the beam pulls its measured position.',
         "print('mean centre', np.nanmean(centers, axis=0))\n" + FIT_PLANE + DESCAN)],
    'center_patterns': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM), (S_PLANE, PLANE)],
    'average_neighbors': [
        (S_OPEN, OPEN),
        ('Average each pattern with its 3 x 3 neighbors (center the patterns first if the beam '
         'moves).', 'smoothed = scan.averageNeighbors(3)'),
        ('Compare one pattern before and after.',
         ONE_PATTERN + '\nbefore = one_pattern(scan, 0)\nafter = one_pattern(smoothed, 0)')],
    'virtual_image': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM),
        ('Bright field: a disk detector inside the central beam.',
         'center = tuple(float(v) for v in np.nanmean(centers, axis=0))\n'
         'ret, bf = scan.generateBDF(center=center, rads=(0, $radius), scol=SCAN_SHAPE[1], '
         "bShow=True, title='Bright field')"),
        ('Annular dark field: a ring detector outside the central beam.',
         'ret, adf = scan.generateBDF(center=center, rads=($adf_in, $adf_out), '
         "scol=SCAN_SHAPE[1], bShow=True, title='Annular dark field')"),
        ('The images come back with one value per scan position; shape them as the scan.',
         'bf = np.asarray(bf, float).reshape(SCAN_SHAPE)\n'
         'adf = np.asarray(adf, float).reshape(SCAN_SHAPE)')],
    'masked_image': [
        (S_OPEN, OPEN),
        ('Draw the detector as a mask the size of a pattern, 1 where it collects, and save it '
         'as .im3.',
         'rows, cols = scan.averagePattern().shape\nyy, xx = np.indices((rows, cols))\n'
         'mask = (np.hypot(xx - cols / 2, yy - rows / 2 - 60) < 20).astype(np.float32)   '
         '# a disk 60 px below the middle\nwrite_im3('"'mask.im3'"', mask)'),
        ('Make the image.',
         "ret, image = scan.generateMaskedImage('mask.im3', SCAN_SHAPE[1], bShow=True)")],
    'ring_fit': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM), (S_PLANE, PLANE),
        ("Fit the rings: give each ring's approximate radius and a window either side "
         "(read them off the average pattern's radial profile).",
         'RINGS = $rings\nfit = centered.fitRings(center, RINGS)\nprint(fit)'),
        ('Radial profiles corrected for the distortion: of the average pattern, and of every '
         'pattern.',
         'radii, profile = radial_profile(centered.averagePattern(), fit=fit)\n'
         'radii, profiles = centered.radialProfiles(fit=fit)   # (patterns, radii)')],
    'fem': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM), (S_PLANE, PLANE),
        ('The fluctuation spectrum: the normalized variance of the intensity in rings, V(k).',
         'radii, variance, mean = centered.fluctuationSpectrum(center, width=2, rmin=10, '
         'rmax=$fem_rmax, band=3.0)\n'
         'past = radii >= $past                           # beyond the central beam\n'
         'peak = int(radii[past][np.nanargmax(variance[past])])\n'
         "print('the variance peaks at', peak, 'px')"),
        ('Map the variance in that ring across the scan: where the order is.',
         'vmap = centered.fluctuationImage(center, peak, peak + 8, band=3.0)')],
    'pca': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM),
        ('Leave out the central beam with a mask (True where pixels are used).',
         'c = np.nanmean(centers, axis=0)\nyy, xx = np.indices(scan.averagePattern().shape)\n'
         'mask = np.hypot(xx - c[0], yy - c[1]) > $excl'),
        ('Find the components, with the values scaled for counting noise.',
         'result = scan.pca(8, mask=mask, poisson=True)\nprint(result)\n'
         "print('the first 8 explain', 100 * result.explained.sum(), '%')"),
        ('Score maps show where each component is; rebuilding patterns from the first few '
         'leaves much of the noise out.',
         'scores = result.scores[0]                       # component 1 across the scan\n'
         'rebuilt = result.reconstruct(8, patterns=0)     # pattern 0 from 8 components')],
    'cepstral_stem': [
        (S_OPEN, OPEN),
        ("Look at one pattern's cepstrum to choose a ring: its peaks sit at interatomic "
         'distances.',
         "power = scan.cepstrum('power', size=256, pattern=0)   # 256 x 256, origin at (128, 128)"),
        ("Go straight from the scan to a Cepstral ADF image: every pattern's differential "
         "cepstrum, against the scan's average pattern, summed over the ring. It runs on an "
         'NVIDIA GPU where that is faster, with the gpu extra.',
         "adf = scan.cepstralImage('differential', rads=(10, 40), size=256)   # rows x columns of "
         'the scan')],
    'similar_patterns': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM),
        ('Leave the central beam out with a mask, so that the patterns are compared by their '
         'spots or rings.',
         'c = np.nanmean(centers, axis=0)\nyy, xx = np.indices(scan.averagePattern().shape)\n'
         'mask = np.hypot(xx - c[0], yy - c[1]) > $mask_r'),
        ('Group the patterns that correlate with each other above a threshold; a lower one makes '
         'fewer, larger groups.',
         'labels, corr = scan.findSimilar(threshold=0.7, mask=mask)   '
         "# each position's group, and how well it fits"),
        ('Average each group, then label every pattern with the large group it matches best.',
         'averages, groups, counts = scan.averageByLabel(labels)\n'
         'big = averages[counts >= 0.5 * counts.max()]\n'
         'classes, match = scan.classifyPatterns(big, mask=mask)')],
    'strain_map': [
        (S_OPEN, OPEN),
        ('Give two boxes, (column, row) and half side in pixels: one around the central beam, '
         'one around a diffracted disk.',
         'ORIGIN = ((128.0, 128.0), 17)   # the central beam\n'
         'DISK = ((188.0, 103.0), 17)     # a diffracted disk'),
        ('Map g, the vector from the beam to the disk, in every pattern.',
         'g, length, angle = scan.gVectorMaps(DISK, ORIGIN)'),
        ('Strain and rotation against a region taken as unstrained, here the top-left 3 x 3 '
         'positions.',
         'ref = (slice(0, 3), slice(0, 3))\nstrain = np.nanmean(length[ref]) / length - 1\n'
         'rotation = angle - np.nanmean(angle[ref])        # degrees')],
    'symmetry_map': [
        (S_OPEN, OPEN),
        ("Find the center of the average pattern's symmetry, from a guess at the middle.",
         'avg = scan.averagePattern()\nrows, cols = avg.shape\n'
         'cc, cr, score = symmetry_center(avg, ((cols - 1) / 2, (rows - 1) / 2), [4])   '
         "# 4: the zone axis' 4-fold rotation"),
        ("Score each pattern's symmetry, 1 for exact: here the 4-fold rotation and the mirrors "
         'across the row and the column.',
         "maps = scan.symmetryMaps((cc, cr), [4, 'm0', 'm90'])")],
    'pixel_correlation': [
        (S_OPEN, OPEN), (S_BEAM, FIND_BEAM),
        ('Make an image of the scan, such as an annular dark field image.',
         'center = tuple(float(v) for v in np.nanmean(centers, axis=0))\n'
         'ret, adf = scan.generateBDF(center=center, rads=($adf_in, $adf_out), '
         'scol=SCAN_SHAPE[1])\nadf = np.asarray(adf, float).reshape(SCAN_SHAPE)'),
        ("Correlate it with every detector pixel across the scan: high where the image's "
         'contrast comes from.', 'cmap = scan.pixelCorrelation(adf)')],
    'database': [
        ('Generate the database for a crystal around a zone axis; a CIF file works too.',
         DATABASE)],
    'index_pattern': [
        ('Generate a diffraction pattern database for the crystal.', DATABASE),
        ('Open the pattern.', OPEN_ONE),
        (S_CALIBRATION, CALIBRATION),
        ('Index it.',
         'scan.indexImage(db, cc=CC, img_center=CENTER, rmin=10, peak_threshold=0.8)\n'
         'StackImage.showMatchedDBDP()                    # the best-matching database pattern')],
    'orientation_map': [
        ('Generate a diffraction pattern database for the crystal.', DATABASE),
        (S_OPEN, OPEN),
        (S_CALIBRATION, CALIBRATION),
        ('Index every pattern and map the orientation.',
         f'm = scan.mapOrientation(\n    db, {SEARCH},\n    scan_shape=SCAN_SHAPE)\n'
         'print(m)\n'
         'print(m.beam_indices()[m.reliable()])          # zone axes of the reliable patterns\n'
         "m.show()                                        # black where the orientation isn't "
         'reliable'),
        ('For a scan of large grains, index one average for each group of similar patterns '
         'instead: seconds, not minutes, but changes inside a grain are lost. Check that no '
         'group joins two grains.',
         f'grouped = scan.mapOrientation(\n    db, {SEARCH},\n    group=0.5, '
         'scan_shape=SCAN_SHAPE)\n'
         "grouped.show('group')")],
    'phase_map': [
        ('Generate a database for each phase.',
         'databases = {}\n'
         "for name in ('Aluminium', 'Copper_FCC'):\n"
         '    ret, databases[name] = Crystal.from_builtin(name).generateDPDB(\n'
         '        emc=EMC(zone=(0, 0, 1)), xa=(2, 0, 0), res=200)'),
        (S_OPEN, OPEN),
        (S_CALIBRATION, CALIBRATION),
        ('Map the phases: each pattern gets the phase whose reflection spacings match it best, '
         "with a confidence. Without orientations=False it also maps each phase's orientations, "
         'which takes much longer and gives the same phases.',
         f'pm = scan.mapPhases(\n    databases, {SEARCH},\n    orientations=False, '
         'scan_shape=SCAN_SHAPE)\nprint(pm)\n'
         'pm.show()                                       # the phases; grey where undecided'),
        ('Try other settings on the finished map, in seconds, such as the score corrected for '
         'chance when one phase has many reflection spacings. Check the map where you know the '
         'phase.',
         "corrected = pm.decide(spacing_score='corrected')\nprint(corrected)")],
}

NAMES = ['EMC', 'Crystal', 'StackImage', 'radial_profile', 'symmetry_center', 'write_im3']


def imports(code):
    """The import lines the code needs."""
    lines = []
    if 'importlib' in code:
        lines.append('import importlib.util')
    if re.search(r'\bos\.', code):
        lines.append('import os')
    if lines:
        lines.append('')
    lines.append('import numpy as np')
    if re.search(r'\bpyemaps\.', code):
        lines.append('import pyemaps')
    used = [n for n in NAMES if re.search(rf'\b{n}\b', code)]
    if used:
        lines.append('from pyemaps import ' + ', '.join(used))
    if 'sample_data(' in code:
        lines.append('from pyemaps.fileutils import sample_data')
    return '\n'.join(lines)


def render(topic, values=None):
    """The recipe's steps, [(text, code)], and its imports, with a scan's values (a dict with
    GENERIC's keys: path_code and pattern_code are code that sets `path`) or the generic ones."""
    v = dict(GENERIC, **(values or {}))
    steps = [(text, Template(code).substitute(v)) for text, code in STEPS[topic]]
    return steps, imports('\n'.join(c for _, c in steps))
