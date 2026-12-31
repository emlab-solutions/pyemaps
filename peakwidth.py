# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
The width of the diffraction spots in experimental patterns, for the peak search of the 4D-STEM
functions when *sigma* isn't given (see :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation`).
"""
import math

import numpy as np

_SPOTS = 8                      # at most this many spots are taken from each pattern of a scan
_LEAST = 30                     # and at least this many are needed in all: with fewer, they
                                # barely stand out and look narrower than they are
_SNR = 8.0                      # a spot must stand out from the noise this many times


class TooFewSpots(ValueError):
    """The patterns have too few diffraction spots that stand out from the noise."""


def spot_width(patterns, center, rmin):
    """
    Measure the diffraction spots of *patterns*, an array [pattern, row, column] with the direct
    beam at *center* (column, row), further than *rmin* pixels from it.

    Returns half their full width at half maximum, in pixels, and how many spots were measured.
    Raises TooFewSpots if too few stand out.
    """
    rows, cols = patterns.shape[1:]
    yy, xx = np.indices((rows, cols))
    dist = np.hypot(xx - center[0], yy - center[1])
    ring = np.floor(dist + 0.5).astype(int)
    counts = np.bincount(ring.ravel())
    middle = np.cumsum(counts) - counts + counts // 2
    flat = []                   # less each ring's median: the direct beam and the background
    for p in patterns:
        p = np.asarray(p, dtype=np.float64)
        flat.append(p - _sorted_rings(p, ring, counts)[middle][ring])
    noise = [_ring_noise(p, ring, counts) for p in flat]
    most = max(_SPOTS, 200 // len(flat))
    least = min(_LEAST, 4 * len(flat))          # one pattern can't be indexed with fewer than 4
    largest = max(3, min(rows, cols) // 16 * 2 + 1)

    def box(half):
        # the size of box, an odd number of pixels, that suits spots of this half width
        return min(max(3, 2 * int(0.6 * half + 0.5) + 1), largest)

    def measure(m):
        # the half width of the spots found with a box of m pixels, and how many there are
        found = [_spots(p, q, dist > rmin + m / 2, m, most) for p, q in zip(flat, noise)]
        n = sum(len(x) for x in found)
        if n < least:
            return None, n
        profiles = np.array([x for p, y in zip(flat, found) for x in _profiles(p, y, m)])
        # by brightness, or the noise's faint peaks, which can be many, outvote the spots
        y = _weighted_median(profiles, np.array([mean for x in found for *_, mean in x]))
        r = np.arange(y.size)
        return _fit_width(r, y, np.maximum(r, 0.25)), n

    # the box has to suit the spots: a small one finds the noise's peaks on faint, wide spots,
    # and a large one misses small spots
    m = box(_first_width(flat, dist > rmin))
    half, n = measure(m)
    while half is None:
        if m == 3:
            raise TooFewSpots(f'only {n} stand{"s" if n == 1 else ""} out from the noise' if n
                              else 'none stands out from the noise')
        m = m // 4 * 2 + 1                      # about half the box
        half, n = measure(m)
    tried = {m}
    while box(half) not in tried:
        m = box(half)
        tried.add(m)
        better, count = measure(m)
        if better is None:
            break
        half, n = better, count
    return half, n


def search_sigma(half):
    """
    The peak search's *sigma* for spots of this half width: 10% more, rounded up to the next half
    pixel, and at least 2 pixels. Up to about 1.5 times the half width indexes as well, but less than
    it can lose most of the peaks, above all of disks, and so does a kernel of only a few pixels.
    """
    return max(2.0, math.ceil(2.2 * half) / 2)


def _weighted_median(values, weights):
    # the median of each column of *values*, in which each row counts by its weight; NaN doesn't
    order = np.argsort(values, axis=0)                      # NaN last
    values = np.take_along_axis(values, order, axis=0)
    sums = np.where(np.isfinite(values), weights[order], 0.0).cumsum(axis=0)
    middle = np.argmax(sums >= sums[-1] / 2, axis=0)
    return np.take_along_axis(values, middle[None], axis=0)[0]


def _box_means(a, m):
    # the means over m x m pixels (m odd), with the edges repeated
    p = np.pad(a, m // 2, mode='edge')
    p = np.pad(p.cumsum(axis=0).cumsum(axis=1), ((1, 0), (1, 0)))
    return (p[m:, m:] - p[:-m, m:] - p[m:, :-m] + p[:-m, :-m]) / m ** 2


def _sorted_rings(values, ring, counts):
    # *values* sorted within each ring, the rings one after the other
    low = values.min()
    step = 2 * (values.max() - low) or 1.0
    start = np.repeat(np.arange(counts.size), counts) * step
    return np.sort((ring * step + (values - low)).ravel()) - start + low


def _overall_noise(values):
    # the noise of *values*, by the lowest 75% of them, or by all of them if those are all 0
    low = np.sort(np.abs(values), axis=None)
    part = np.sqrt(np.mean(low[:max(1, int(0.75 * low.size))] ** 2)) / 0.605
    return part or np.sqrt(np.mean(low ** 2))


def _ring_noise(flat, ring, counts):
    # each pixel's noise, by how much the pixels of its ring differ from the mean of their
    # neighbors: more near the direct beam, and little affected by the spots
    p = np.pad(flat, 1, mode='edge')
    rough = np.abs(flat - (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4)
    square = _sorted_rings(rough, ring, counts) ** 2 / 1.25
    total = np.concatenate(([0.0], np.cumsum(square)))
    start = np.cumsum(counts) - counts
    keep = np.maximum(1, (0.75 * counts).astype(int))
    part = np.sqrt(np.maximum(total[start + keep] - total[start], 0) / keep) / 0.605
    every = np.sqrt(np.maximum(total[start + counts] - total[start], 0) / np.maximum(counts, 1))
    return np.where(part > 1e-6 * every, part, every)[ring]


def _fit_width(r, y, weight):
    # half the full width at half maximum of the Gaussian, on a flat background, that fits y(r)
    # best out to about twice the distance where y falls to half
    ok = np.isfinite(y)
    r, y, weight = r[ok], y[ok], weight[ok]
    below = np.flatnonzero(y < y[:2].max() / 2)
    drop = r[below[0]] if below.size else r[-1]
    n = max(4, np.count_nonzero(r <= 2 * drop))
    r, y, root = r[:n], y[:n], np.sqrt(weight[:n])
    best = (np.inf, 0.5)
    for half in np.geomspace(0.5, 2.0 * drop + 1, 80):
        a = np.stack([np.exp(-math.log(2) * (r / half) ** 2), np.ones(r.size)], axis=1)
        fit = np.linalg.lstsq(a * root[:, None], y * root, rcond=None)[0]
        if fit[0] > 0:
            best = min(best, (np.sum(((a @ fit - y) * root) ** 2), half))
    return float(best[1])


def _first_width(flat, outside):
    # about the spots' half width, by how far a pattern can be shifted and still be like itself.
    # Random noise is like itself only unshifted, so however much there is, it doesn't count
    rows, cols = outside.shape
    reach = min(rows, cols) // 4
    dy, dx = np.meshgrid(np.fft.fftfreq(rows, 1 / rows), np.fft.fftfreq(cols, 1 / cols),
                         indexing='ij')
    k = np.floor(np.hypot(dy, dx) + 0.5).astype(int)
    near = k <= reach
    counts = np.bincount(k[near])
    total = np.zeros(reach + 1)
    for d in flat:
        a = np.where(outside, np.maximum(d, 0), 0)
        b = a * a
        scale = np.sqrt(np.sum(b[:, 1:] * b[:, :-1]) + np.sum(b[1:] * b[:-1]))
        if scale > 0:
            like = np.fft.irfft2(np.abs(np.fft.rfft2(a)) ** 2, a.shape) / scale
            total += np.bincount(k[near], like[near]) / counts
    if not total[1] > 0:
        return 0.0
    r = np.arange(1, reach + 1)
    return _fit_width(r, total[1:], r) / math.sqrt(2)


def _spots(flat, noise, outside, m, most):
    # the brightest spots, by their means over m x m pixels: [(row, column, mean)]
    means = _box_means(flat, m)
    least = _SNR * np.maximum(noise / m, _overall_noise(means))
    # simulated patterns without noise still have rounding errors
    least = np.maximum(least, 1e-6 * np.abs(means).max())
    p = np.pad(means, 1, mode='edge')           # local maxima only, not the flank of a bright spot
    top = np.max([p[i:i + flat.shape[0], j:j + flat.shape[1]] for i in range(3) for j in range(3)],
                 axis=0)
    left = np.where(outside & (means > least) & (means == top), means, 0.0)
    left[:m] = left[-m:] = left[:, :m] = left[:, -m:] = 0.0
    spots = []
    while len(spots) < most:
        r, c = np.unravel_index(np.argmax(left), left.shape)
        if not left[r, c] > 0:
            break
        spots.append((r, c, means[r, c]))
        left[max(0, r - 2 * m):r + 2 * m + 1, max(0, c - 2 * m):c + 2 * m + 1] = 0.0
    return spots


def _profiles(flat, spots, m):
    # each spot's mean 0, 1, 2 ... pixels from its centroid, in units of its mean over the box
    reach = max(8, min(4 * m, min(flat.shape) // 4))
    wide = np.pad(flat, reach, constant_values=np.nan)
    gy, gx = np.mgrid[-reach:reach + 1, -reach:reach + 1]
    near = np.hypot(gx, gy) <= m
    out = []
    for r, c, mean in spots:
        win = wide[r:r + 2 * reach + 1, c:c + 2 * reach + 1]
        inside = np.isfinite(win)
        weight = np.where(near & inside, np.maximum(np.nan_to_num(win) - mean / 4, 0), 0)
        total = weight.sum()                    # above 0: the box has pixels above its mean / 4
        dist = np.hypot(gx - (weight * gx).sum() / total, gy - (weight * gy).sum() / total)
        k = np.floor(dist + 0.5).astype(int)
        inside &= k <= reach
        counts = np.bincount(k[inside], minlength=reach + 1)
        with np.errstate(invalid='ignore', divide='ignore'):
            out.append(np.bincount(k[inside], win[inside], reach + 1) / counts / mean)
    return out
