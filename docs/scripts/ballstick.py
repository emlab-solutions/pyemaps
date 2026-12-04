# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
Ball-and-stick drawings of crystal structures from pyEMAPS's generateMxtal output, for the docs:
atoms in Jmol's colours, bonds between atoms closer than their covalent radii allow, drawn back to
front with matplotlib on a white background. Used by crystal_figures.py and card_thumbnails.py.
"""
import numpy as np
from matplotlib.patches import Circle

# Jmol's element colours, and covalent radii in Å (bonds) and drawing radii in Å (balls)
COLOR = {'H': '#FFFFFF', 'C': '#909090', 'N': '#3050F8', 'O': '#FF0D0D', 'SI': '#F0C8A0',
         'S': '#FFFF30', 'P': '#FF8000', 'F': '#90E050', 'CL': '#1FF01F'}
RCOV = {'H': 0.31, 'C': 0.76, 'N': 0.71, 'O': 0.66, 'SI': 1.11, 'S': 1.05, 'P': 1.07,
        'F': 0.57, 'CL': 1.02}
RDRAW = {'H': 0.22, 'C': 0.38, 'N': 0.36, 'O': 0.35, 'SI': 0.55}
BOND_TOL = 1.15         # bonded if closer than BOND_TOL x the sum of the covalent radii


def element(symbol):
    """The element of a generateMxtal atom symbol, e.g. 'SI  ' -> 'SI', 'C1' -> 'C'."""
    s = ''.join(ch for ch in symbol if ch.isalpha()).upper()
    return s if s in RCOV else s[:1]


def atoms(xtal):
    """Elements and Cartesian positions (Å) of a generateMxtal result."""
    return ([element(a.symb) for a in xtal.acoordList],
            np.array([a.coord for a in xtal.acoordList], dtype=float))


def bonds(elems, xyz):
    """Index pairs of the bonded atoms."""
    r = np.array([RCOV.get(e, 0.8) for e in elems])
    pairs = []
    for i in range(len(xyz)):
        d = np.linalg.norm(xyz[i + 1:] - xyz[i], axis=1)
        for j in np.nonzero((d < BOND_TOL * (r[i] + r[i + 1:])) & (d > 0.4))[0] + i + 1:
            pairs.append((i, int(j)))
    return pairs


def whole_molecules(crystal, cellbox, xz):
    """
    The molecules of a generateMxtal block, completed where the cell edges cut them: the bonded
    groups of a block one cell larger on every side, kept when at least half of their atoms are
    in the block itself. Returns (elements, positions, number of molecules, atoms per molecule).
    """
    import io
    from contextlib import redirect_stdout
    (x0, y0, z0), (x1, y1, z1) = cellbox
    with redirect_stdout(io.StringIO()):
        inner = crystal.generateMxtal(cellbox=cellbox, xz=xz)
        outer = crystal.generateMxtal(cellbox=[[x0 - 1, y0 - 1, z0 - 1], [x1 + 1, y1 + 1, z1 + 1]],
                                      xz=xz)
    _, a_xyz = atoms(inner)
    elems, xyz = atoms(outer)
    parent = list(range(len(xyz)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in bonds(elems, xyz):
        parent[find(i)] = find(j)
    roots = np.array([find(i) for i in range(len(xyz))])
    inside = np.min(np.linalg.norm(xyz[:, None] - a_xyz[None], axis=2), axis=1) < 0.01
    groups = {r: np.nonzero(roots == r)[0] for r in set(roots)}
    sizes = [len(g) for g in groups.values()]
    # the molecule is the group size holding the most atoms; fragments at the edges are smaller
    size = max(set(sizes), key=lambda n: n * sizes.count(n))
    keep = np.zeros(len(xyz), bool)
    count = 0
    for g in groups.values():
        if len(g) == size and 2 * inside[g].sum() >= size:
            keep[g] = True
            count += 1
    return [e for e, k in zip(elems, keep) if k], xyz[keep], count, size


def view_rotation(direction, up=(0, 0, 1)):
    """Rotation that turns Cartesian *direction* towards the viewer (+z), with *up* upwards."""
    z = np.asarray(direction, float)
    z /= np.linalg.norm(z)
    y = np.asarray(up, float) - np.dot(up, z) * z
    if np.linalg.norm(y) < 1e-6:
        y = np.array([0.0, 1.0, 0.0]) - z[1] * z
    y /= np.linalg.norm(y)
    return np.array([np.cross(y, z), y, z])


def draw(ax, elems, xyz, tilt=(12, -8), ball=1.0, bond_width=2.0, view=None):
    """
    Draw atoms *elems* at *xyz* on *ax*, viewed down z, or down the Cartesian direction *view*
    (a 3 x 3 rotation from view_rotation), after tilting by *tilt* degrees about x then y.
    *ball* scales the balls, *bond_width* is the bonds' width in points.
    """
    if view is not None:
        xyz = xyz @ np.asarray(view).T
    a, b = np.radians(tilt)
    rx = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    ry = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    p = xyz @ (ry @ rx).T
    items = [(p[i, 2], 'atom', i) for i in range(len(p))]
    items += [((p[i, 2] + p[j, 2]) / 2 - 0.01, 'bond', (i, j)) for i, j in bonds(elems, xyz)]
    for _, kind, it in sorted(items, key=lambda t: t[0]):
        if kind == 'bond':
            i, j = it
            mid = (p[i, :2] + p[j, :2]) / 2
            for k in (i, j):        # each half in its atom's colour, with a dark outline
                xs, ys = [p[k, 0], mid[0]], [p[k, 1], mid[1]]
                ax.plot(xs, ys, color='#303030', lw=bond_width * 1.6, solid_capstyle='round',
                        zorder=1)
                ax.plot(xs, ys, color=COLOR.get(elems[k], '#FF1493'), lw=bond_width,
                        solid_capstyle='round', zorder=1)
        else:
            e = elems[it]
            r = RDRAW.get(e, 0.4) * ball
            ax.add_patch(Circle(p[it, :2], r, facecolor=COLOR.get(e, '#FF1493'),
                                edgecolor='#202020', lw=0.8, zorder=2))
            ax.add_patch(Circle(p[it, :2] + r * np.array([-0.3, 0.3]), r * 0.28, facecolor='white',
                                alpha=0.55, edgecolor='none', zorder=2))
    ax.set_aspect('equal')
    ax.autoscale_view()
    ax.axis('off')
    return p
