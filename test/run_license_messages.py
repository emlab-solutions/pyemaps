# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Check what the advanced features say when they can't run for want of a license.

    python run_license_messages.py     # any arguments (such as ci_sanity's "-bc all") are ignored

Every advanced feature (multislice, diffraction pattern databases, 4D-STEM) gives the same
message for the same license state, from pyemaps.errors.license_message:

* no license: start the free trial with "pyemaps -l trial";
* expired (a trial that has ended): get a license, the core features keep working;
* unreadable: "pyemaps -l info", then support.

The checks map each feature's backend code to its message without running anything licensed,
so they don't depend on this computer's license. Exits 1 if any check fails.
'''
import os
import re
import sys

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')

from pyemaps.errors import (LicenseError, XDPImageError, license_message,   # noqa: E402
                            LICENSE_NONE, LICENSE_EXPIRED, LICENSE_UNREADABLE)

failures = []


def check(name, fn):
    try:
        note = fn()
        print(f'PASS  {name}: {note}')
    except Exception as e:                          # noqa: BLE001 - report every failure
        failures.append(name)
        print(f'FAIL  {name}: {type(e).__name__}: {e}')


def raised(fn, cls):
    '''The message of the *cls* that fn() raises.'''
    try:
        fn()
    except cls as e:
        return str(e)
    raise AssertionError(f'no {cls.__name__}')


def c_messages():
    none = license_message('Multislice simulation', LICENSE_NONE)
    assert none.startswith('Multislice simulation is an advanced feature'), none
    assert '"pyemaps -l trial"' in none and 'Try it free' in none, none
    assert 'core features need no license' in none, none

    ended = license_message('Multislice simulation', LICENSE_EXPIRED)
    assert ended.startswith('Your free pyEMAPS trial has ended, and multislice simulation'), ended
    assert 'pyemaps -l <license token>' in ended and 'support@emlabsoftware.com' in ended, ended
    assert 'core features keep working' in ended, ended
    assert 'pyemaps -l trial' not in ended, 'an ended trial must not suggest another trial'
    for m in (none, ended):         # LicenseSpring sets the trial's length; none is written here
        assert not re.search(r'\d+[- ]day', m), m

    unreadable = license_message('Phase mapping', LICENSE_UNREADABLE)
    assert 'could not read its license' in unreadable and 'pyemaps -l info' in unreadable
    return 'no license, trial ended and unreadable each have their own message'


def c_multislice():
    from pyemaps.probe import _check_license
    assert raised(lambda: _check_license(5), LicenseError) == license_message(
        'Multislice simulation', LICENSE_NONE)
    assert raised(lambda: _check_license(8), LicenseError) == license_message(
        'Multislice simulation', LICENSE_EXPIRED)
    assert 'not in this emaps package' in raised(lambda: _check_license(6), LicenseError)
    _check_license(0)
    _check_license(7)            # MKL's FFT failure: not a license error
    return 'errors 5 (none) and 8 (trial ended) give the shared messages; 6 and 7 are not license states'


def c_stem4d():
    from emaps import PKG_TYPE, TYPE_FREE
    if PKG_TYPE == TYPE_FREE:
        return 'skipped: no 4D-STEM features in the free emaps'
    from emaps.stem4d import stem4d
    from pyemaps.stackimg import _check_scan_call, _check_phase_map
    for code, state in ((stem4d.LICENSE_NONEXISTENT, LICENSE_NONE),
                        (stem4d.LICENSE_EXPIRED, LICENSE_EXPIRED),
                        (stem4d.LICENSE_OTHERS, LICENSE_UNREADABLE)):
        assert raised(lambda: _check_scan_call(code, 'Averaging the patterns'),
                      XDPImageError) == license_message('Averaging the patterns', state)
        assert raised(lambda: _check_phase_map(code, 'start the phase map'),
                      XDPImageError) == license_message('Phase mapping', state)
    _check_scan_call(0, 'Averaging the patterns')
    return 'the scan-analysis and phase-map codes give the shared messages'


def main():
    check('the three messages', c_messages)
    check('multislice codes', c_multislice)
    check('4D-STEM codes', c_stem4d)
    if failures:
        print(f'++++++ License message checks FAILED: {len(failures)} of 3 ++++++')
        return 1
    print('++++++ License message checks SUCCEEDED: 3 checks ++++++')
    return 0


if __name__ == '__main__':
    sys.exit(main())
