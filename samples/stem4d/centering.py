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

"""Centering the patterns of a 4D-STEM scan, and averaging neighbors.

As the probe scans, the central beam drifts across the detector, because the descan coils don't
quite undo the scan coils. Every analysis that uses rings about the center, such as fluctuation
electron microscopy, ring fits or polar transforms, needs the beam in the same place in every
pattern. Descan changes smoothly across the scan, so a plane fitted to the beam's position
follows it, without the jumps that strong diffraction near the beam causes at grain boundaries.

This sample uses adftest900.im3, a 30 x 30 scan of a nanocrystalline gold film, and shows:

1. the central beam's column and row in each pattern, across the scan;
2. how far each beam is from the fitted plane, largest at the grain boundaries, where strong
   diffraction near the beam pulls its measured position;
3. the shift the plane gives each pattern. This scan has little descan, under a pixel and a
   half across the whole scan, so its shifts are small; the jumps at the grain boundaries,
   which centering each pattern on its own beam would follow, are left out;
4. one pattern, and the same pattern averaged with its 3 x 3 neighbors, for less noise.

adftest900.im3 (472 MB) is too large for the pyEMAPS package; it is on Zenodo:
https://zenodo.org/records/14028793/files/adftest900.im3?download=1
The first time the sample runs, it offers to download it, checks it against the Zenodo record,
and says where it saved it (see pyemaps.fileutils.sample_data_folder). You can also save it
there, or next to this script, yourself.

It needs an activated pyEMAPS license; see the License page of the pyEMAPS documentation.
Contact support@emlabsoftware.com for license information.

Run it with:

    python centering.py
"""
import sys

import numpy as np

from pyemaps import StackImage, fit_window
from pyemaps.fileutils import sample_data

SCAN_SHAPE = (30, 30)       # scan rows and columns
BEAM = (263.0, 263.0)       # a circle about here, of radius 25 pixels, holds the central beam
PATTERN = 465               # the pattern shown with and without its neighbors


def one_pattern(scan, p):
    """Pattern p of a scan: the average of a group of one."""
    labels = np.full(SCAN_SHAPE[0] * SCAN_SHAPE[1], -1)
    labels[p] = 0
    return scan.averageByLabel(labels)[0][0]


def centering(image_file):
    """The beam's positions, the plane fitted to them, and the centered and averaged scans."""
    scan = StackImage.from_file(image_file, scan_shape=SCAN_SHAPE)
    centers = scan.findBeamCenters(BEAM, 25, rmax=10)          # (900, 2): column, row

    # a plane, center = c0 + c1 * scan column + c2 * scan row, fitted to the beams found
    rows, cols = np.mgrid[0:SCAN_SHAPE[0], 0:SCAN_SHAPE[1]]
    a = np.column_stack([np.ones(rows.size), cols.ravel(), rows.ravel()])
    found = ~np.isnan(centers[:, 0])
    plane = a @ np.linalg.lstsq(a[found], centers[found], rcond=None)[0]
    target = plane.mean(axis=0)                                 # where every beam goes
    centered = scan.shiftPatterns(target - plane)
    smoothed = centered.averageNeighbors(3)

    center = tuple(float(v) for v in target)
    single = one_pattern(centered, PATTERN)
    averaged = one_pattern(smoothed, PATTERN)
    print(f'Beam centers: columns {np.nanmin(centers[:, 0]):.1f} to '
          f'{np.nanmax(centers[:, 0]):.1f}, rows {np.nanmin(centers[:, 1]):.1f} to '
          f'{np.nanmax(centers[:, 1]):.1f}; moved to ({center[0]:.2f}, {center[1]:.2f})')
    return centers, plane, single, averaged


def show(centers, plane, single, averaged):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 3, figsize=(15, 9), layout='constrained')
    for k, name in enumerate(('column', 'row')):
        im = ax[0, k].imshow(centers[:, k].reshape(SCAN_SHAPE), cmap='viridis')
        ax[0, k].set_title(f'Central beam: {name} (pixels)')
        fig.colorbar(im, ax=ax[0, k], shrink=0.8)
    off = np.hypot(*(centers - plane).T).reshape(SCAN_SHAPE)
    im = ax[0, 2].imshow(off, cmap='magma')
    ax[0, 2].set_title('Distance from the fitted plane (pixels)')
    fig.colorbar(im, ax=ax[0, 2], shrink=0.8)
    for a in ax[0]:
        a.set_xlabel('scan column')
        a.set_ylabel('scan row')
    shift = np.hypot(*(plane - plane.mean(axis=0)).T).reshape(SCAN_SHAPE)
    im = ax[1, 0].imshow(shift, cmap='viridis')
    ax[1, 0].set_title('Shift from the plane (pixels)')
    ax[1, 0].set_xlabel('scan column')
    ax[1, 0].set_ylabel('scan row')
    fig.colorbar(im, ax=ax[1, 0], shrink=0.8)
    vmax = np.percentile(single, 99.5)
    for a, img, title in ((ax[1, 1], single, f'Pattern {PATTERN}'),
                          (ax[1, 2], averaged, f'Pattern {PATTERN}, 3 x 3 neighbor average')):
        a.imshow(np.clip(img, 0, None) ** 0.5, cmap='gray', vmax=vmax ** 0.5)
        a.set_title(title + ' (square root)')
        a.set_xticks([])
        a.set_yticks([])
    fit_window(fig, title='pyEMAPS - Centering a 4D-STEM scan')
    plt.show()


def main():
    try:
        image_file = sample_data('adftest900.im3')
    except FileNotFoundError as e:
        print(e)
        sys.exit(1)
    show(*centering(image_file))


if __name__ == '__main__':
    main()
