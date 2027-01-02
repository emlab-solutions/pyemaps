# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Checks for pyEMAPS' orientation maps (pyemaps/orientmap.py): the crystal frame, rotation
fitting, Euler angles, inverse pole figure colours, saving and plotting.

    python run_orientmap.py        # any arguments (such as ci_sanity's "-bc all") are ignored

Needs no license; runs in CI. Exits 1 if any check fails. Mapping real scans needs a full
build and is checked by run_stem4d.py.
'''
import os
import sys
import tempfile

import numpy as np

RESULTS = []
RNG = np.random.default_rng(20261118)


def check(name, fn):
    try:
        out = fn()
        RESULTS.append((name, True, out or ''))
    except AssertionError as e:
        RESULTS.append((name, False, str(e) or 'assertion failed'))
    except Exception as e:
        RESULTS.append((name, False, f'{type(e).__name__}: {e}'))


def metric(a, b, c, al, be, ga):
    al, be, ga = np.radians([al, be, ga])
    return np.array([[a * a, a * b * np.cos(ga), a * c * np.cos(be)],
                     [a * b * np.cos(ga), b * b, b * c * np.cos(al)],
                     [a * c * np.cos(be), b * c * np.cos(al), c * c]])


def random_rotation():
    q = RNG.normal(size=4)
    w, x, y, z = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def with_beam(b):
    '''An orientation matrix whose beam direction (crystal frame) is *b*.'''
    b = np.asarray(b, float) / np.linalg.norm(b)
    x = np.cross(b, [0.3, 0.5, 0.8])
    x /= np.linalg.norm(x)
    return np.array([x, np.cross(b, x), b])


CUBIC = dict(basis=np.eye(3) * 4.0493, corners=[[0, 0, 1], [1, 1, 1], [0, 1, 1]])


def make_map(orients, status=None, rindex=None, nindexed=None, **kw):
    from pyemaps.orientmap import OrientationMap
    n = len(orients)
    args = dict(CUBIC)
    args.update(kw)
    return OrientationMap((1, n),
                          status=np.zeros(n) if status is None else status,
                          dp=np.arange(n), rotation=np.zeros(n), correlation=np.ones(n),
                          map_peak=np.ones(n),
                          rindex=np.full(n, 20.0) if rindex is None else rindex,
                          npeaks=np.full(n, 10),
                          nindexed=np.full(n, 8) if nindexed is None else nindexed,
                          orientation=np.array(orients), **args)


def c_basis():
    from pyemaps.orientmap import direct_basis, reciprocal_basis
    for cell in [(4.0493, 4.0493, 4.0493, 90, 90, 90), (3.25, 3.25, 5.21, 90, 90, 120),
                 (5.1, 6.3, 7.7, 81, 97, 103)]:
        G = metric(*cell)
        A = direct_basis(G)
        assert np.allclose(A @ A.T, G), f'{cell}: A A^T != G'
        assert abs(A[0, 1]) < 1e-12 and abs(A[0, 2]) < 1e-12 and abs(A[1, 2]) < 1e-12, 'a along x, b in xy'
        B = reciprocal_basis(A)
        assert np.allclose(A @ B.T, np.eye(3)), 'reciprocal basis'
    return 'cubic, hexagonal and triclinic cells'


def c_fit_rotation():
    from pyemaps.orientmap import fit_rotation
    worst = 0.0
    for _ in range(20):
        R = random_rotation()
        # coplanar points, as in a zero-order Laue zone pattern
        P = np.c_[RNG.normal(size=(6, 2)), np.zeros(6)] @ random_rotation().T
        R2 = fit_rotation(P, P @ R.T)
        assert np.isclose(np.linalg.det(R2), 1.0), 'not a proper rotation'
        worst = max(worst, np.abs(P @ R2.T - P @ R.T).max())
    assert worst < 1e-9, f'worst residual {worst}'
    return f'20 random rotations of coplanar points, worst residual {worst:.1e}'


def c_image_rotation():
    from pyemaps.orientmap import image_rotation
    # stem4d (DFPgaussian): column = x cos a + y sin a, row = -x sin a + y cos a
    x, y, a = 0.3, -0.7, 37.0
    c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
    v = image_rotation(a) @ [x, y, 0.0]
    assert np.allclose(v[:2], [x * c + y * s, -x * s + y * c])
    return 'matches the stem4d pattern rotation'


def c_orientation():
    '''
    The orientation of a match, and of a mirror image match, against the physics: the spots its
    crystal shows, worked out here from the Ewald sphere for electrons travelling into the image,
    are the spots matched.
    '''
    from pyemaps.orientmap import _DatabaseGeometry
    a, k = 4.0, 1 / 0.0251
    h = np.arange(-6, 7)
    H = np.array(np.meshgrid(h, h, h, indexing='ij')).reshape(3, -1).T
    H = H[np.any(H != 0, axis=1)]

    def excited(d):
        # the reflections near the Ewald sphere for electrons travelling along the unit vector d
        g = H / a
        s = -(2 * k * (g @ d) + (g ** 2).sum(1)) / (2 * k)
        return H[(np.abs(s) < 0.01) & ((g ** 2).sum(1) < 1.5 ** 2)]

    class Database:
        # one pattern as dpgen makes it: electrons travelling against b, drawn along x and y with
        # (x, y, b) right-handed
        def __init__(self, b):
            self.b = np.asarray(b, float) / np.linalg.norm(b)
            x = np.cross(self.b, [0.3, 0.5, 0.8])
            self.x = x / np.linalg.norm(x)
            self.y = np.cross(self.b, self.x)
            self.H = excited(-self.b)
            g = self.H / a
            self.xy = np.c_[g @ self.x, g @ self.y]

        def getDPDBMetric(self, n):
            return 0, (np.eye(3) * a * a).ravel()

        def getDPDBCorners(self, n):
            return 0, np.array([0, 0, 1, 1, 1, 1, 0, 1, 1, 0, 0, 0], float), 3

        def getDPDBPattern(self, i, n):
            out = np.zeros(n)
            r = np.c_[self.H, self.xy, np.ones(len(self.H))].ravel()
            out[:min(n, len(r))] = r[:n]
            return 0, out, len(self.H)

        def getDPDBBeam(self, i):
            return (0, *(self.b * a), 0, 0)

    def same(p, q):
        d = np.linalg.norm(p[:, None] - q[None], axis=2)
        return len(p) == len(q) and d.min(axis=0).max() < 1e-6 and d.min(axis=1).max() < 1e-6

    checked = 0
    for b in ([0.05, 0.02, 1], [0.1, 1.05, 1], [1.1, 1.02, 1], [1, 2.1, 3.05]):
        db = Database(b)
        geo = _DatabaseGeometry(db)
        for angle in (0.0, 73.0, 288.5):
            t = np.radians(angle)
            c, s = np.cos(t), np.sin(t)
            for mirror in (False, True):
                xy = db.xy * [1, -1] if mirror else db.xy
                # the matched spots: turned as stem4d turns them, on the image's columns and rows
                spots = np.c_[xy[:, 0] * c + xy[:, 1] * s, -xy[:, 0] * s + xy[:, 1] * c]
                U = geo.orientation(0, angle, mirror)
                assert np.allclose(U @ U.T, np.eye(3)) and np.linalg.det(U) > 0.99, 'a rotation'
                shown = excited(U[2]) / a @ U.T              # U[2]: the beam in the crystal
                assert same(shown[:, :2], spots), \
                    f'{b}, {angle} degrees, mirror {mirror}: the crystal shows other spots'
                checked += len(spots)
    return f'{checked} spots of tilted patterns, matched as they are and as mirror images'


def c_euler():
    from pyemaps.orientmap import euler_from_matrix, matrix_from_euler
    Us = np.array([random_rotation() for _ in range(200)])
    back = matrix_from_euler(euler_from_matrix(Us))
    assert np.allclose(back, Us, atol=1e-9), 'round trip through Euler angles'
    assert np.allclose(euler_from_matrix(np.eye(3)), 0.0), 'identity'
    # Bunge: g = Rz(phi2) Rx(Phi) Rz(phi1); phi1 = 30 alone turns sample x into crystal (cos30, -sin30)
    g = matrix_from_euler([30.0, 0.0, 0.0]).T
    assert np.allclose(g @ [1, 0, 0], [np.cos(np.radians(30)), -np.sin(np.radians(30)), 0]), 'Bunge convention'
    e = euler_from_matrix(matrix_from_euler([10.0, 0.0, 25.0]))
    assert np.allclose(e, [35.0, 0.0, 0.0]), f'Phi = 0 puts phi1 + phi2 in phi1: {e}'
    return '200 random orientations; identity; Bunge convention; Phi = 0'


def c_ipf_corners():
    m = make_map([with_beam(b) for b in ([0, 0, 1], [0, 1, 1], [1, 1, 1], [0, 0, -1])])
    rgb = m.ipf_colors()[0]
    expect = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0]]
    assert np.allclose(rgb, expect, atol=1e-6), f'corner colours {np.round(rgb, 3).tolist()}'
    # the corners' order in the database doesn't matter
    m2 = make_map([with_beam([0, 1, 1])], corners=[[1, 1, 1], [0, 1, 1], [0, 0, 1]])
    assert np.allclose(m2.ipf_colors()[0, 0], [0, 1, 0]), '[011] green whatever the order'
    mid = make_map([with_beam([1, 2, 6])]).ipf_colors()[0, 0]
    assert mid.max() == 1.0 and (mid > 0.05).all(), f'inside the triangle: a mix, {mid}'
    return '[001] red, [011] green, [111] blue, -[001] red; mixes inside'


def c_ipf_background():
    from pyemaps.orientmap import OM_FEW_PEAKS
    nan = np.full((3, 3), np.nan)
    m = make_map([with_beam([0, 0, 1])] * 3 + [nan],
                 status=[0, 0, 0, OM_FEW_PEAKS], rindex=[20.0, 2.0, 20.0, 0.0],
                 nindexed=[8, 8, 2, 0])
    assert m.reliable().tolist() == [[True, False, False, False]], m.reliable()
    rgb = m.ipf_colors(background=(1, 1, 1))
    assert np.allclose(rgb[0, 1:], 1.0) and np.allclose(rgb[0, 0], [1, 0, 0])
    assert np.isnan(m.euler_angles()[0, 3]).all(), 'not indexed: NaN Euler angles'
    return 'low reliability, too few indexed and unindexed patterns get the background'


def c_explained():
    from pyemaps.orientmap import MIN_INDEXED
    nan = np.nan
    ups = [with_beam([0, 0, 1])] * 5
    m = make_map(ups, explained=[0.95, 0.71, 0.69, nan, 0.95],
                 rindex=[20.0, 20.0, 20.0, 20.0, 2.0], nindexed=np.full(5, 6))
    # off by default
    assert m.reliable().tolist() == [[True, True, True, True, False]], m.reliable()
    assert m.reliable(min_explained=0.7).tolist() == [[True, True, False, True, False]]
    assert m.reliable(min_explained=0.9).tolist() == [[True, False, False, True, False]]
    black = (m.ipf_colors() == 0).all(axis=-1)[0]
    assert black.tolist() == [False, False, False, False, True], black
    black = (m.ipf_colors(min_explained=0.7) == 0).all(axis=-1)[0]
    assert black.tolist() == [False, False, True, False, True], black
    assert '4 reliable' in repr(m), repr(m)
    # enough peaks indexed count by themselves, and too few never do
    m = make_map(ups[:4], explained=[0.3, 0.3, 1.0, 1.0],
                 nindexed=[7, 6, MIN_INDEXED, MIN_INDEXED - 1])
    assert m.reliable().tolist() == [[True, True, True, False]], m.reliable()
    assert m.reliable(min_explained=0.7).tolist() == [[True, False, True, False]]
    assert m.reliable(min_explained=0.7, enough_indexed=1000).tolist() == \
        [[False, False, True, False]]
    # a map without the value (an emaps or a saved map from before it) passes the test
    old = make_map(ups)
    assert np.isnan(old.explained).all() and old.reliable(min_explained=0.7).all()
    return f'at least {MIN_INDEXED} peaks; the share is tested only when asked; unknown passes'


def c_lead():
    from pyemaps.orientmap import MIN_INDEXED, MIN_LEAD, OM_FAILED
    ups = [with_beam([0, 0, 1])] * 7
    # chosen by the peaks explained: index 0, and reliable by the lead alone
    m = make_map(ups, rindex=[0, 0, 0, 0, 0, 20.0, 2.0],
                 lead=[MIN_LEAD, MIN_LEAD - 1, 0, 5, 5, -1, -1],
                 nindexed=[8, 8, 8, MIN_INDEXED - 1, 8, 8, 8], status=[0, 0, 0, 0, OM_FAILED, 0, 0])
    want = [True, False, False, False, False, True, False]
    assert m.reliable().tolist() == [want], m.reliable()
    assert '2 reliable' in repr(m), repr(m)
    black = (m.ipf_colors() == 0).all(axis=-1)[0]
    assert black.tolist() == [not v for v in want], black
    assert m.reliable(min_lead=1).tolist() == [[True, True, False, False, False, True, False]]
    # as pyEMAPS 2.19.0 chose them; and -1 (the best score, or not known) never passes
    assert m.reliable(min_lead=None).tolist() == [[False] * 5 + [True, False]]
    assert m.reliable(min_lead=-1).tolist() == [[True, True, True, False, False, True, False]]
    old = make_map(ups, rindex=np.zeros(7))
    assert (old.lead == -1).all() and not old.reliable().any(), 'a map without the value'
    return f'a lead of {MIN_LEAD} peaks is reliable, with {MIN_INDEXED} indexed; -1 is not a lead'


def c_region4():
    from pyemaps.orientmap import _region_weights
    c = np.array([[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1.0]])
    c /= np.linalg.norm(c, axis=1, keepdims=True)
    w = _region_weights(c, c)
    assert np.allclose(w, np.eye(4), atol=1e-6), f'corners {np.round(w, 3)}'
    centre = c.mean(0) / np.linalg.norm(c.mean(0))
    wc = _region_weights(centre[None], c)[0]
    assert np.allclose(wc.sum(), 1) and (wc > 0.15).all(), f'centre {wc}'

    # the same weights whatever the corners' order, round the region either way or across it
    rng = np.random.default_rng(2)
    inside = rng.dirichlet(np.ones(4), 200) @ c
    inside /= np.linalg.norm(inside, axis=1, keepdims=True)
    want = _region_weights(inside, c)
    m = c.mean(0) / np.linalg.norm(c.mean(0))
    plane = lambda v: v / (v @ m)[:, None]
    # mean value coordinates give back the point they're for
    assert np.allclose(want @ plane(c), plane(inside), atol=1e-9), 'not the points'
    for order in ([3, 2, 1, 0], [1, 2, 3, 0], [0, 2, 1, 3], [2, 0, 3, 1]):
        w = _region_weights(inside, c[order])
        assert np.allclose(w, want[:, order]), f'order {order}'
        # on a side, its two corners share the weight, by distance
        for i in range(4):
            a, b = plane(c)[[i, (i + 1) % 4]]
            for t in (0.0, 1e-6, 0.1, 0.25, 0.5, 0.77, 1.0):
                p = (1 - t) * a + t * b
                w = _region_weights(p[None] / np.linalg.norm(p), c[order])[0]
                expect = np.zeros(4)
                expect[order.index(i)], expect[order.index((i + 1) % 4)] = 1 - t, t
                assert np.allclose(w, expect, atol=1e-6), f'side {i} at {t}: {w}, not {expect}'
    return 'four-corner regions: each corner is its own colour, and a side is a mix of its two'


def c_beam_indices():
    m = make_map([with_beam([1, 1, 2])], basis=np.diag([3.0, 4.0, 5.0]),
                 corners=[[0, 0, 1], [1, 0, 0], [0, 1, 0]])
    uvw = m.beam_indices()[0, 0]
    # beam along Cartesian (1,1,2) is [1/3, 1/4, 2/5] in lattice units
    expect = np.array([1 / 3, 1 / 4, 2 / 5]) / (2 / 5)
    assert np.allclose(uvw, expect), uvw
    return 'zone axis indices from the crystal frame'


def c_hexagonal():
    from pyemaps.orientmap import direct_basis
    # the region's corners are zone axes [u v w], as generateDPDB's vertices are
    A = direct_basis(metric(3.25, 3.25, 5.21, 90, 90, 120))
    corners = [[0, 0, 1], [2, 1, 0], [1, 1, 0]]
    m = make_map([with_beam(np.array(c, float) @ A) for c in corners], basis=A, corners=corners)
    rgb = m.ipf_colors()[0]
    assert np.allclose(np.sort(rgb, axis=0), np.sort(np.eye(3), axis=0), atol=1e-6) and \
        np.allclose(rgb.max(axis=1), 1.0) and np.allclose(rgb.sum(axis=1), 1.0), rgb
    labels = sorted(t for _, t in m.color_key()[2])
    assert labels == ['[0 0 1]', '[1 1 0]', '[2 1 0]'], labels
    # one that isn't a small [u v w]: the plane normal, or else its numbers
    n = np.linalg.solve(A.T, np.linalg.inv(A).T.T @ [1.0, 1.0, 1.0])
    m = make_map([with_beam([0, 0, 1])], basis=A, corners=[[0, 0, 1], n, [1, 0.37, 0.61]])
    labels = sorted(t for _, t in m.color_key()[2])
    assert labels == ['(1 1 1) normal', '[0 0 1]', '[1 0.37 0.61]'], labels
    return f'each corner its own colour; labels {labels}'


def c_older_corners():
    '''
    dpgen up to emaps 2.16.0 took the directions between the corners for reciprocal lattice
    components, so such a database's patterns lie between the corners read as plane normals.
    '''
    from pyemaps.orientmap import OrientationMap, _DatabaseGeometry, direct_basis, reciprocal_basis

    class Database:
        # patterns spread over the triangle between the corners
        def __init__(self, G, corners, older):
            w = RNG.dirichlet([0.5] * 3, 2000)
            w = np.vstack([w, np.eye(3) * 0.98 + 0.01])       # and one next to each corner
            self.G, self.corners = G, np.array(corners, float)
            self.bm = w @ self.corners
            if not older:
                self.bm = self.bm @ G

        def getDPDBMetric(self, n):
            return 0, self.G.ravel()

        def getDPDBCorners(self, n):
            return 0, np.append(self.corners.ravel(), [0.0] * 3), 3

        def getDPDBSize(self):
            return 0, len(self.bm)

        def getDPDBBeam(self, i):
            return (0, *self.bm[i], 0, 0)

    def unit(v):
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    cells = {'cubic': ((4.05, 4.05, 4.05, 90, 90, 90), [[0, 0, 1], [1, 1, 1], [0, 1, 1]]),
             'hexagonal': ((2.95, 2.95, 4.68, 90, 90, 120), [[0, 0, 1], [2, 1, 0], [1, 1, 0]]),
             'trigonal': ((4.76, 4.76, 12.99, 90, 90, 120), [[0, 0, 1], [1, 0, 0], [0, 1, 0]]),
             'tetragonal': ((4.0, 4.0, 9.0, 90, 90, 90), [[0, 0, 1], [1, 0, 1], [1, 1, 0]]),
             'monoclinic': ((5.0, 4.0, 9.0, 90, 110, 90), [[0, 0, 1], [1, 0, 1], [0, 1, 1]])}
    for name, (cell, corners) in cells.items():
        G = metric(*cell)
        A = direct_basis(G)
        for older in (False, True):
            geo = _DatabaseGeometry(Database(G, corners, older))
            want = unit(np.array(corners, float) @ (reciprocal_basis(A) if older else A))
            assert np.allclose(unit(geo.corners @ A), want), f'{name}, older {older}: {geo.corners}'
            if not older or name == 'cubic':
                assert np.array_equal(geo.corners, corners), f'{name}: the corners changed'
    # a map saved by pyEMAPS 2.19.0 or earlier, whose colours must stay
    A = direct_basis(metric(*cells['trigonal'][0]))
    normals = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)
    beams = [np.array(c, float) @ reciprocal_basis(A) for c in ([0, 0, 1], [1, 0, 0], [0, 1, 0])]
    m = make_map([with_beam(b) for b in beams], basis=A, corners=normals)
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 'map.npz')
        m.save(fn)
        with np.load(fn) as z:
            np.savez(fn, **{k: z[k] for k in z.files if k not in ('lead', 'mirror', 'group')})
        old = OrientationMap.load(fn)
    rgb = old.ipf_colors()[0]
    assert np.allclose(rgb.max(axis=1), 1.0) and np.allclose(rgb.sum(axis=1), 1.0), rgb
    labels = sorted(t for _, t in old.color_key()[2])
    assert labels == ['[0 0 1]', '[1 2 0]', '[2 1 0]'], labels
    return 'databases of five crystal systems, from before and after the fix; an older saved map'


def c_save_load():
    from pyemaps.orientmap import OrientationMap
    m = make_map([random_rotation() for _ in range(6)], database='x.bin',
                 params={'cc': 29.0, 'img_center': (99.9, 99.9)},
                 explained=[0.1, 0.5, 0.7, 0.9, 1.0, np.nan], lead=[-1, 0, 1, 2, 3, -1],
                 mirror=[True, False, False, True, True, False], group=[3, 3, -1, 0, 0, 3])
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 'map.npz')
        m.save(fn)
        m2 = OrientationMap.load(fn)
        # a map saved before 'explained', 'lead', 'mirror' and 'group' existed
        with np.load(fn) as z:
            np.savez(fn, **{k: z[k] for k in z.files
                            if k not in ('explained', 'lead', 'mirror', 'group')})
        old = OrientationMap.load(fn)
    assert np.array_equal(m.explained, m2.explained, equal_nan=True), 'explained'
    assert np.isnan(old.explained).all() and np.array_equal(old.dp, m.dp), 'an older file'
    assert (old.lead == -1).all() and not old.mirror.any(), 'an older file'
    assert (old.group == -1).all() and 'groups' not in repr(old), 'an older file'
    assert '5 in 2 groups' in repr(m), repr(m)
    # such a map's orientations were turned 180 degrees about the beam: loading turns them back
    assert np.array_equal(old.orientation, m.orientation * [[-1.0], [-1.0], [1.0]]), 'an older file'
    assert np.array_equal(old.ipf_colors(), m.ipf_colors()), 'the colours stay'
    for f in ('status', 'dp', 'rotation', 'correlation', 'map_peak', 'rindex', 'npeaks',
              'nindexed', 'orientation', 'basis', 'corners', 'lead', 'mirror', 'group'):
        assert np.array_equal(getattr(m, f), getattr(m2, f)), f
    assert m2.params == m.params and m2.database == 'x.bin' and m2.scan_shape == (1, 6)
    return 'every field round trips; an older file loads, its orientations corrected'


def c_phasemap_save_load():
    from pyemaps.errors import XDPImageError
    from pyemaps.phasemap import PhaseMap
    maps = [make_map([random_rotation() for _ in range(3)], explained=e, lead=n, mirror=i)
            for e, n, i in (([0.2, 0.7, np.nan], [2, -1, 0], [1, 0, 0]),
                            ([0.9, 0.3, 0.6], [-1, -1, 4], [0, 1, 1]))]
    one, two = np.zeros((1, 3)), np.zeros((1, 3, 2))
    chance = np.array([[[0.3, 0.9], [np.nan, np.nan], [0.5, 0.8]]])
    evidence = dict(peaks=np.array([12.5, 30.25, 41.0], np.float32), counts=np.array([2, 0, 1]),
                    rindex=two[0] + 7, indexed=two[0] > 0,
                    spacings=[np.array([0.4, 0.7]), np.array([0.3, 0.5, 0.9])])
    pm = PhaseMap(['a', 'b'], maps, one.astype(int), one.astype(bool), one, one, two, two, two,
                  chance=chance, corrected=two + 0.25, evidence=evidence)
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 'phases.npz')
        pm.save(fn)
        pm2 = PhaseMap.load(fn)
        with np.load(fn) as z:
            np.savez(fn, **{k: z[k] for k in z.files
                            if not k.endswith(('_explained', '_lead', '_mirror', '_group'))
                            and k not in ('chance', 'corrected')
                            and not k.startswith('evidence_')})
        old = PhaseMap.load(fn)
    assert np.array_equal(pm2.chance, pm.chance, equal_nan=True), 'chance'
    assert np.array_equal(pm2.corrected, pm.corrected), 'corrected'
    for f in ('peaks', 'counts', 'rindex', 'indexed'):
        assert np.array_equal(pm2._evidence[f], evidence[f]), f'what decide needs: {f}'
    assert len(pm2._evidence['spacings']) == 2 and all(
        np.array_equal(a, b) for a, b in zip(pm2._evidence['spacings'], evidence['spacings']))
    try:
        old.decide()
    except XDPImageError as e:
        assert 'mapPhases' in str(e), e
    else:
        raise AssertionError('an older map is decided again')
    level = pm2.chance_level()
    assert np.allclose([level['a'], level['b']], [0.4, 0.85]), level
    assert 'by chance: a 0.40, b 0.85' in repr(pm2), repr(pm2)
    assert np.isnan(old.chance).all() and np.isnan(old.corrected).all(), 'an older file'
    assert np.isnan(list(old.chance_level().values())).all() and 'chance' not in repr(old)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for kind in ('phase', 'confidence', 'spacing', 'chance', 'corrected'):
        plt.close(pm2.show(kind, show=False))
    plt.close(old.show(show=False))
    try:
        old.show('chance', show=False)
    except ValueError:
        pass
    else:
        raise AssertionError('an older map shows a score it has not got')
    for m, m2, m0 in zip(pm.maps, pm2.maps, old.maps):
        assert np.array_equal(m.explained, m2.explained, equal_nan=True), 'explained'
        assert np.array_equal(m.lead, m2.lead), 'lead'
        assert np.array_equal(m.mirror, m2.mirror), 'mirror'
        assert np.array_equal(m.orientation, m2.orientation), 'orientation'
        assert np.isnan(m0.explained).all() and (m0.lead == -1).all(), 'an older file'
        assert np.array_equal(m0.orientation, m.orientation * [[-1.0], [-1.0], [1.0]]), \
            'an older file: orientations not corrected'
    return "each phase's orientation map keeps every field; an older file's orientations corrected"


def c_phases_only():
    from pyemaps.phasemap import PhaseMap
    one, two = np.zeros((2, 3)), np.zeros((2, 3, 2))
    score = np.arange(12.0).reshape(2, 3, 2) / 16      # exact in single precision
    phase = np.array([[0, 1, -1], [1, 1, 0]])
    evidence = dict(peaks=np.array([12.5], np.float32), counts=np.array([1, 0, 0, 0, 0, 0]),
                    rindex=np.zeros((6, 2)), indexed=np.zeros((6, 2), bool),
                    spacings=[np.array([0.4]), np.array([0.3, 0.5])])
    pm = PhaseMap(['a', 'b'], [], phase, one.astype(bool), one, one, score, two * np.nan,
                  two * np.nan, params=dict(orientations=False), chance=score / 2, corrected=score / 4,
                  evidence=evidence, scan_shape=(2, 3))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 'phases.npz')
        pm.save(fn)
        pm2 = PhaseMap.load(fn)
    for m in (pm, pm2):
        assert m.maps == [] and m.scan_shape == (2, 3) and m.params == dict(orientations=False), m
        assert np.array_equal(m.phase, phase) and np.array_equal(m.spacing, score), 'phase, spacing'
        assert np.array_equal(m.corrected, score / 4) and np.isnan(m.explained).all(), 'scores'
        assert len(m._evidence['spacings']) == 2, 'what decide needs'
        for kind in ('phase', 'confidence', 'spacing', 'chance', 'corrected'):
            plt.close(m.show(kind, show=False))
        for what, fn in [('orientation', m.orientation), ('ipf_colors', m.ipf_colors)] + [
                (kind, lambda kind=kind: m.show(kind, show=False))
                for kind in ('ipf', 'explained', 'predicted')]:
            try:
                fn()
            except ValueError as e:
                assert 'orientations=False' in str(e), e
            else:
                raise AssertionError(f'{what} of a map without orientations')
    return 'a map without orientations: saved, loaded and drawn; asking for orientations says why not'


def c_numpy_params():
    from pyemaps.orientmap import OrientationMap
    from pyemaps.phasemap import PhaseMap
    params = dict(cc=np.float64(29.5), img_center=(np.float32(99.5), np.float64(100.25)), rmax=None,
                  search_box=np.int64(10), remove_beam=np.True_, databases={'a': r'C:\np.x(1)\a.bin'})
    want = dict(cc=29.5, img_center=(99.5, 100.25), rmax=None, search_box=10, remove_beam=True,
                databases={'a': r'C:\np.x(1)\a.bin'})
    m = make_map([random_rotation() for _ in range(3)])
    m.params = params
    one, two = np.zeros((1, 3)), np.zeros((1, 3, 2))
    pm = PhaseMap(['a', 'b'], [m, m], one, one, one, one, two, two, two, params=params)
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 'map.npz')
        for obj in (m, pm):
            obj.save(fn)
            got = type(obj).load(fn).params
            assert got == want and type(got['cc']) is float, got
        # a file as pyEMAPS 2.19.0 wrote it
        m.save(fn)
        with np.load(fn) as z:
            old = dict({k: z[k] for k in z.files}, params=np.array(
                "{'cc': np.float64(29.5), 'img_center': (np.float32(99.5), np.float64(100.25)), "
                "'rmax': None, 'search_box': np.int64(10), 'remove_beam': np.True_}"))
        np.savez(fn, **old)
        got = OrientationMap.load(fn).params
        assert got == {k: v for k, v in want.items() if k != 'databases'}, got
        # settings that aren't numbers, or not finite ones; and text that looks like a NumPy number
        odd = dict(sigma=float('nan'), rmax=np.float64('inf'), low=-np.inf, pair=(1.0, np.nan),
                   note='nan, inf and np.float64(2.0)')
        m.params = pm.params = odd
        for obj in (m, pm):
            obj.save(fn)
            got = type(obj).load(fn).params
            assert repr(got) == ("{'sigma': nan, 'rmax': inf, 'low': -inf, 'pair': (1.0, nan), "
                                 "'note': 'nan, inf and np.float64(2.0)'}"), got
        old['params'] = np.array("{'sigma': np.float64(nan), 'rmax': np.float64(-inf), "
                                 "'note': 'np.float64(2.0)', 'on': np.False_}")
        np.savez(fn, **old)
        got = OrientationMap.load(fn).params
        assert repr(got) == ("{'sigma': nan, 'rmax': -inf, 'note': 'np.float64(2.0)', "
                             "'on': False}"), got
        # nothing in the file is run
        for text in ("{'a': np.load('x')()}", "__import__('os').getcwd()", "{'a': open('x')}",
                     "{'a': np.load('x', allow_pickle=True)}", "{'a': nan.real}"):
            old['params'] = np.array(text)
            np.savez(fn, **old)
            try:
                got = OrientationMap.load(fn).params
            except ValueError:
                continue
            raise AssertionError(f'{text} was read as {got}')
    return ('settings given as NumPy numbers load as plain ones, also from an older file; NaN and '
            'infinity too')


def c_show():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    m = make_map([random_rotation() for _ in range(4)], explained=[0.2, 0.8, 1.0, np.nan],
                 group=[5, -1, 5, 0])
    for kind in ('ipf', 'rindex', 'lead', 'explained', 'correlation', 'nindexed', 'npeaks', 'status',
                 'group'):
        fig = m.show(kind, show=False)
        plt.close(fig)
    rgb = m._group_colors()[0]
    assert not rgb[1].any() and np.array_equal(rgb[0], rgb[2]) and rgb[0].any() \
        and not np.array_equal(rgb[0], rgb[3]), 'the colours of the groups'
    try:
        m.show('nonsense', show=False)
    except ValueError:
        pass
    else:
        raise AssertionError('an unknown kind is accepted')
    xy, rgb, labels = m.color_key()
    assert len(labels) == 3 and labels[0][1] == '[0 0 1]', labels
    return 'every kind plots; the key labels the corners'


def main():
    for name, fn in (('direct and reciprocal bases from the metric', c_basis),
                     ('rotation fitting', c_fit_rotation),
                     ('stem4d pattern rotation', c_image_rotation),
                     ('orientation of a match, against the Ewald sphere', c_orientation),
                     ('Bunge Euler angles', c_euler),
                     ('IPF colours at the corners', c_ipf_corners),
                     ('unreliable patterns', c_ipf_background),
                     ("share of the peaks' intensity explained", c_explained),
                     ('the lead of a match chosen by its peaks', c_lead),
                     ('four-corner regions', c_region4),
                     ('beam direction indices', c_beam_indices),
                     ('a hexagonal crystal: corners are zone axes', c_hexagonal),
                     ('corners of older databases and maps', c_older_corners),
                     ('save and load', c_save_load),
                     ('save and load a phase map', c_phasemap_save_load),
                     ('a phase map without orientations', c_phases_only),
                     ('save and load NumPy settings', c_numpy_params),
                     ('plots', c_show)):
        check(name, fn)
    for name, ok, msg in RESULTS:
        print(f'{"PASS" if ok else "FAIL"}  {name}: {msg}')
    failed = [r for r in RESULTS if not r[1]]
    if failed:
        print(f'------ Orientation map checks FAILED: {len(failed)} of {len(RESULTS)} ------')
        return 1
    print(f'++++++ Orientation map checks SUCCEEDED: {len(RESULTS)} checks ++++++')
    return 0


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    sys.exit(main())
