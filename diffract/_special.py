# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Atoms on special positions, and the symmetry operators that the simulations share.

emaps applies the space group's operators to each atom, and takes two images for one atom only
if they agree to about 1e-5. An atom at 1/3, 2/3, z written as 0.3333, 0.6667, z was therefore
three atoms 1e-4 apart, and its structure factors three times too large.
'''
import numpy as np

# Moves smaller than this are left out: emaps already takes such images for one atom.
_SMALLEST_MOVE = 2e-6


def operators(spg):
    '''
    The operators of *spg*, an SPG, with every centring translation: (rotations, translations),
    arrays of n x 3 x 3 whole numbers and n x 3, the identity first. None if pyEMAPS' table
    doesn't have them.
    '''
    from ..fileutils import _space_group_settings
    for s in _space_group_settings():
        if (s.number, s.setting) == (spg._number, spg._setting):
            if s.operators is None:
                return None
            # the table's 1/3 may be written with a few decimals
            ops = [(r, np.round(24 * (np.array(t) + c)) / 24)
                   for c in s.centring for r, t in s.operators]
            return np.array([r for r, _ in ops]), np.array([t for _, t in ops]) % 1.0
    return None


def _last_place(v):
    '''One unit in the last decimal place of *v*, or 0 for a value with fewer than 3 decimals,
    such as 0.25, which is taken as exact.'''
    digits, _, exponent = repr(float(v)).partition('e')
    decimals = len(digits.partition('.')[2].rstrip('0')) - int(exponent or 0)
    return 10.0 ** -decimals if decimals >= 3 else 0.0


def special_positions(positions, spg):
    '''
    Fractional *positions*, n x 3, with each one that is a special position of *spg* rounded
    to 3 or more decimals moved onto it. A position moves by less than one unit in the last
    place of each coordinate (values are also cut off, as 0.6666 for 2/3), so an atom near a
    symmetry element, but not there by rounding, stays where it is.
    '''
    out = np.array(positions, dtype=float)
    places = np.array([[_last_place(v) for v in p] for p in out]).reshape(out.shape)
    if not places.any():
        return out
    ops = operators(spg)
    if ops is None:
        return out
    rotations, translations = ops
    # how far rounding can take an atom on a symmetry element from its image
    spread = np.abs(rotations - np.eye(3))
    for k, (x, place) in enumerate(zip(out, places)):
        if not place.any():
            continue

        def moves(p):
            d = p @ rotations.transpose(0, 2, 1) + translations - p
            return d - np.round(d)

        fixing = np.all(np.abs(moves(x)) <= spread @ place + 1e-9, axis=1)
        # the mean of the images is the nearest point that all these operators leave in place
        new = x + moves(x)[fixing].mean(axis=0)
        if np.abs(moves(new)[fixing]).max() > 1e-9:
            continue            # the operators share no point within the rounding
        move = np.abs(new - x)
        if move.max() > _SMALLEST_MOVE and np.all(move <= place + 1e-9):
            out[k] = new
    return out
