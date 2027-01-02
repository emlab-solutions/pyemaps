# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Orientation maps from 4D-STEM scans: the result of
:py:meth:`StackImage.mapOrientation <pyemaps.stackimg.StackImage.mapOrientation>`.

Frames. The *sample frame* is the image's: x along the image columns (to the right), y along
the image rows (down), and z = x × y, into the image, the way the electrons travel. The *crystal
frame* is Cartesian, with x along the crystal's a axis and y in the plane of a and b. An
orientation matrix U turns a vector's crystal components into its sample components:
``v_sample = U @ v_crystal``.
'''

import numpy as np

#: The pattern was indexed.
OM_INDEXED = 0
#: Too few diffraction peaks were found to index the pattern.
OM_FEW_PEAKS = 1
#: The indexing failed.
OM_FAILED = 2
#: The pattern wasn't processed, because the run was interrupted.
OM_NOT_RUN = 3

_STATUS_NAMES = {OM_INDEXED: 'indexed', OM_FEW_PEAKS: 'too few peaks',
                 OM_FAILED: 'indexing failed', OM_NOT_RUN: 'not processed'}

# The fields saved by OrientationMap.save, besides the scan shape.
_FIELDS = ('status', 'dp', 'rotation', 'correlation', 'map_peak', 'rindex', 'npeaks',
           'nindexed', 'orientation')
# Saved too, but missing from the files of earlier versions: 'explained' came with pyEMAPS 2.19.0,
# 'lead', 'mirror' and 'group' after it.
_LATER_FIELDS = ('explained', 'lead', 'mirror', 'group')

#: The fewest peaks a reliable match indexes, by default. Of the simulated patterns matched on
#: just 3 peaks, more were wrong than right.
MIN_INDEXED = 4

#: How many more peaks than any rival a match chosen by the peaks it explains must explain to
#: be reliable, by default. Of the simulated gold patterns matched that way, 38 of the 42 leading by
#: 2 or more were within 3 degrees of the truth or its twin (see OrientationMap), and 121 of the 138
#: with a smaller lead; of those with a reliability index above 5, 97%.
MIN_LEAD = 2


def direct_basis(gmx):
    '''
    The crystal's direct lattice vectors a, b, c as the rows of a 3 x 3 matrix in the
    Cartesian crystal frame (a along x, b in the xy plane), from the metric tensor *gmx*.
    '''
    G = np.asarray(gmx, dtype=float).reshape(3, 3)
    a, b, c = np.sqrt(np.diag(G))
    cos_g = G[0, 1] / (a * b)
    cos_b = G[0, 2] / (a * c)
    cos_a = G[1, 2] / (b * c)
    sin_g = np.sqrt(1.0 - cos_g * cos_g)
    cx = c * cos_b
    cy = c * (cos_a - cos_b * cos_g) / sin_g
    return np.array([[a, 0.0, 0.0],
                     [b * cos_g, b * sin_g, 0.0],
                     [cx, cy, np.sqrt(max(c * c - cx * cx - cy * cy, 0.0))]])


def reciprocal_basis(A):
    '''The reciprocal lattice vectors a*, b*, c* as rows (without 2 pi), from *A*'s rows.'''
    return np.linalg.inv(np.asarray(A, dtype=float)).T


def fit_rotation(P, Q):
    '''The proper rotation R that best maps the rows of *P* onto the rows of *Q* (Kabsch).'''
    U, _, Vt = np.linalg.svd(np.asarray(P, float).T @ np.asarray(Q, float))
    d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
    return Vt.T @ np.diag([1.0, 1.0, d]) @ U.T


def image_rotation(alpha):
    '''
    The in-plane rotation stem4d applies to a database pattern rotated by *alpha* degrees:
    image column = x cos a + y sin a, image row = -x sin a + y cos a.
    '''
    a = np.radians(alpha)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]])


