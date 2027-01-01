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

"""Fluctuation electron microscopy (FEM) of a 4D-STEM scan.

FEM measures medium-range order, order over 1 to 3 nm that the average pattern can't show,
from the speckle in rings of the diffraction patterns: the normalized variance of the intensity
in each ring, V(k) = <I^2> / <I>^2 - 1. See M. M. J. Treacy and J. M. Gibson, Acta
Crystallographica A 52 (1996) 212-220, and P. M. Voyles and D. A. Muller, Ultramicroscopy 93
(2002) 147-159.

This sample uses adftest900.im3, a 30 x 30 scan of a nanocrystalline gold film, and shows:

1. the scan's fluctuation spectrum: the variance of each ring, averaged over the scan, with the
   rings' mean intensity;
2. a map of the variance in the ring that varies most: where that order is;
3. where in the patterns the map's contrast comes from: the correlation of the map with each
   detector pixel across the scan, which lights up the reflections that make it bright.

The patterns are centered first, by a plane fitted to the central beam's position, as the
centering.py sample does.

adftest900.im3 (472 MB) is too large for the pyEMAPS package; it is on Zenodo:
https://zenodo.org/records/14028793/files/adftest900.im3?download=1
The first time the sample runs, it offers to download it, checks it against the Zenodo record,
and says where it saved it (see pyemaps.fileutils.sample_data_folder). You can also save it
there, or next to this script, yourself.

It needs an activated pyEMAPS license; see the License page of the pyEMAPS documentation.
Contact support@emlabsoftware.com for license information.

Run it with:

    python fem.py
"""
import sys

import numpy as np

from pyemaps import StackImage, fit_window
from pyemaps.fileutils import sample_data

SCAN_SHAPE = (30, 30)       # scan rows and columns
BEAM = (263.0, 263.0)       # a circle about here, of radius 25 pixels, holds the central beam
WIDTH = 2                   # each ring's width, in pixels
RING = 8                    # the mapped ring's width, in pixels


def center_by_plane(scan):
    """The scan with its descan undone: each pattern shifted by a plane fitted to the central
    beam's position across the scan (see centering.py), and where the beam is now."""
    centers = scan.findBeamCenters(BEAM, 25, rmax=10)
    rows, cols = np.mgrid[0:SCAN_SHAPE[0], 0:SCAN_SHAPE[1]]
    a = np.column_stack([np.ones(rows.size), cols.ravel(), rows.ravel()])
    found = ~np.isnan(centers[:, 0])
    plane = a @ np.linalg.lstsq(a[found], centers[found], rcond=None)[0]
    target = plane.mean(axis=0)
    return scan.shiftPatterns(target - plane), (float(target[0]), float(target[1]))


def fem(image_file):
    """The fluctuation spectrum, the map of its strongest ring, and that map's pixel correlation."""
    scan = StackImage.from_file(image_file, scan_shape=SCAN_SHAPE)
    centered, center = center_by_plane(scan)
    # band leaves out the pixels near the center's row and column, where the detector streaks
    radii, variance, mean = centered.fluctuationSpectrum(center, width=WIDTH, rmin=10,
                                                         rmax=200, band=3.0)
    past_beam = radii >= 30                                     # past the central beam's tail
    peak = int(radii[past_beam][np.nanargmax(variance[past_beam])])
    vmap = centered.fluctuationImage(center, peak, peak + RING, band=3.0)
    cmap = centered.pixelCorrelation(vmap)
    print(f'The variance peaks in the ring at {peak} to {peak + WIDTH} pixels; mapped '
          f'{peak} to {peak + RING}')
    return radii, variance, mean, peak, vmap, cmap


def show(radii, variance, mean, peak, vmap, cmap):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(1, 3, figsize=(16, 5), layout='constrained')
    ax[0].plot(radii, variance, color='C0')
    ax[0].axvspan(peak, peak + RING, color='C3', alpha=0.2, label=f'mapped: {peak}-{peak + RING} px')
    ax[0].set_xlabel('ring radius (pixels)')
    ax[0].set_ylabel('V(k), mean over the scan')
    ax[0].set_title('Fluctuation spectrum (grey: mean intensity, log)')
    ax[0].legend(loc='upper right')
    twin = ax[0].twinx()
    twin.plot(radii, mean, color='0.6', lw=1)
    twin.set_yscale('log')
    twin.set_yticks([])
    twin.minorticks_off()
    im = ax[1].imshow(vmap, cmap='magma')
    ax[1].set_title(f'Variance in the ring {peak}-{peak + RING} px')
    ax[1].set_xlabel('scan column')
    ax[1].set_ylabel('scan row')
    fig.colorbar(im, ax=ax[1], shrink=0.8)
    im = ax[2].imshow(cmap, cmap='RdBu_r', vmin=-0.5, vmax=0.5)
    ax[2].set_title('Where its contrast comes from (pixel correlation)')
    ax[2].set_xticks([])
    ax[2].set_yticks([])
    fig.colorbar(im, ax=ax[2], shrink=0.8)
    fit_window(fig, title='pyEMAPS - Fluctuation electron microscopy')
    plt.show()


def main():
    try:
        image_file = sample_data('adftest900.im3')
    except FileNotFoundError as e:
        print(e)
        sys.exit(1)
    show(*fem(image_file))


if __name__ == '__main__':
    main()
