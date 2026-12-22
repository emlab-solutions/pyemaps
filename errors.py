# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
The exceptions pyEMAPS raises when input data is invalid or a calculation fails. Each one
has a ``message`` attribute with its error message.

.. Author:             EMLab Solutions, Inc.
.. Date Created:       June 28, 2022
"""

import warnings as _warnings


class PyemapsWarning(UserWarning):
    """
    The category of the warnings pyEMAPS gives, such as that dynamic diffraction images will
    take long or need much of the free memory. They print as ``User Warning: <message>``,
    without Python's file name, line number and source line, which point inside pyEMAPS rather
    than at your code. Being a ``UserWarning``, they are filtered and caught as before:

    .. code-block:: python

        import warnings
        from pyemaps import PyemapsWarning

        warnings.simplefilter('ignore', PyemapsWarning)     # silence pyEMAPS' warnings
    """
    pass


def _format_warning(message, category, filename, lineno, line=None,
                    _python_format=_warnings.formatwarning):
    '''pyEMAPS' warnings as "User Warning: <message>"; any other warning as Python shows it.'''
    if isinstance(category, type) and issubclass(category, PyemapsWarning):
        return f'User Warning: {message}\n'
    return _python_format(message, category, filename, lineno, line)


if not getattr(_warnings.formatwarning, '_pyemaps', False):     # once, even on a reload
    _format_warning._pyemaps = True
    _warnings.formatwarning = _format_warning


class pyemapsError(Exception):
    """
    Reserved for future use; not raised.
    """
    pass # reserved for later

    
class CrystalClassError(Exception):
    """
    Raised when a crystal can't be created, validated or loaded into the backend.
    """
    def __init__(self, message):
        self.message = str(f'Error creating pyemaps crystal object with message:\n{message}')
        super().__init__(self.message)

class XTLError(Exception):
    """
    Raised when a crystal data (``.xtl``) file can't be read or has invalid data.
    """
    def __init__(self, fn='', message=''):
        self.message = str(f'Error importing XTL file {fn}: {message}')
        super().__init__(self.message)

class CIFError(Exception):
    """
    Raised when a CIF file can't be read or has invalid data.
    """
    def __init__(self, fn='', message=''):
        self.message = str(f'Error importing CIF file {fn}: {message}')
        super().__init__(self.message)

class CellError(Exception): 
    """
    Base class for invalid cell constants.
    """
    def __init__(self, message):
        self.message = message
        super().__init__(self.message)

class CellValueError(CellError):
    """
    Raised when a cell length or angle is invalid.
    """
    def __init__(self, ty=0, cn='', detail=''):
        self.message = str(f'Invalid cell length value for {cn}') if ty ==1 else \
                       str(f'Invalid cell angle value for {cn}')
        if detail:
            self.message += f': {detail}'
        super().__init__(self.message)

class CellDataError(CellError):
    """
    Raised when the cell constants as a whole are invalid.
    """
    def __init__(self, message = 'invalid cell data'):
        self.message = message
        super().__init__(self.message)

class SPGError(Exception):
    """
    Raised when space group data is invalid or can't be identified.
    """
    def __init__(self, message):
        self.message = message
        super().__init__(self.message)

class SPGITMumberNotInRangeError(SPGError):
    """
    Raised when a space group number is out of range.
    """
    def __init__(self, nummax):
        self.message = str(f'Space Group IT number is not in (1, {nummax}) range')
        super().__init__(self.message)

class SPGSettingNotInRangeError(SPGError):
    """
    Raised when a space group setting is out of range.
    """
    def __init__(self, setmax):
        self.set_max = setmax
        self.message = str(f'Space Group Setting is not in (1, {setmax}) range')
        super().__init__(self.message)

class SPGInvalidDataInputError(SPGError):
    """
    Raised when space group data has the wrong form.
    """
    def __init__(self, message = 'Invalid Space group data entered'):
        self.message = message
        super().__init__(self.message)

class UCError(Exception):
    """
    Raised when the atoms in the unit cell are invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Invalid unit cell data: {message}')
        super().__init__(self.message)

# Diffraction pattern errors
class DPError(Exception):
    """
    Raised when a kinematic diffraction pattern can't be generated or is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Invalid diffraction pattern: {message}')
        super().__init__(self.message)

class PointError(DPError):
    """
    Raised when a :py:class:`~pyemaps.kdiffs.Point` is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error creating Point object: {message}')
        super().__init__(self.message)

