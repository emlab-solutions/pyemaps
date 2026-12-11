# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.
#
# Author: EMLab Solutions, Inc. Questions and comments: support@emlabsoftware.com

"""Symmetry maps of a 4D-STEM scan of convergent-beam patterns.

A convergent-beam (CBED) pattern taken on a zone axis has the zone's symmetry: Silicon's [001]
patterns have a 4-fold axis and four mirror lines. Where the crystal tilts off the zone, bends
or is strained, the symmetry breaks, and how far it breaks maps the tilt. The symmetry of each
pattern is scored as the correlation coefficient between the pattern and its image under a
rotation or a mirror: 1 for exact symmetry. See K.-H. Kim and J.-M. Zuo, "Symmetry
quantification and mapping using convergent beam electron diffraction", Ultramicroscopy 124
(2013) 71-76.

This sample makes its own scan, so nothing needs downloading: 9 x 9 Silicon [001] CBED
patterns, simulated by pyEMAPS' Bloch-wave method with counting noise, of a crystal bent so
that its tilt grows away from one point of the scan, up to about 0.4 degrees. It shows:

1. the pattern where the crystal is on the zone axis, and one where it is tilted;
2. the tilt at each scan point;
3. maps of the 4-fold symmetry and of the mirrors across the row and the column through the
   center: the 4-fold is highest on the zone axis; the mirror across the row holds where the
   tilt has no x part, and the mirror across the column where it has no y part.

The patterns' center is found first, as the center of 4-fold symmetry of the scan's average
pattern.

It needs an activated pyEMAPS license; see the License page of the pyEMAPS documentation.
Contact support@emlabsoftware.com for license information.

Run it with:

    python symmetry_map.py
"""
import concurrent.futures

import numpy as np

from pyemaps import (DEF_CBED_DSIZE, EMC, Crystal, StackImage, fit_window, symmetry_center)

SCAN_SHAPE = (9, 9)         # scan rows and columns
ZONE_POINT = (5.3, 3.4)     # the scan (column, row) where the crystal is on the zone axis
BEND = 0.06                 # the tilt, in degrees, per scan step from that point
COUNTS = 3000               # the brightest pixel's mean count, for the counting noise
OPERATIONS = [4, 'm0', 'm90']
NAMES = ['4-fold rotation', 'mirror across the row', 'mirror across the column']
MAX_WORKERS = 4             # simulations run in parallel processes


def tilts():
    """The crystal's tilt (x, y) in degrees at each scan point, row by row."""
    rows, cols = np.mgrid[0:SCAN_SHAPE[0], 0:SCAN_SHAPE[1]]
    tx = BEND * (cols - ZONE_POINT[0])
    ty = BEND * (ZONE_POINT[1] - rows)
    return np.column_stack([tx.ravel(), ty.ravel()])


def simulate(t):
    """Silicon's [001] CBED pattern at tilt t, by the Bloch-wave method."""
    emc = EMC(cl=200, tilt=(float(t[0]), float(t[1])))
    result = Crystal.from_builtin('Silicon').generateBloch(
        disk_size=DEF_CBED_DSIZE, sampling=10, sample_thickness=(1000, 1000, 100),
        em_controls=emc)
    return np.asarray(result[0][1], dtype=np.float32)


def symmetry_maps():
    t = tilts()
    with concurrent.futures.ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
        patterns = np.stack(list(executor.map(simulate, t)))
    # counts, with their noise
    rng = np.random.default_rng(3)
    patterns = rng.poisson(patterns / patterns.max() * COUNTS).astype(np.float32)
    scan = StackImage.from_array(patterns, scan_shape=SCAN_SHAPE)

    h, w = patterns.shape[1:]
    cc, cr, score = symmetry_center(scan.averagePattern(), ((w - 1) / 2, (h - 1) / 2), [4])
    print(f'The patterns are most 4-fold symmetric about ({cc:.2f}, {cr:.2f}): score {score:.3f}')
    maps = scan.symmetryMaps((cc, cr), OPERATIONS)
    for name, m in zip(NAMES, maps):
        print(f'{name}: {np.nanmin(m):.3f} to {np.nanmax(m):.3f}')
    zone = int(round(ZONE_POINT[1])) * SCAN_SHAPE[1] + int(round(ZONE_POINT[0]))
    corner = SCAN_SHAPE[0] * SCAN_SHAPE[1] - 1
    return patterns[zone], patterns[corner], t, maps, (cc, cr)


def show(on_zone, tilted, t, maps, center):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 3, figsize=(15, 9.5), layout='constrained')
    half = 150
    view = (slice(int(center[1]) - half, int(center[1]) + half),
            slice(int(center[0]) - half, int(center[0]) + half))
    for a, p, title in ((ax[0, 0], on_zone, 'On the zone axis'),
                        (ax[0, 1], tilted, f'Tilted {np.hypot(*t[-1]):.2f} degrees, the last scan point')):
        a.imshow(np.sqrt(p[view]), cmap='gray')
        a.set_title(title + ' (square root)')
        a.set_axis_off()
    size = np.hypot(t[:, 0], t[:, 1]).reshape(SCAN_SHAPE)
    im = ax[0, 2].imshow(size, cmap='viridis')
    ax[0, 2].set_title('The crystal\'s tilt from the zone axis (degrees)')
    ax[0, 2].set_xlabel('scan column')
    ax[0, 2].set_ylabel('scan row')
    fig.colorbar(im, ax=ax[0, 2], shrink=0.8)
    for a, m, name in zip(ax[1], maps, NAMES):
        im = a.imshow(m, cmap='magma', vmin=np.nanmin(maps), vmax=1.0)
        a.set_title(f'Symmetry: {name}')
        a.set_xlabel('scan column')
        a.set_ylabel('scan row')
        fig.colorbar(im, ax=a, shrink=0.8)
    fit_window(fig, title='pyEMAPS - Symmetry maps')
    plt.show()


def main():
    show(*symmetry_maps())


if __name__ == '__main__':
    main()
