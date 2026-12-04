# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
Make the crystal-structure figures of the Crystals guide, drawn as balls and sticks by
ballstick.py from pyEMAPS's own generateMxtal output, on a white background:

    silicon      _static/images/mxtal01.png         Inorganic crystals: the default
                                                     generateMxtal block of Silicon,
                                                     down [110]
    glycine      _static/images/glycine_bloch.png   Organic crystals: the structure and Bloch
    paracetamol  _static/images/paracetamol_bloch.png  images down [001], 500 to 1500 Å thick

The organic crystals are read from test/cifdata/organic (COD 2310002 and 2104364). Run it from
anywhere, with emaps and this pyemaps installed:

    python docs/scripts/crystal_figures.py              # all of them
    python docs/scripts/crystal_figures.py silicon      # only these
"""
import io
import os
import sys
from contextlib import redirect_stdout

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ballstick                                          # noqa: E402

IMAGES = os.path.normpath(os.path.join(HERE, '..', 'source', '_static', 'images'))
CIFS = os.path.normpath(os.path.join(HERE, '..', '..', 'test', 'cifdata', 'organic'))

# Silicon as the Inorganic crystals page builds it, viewed down [110], slightly tilted: diamond's
# hexagonal channels
SILICON_VIEW = ballstick.view_rotation((1, 1, 0))
SILICON_TILT = (6, -5)


def save(fig, name):
    path = os.path.join(IMAGES, name)
    fig.savefig(path, facecolor='white')
    plt.close(fig)
    print(f'{path}: {os.path.getsize(path) // 1024} KB')


def silicon_atoms():
    """The default generateMxtal block of Silicon (3 x 3 x 3 cells), as the docs example makes."""
    from pyemaps import Crystal
    with redirect_stdout(io.StringIO()):
        mx = Crystal.from_builtin('Silicon').generateMxtal()
    return ballstick.atoms(mx)


def silicon():
    elems, xyz = silicon_atoms()
    fig, ax = plt.subplots(figsize=(7.5, 7.5), dpi=110, facecolor='white')
    ballstick.draw(ax, elems, xyz, tilt=SILICON_TILT, ball=0.8, bond_width=2.6,
                   view=SILICON_VIEW)
    fig.tight_layout(pad=0.6)
    save(fig, 'mxtal01.png')


def molecular(cod, title, name):
    """
    A molecular crystal's structure (whole molecules of a 2 x 2 x 1 block, z along [001]) and its
    Bloch images down [001] at 500, 1000 and 1500 Å, in a 2 x 2 grid. The settings are the Organic
    crystals page's example.
    """
    from pyemaps import Crystal, EMC
    with redirect_stdout(io.StringIO()):
        cr = Crystal.from_cif(os.path.join(CIFS, f'{cod}.cif'))
    # z along [001] and x along b, perpendicular to it, as the Organic crystals example has them
    elems, xyz, _, _ = ballstick.whole_molecules(cr, [[0, 0, 0], [2, 2, 1]],
                                                 [[0, 1, 0], [0, 0, 1]])
    with redirect_stdout(io.StringIO()):
        bi = cr.generateBloch(disk_size=0.04, sample_thickness=(500, 1500, 500),
                              em_controls=EMC(zone=(0, 0, 1), cl=300))

    fig, axs = plt.subplots(2, 2, figsize=(8.0, 8.6), dpi=120, facecolor='white')
    ballstick.draw(axs[0, 0], elems, xyz)
    axs[0, 0].set_title('Structure (generateMxtal), down [001]', fontsize=13)
    for ax, (emc, img) in zip(axs.flat[1:], bi):
        im = np.asarray(img, dtype=float)
        if im.max() > 0:
            im = im / im.max()
        ax.imshow(np.sqrt(im), cmap='gray', origin='lower')
        ax.set_title(f'Bloch [001], {emc.simc.sth:.0f} Å thick', fontsize=13)
        ax.axis('off')
    fig.suptitle(f'{title} (COD {cod})', fontsize=15, y=0.985)
    fig.tight_layout(rect=(0, 0, 1, 0.95), h_pad=2.5)
    save(fig, name)


SUBJECTS = {
    'silicon': silicon,
    'glycine': lambda: molecular('2310002', 'α-Glycine, P2₁/n', 'glycine_bloch.png'),
    'paracetamol': lambda: molecular('2104364', 'Paracetamol form I, P2₁/n',
                                     'paracetamol_bloch.png'),
}

if __name__ == '__main__':          # Bloch runs in worker processes on Windows
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    for n in sys.argv[1:] or list(SUBJECTS):
        SUBJECTS[n]()
