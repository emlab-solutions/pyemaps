# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
What the simulation backend holds: one crystal, and one Bloch session, for the whole process.

This is the only record of both. A crystal that kept its own would be wrong as soon as another one
was loaded, and so would a copy of it: simulations then used the other crystal's data, or
memory already freed, which ends the Python process.
"""
import weakref

from . import bloch, dif
from ..errors import BlochError, CrystalClassError

_crystal = None     # a weak reference to the crystal whose data is in the backend
_data = None        # that data: (its key, the arguments of dif.loadcrystal)
_session = None     # the running Bloch session: (a weak reference to its crystal, its _data)


def loaded_crystal():
    """The crystal whose data is in the backend, or None."""
    return _crystal() if _crystal is not None else None


def loaded_key():
    """The key that the data in the backend was loaded with, or None."""
    return _data[0] if _data is not None else None


def load(crystal, key, args):
    """
    Put *crystal*'s data, *args*, in the backend, in place of any other crystal's. *key* is
    everything in the crystal that the data comes from, to tell later whether it was edited.
    """
    global _crystal, _data
    _crystal = _data = None
    if dif.loadcrystal(**args) != 0:
        dif.crystaldelete()     # remove any memory from the backend
        raise CrystalClassError('Failed to load crystal')
    _crystal, _data = weakref.ref(crystal), (key, args)


def unload(crystal):
    """Remove *crystal*'s data from the backend, if it's there."""
    global _crystal, _data
    if loaded_crystal() is crystal:
        dif.crystaldelete()
        _crystal = _data = None


def start_session(crystal):
    """Record that the Bloch session now in the backend is *crystal*'s, with the data loaded."""
    global _session
    _session = (weakref.ref(crystal), _data)
    crystal._session_ended_by = None


def end_session(crystal):
    """
    Free the Bloch session's memory, including what's left of one that failed to start. Another
    crystal's session stays.
    """
    global _session
    owner = _session[0]() if _session is not None else None
    if owner is not None and owner is not crystal:
        return
    _session = None
    dif.diff_delete()
    bloch.free_bloch()


def replace_session(crystal, method):
    """
    Before *crystal*'s *method* runs a simulation that replaces the beams and the microscope
    settings in the backend: end the Bloch session that uses them, if one is running.
    """
    if _session is None:
        return
    owner = _session[0]()
    end_session(owner)
    if owner is not None:
        whose = 'its' if owner is crystal else f"{crystal.name}'s"
        owner._session_ended_by = f'{whose} {method}'


def use_session(crystal):
    """
    Before reading the Bloch session: check that *crystal*'s is running, or BlochError. Other
    calculations may have loaded another crystal since, or this one after an edit, so load the
    data that the session started with again if so: the session still uses its metric tensor.
    """
    if _session is None or _session[0]() is not crystal:
        by = getattr(crystal, '_session_ended_by', None)
        if by is not None:
            raise BlochError(f"{crystal.name}'s Bloch session has ended, because {by} ran: the "
                             f'simulation backend holds one of them at a time. Start the session '
                             f'again with beginBloch, and get its results first')
        raise BlochError(f'{crystal.name} has no Bloch session: start one with beginBloch, and '
                         f'get its results before endBloch')
    key, args = _session[1]
    if loaded_crystal() is not crystal or loaded_key() != key:
        load(crystal, key, args)
