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

"""Fitting the rings of a 4D-STEM scan, and correcting the lenses' distortion.

The projector lenses distort diffraction patterns: a ring that should be a circle comes out as
an ellipse, a few percent longer one way than the other. fit_rings, and StackImage.fitRings for
a scan's average pattern, find each ring along 360 rays from the center and fit them all
together: one center, and each ring's radius and its 2-fold (elliptical) and 3-fold terms.
radial_profile and StackImage.radialProfiles then correct each pixel's radius for them.

This sample uses adftest900.im3, a 30 x 30 scan of a nanocrystalline gold film, and shows:

1. the average pattern, with the peaks found along each ray and the fitted rings;
2. each ring's radius against the angle: the 2-fold wave is the ellipticity;
3. the average pattern's radial profile, about the center only and corrected;
4. the corrected radial profile of every pattern of the scan.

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

    python ring_fit.py
"""
import sys

import numpy as np

from pyemaps import StackImage, fit_window, radial_profile
from pyemaps.fileutils import sample_data

SCAN_SHAPE = (30, 30)       # scan rows and columns
BEAM = (263.0, 263.0)       # a circle about here, of radius 25 pixels, holds the central beam
RINGS = [(64, 8), (113, 7), (171, 8)]   # each ring's radius, and the window either side of it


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


def ring_fit(image_file):
    """The fit, the average pattern, its profiles and every pattern's corrected profile."""
    scan = StackImage.from_file(image_file, scan_shape=SCAN_SHAPE)
    centered, center = center_by_plane(scan)
    fit = centered.fitRings(center, RINGS)
    print(fit)
    for k, R in enumerate(fit.radii):
        print(f'  ring {R:6.1f} px: ellipticity {100 * fit.ellipticity[k]:.2f}% at '
              f'{fit.ellipse_angle[k]:5.1f} deg, found along {fit.npeaks[k]} rays, rms '
              f'{fit.rms[k]:.2f} px')
    average = centered.averagePattern()
    plain = radial_profile(average, center=fit.center)[1]
    corrected = radial_profile(average, fit=fit)[1]
    profiles = centered.radialProfiles(fit=fit)[1]              # (900, radii)
    return fit, average, plain, corrected, profiles


def show(fit, average, plain, corrected, profiles):
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(2, 2, figsize=(13, 10.5), layout='constrained')
    lo, hi = np.percentile(average, [1, 99.7])
    ax[0, 0].imshow(average, cmap='gray', vmin=lo, vmax=hi)
    for k in range(len(fit.radii)):
        ax[0, 0].plot(*fit.peaks[k].T, '.', ms=1.5, color=f'C{k}')
        ax[0, 0].plot(*fit.ring(k).T, lw=0.8, color='w')
    ax[0, 0].plot(*fit.center, '+', color='r', ms=10)
    ax[0, 0].set_title('Average pattern: peaks found (dots) and the fitted rings')
    angles = np.arange(361.0)
    for k, R in enumerate(fit.radii):
        found = ~np.isnan(fit.peaks[k][:, 0])
        r = np.hypot(*(fit.peaks[k][found] - fit.center).T)
        ax[0, 1].plot(np.arange(360.0)[found], r / R - 1, '.', ms=2, color=f'C{k}',
                      label=f'ring {R:.1f} px: {100 * fit.ellipticity[k]:.2f}%')
        model = np.hypot(*(fit.ring(k, angles) - fit.center).T)
        ax[0, 1].plot(angles, model / R - 1, color=f'C{k}', lw=1.2)
    ax[0, 1].set_xlabel('angle (degrees, counterclockwise from +column)')
    ax[0, 1].set_ylabel('r / R - 1')
    ax[0, 1].set_title('Each ring\'s radius against angle, and the fit')
    ax[0, 1].legend(fontsize=8)
    r = np.arange(len(plain))
    ax[1, 0].plot(r, plain, color='0.5', label='about the center only')
    ax[1, 0].plot(r, corrected, color='C3', label='corrected for the distortion')
    ax[1, 0].set_yscale('log')
    ax[1, 0].set_xlim(30, 200)
    ax[1, 0].set_ylim(np.nanmin(corrected[30:200]) * 0.8, np.nanmax(corrected[30:200]) * 1.3)
    ax[1, 0].set_xlabel('radius (pixels)')
    ax[1, 0].set_title('Average pattern: radial profile')
    ax[1, 0].legend()
    part = profiles[:, 30:200]
    im = ax[1, 1].imshow(part.T, aspect='auto', cmap='viridis', vmax=np.nanpercentile(part, 99),
                         extent=(-0.5, len(profiles) - 0.5, 199.5, 29.5))
    ax[1, 1].set_xlabel('pattern')
    ax[1, 1].set_ylabel('radius (pixels)')
    ax[1, 1].set_title('Corrected radial profile of each pattern')
    fig.colorbar(im, ax=ax[1, 1], shrink=0.8)
    fit_window(fig, title='pyEMAPS - Ring fit and distortion correction')
    plt.show()


def main():
    try:
        image_file = sample_data('adftest900.im3')
    except FileNotFoundError as e:
        print(e)
        sys.exit(1)
    show(*ring_fit(image_file))


if __name__ == '__main__':
    main()
