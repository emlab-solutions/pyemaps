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


"""Principal component analysis (PCA) of a 4D-STEM scan.

PCA finds the patterns along which a scan's patterns vary most, the components, and how much of
each every pattern holds, its scores. A component's scores across the scan map where it is: in
a polycrystalline film, the grains whose reflections it holds. The first few components hold
most of the structure and the rest mostly noise, so the patterns rebuilt from the first few
keep the structure and leave much of the noise out.

This sample uses adftest900.im3, a 30 x 30 scan of a nanocrystalline gold film, and shows:

1. how much of the variance each component explains;
2. the first three components and their score maps, and the three maps together in color;
3. one pattern as recorded, and rebuilt from the first eight components.

The values are scaled for counting noise first (poisson=True), so that the components follow
the reflections rather than the brightest pixels, and the central beam is left out with a mask.

adftest900.im3 (472 MB) is too large for the pyEMAPS package; it is on Zenodo:
https://zenodo.org/records/14028793/files/adftest900.im3?download=1
The first time the sample runs, it offers to download it, checks it against the Zenodo record,
and says where it saved it (see pyemaps.fileutils.sample_data_folder). You can also save it
there, or next to this script, yourself.

It needs an activated pyEMAPS license; see the License page of the pyEMAPS documentation.
Contact support@emlabsoftware.com for license information.

Run it with:

    python pca_map.py
"""
import sys

import numpy as np

from pyemaps import StackImage, fit_window
from pyemaps.fileutils import sample_data

SCAN_SHAPE = (30, 30)       # scan rows and columns
BEAM = (263.0, 263.0)       # the central beam, left out within BEAM_RADIUS pixels
BEAM_RADIUS = 20
COMPONENTS = 8              # components found, and used to rebuild the pattern
PATTERN = 465               # the pattern shown as recorded and rebuilt
HALF = 160                  # the patterns are shown within HALF pixels of the beam


def one_pattern(scan, p):
    """Pattern p of a scan: the average of a group of one."""
    labels = np.full(SCAN_SHAPE[0] * SCAN_SHAPE[1], -1)
    labels[p] = 0
    return scan.averageByLabel(labels)[0][0]


def pca(image_file):
    """The analysis, the pattern as recorded and the mask."""
    scan = StackImage.from_file(image_file, scan_shape=SCAN_SHAPE)
    yy, xx = np.indices(scan.averagePattern().shape)
    mask = np.hypot(xx - BEAM[0], yy - BEAM[1]) > BEAM_RADIUS
    result = scan.pca(COMPONENTS, mask=mask, poisson=True)
    print(result)
    print(f'The first {COMPONENTS} components explain '
          f'{100 * result.explained.sum():.1f}% of the variance')
    return result, one_pattern(scan, PATTERN), mask


def show(result, raw, mask):
    import matplotlib.pyplot as plt

    c0, r0 = int(BEAM[0]), int(BEAM[1])
    window = (slice(r0 - HALF, r0 + HALF), slice(c0 - HALF, c0 + HALF))
    extent = (c0 - HALF - 0.5, c0 + HALF - 0.5, r0 + HALF - 0.5, r0 - HALF - 0.5)

    fig, ax = plt.subplots(2, 5, figsize=(20, 8.5), layout='constrained')
    n = np.arange(1, COMPONENTS + 1)
    ax[0, 0].bar(n, 100 * result.explained, color='C0')
    ax[0, 0].set_xlabel('component')
    ax[0, 0].set_ylabel('variance explained (%)')
    ax[0, 0].set_xticks(n)
    ax[0, 0].set_title('Variance explained')

    for c in range(3):
        comp = result.components[c][window]
        lim = np.nanmax(np.abs(comp))
        ax[0, c + 1].imshow(comp, cmap='RdBu_r', vmin=-lim, vmax=lim, extent=extent)
        ax[0, c + 1].set_title(f'Component {c + 1} ({100 * result.explained[c]:.1f}%)')
        s = result.scores[c]
        lim = np.abs(s).max()
        im = ax[1, c + 1].imshow(s, cmap='RdBu_r', vmin=-lim, vmax=lim)
        ax[1, c + 1].set_title(f'Component {c + 1} scores')
        ax[1, c + 1].set_xlabel('scan column')
        fig.colorbar(im, ax=ax[1, c + 1], shrink=0.8)

    # the three score maps as red, green and blue, each from 0 to its 99th percentile
    rgb = np.stack([np.clip(result.scores[c] / np.percentile(result.scores[c], 99), 0, 1)
                    for c in range(3)], axis=-1)
    ax[1, 0].imshow(rgb)
    ax[1, 0].set_title('Scores 1, 2, 3 as red, green, blue')
    ax[1, 0].set_xlabel('scan column')
    ax[1, 0].set_ylabel('scan row')

    rebuilt = result.reconstruct(COMPONENTS, patterns=PATTERN)
    shown = np.where(mask, raw, np.nan)[window]
    hi = np.log1p(np.nanpercentile(shown, 99.9))
    for a, img, title in ((ax[0, 4], shown, f'Pattern {PATTERN} as recorded'),
                          (ax[1, 4], rebuilt[window],
                           f'Pattern {PATTERN} from {COMPONENTS} components')):
        a.imshow(np.log1p(np.clip(img, 0, None)), cmap='gray', vmin=0, vmax=hi, extent=extent)
        a.set_title(title + ' (log)')
    for a in (*ax[0, 1:], ax[1, 4]):
        a.set_xticks([])
        a.set_yticks([])
    fit_window(fig, title='pyEMAPS - Principal component analysis')
    plt.show()


def main():
    try:
        image_file = sample_data('adftest900.im3')
    except FileNotFoundError as e:
        print(e)
        sys.exit(1)
    show(*pca(image_file))


if __name__ == '__main__':
    main()
