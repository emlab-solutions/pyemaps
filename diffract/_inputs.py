# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""Checks of the inputs that the simulations share."""


def whole_numbers(value, shape, name, error):
    '''
    *value* as an integer array of *shape*, in which None is any length, or *error*. emaps takes
    these inputs as integers, and f2py cuts decimals off without a word: 2.7 ran as 2. Whole
    numbers given as decimals, such as 3.0, are fine.
    '''
    import numpy as np
    try:
        a = np.array(value, dtype=float)
    except (TypeError, ValueError):
        a = None
    if a is None or a.ndim != len(shape) or \
            any(n is not None and n != m for n, m in zip(shape, a.shape)):
        size = ' × '.join('n' if n is None else str(n) for n in shape)
        raise error(f'{name} must be {size} whole numbers, not {value!r}')
    if not np.all(np.isfinite(a)) or np.any(a != np.round(a)):
        raise error(f'{name} must be whole numbers, not {value!r}')
    return a.astype(int)