def _params_text(params):
    '''The settings of a map as text, to save with it: NumPy numbers become plain ones.'''
    def plain(v):
        if isinstance(v, dict):
            return {k: plain(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return type(v)(plain(x) for x in v)
        return v.tolist() if isinstance(v, (np.generic, np.ndarray)) else v
    return np.array(repr(plain(params)))


def _read_params(text):
    '''
    The settings :py:func:`_params_text` wrote. They're Python values, among them ``nan`` and
    ``inf``, which aren't literals. pyEMAPS 2.19.0 and earlier wrote NumPy numbers as they are,
    such as ``np.float64(29.0)``; those are read too. Nothing else is evaluated.
    '''
    import ast

    def is_np(node):
        return (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and
                node.value.id == 'np')

    class Plain(ast.NodeTransformer):
        def visit_Name(self, node):
            return ast.Constant(float(node.id)) if node.id in ('nan', 'inf') else node

        def visit_Attribute(self, node):
            known = {'True_': True, 'False_': False, 'nan': np.nan, 'inf': np.inf}
            return ast.Constant(known[node.attr]) if is_np(node) and node.attr in known else node

        def visit_Call(self, node):
            if is_np(node.func) and len(node.args) == 1 and not node.keywords:
                return self.visit(node.args[0])
            return node                     # refused below

    return ast.literal_eval(Plain().visit(ast.parse(str(text).strip(), mode='eval')))


def _blank_fields(npat):
    '''A map's fields for *npat* patterns, none of them indexed yet.'''
    fields = {k: np.zeros(npat, dtype=np.float32)
              for k in ('rotation', 'correlation', 'map_peak', 'rindex')}
    fields.update(status=np.full(npat, OM_NOT_RUN, dtype=np.int8),
                  dp=np.full(npat, -1, dtype=np.int32),
                  npeaks=np.zeros(npat, dtype=np.int32),
                  nindexed=np.zeros(npat, dtype=np.int32),
                  orientation=np.full((npat, 3, 3), np.nan),
                  explained=np.full(npat, np.nan, dtype=np.float32),
                  lead=np.full(npat, -1, dtype=np.int32),
                  mirror=np.zeros(npat, dtype=bool),
                  group=np.full(npat, -1, dtype=np.int32))
    return fields


# 180 degrees about the beam
_HALF_TURN = np.diag([-1.0, -1.0, 1.0])


def _corrected(fields):
    '''
    The *fields* read from a saved map, with the orientations of one from pyEMAPS 2.19.0 or
    earlier (it has no 'mirror') turned 180 degrees about the beam: those versions gave them so.
    Its corners become zone axes: its database gave them in reciprocal lattice components.
    '''
    if 'mirror' not in fields:
        fields = dict(fields, orientation=_HALF_TURN @ fields['orientation'],
                      corners=_zone_axes(fields['corners'], fields['basis']))
    return fields


def _zone_axes(normals, basis):
    '''The rows of *normals*, in reciprocal lattice components (h k l), as zone axes [u v w].'''
    return np.asarray(normals, float).reshape(-1, 3) @ reciprocal_basis(basis) @ np.linalg.inv(basis)


def _small_indices(v):
    '''The three components *v* as a string of whole numbers up to 6 in the same direction, or None.'''
    v = np.asarray(v, float) / np.max(np.abs(v))
    for n in range(1, 7):
        if np.allclose(v * n, np.round(v * n), atol=0.02):
            return ' '.join(f'{int(x):d}' for x in np.round(v * n) + 0)
    return None


def euler_from_matrix(U):
    '''
    Bunge Euler angles (phi1, Phi, phi2), in degrees, of orientation matrices *U* (crystal to
    sample, shape (..., 3, 3)). Bunge's g turns sample components into crystal components,
    so g is U transposed.
    '''
    g = np.swapaxes(np.asarray(U, float), -1, -2)
    Phi = np.arccos(np.clip(g[..., 2, 2], -1.0, 1.0))
    phi1 = np.arctan2(g[..., 2, 0], -g[..., 2, 1])
    phi2 = np.arctan2(g[..., 0, 2], g[..., 1, 2])
    flat = np.abs(np.sin(Phi)) < 1e-6
    # Phi = 0 or 180 degrees: only phi1 + phi2 (or phi1 - phi2) is defined; put it in phi1
    phi1 = np.where(flat, np.arctan2(g[..., 0, 1], g[..., 0, 0]), phi1)
    phi2 = np.where(flat, 0.0, phi2)
    e = np.degrees(np.stack([phi1, Phi, phi2], axis=-1))
    e[..., 0] %= 360.0
    e[..., 2] %= 360.0
    return e


def matrix_from_euler(e):
    '''Orientation matrices U (crystal to sample) from Bunge Euler angles in degrees.'''
    p1, P, p2 = np.radians(np.moveaxis(np.asarray(e, float), -1, 0))
    c1, s1, c, s, c2, s2 = np.cos(p1), np.sin(p1), np.cos(P), np.sin(P), np.cos(p2), np.sin(p2)
    g = np.stack([np.stack([c1 * c2 - s1 * s2 * c, s1 * c2 + c1 * s2 * c, s2 * s], -1),
                  np.stack([-c1 * s2 - s1 * c2 * c, -s1 * s2 + c1 * c2 * c, c2 * s], -1),
                  np.stack([s1 * s, -c1 * s, c], -1)], -2)
    return np.swapaxes(g, -1, -2)


def _corner_order(corners):
    '''Corner order for the colours: simplest zone axis first ([001] red, [011] green, [111] blue).'''
    c = np.asarray(corners, float)
    m = np.max(np.abs(c), axis=1)
    m[m == 0] = 1.0
    complexity = np.sum(np.abs(c), axis=1) / m
    return np.argsort(complexity, kind='stable')


_CORNER_COLOURS = np.array([[1.0, 0.0, 0.0], [0.0, 0.8, 0.0], [0.0, 0.0, 1.0], [1.0, 0.85, 0.0]])


def _tangent_axes(corner_dirs):
    '''The region's centre, a unit vector, and two axes perpendicular to it.'''
    m = corner_dirs.mean(axis=0)
    m = m / np.linalg.norm(m)
    e1 = corner_dirs[0] - (corner_dirs[0] @ m) * m
    e1 = e1 / np.linalg.norm(e1)
    return m, e1, np.cross(m, e1)


def _around(corner_dirs):
    '''The order of the region's corners going round it, counterclockwise about its centre.'''
    _, e1, e2 = _tangent_axes(corner_dirs)
    return np.argsort(np.arctan2(corner_dirs @ e2, corner_dirs @ e1), kind='stable')


def _region_weights(dirs, corner_dirs):
    '''
    Weights of the unit vectors *dirs* (..., 3) with respect to the region's corner unit
    vectors (n, 3): barycentric for a triangle, mean value coordinates for a quadrilateral,
    on the gnomonic projection about the region's centre. Clipped to >= 0; rows sum to 1. The
    corners can be in any order.
    '''
    m, e1, e2 = _tangent_axes(corner_dirs)

    def project(v):
        v = np.asarray(v, float)
        t = v @ m
        t = np.where(np.abs(t) < 1e-9, 1e-9, t)
        p = v / t[..., None]
        return np.stack([p @ e1, p @ e2], axis=-1)

    P = project(dirs)
    C = project(corner_dirs)
    n = len(C)
    if n == 3:
        T = np.array([C[0] - C[2], C[1] - C[2]]).T
        ab = np.linalg.solve(T, (P - C[2]).reshape(-1, 2).T).T.reshape(P.shape)
        w = np.concatenate([ab, 1.0 - ab.sum(-1, keepdims=True)], axis=-1)
    else:
        order = _around(corner_dirs)        # the formula needs neighbours next to each other
        d = C[None, order, :] - P.reshape(-1, 1, 2)                 # (k, n, 2)
        r = np.linalg.norm(d, axis=-1)
        r = np.maximum(r, 1e-12)
        nxt, rnxt = np.roll(d, -1, axis=1), np.roll(r, -1, axis=1)
        cross = d[..., 0] * nxt[..., 1] - d[..., 1] * nxt[..., 0]
        dot = (d * nxt).sum(-1)
        ang = np.arctan2(cross, dot)                                 # angle at P, corner i to i+1
        tanh = np.tan(ang / 2.0)
        w = (np.roll(tanh, 1, axis=1) + tanh) / r
        total = w.sum(axis=1, keepdims=True)                         # negative outside
        w = w / np.where(total == 0, 1.0, total)
        # on the side between two corners, the tangent is infinite: they share the weight
        side = (np.abs(cross) <= 1e-9 * r * rnxt) & (dot < 0)
        on = side.any(axis=1)
        k, i = np.flatnonzero(on), side[on].argmax(axis=1)
        w[on] = 0.0
        w[k, i], w[k, (i + 1) % n] = rnxt[k, i], r[k, i]
        # at a corner itself the formula is 0/0: that corner gets all the weight
        at = r < 1e-9
        hit = at.any(axis=1)
        w[hit] = at[hit].astype(float)
        w[:, order] = w.copy()
        w = w.reshape(P.shape[:-1] + (n,))
    w = np.clip(w, 0.0, None)
    s = w.sum(-1, keepdims=True)
    s[s == 0] = 1.0
    return w / s


class OrientationMap:
    '''
    The crystal orientation at each pattern of a 4D-STEM scan, from
    :py:meth:`StackImage.mapOrientation <pyemaps.stackimg.StackImage.mapOrientation>`. Each
    array has the scan's shape, ``(rows, columns)``, with an extra axis or two for vectors
    and matrices.

    Every pattern is indexed against the database on its own, as by
    :py:meth:`~pyemaps.stackimg.StackImage.indexImage`, unless *mapOrientation* was asked to
    group similar patterns first: then the average of each group is indexed, and every pattern of
    the group has its result (``group``). Each result is a database pattern
    (``dp``) and the in-plane rotation that best match the pattern. The orientation follows
    from them.

    The database covers one region of beam directions. Half of the directions equivalent to them
    by the crystal's symmetry have patterns that are mirror images of the database's, so each
    pattern is matched with those too; ``mirror`` tells which patterns matched one.

    Turning the crystal 180 degrees about a zone axis near the beam leaves that zone's pattern as
    it is, so often two orientations fit a pattern equally well, unless that turn is one of the
    crystal's own symmetries. The map takes the better-scoring one, and neighbouring points of
    one grain can come out as either. Allow that turn when comparing orientations.

    :py:meth:`reliable` selects the patterns whose indexing can be trusted, by the reliability
    index (``rindex``) and the number of peaks indexed (``nindexed``). The reliability index
    tells how far the best orientation stands out from the second best. It says nothing about
    how well the best one fits: a wrong orientation can stand out too. ``explained``, the share
    of the found peaks' intensity that the match indexed, tells how much of the pattern it
    accounts for, and *reliable* can test it too.

    Where several orientations score almost alike, the match is the one that explains the most
    peaks (*near_best* in *mapOrientation*). If it isn't the best-scoring one its reliability
    index is 0, and *reliable* goes by its ``lead`` instead: how many more peaks it explains
    than any rival orientation.
    '''

    def __init__(self, scan_shape, status, dp, rotation, correlation, map_peak, rindex,
                 npeaks, nindexed, orientation, basis, corners, database='', params=None,
                 explained=None, lead=None, mirror=None, group=None):
        '''
        :param scan_shape: ``(rows, columns)``.
        :param status: per pattern, one of ``OM_INDEXED``, ``OM_FEW_PEAKS``, ``OM_FAILED``,
            ``OM_NOT_RUN``.
        :param dp: the best matching database pattern, -1 where not indexed.
        :param rotation: its in-plane rotation, in degrees.
        :param correlation: correlation of the experimental and the database pattern.
        :param map_peak: peak of the matching index map.
        :param rindex: reliability index; above 5 means the indexing succeeded. 0 where the
            orientation was chosen by the peaks it explains and another scores higher.
        :param npeaks: peaks found in the pattern.
        :param nindexed: peaks indexed.
        :param orientation: orientation matrices, shape (rows, columns, 3, 3); NaN where not
            indexed.
        :param basis: the crystal's direct lattice vectors as rows, in the crystal frame.
        :param corners: the zone axes at the corners of the database's orientation region,
            as rows of [u, v, w].
        :param database: the database file.
        :param params: the indexing parameters used.
        :param explained: the share, 0 to 1, of the intensity of the peaks found between *rmin*
            and *rmax* that the match indexed. NaN where it isn't known: where the pattern isn't
            indexed, and everywhere in a map made with emaps 2.15.0 or earlier. (A
            :py:class:`~pyemaps.phasemap.PhaseMap`'s *explained* counts peaks instead.)
        :param lead: where the orientation was chosen by the peaks it explains, how many more it
            explains than any other near-best orientation more than 3 degrees away. -1 where it
            has the best score, where the pattern isn't indexed, and everywhere in a map made
            with emaps 2.16.0 or earlier.
        :param mirror: whether the pattern matches the mirror image of its database pattern.
            False everywhere in a map made with emaps 2.16.0 or earlier, which doesn't try the
            mirror images.
        :param group: the label of the group of similar patterns whose average was indexed for
            the pattern. -1 where the pattern was indexed on its own.
        '''
        self.scan_shape = tuple(int(n) for n in scan_shape)
        shape = self.scan_shape
        self.status = np.asarray(status, dtype=np.int8).reshape(shape)
        self.dp = np.asarray(dp, dtype=np.int32).reshape(shape)
        self.rotation = np.asarray(rotation, dtype=np.float32).reshape(shape)
        self.correlation = np.asarray(correlation, dtype=np.float32).reshape(shape)
        self.map_peak = np.asarray(map_peak, dtype=np.float32).reshape(shape)
        self.rindex = np.asarray(rindex, dtype=np.float32).reshape(shape)
        self.npeaks = np.asarray(npeaks, dtype=np.int32).reshape(shape)
        self.nindexed = np.asarray(nindexed, dtype=np.int32).reshape(shape)
        self.orientation = np.asarray(orientation, dtype=float).reshape(shape + (3, 3))
        self.explained = (np.full(shape, np.nan, dtype=np.float32) if explained is None
                          else np.asarray(explained, dtype=np.float32).reshape(shape))
        self.lead = (np.full(shape, -1, dtype=np.int32) if lead is None
                     else np.asarray(lead, dtype=np.int32).reshape(shape))
        self.mirror = (np.zeros(shape, dtype=bool) if mirror is None
                       else np.asarray(mirror, dtype=bool).reshape(shape))
        self.group = (np.full(shape, -1, dtype=np.int32) if group is None
                      else np.asarray(group, dtype=np.int32).reshape(shape))
        self.basis = np.asarray(basis, dtype=float).reshape(3, 3)
        self.corners = np.asarray(corners, dtype=float).reshape(-1, 3)
        self.database = str(database)
        self.params = dict(params or {})

    def __repr__(self):
        n = self.status.size
        counts = ', '.join(f'{np.count_nonzero(self.status == k)} {name}'
                           for k, name in _STATUS_NAMES.items()
                           if np.count_nonzero(self.status == k))
        held = np.count_nonzero(self.group >= 0)
        if held:
            counts += (f'; {held} in {len(np.unique(self.group[self.group >= 0]))} groups indexed '
                       f'as one')
        return (f'OrientationMap: {self.scan_shape[0]} x {self.scan_shape[1]} scan, {n} '
                f'patterns: {counts}; {np.count_nonzero(self.reliable())} reliable '
                f'(reliability index >= 5 or a lead of {MIN_LEAD} peaks, '
                f'at least {MIN_INDEXED} peaks indexed)')

    def reliable(self, min_rindex=5.0, min_indexed=MIN_INDEXED, min_explained=0.0,
                 enough_indexed=7, min_lead=MIN_LEAD):
        '''
        The patterns whose indexing can be trusted, as a boolean array of the scan's shape.

        :param min_rindex: the lowest reliability index, for a match with the best score.
        :param min_indexed: the fewest peaks indexed.
        :param min_explained: the lowest share of the peaks' intensity explained (``explained``),
            0 to 1, for a pattern with fewer than *enough_indexed* peaks indexed. The default, 0,
            leaves this test out. A value such as 0.7 drops more wrong orientations, and suits
            scans of large, separate grains. Where grains overlap it drops right ones too, since
            part of such a pattern's intensity belongs to another grain. A pattern whose share
            isn't known passes it.
        :param enough_indexed: the number of peaks indexed from which *min_explained* doesn't
            apply: a wrong orientation seldom indexes that many. A large number, such as 1000,
            applies it to every pattern.
        :param min_lead: for a match chosen by the peaks it explains, whose reliability index is
            0, how many more of them it must explain than any rival orientation (``lead``). None
            leaves such matches out, as pyEMAPS 2.19.0 did. Needs a map made with an emaps later
            than 2.16.0; in others such matches aren't reliable.
        '''
        enough = ((self.nindexed >= enough_indexed) | np.isnan(self.explained)
                  | (self.explained >= min_explained))
        stands_out = self.rindex >= min_rindex
        if min_lead is not None:
            stands_out |= (self.lead >= 0) & (self.lead >= min_lead)
        return ((self.status == OM_INDEXED) & stands_out
                & (self.nindexed >= min_indexed) & enough)

    def beam_directions(self):
        '''
        The beam direction at each pattern as a unit vector in the crystal frame, shape
        (rows, columns, 3), taken in the database's orientation region; NaN where not indexed.
        '''
        d = self.orientation[..., 2, :]               # U^T z: the beam's crystal components
        corners = self._corner_dirs()
        m = corners.mean(axis=0)
        flip = (d @ m) < 0
        return np.where(flip[..., None], -d, d)

    def beam_indices(self):
        '''The beam directions as zone axis indices [u, v, w], scaled so the largest is 1.'''
        uvw = self.beam_directions() @ np.linalg.inv(self.basis)
        m = np.max(np.abs(uvw), axis=-1, keepdims=True)       # NaN where not indexed
        with np.errstate(invalid='ignore', divide='ignore'):
            return uvw / m

    def euler_angles(self):
        '''
        Bunge Euler angles (phi1, Phi, phi2) in degrees, shape (rows, columns, 3), for the
        sample and crystal frames described in :py:mod:`pyemaps.orientmap`; NaN where not
        indexed.
        '''
        return euler_from_matrix(self.orientation)

    def ipf_colors(self, min_rindex=5.0, background=(0.0, 0.0, 0.0), min_explained=0.0):
        '''
        Inverse pole figure colours of the beam direction, shape (rows, columns, 3), values
        0 to 1. The corners of the database's orientation region are red, green and blue (and
        yellow, for a fourth corner), simplest zone axis first: for a cubic crystal, [001] is
        red, [011] green and [111] blue. Patterns that aren't :py:meth:`reliable` get
        *background*.
        '''
        corners = self._corner_dirs()
        order = _corner_order(self.corners)
        w = _region_weights(np.nan_to_num(self.beam_directions()), corners[order])
        rgb = w @ _CORNER_COLOURS[:len(order)]
        peak = rgb.max(axis=-1, keepdims=True)
        peak[peak == 0] = 1.0
        rgb = rgb / peak
        ok = self.reliable(min_rindex, min_explained=min_explained)
        rgb[~ok] = background
        return rgb

    def color_key(self, n=120):
        '''
        The colour key of :py:meth:`ipf_colors`: ``(xy, rgb, labels)``, points across the
        orientation region in stereographic projection about its centre, their colours, and
        the corners' positions and [u v w] labels.
        '''
        corners_c = self._corner_dirs()
        order = _corner_order(self.corners)
        cs = corners_c[order]
        k = len(cs)
        # directions across the region: combinations of the corners
        t = np.linspace(0.0, 1.0, n)
        if k == 3:
            a, b = np.meshgrid(t, t)
            keep = a + b <= 1.0
            wts = np.stack([a[keep], b[keep], 1.0 - a[keep] - b[keep]], -1)
        else:
            a, b = np.meshgrid(t, t)
            wts = np.stack([(1 - a) * (1 - b), a * (1 - b), a * b, (1 - a) * b], -1).reshape(-1, 4)
        dirs = wts @ (cs if k == 3 else cs[_around(cs)])
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        w = _region_weights(dirs, cs)
        rgb = w @ _CORNER_COLOURS[:k]
        rgb /= np.maximum(rgb.max(axis=1, keepdims=True), 1e-12)
        xy = self._stereo(dirs, cs)
        labels = [(self._stereo(cs[i:i + 1], cs)[0], self._corner_label(order[i]))
                  for i in range(k)]
        return xy, rgb, labels

    def _group_colors(self):
        '''A colour for each group, shape (rows, columns, 3); black outside the groups.'''
        values, of = np.unique(self.group, return_inverse=True)
        rgb = np.random.default_rng(1).uniform(0.25, 1.0, (len(values), 3))
        rgb[values < 0] = 0.0
        return rgb[of.reshape(self.group.shape)]

    def _corner_dirs(self):
        '''The region's corners, zone axes [u v w], as unit vectors in the crystal frame.'''
        c = self.corners @ self.basis
        return c / np.linalg.norm(c, axis=1, keepdims=True)

    def _corner_label(self, i):
        '''[u v w] when the corner is a zone axis with small indices, or the plane normal (h k l)
        when that has them; otherwise [u v w] to two decimals, the largest index 1.'''
        uvw = self.corners[i]
        text = _small_indices(uvw)
        if text:
            return f'[{text}]'
        text = _small_indices(self._corner_dirs()[i] @ np.linalg.inv(reciprocal_basis(self.basis)))
        if text:
            return f'({text}) normal'
        return '[' + ' '.join(f'{x:.2g}' for x in uvw / np.max(np.abs(uvw)) + 0) + ']'

    @staticmethod
    def _stereo(dirs, corners):
        '''
        Stereographic projection about the region's centre, turned so the first corner is at
        the bottom left, the second at the bottom right and the third above them.
        '''
        m = corners.mean(axis=0)
        m /= np.linalg.norm(m)

        def tangent(v):
            return v - (v @ m) * m

        e1 = tangent(corners[1]) - tangent(corners[0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(m, e1)
        if tangent(corners[2]) @ e2 < tangent(corners[0]) @ e2:
            e2 = -e2
        t = 1.0 + dirs @ m
        return np.stack([(dirs @ e1) / t, (dirs @ e2) / t], -1)

    def show(self, kind='ipf', min_rindex=5.0, title=None, show=True, min_explained=0.0):
        '''
        Plot the map.

        :param kind: ``'ipf'`` for the inverse pole figure colours of the beam direction, with
            their colour key; or one of ``'rindex'``, ``'lead'``, ``'explained'``,
            ``'correlation'``, ``'nindexed'``, ``'npeaks'`` and ``'status'`` for that value at
            each pattern; or ``'group'`` for the groups of similar patterns, each in a colour of
            its own, with the patterns indexed on their own in black.
        :param min_rindex: for ``'ipf'``, the reliability index below which a pattern is
            black, unless it's reliable by its ``lead``; see :py:meth:`reliable`.
        :param title: the figure title.
        :param show: call ``matplotlib.pyplot.show``; with False, the figure is returned for
            you to save or change.
        :param min_explained: for ``'ipf'``, the share of the peaks' intensity explained below
            which a pattern with few peaks indexed is black. The default, 0, leaves this test
            out; see :py:meth:`reliable`.
        :return: the matplotlib figure.
        '''
        import matplotlib.pyplot as plt

        if kind == 'ipf':
            fig, (ax, kax) = plt.subplots(1, 2, figsize=(10, 4.8),
                                          gridspec_kw={'width_ratios': [3, 1.4]})
            ax.imshow(self.ipf_colors(min_rindex, min_explained=min_explained),
                      interpolation='nearest')
            ax.set_title(title or 'Orientation map (beam direction)')
            xy, rgb, labels = self.color_key()
            kax.scatter(xy[:, 0], xy[:, 1], c=rgb, s=6, marker='s', linewidths=0)
            for (x, y), text in labels:
                kax.annotate(text, (x, y), textcoords='offset points', xytext=(0, 6),
                             ha='center', fontsize=9)
            kax.set_aspect('equal')
            kax.axis('off')
            kax.set_title('Colour key', pad=14)     # above the corner labels
        elif kind == 'group':
            fig, ax = plt.subplots(figsize=(6, 5))
            ax.imshow(self._group_colors(), interpolation='nearest')
            ax.set_title(title or 'Groups of similar patterns')
        else:
            values = {'rindex': self.rindex, 'lead': self.lead, 'explained': self.explained,
                      'correlation': self.correlation, 'nindexed': self.nindexed,
                      'npeaks': self.npeaks, 'status': self.status}
            if kind not in values:
                raise ValueError(f"kind must be 'ipf', 'group' or one of {sorted(values)}, "
                                 f"not {kind!r}")
            fig, ax = plt.subplots(figsize=(6, 5))
            im = ax.imshow(values[kind], interpolation='nearest', cmap='viridis')
            fig.colorbar(im, ax=ax)
            ax.set_title(title or kind)
        ax.set_xlabel('scan column')
        ax.set_ylabel('scan row')
        if show:
            from .display import fit_window
            fit_window(fig, title='pyEMAPS - Orientation Map')
        fig.tight_layout()
        if show:
            plt.show()
        return fig

    def save(self, path):
        '''Save the map to a NumPy ``.npz`` file, to load with :py:meth:`load`.'''
        np.savez_compressed(path, scan_shape=np.array(self.scan_shape),
                            basis=self.basis, corners=self.corners,
                            database=np.array(self.database),
                            params=_params_text(self.params),
                            **{f: getattr(self, f) for f in _FIELDS + _LATER_FIELDS})

    @classmethod
    def load(cls, path):
        '''
        Load a map saved by :py:meth:`save`.

        pyEMAPS 2.19.0 and earlier gave every orientation turned 180 degrees about the beam. In a
        map saved by one of them, loading corrects that. It can't correct the patterns that only
        a mirror image matches, which those versions indexed wrongly: map the scan again.
        '''
        with np.load(path, allow_pickle=False) as z:
            kw = {f: z[f] for f in _FIELDS + ('basis', 'corners')}
            params = _read_params(z['params'])
            kw.update({f: z[f] for f in _LATER_FIELDS if f in z.files})
            return cls(tuple(z['scan_shape']), database=str(z['database']), params=params,
                       **_corrected(kw))


class _DatabaseGeometry:
    '''The loaded stem4d database's crystal and each pattern's frame, for orientations.'''

    def __init__(self, stem4d):
        self._s = stem4d
        ret, gmx = stem4d.getDPDBMetric(9)
        if ret != 0:
            raise RuntimeError('the diffraction pattern database is not loaded')
        self.basis = direct_basis(gmx)
        self.recip = reciprocal_basis(self.basis)
        ret, uvw, n = stem4d.getDPDBCorners(12)
        self.corners = np.array(uvw, dtype=float).reshape(4, 3)[:n] if ret == 0 else np.eye(3)
        if ret == 0:
            self._correct_corners()
        self._frames = {}

    def _correct_corners(self):
        '''
        Make the corners zone axes [u v w]. They are, as *vertices* gives them, but dpgen up to
        emaps 2.16.0 took the directions between them for reciprocal lattice components: the
        patterns of such a database lie between the plane normals with the corners' indices. The
        two are the same for a cubic crystal. For another, the right reading is the one that has
        a pattern next to every corner.
        '''
        def unit(v):
            return v / np.linalg.norm(v, axis=1, keepdims=True)

        zones, normals = unit(self.corners @ self.basis), unit(self.corners @ self.recip)
        if np.allclose(zones, normals, atol=1e-4):
            return
        ret, n = self._s.getDPDBSize()
        if ret != 0 or n <= 0:
            return
        beams = unit(np.array([self._s.getDPDBBeam(k)[1:4] for k in range(n)]) @ self.recip)
        # how close the nearest pattern comes to the corner it's furthest from
        if (normals @ beams.T).max(axis=1).min() > (zones @ beams.T).max(axis=1).min():
            self.corners = _zone_axes(self.corners, self.basis)

    def pattern(self, idp):
        ret, refl, ng = self._s.getDPDBPattern(int(idp), 6 * 256)
        if ret == 0 and ng > 256:
            ret, refl, ng = self._s.getDPDBPattern(int(idp), 6 * ng)
        if ret != 0:
            raise RuntimeError(f'database pattern {idp} is not available')
        return np.array(refl, dtype=float).reshape(-1, 6)[:ng]

    def beam(self, idp):
        '''
        Database pattern *idp*'s beam direction as a unit vector in the crystal frame. dpgen
        stores it in reciprocal lattice components (along a*, b*, c*).
        '''
        ret, bx, by, bz, _, _ = self._s.getDPDBBeam(int(idp))
        if ret != 0:
            raise RuntimeError(f'database pattern {idp} is not available')
        b = np.array([bx, by, bz]) @ self.recip
        return b / np.linalg.norm(b)

    def frame(self, idp):
        '''
        Rotation from the crystal frame to database pattern *idp*'s frame (x, y, beam): the
        pattern's reflections fitted to their positions, with its beam direction along z.

        The reflections lie on the Ewald sphere, a little off the plane of the pattern: each at
        its height along the beam. Taking them for flat, as pyEMAPS 2.19.0 did, tilts the frame
        by up to a degree, and for a few patterns turns the beam round.
        '''
        if idp not in self._frames:
            r = self.pattern(idp)
            g = r[:, :3] @ self.recip
            b = self.beam(idp)
            q = np.c_[r[:, 3:5], g @ b]
            # the beam weighs as much as all the reflections together; it fixes the frame
            # even when the reflections are few or in a line
            w = np.sqrt(max(np.sum(g * g), 1e-6))
            self._frames[idp] = fit_rotation(np.vstack([g, w * b]), np.vstack([q, [0.0, 0.0, w]]))
        return self._frames[idp]

    def orientation(self, idp, rotation, mirror=False):
        '''
        The orientation matrix of a pattern that matches database pattern *idp*, or with *mirror*
        its mirror image, turned by *rotation* degrees.

        A database pattern is drawn for electrons travelling against its beam direction, seen with
        y up. In the image y is down, so the electrons travel into it, along the beam direction.
        Each reflection g is then seen where -g was drawn, which turns the pattern's frame by
        180 degrees about the beam. In the mirror image (y negated) each reflection stays itself
        and the electrons travel against the beam direction: the frame turned 180 degrees about x.
        '''
        turn = np.diag([1.0, -1.0, -1.0]) if mirror else _HALF_TURN
        return image_rotation(rotation) @ turn @ self.frame(idp)