class LineError(DPError):
    """
    Raised when a :py:class:`~pyemaps.kdiffs.Line` (Kikuchi or HOLZ line) is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error creating Line object: {message}')
        super().__init__(self.message)

class PIndexError(DPError):
    """
    Raised when an :py:class:`~pyemaps.kdiffs.Index` (Miller indices of a diffracted beam) is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error creating Index object: {message}')
        super().__init__(self.message)

class DiskError(DPError):
    """
    Raised when a :py:class:`~pyemaps.kdiffs.Disk` (diffracted beam) is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error creating Disk object: {message}')
        super().__init__(self.message)

class DPListError(Exception):
    """
    Raised when a list of diffraction patterns, :py:class:`DPList <pyemaps.kdiffs.Diffraction>`, is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error creating DP list: {message}')
        super().__init__(self.message)

class BlochError(Exception):
    """
    Raised when a dynamic diffraction simulation fails or its input is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error generating dynamic diffraction: {message}')
        super().__init__(self.message)

# EM controls

class EMCError(Exception):
    """
    Raised when microscope or simulation controls are invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error creating EMC object: {message}')
        super().__init__(self.message)

class BlochListError(Exception):
    """
    Raised when a list of dynamic diffraction images, :py:class:`BImgList <pyemaps.ddiffs.BlochImgs>`, is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error creating blochList object: {message}')
        super().__init__(self.message)

class StereodiagramError(Exception):
    """
    Raised when a stereodiagram can't be generated.
    """
    def __init__(self, message=''):
        self.message = str(f'Error generating stereodiagram: {message}')
        super().__init__(self.message)

class MxtalError(Exception):
    """
    Raised when a crystal structure can't be built, or its data is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error generating mxtal: {message}')
        super().__init__(self.message)


class CSFError(Exception):
    """
    Raised when structure factors can't be calculated, or their input is invalid.
    """
    def __init__(self, message=''):
        self.message = str(f'Error generating structure factors: {message}')
        super().__init__(self.message)


class PowderError(Exception):
    """
    Raised when a powder diffraction profile can't be calculated.
    """
    def __init__(self, message=''):
        self.message = str(f'Error generating powder diffraction: {message}')
        super().__init__(self.message)


class XDPImageError(Exception):
    """
    Raised when an experimental image (:py:class:`~pyemaps.stackimg.StackImage`) is invalid or can't be loaded or analyzed.
    """
    def __init__(self, message=''):
        self.message = str(f'{message}')
        super().__init__(self.message)


# Why an advanced feature can't run: no license, an expired one (a trial that has ended), or one
# that couldn't be read
LICENSE_NONE, LICENSE_EXPIRED, LICENSE_UNREADABLE = 'none', 'expired', 'unreadable'


def license_message(feature, state):
    '''
    The message for an advanced feature that can't run for want of a license. *feature* names
    it as a sentence starts ("Multislice simulation"); *state* is ``LICENSE_NONE``,
    ``LICENSE_EXPIRED`` or ``LICENSE_UNREADABLE``. Every advanced feature says the same thing,
    and says that the core features need no license.
    '''
    if state == LICENSE_EXPIRED:
        return (f'Your free pyEMAPS trial has ended, and {feature[:1].lower()}{feature[1:]} is '
                'an advanced feature. To keep using it, get a license from '
                'support@emlabsoftware.com, then run "pyemaps -l <license token>". The core '
                'features keep working without a license.')
    if state == LICENSE_UNREADABLE:
        return (f'{feature} is an advanced feature, and pyEMAPS could not read its license. Run '
                '"pyemaps -l info" to see it, and contact support@emlabsoftware.com if this '
                'persists.')
    return (f'{feature} is an advanced feature, and no pyEMAPS license is active. Try it free: '
            'run "pyemaps -l trial" (it needs an internet connection once). The core '
            'features need no license.')


class LicenseError(Exception):
    """
    Raised when an advanced feature is used without an active pyEMAPS license, after a trial
    has ended, or when the feature isn't in this emaps package: the multislice simulations of
    :py:class:`~pyemaps.probe.Probe` (:py:meth:`~pyemaps.probe.Probe.crystal_exit_wave` and
    :py:meth:`~pyemaps.probe.Probe.crystal_ronchigram`) and diffraction pattern database
    generation (:py:meth:`~pyemaps.crystals.Crystal.generateDPDB`). The message says what to do:
    ``pyemaps -l trial`` starts a free trial, and support@emlabsoftware.com has licenses.
    The 4D-STEM features raise :py:class:`XDPImageError` with the same message.
    """
    def __init__(self, message=''):
        self.message = str(f'{message}')
        super().__init__(self.message)
