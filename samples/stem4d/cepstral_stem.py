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

"""Cepstral STEM images from an experimental 4D-STEM scan.

Cepstral STEM, J. M. Zuo's method, takes the cepstrum of every diffraction pattern of a scan:
the Fourier transform of the pattern's logarithm, whose peaks sit at interatomic distances.
The differential cepstrum, against the scan's average pattern, keeps what differs from the
average structure, such as lattice distortions. Virtual detectors on the cepstra then make
images of them. See Y.-T. Shao et al., "Cepstral scanning transmission electron microscopy
imaging of severe lattice distortions", Ultramicroscopy (2021) 113252.

This sample uses adftest900.im3, a 30 x 30 scan of a nanocrystalline gold film, and shows:

1. the scan's average pattern;
2. the mean of its power cepstra, with rings at the interatomic distances;
3. a Cepstral annular dark field image: the differential cepstra integrated over a ring of
   cepstral radii, in which the grain boundaries show.

adftest900.im3 (472 MB) is too large for the pyEMAPS package; it is on Zenodo:
https://zenodo.org/records/14028793/files/adftest900.im3?download=1
The first time the sample runs, it offers to download it, checks it against the Zenodo record,
and says where it saved it (see pyemaps.fileutils.sample_data_folder). You can also save it
there, or next to this script, yourself.

It needs an activated pyEMAPS license; see the License page of the pyEMAPS documentation.
Contact support@emlabsoftware.com for license information.

Run it with:

    python cepstral_stem.py
"""
import sys

import numpy as np

from pyemaps import EM_INT, StackImage, XDPImageError, fit_window
from pyemaps.fileutils import sample_data

SCAN_SHAPE = (30, 30)       # scan rows and columns
SIZE = 256                  # the cepstra's side, in pixels; their origin is at (128, 128)
RING = (10.0, 40.0)         # the Cepstral ADF detector's inner and outer radius, in pixels


def cepstral_stem(image_file):
    """The average pattern, the mean power cepstrum and a Cepstral ADF image."""
    scan = StackImage(image_file, ndtype=EM_INT)
    average = scan.averagePattern()
    power = scan.cepstrum('power', size=SIZE)                   # 900 x 256 x 256
    differential = scan.cepstrum('differential', size=SIZE)     # against the average pattern

    # the differential cepstra as a scan of their own, for a virtual detector on them
    cepstra = StackImage.from_array(differential, scan_shape=SCAN_SHAPE)
    ret, adf = cepstra.generateBDF(center=(SIZE / 2, SIZE / 2), rads=RING)
    if ret != 0:
        raise XDPImageError('The Cepstral ADF image failed')
    return average, power.mean(axis=0), np.array(adf, dtype=float).reshape(SCAN_SHAPE)


def show(average, mean_power, adf):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle

    fig, ax = plt.subplots(1, 3, figsize=(15, 5.2), layout='constrained')
    ax[0].imshow(np.log(np.maximum(average, 1.0)), cmap='gray')
    ax[0].set_title('Average pattern (log)')
    ax[1].imshow(np.log(mean_power), cmap='inferno')
    for r in RING:
        ax[1].add_patch(Circle((SIZE / 2, SIZE / 2), r, fill=False, color='cyan', lw=1))
    ax[1].set_title('Mean power cepstrum (log), and the detector')
    ax[2].imshow(adf, cmap='gray')
    ax[2].set_title(f'Cepstral ADF image, radii {RING[0]:g}-{RING[1]:g} px')
    for a in ax:
        a.set_xticks([])
        a.set_yticks([])
    fit_window(fig, title='pyEMAPS - Cepstral STEM')
    plt.show()


def main():
    try:
        image_file = sample_data('adftest900.im3')
    except FileNotFoundError as e:
        print(e)
        sys.exit(1)
    show(*cepstral_stem(image_file))


if __name__ == '__main__':
    main()
