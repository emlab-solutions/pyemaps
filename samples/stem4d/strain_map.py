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

"""Strain maps from the diffracted disks of a 4D-STEM scan.

In nanobeam electron diffraction, a convergent probe makes disks in each pattern. The vector g
from the central beam to a diffracted disk measures the lattice: a spacing along g is 1 / |g|,
so its strain against a reference region is |g_ref| / |g| - 1, and g's rotation is the
lattice's. StackImage.gVectorMaps finds the two disks in every pattern and maps g.

This sample makes its own scan, 24 x 24 patterns of 256 x 256 pixels with Poisson noise, so the
true strain is known, and nothing needs downloading:

- a strained inclusion in the middle, up to +2% along g;
- a lattice rotation from -1.5 to +1.5 degrees across the scan;
- the central beam drifting by a few pixels across the scan, as the descan does.

It shows the average pattern with the boxes searched for the two disks, and the measured strain
and rotation beside the true ones. The beam's drift doesn't show in the maps, because g is
measured from the beam in each pattern.

It needs an activated pyEMAPS license; see the License page of the pyEMAPS documentation.
Contact support@emlabsoftware.com for license information.

Run it with:

    python strain_map.py
"""
import numpy as np

from pyemaps import StackImage, fit_window

SCAN_SHAPE = (24, 24)       # scan rows and columns
SIZE = 256                  # pattern side, pixels
G0 = (60.0, -25.0)          # the unstrained g, (column, row) in pixels
G2 = (20.0, 55.0)           # a second reflection, for a realistic pattern
ORIGIN = ((128.0, 128.0), 17)   # the central beam: (column, row) and the search box's half side
DISK = ((188.0, 103.0), 17)     # the diffracted disk at the beam plus G0


def make_scan(seed=5):
    """A synthetic scan with a known strain and rotation: the scan and the true g vectors."""
    rng = np.random.default_rng(seed)
    rows, cols = np.mgrid[0:SCAN_SHAPE[0], 0:SCAN_SHAPE[1]]
    mid = (SCAN_SHAPE[0] / 2, SCAN_SHAPE[1] / 2)
    strain = 0.02 * np.exp(-((rows - mid[0]) ** 2 + (cols - mid[1]) ** 2) / (2 * 4.0 ** 2))
    rotation = np.radians(1.5) * (cols - (SCAN_SHAPE[1] - 1) / 2) / ((SCAN_SHAPE[1] - 1) / 2)
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]

    def disk(c, r, radius, height):
        return height * np.clip(radius + 0.5 - np.hypot(xx - c, yy - r), 0, 1)

    n = SCAN_SHAPE[0] * SCAN_SHAPE[1]
    patterns = np.empty((n, SIZE, SIZE), np.float32)
    true_g = np.empty((n, 2))
    for p in range(n):
        i, j = divmod(p, SCAN_SHAPE[1])
        beam = np.array([128 + 3 * np.sin(j / 4), 128 + 2 * np.cos(i / 5)])   # descan drift
        s, a = strain[i, j], rotation[i, j]
        # a lattice stretched by s and rotated by a: its g vectors shrink and rotate
        m = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) / (1 + s)
        g1, g2 = m @ G0, m @ G2
        true_g[p] = g1
        img = 30 + disk(*beam, 9, 2000)
        for g in (g1, -g1, g2, -g2):
            img += disk(*(beam + g), 7, 500)
        patterns[p] = rng.poisson(img)
    return StackImage.from_array(patterns, scan_shape=SCAN_SHAPE), true_g


def strain_maps():
    """The measured and true strain and rotation, against the scan's top-left corner."""
    scan, true_g = make_scan()
    g, length, angle = scan.gVectorMaps(DISK, ORIGIN)
    corner = (slice(0, 3), slice(0, 3))                      # taken as unstrained
    strain = np.nanmean(length[corner]) / length - 1
    rotation = angle - np.nanmean(angle[corner])
    true_length = np.hypot(*true_g.T).reshape(SCAN_SHAPE)
    true_strain = true_length[corner].mean() / true_length - 1
    true_rotation = np.degrees(np.arctan2(-true_g[:, 1], true_g[:, 0])).reshape(SCAN_SHAPE)
    true_rotation -= true_rotation[corner].mean()
    print(f'Largest error: strain {np.nanmax(np.abs(strain - true_strain)):.4f}, rotation '
          f'{np.nanmax(np.abs(rotation - true_rotation)):.2f} degrees')
    return scan.averagePattern(), strain, true_strain, rotation, true_rotation


def show(average, strain, true_strain, rotation, true_rotation):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 3, figsize=(15, 9.4), layout='constrained')
    ax[0, 0].imshow(np.log1p(np.clip(average, 0, None)), cmap='gray')
    for ((c, r), half), color, name in ((ORIGIN, 'C0', 'origin: central beam'),
                                        (DISK, 'C3', 'diffracted disk')):
        ax[0, 0].add_patch(plt.Rectangle((c - half, r - half), 2 * half, 2 * half, fill=False,
                                         ec=color, lw=2, label=name))
    ax[0, 0].legend(loc='lower left', fontsize=9)
    ax[0, 0].set_title('Average pattern (log), and the boxes searched')
    for k, (data, title) in enumerate(((true_strain, 'True strain along g'),
                                       (strain, 'Measured: |g_ref| / |g| - 1'))):
        im = ax[0, k + 1].imshow(data, cmap='RdBu_r', vmin=-0.022, vmax=0.022)
        ax[0, k + 1].set_title(title)
        fig.colorbar(im, ax=ax[0, k + 1], shrink=0.8)
    for k, (data, title) in enumerate(((true_rotation, 'True lattice rotation (degrees)'),
                                       (rotation, 'Measured rotation of g (degrees)'))):
        im = ax[1, k].imshow(data, cmap='viridis', vmin=0.0, vmax=3.1)
        ax[1, k].set_title(title)
        fig.colorbar(im, ax=ax[1, k], shrink=0.8)
    row = SCAN_SHAPE[0] // 2
    cols = np.arange(SCAN_SHAPE[1])
    ax[1, 2].plot(cols, 100 * true_strain[row], 'k-', lw=2, label='true')
    ax[1, 2].plot(cols, 100 * strain[row], 'C3o', label='measured')
    ax[1, 2].set_xlabel(f'scan column (row {row})')
    ax[1, 2].set_ylabel('strain (%)')
    ax[1, 2].set_title('Profile through the inclusion')
    ax[1, 2].legend()
    for a in list(ax[0, 1:]) + list(ax[1, :2]):
        a.set_xlabel('scan column')
        a.set_ylabel('scan row')
    fit_window(fig, title='pyEMAPS - Strain maps from diffracted disks')
    plt.show()


def main():
    show(*strain_maps())


if __name__ == '__main__':
    main()
