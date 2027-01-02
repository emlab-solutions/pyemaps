# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
Fileutils is a helper module in assisting pyemaps file i/o functions.
Its methods include reading crystal data files and writing simulation 
output files. 

It also detects pyemaps data home environment variables and directs
file i/o accoridng to the rule set in :ref:`Environment Variables <Environment Variables>`.

.. Author:     EMLab Solutions, Inc.
.. Date:       September 26th, 2022    
"""


from pathlib import Path
from decimal import Decimal
from typing import NamedTuple, Optional
import functools
import math
import os
import re
import warnings

# ------------------pyemaps data file and locations-------------
#             set by PYEMAPS_DATAHOME 
#             -- location to retrieve data and put darta
# 


pyemaps_datahome = None

def find_datahome():
    """
    Return the pyEMAPS data folder.

    That's the folder named by the ``PYEMAPS_DATA`` environment variable, or by the older
    ``PYEMAPS_CRYSTALS`` if it's set. The folder is created if it doesn't exist, with the folders
    above it. If neither variable is set, the current working directory is used, and also, with a
    warning, if the folder can't be created, for example because it's the name of a file.
    See :ref:`Environment Variables <Environment Variables>`.

    :return: the folder's path.
    :rtype: str
    """
    bLegacy = False
    if 'PYEMAPS_CRYSTALS' in os.environ:
        bLegacy = True

    env_name = 'PYEMAPS_CRYSTALS' if bLegacy else 'PYEMAPS_DATA'

    # defaults to current working directory
    datahome = os.getcwd()

    # but find pyeamsp home if exists
    if env_name in os.environ:
        pyemaps_home = os.getenv(env_name)
        
        if Path(pyemaps_home).is_dir():
            datahome = pyemaps_home
        else:
            try:
                os.makedirs(pyemaps_home, exist_ok=True)

            except OSError as e:
                # can't create the directory, fall back to current directory
                why = 'it is a file' if os.path.exists(pyemaps_home) else e.strerror or str(e)
                warnings.warn(f"{env_name} is {pyemaps_home}, which can't be the data folder "
                              f'({why}), so pyEMAPS uses the current folder, {datahome}.',
                              PyemapsWarning, stacklevel=2)
            else:
                datahome = pyemaps_home
                   
    return datahome


def auto_fn(cn):
    """
    Make a file name for simulation output from a crystal name and the current time.

    :param cn: the crystal name.
    :type cn: str
    :return: the name, ``<cn>-<yyyymmddHHMMSS>``, without an extension.
    :rtype: str
    """
    import datetime

    curr_time  = datetime.datetime.now().strftime("%Y%m%d%H%M%S")

    return cn + '-' + curr_time

def find_pyemaps_datahome(home_type='crystals'):
    """
    Return the folder for one kind of pyEMAPS data: a subfolder of the pyEMAPS data folder
    (:py:func:`~pyemaps.fileutils.find_datahome`), created if needed.

    :param home_type: the subfolder name, for example:

        - ``crystals``: crystal data files.
        - ``bloch``: dynamic diffraction output.
        - ``mxtal``: ``.xyz`` files from :py:meth:`~pyemaps.crystals.Crystal.writeXYZ`.
        - ``stereo``: stereodiagram plots.

    :type home_type: str, optional
    :return: the folder's path. If the legacy ``PYEMAPS_CRYSTALS`` variable is set, or the
        subfolder can't be created, the data folder itself.
    :rtype: str
    """
    
    global pyemaps_datahome
    if pyemaps_datahome is None:
        pyemaps_datahome = find_datahome()

    if 'PYEMAPS_CRYSTALS' in os.environ:
        return pyemaps_datahome # done when legacy

    # if the environment home folder does extists
    
    pyemaps_home = os.path.join(pyemaps_datahome, home_type)

    if Path(pyemaps_home).is_dir():
        return pyemaps_home

    try:
        os.mkdir(pyemaps_home)
    except OSError:
        print(f'failed to create {home_type} folder in pyemaps data home directory {pyemaps_datahome}')
        print(f'{pyemaps_datahome} will be used to host {home_type} data instead')
        return pyemaps_datahome
    else: 
        return pyemaps_home

# Sample data too large for the package, kept on Zenodo: the file's name, then its URL, size in
# bytes and MD5 checksum, as the Zenodo record gives them
SAMPLE_DATA = {
    'adftest900.im3': ('https://zenodo.org/records/14028793/files/adftest900.im3?download=1',
                       471859208, '81d8f8cad15f7fb51c2845505e7209a7'),
}


def sample_data_folder():
    """
    Return the folder that pyEMAPS downloads sample data into (:py:func:`sample_data`): the
    same folder wherever a sample or notebook runs from, and kept when pyEMAPS is upgraded.
    It's the ``sample_data`` folder of the pyEMAPS data folder when ``PYEMAPS_DATA`` (or the
    older ``PYEMAPS_CRYSTALS``) is set, and otherwise of your own pyEMAPS folder:
    ``%LOCALAPPDATA%\\EMLabSolutionsInc\\pyEMAPS`` on Windows, ``~/.local/share/pyemaps``
    elsewhere. The folder isn't created until something is downloaded into it.

    :return: the folder's path.
    :rtype: str
    """
    import sys

    if os.environ.get('PYEMAPS_DATA') or os.environ.get('PYEMAPS_CRYSTALS'):
        return os.path.join(find_datahome(), 'sample_data')
    if sys.platform == 'win32' and os.environ.get('LOCALAPPDATA'):
        base = os.path.join(os.environ['LOCALAPPDATA'], 'EMLabSolutionsInc', 'pyEMAPS')
    else:
        base = os.path.join(os.path.expanduser('~'), '.local', 'share', 'pyemaps')
    return os.path.join(base, 'sample_data')


def _interactive():
    """Whether a question can be asked: in a terminal, or in a Jupyter notebook."""
    import sys
    if 'ipykernel' in sys.modules:
        return True
    return sys.stdin is not None and sys.stdin.isatty()


def sample_data(name, download=None):
    """
    Return the path of a sample data file too large for the pyEMAPS package, which is kept on
    Zenodo instead, such as ``adftest900.im3``, the 4D-STEM image of the ``adf.py`` sample and
    the ``adf.ipynb`` notebook (472 MB). It is looked for among the samples, then in
    :py:func:`sample_data_folder`, and then where earlier pyEMAPS versions saved it: the
    pyEMAPS data folder and its ``sample_data`` folder. If it is in none of them, it can be
    downloaded into :py:func:`sample_data_folder`, its size and checksum checked against the
    Zenodo record, so that every sample and notebook finds it there afterwards.

    .. code-block:: python

        from pyemaps.fileutils import sample_data

        path = sample_data('adftest900.im3', download=True)

    :param name: the file's name.
    :type name: str
    :param download: ``True`` to download a missing file, ``False`` not to. By default, in a
        terminal or a Jupyter notebook, it asks first; otherwise it doesn't download.
    :type download: bool, optional
    :return: the file's path.
    :rtype: str
    :raise ValueError: if *name* isn't one of the sample data files.
    :raise FileNotFoundError: if the file is missing and isn't downloaded, or the download fails;
        the message says where to download it from and where to save it.
    """
    import sys

    if name not in SAMPLE_DATA:
        raise ValueError(f'{name} is not a pyEMAPS sample data file; they are: '
                         f'{", ".join(sorted(SAMPLE_DATA))}')
    url, size, md5 = SAMPLE_DATA[name]
    samples = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'samples')
    folder = sample_data_folder()
    # the samples' folders, whether the samples are in one folder or in a folder for each
    # feature; then the download folder; then where earlier versions saved it (the adf.ipynb
    # notebook in the data folder, adf.py in its sample_data folder)
    data = find_datahome()
    places = ([root for root, _, _ in os.walk(samples)] +
              [folder, data, os.path.join(data, 'sample_data')])
    for d in places:
        path = os.path.join(d, name)
        if os.path.isfile(path) and os.path.getsize(path) == size:
            return path

    target = os.path.join(folder, name)
    mb = round(size / 1e6)
    how = (f'{name} ({mb} MB) is not on this computer. Download it from Zenodo:\n'
           f'    {url}\n'
           f'and save it as\n'
           f'    {target}\n'
           f'or let pyEMAPS download it there:\n'
           f'    python -c "from pyemaps.fileutils import sample_data; '
           f'sample_data({name!r}, download=True)"')
    if download is None:
        download = False
        if _interactive():
            try:
                answer = input(f'{name} ({mb} MB) is not on this computer. Download it from '
                               f'Zenodo into {folder}? [y/N] ')
            except Exception:
                # nothing to read: Windows' NUL counts as a terminal, and a notebook run by
                # nbclient (run_notebooks.py) has no stdin. No answer means no.
                answer = ''
                print()
            download = answer.strip().lower() in ('y', 'yes')
    if not download:
        raise FileNotFoundError(how)
    try:
        os.makedirs(folder, exist_ok=True)
        _download(url, target, size, md5)
    except Exception as e:
        raise FileNotFoundError(f'The download failed: {e}\n\n{how}') from e
    print(f'Saved {name} as {target}; the pyEMAPS samples and notebooks find it there.')
    return target


def _download(url, target, size, md5):
    """Download *url* into *target*, showing progress, and check its *size* and *md5*."""
    import hashlib
    import urllib.request

    part = target + '.part'
    digest = hashlib.md5()
    done, shown = 0, -1
    try:
        with urllib.request.urlopen(url, timeout=60) as response, open(part, 'wb') as out:
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                percent = 100 * done // size
                if percent // 5 != shown:
                    shown = percent // 5
                    print(f'\rDownloading {os.path.basename(target)}: {percent}% '
                          f'of {round(size / 1e6)} MB', end='', flush=True)
        print()
        if done != size or digest.hexdigest() != md5:
            raise OSError(f'the file downloaded is not the one on Zenodo ({done:,} bytes, '
                          f'checksum {digest.hexdigest()})')
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)


def compose_ofn(fn, name, ty='diffraction'):
    """
    Return the path of an output file.

    :param fn: the file name. A name without a folder is put in the *ty* folder of the pyEMAPS
        data folder (:py:func:`~pyemaps.fileutils.find_pyemaps_datahome`); a path is used as
        it is.
    :type fn: str or None
    :param name: the crystal name, used to make a file name
        (:py:func:`~pyemaps.fileutils.auto_fn`) if *fn* is ``None``.
    :type name: str
    :param ty: the kind of output, which names its folder.
    :type ty: str, optional
    :return: the file's path.
    :rtype: str
    :raise FileNotFoundError: if *fn* includes a folder that doesn't exist.
    """
    pyemaps_datahome=find_pyemaps_datahome(home_type=ty)

    if fn is None:
        fn = auto_fn(name)
        return os.path.join(pyemaps_datahome, fn)
    
    # valid input fn
    fpath, fname = os.path.split(fn)
    
    # can't write any file to a path that does not exist  
    if fpath and not Path(fpath).exists():
        raise FileNotFoundError('Error: file path not found')

    if not fpath: # if no path compose fn 
        if not fname:
            fn = auto_fn(name)
        else:
            fn = fname
        return os.path.join(pyemaps_datahome, fn)

    # left with both path not empty and exists, then go with the input
    return fn


def _new_file(name, ty, ext):
    """
    Make a new, empty output file, and return its path: compose_ofn's for *name* and *ty*, and
    then *ext*. If there is such a file, ``_2``, ``_3`` and so on go before *ext*.

    The time in the name is in whole seconds, so a second save in the same second used to
    overwrite the first. Making the file, rather than looking for it, keeps the name from
    another process too. If it can't be made, the path is returned all the same, and the
    caller's own write gives the error.
    """
    stem = compose_ofn(None, name, ty=ty)
    path, n = stem + ext, 1
    while True:
        try:
            open(path, 'x').close()
            return path
        except FileExistsError:
            n += 1
            path = f'{stem}_{n}{ext}'
        except OSError:
            return path


def _discard_empty(path):
    """Remove a _new_file that is still empty, after a save that failed before it wrote."""
    try:
        if os.path.getsize(path) == 0:
            os.remove(path)
    except OSError:
        pass


# -----------------crystal data loading and saving -----------------
#                  from/to data files on disks
#       
#                   CIF files


import numpy as np
from numpy import asfortranarray as farray
from .spg.spg_dec import *

from . import XTLError, SPGError, CIFError
from .errors import PyemapsWarning


cell_keys=['a','b','c','alpha','beta','gamma']

at_iso_keys=['symb','x','y','z','d-w','occ']

at_noniso_keys=['symb','x','y','z','b11','b22','b33','b12','b13','b23','occ']

spg_keys=['number','setting']

crystal_data_basedir = 'cdata'

required_keys = ['cell', 'dw', 'atoms', 'spg']

NUMERIC_PATTERN = r'[-+]? (?: (?: \d* \. \d+ ) | (?: \d+ \.? ) )(?: [Ee] [+-]? \d+ ) ?'

HM_CORE_PATTERN = r'[A-Za-z0-9 _/\-+]+'
HM_RX = re.compile(HM_CORE_PATTERN, re.VERBOSE)


def _float_eq(a,b):
    return abs(a-b) < 0.000001

ANISO_KEYS = ('11', '22', '33', '12', '13', '23')

# A CIF number: the whole value, with an optional standard uncertainty in parentheses.
_CIF_NUMBER = re.compile(rf'({NUMERIC_PATTERN}) (?: \( (\d+) \) )?', re.VERBOSE)
_CIF_INTEGER = re.compile(r'[-+]?\d+')

# The CIF null markers, when written without quotes: unknown and inapplicable.
# Quoted, '?' and '.' are text.
UNKNOWN, INAPPLICABLE = '?', '.'


class CifNumber(NamedTuple):
    '''A CIF numeric value: its value, its standard uncertainty (None if not given) and the
    number as written, without the uncertainty.'''
    value: float
    su: Optional[float]
    text: str


def _cif_number(token):
    '''
    Read a CIF numeric value strictly: the whole token must be one number, unquoted.

    Returns a :py:class:`CifNumber`, ``UNKNOWN`` or ``INAPPLICABLE`` for an unquoted ``?`` or
    ``.``, or None for anything else: text such as ``1/2``, ``0.5junk``, ``NaN`` or ``par``, a
    number too large for a float (``1e999``), or any quoted value or text field, such as
    ``'0.5'`` or ``'?'``. The CIF 1.1 syntax (paragraphs 10 and 13), which CIF 2.0 keeps,
    lets a number be quoted only if it is to be read as text. The uncertainty applies to the
    last digits written: ``0.65(3)`` is 0.65 with 0.03, and ``3.45E1(12)`` is 34.5 with 1.2.
    '''
    if not isinstance(token, str) or getattr(token, 'quoted', False):
        return None
    if token in (UNKNOWN, INAPPLICABLE):
        return str(token)
    match = _CIF_NUMBER.fullmatch(token)
    if not match:
        return None
    value = float(match[1])
    if not math.isfinite(value):
        return None
    su = None
    if match[2] is not None:
        exponent = Decimal(match[1]).as_tuple().exponent
        su = float(Decimal(int(match[2])).scaleb(exponent))
        if not math.isfinite(su):
            return None
    return CifNumber(value, su, match[1])


def _as_list(v):
    '''A CIF value as a list: a looped value already is one; a single value becomes [value].'''
    return v if isinstance(v, list) else [v]


# The data names the CIF loader reads, by their DDL1 names (cif_core 2.4.5), with their DDLm
# (dotted) names, as cif_core 3.3.0 gives them. Data names are case-insensitive.
CIF_ALIASES = {
    '_cell_length_a': '_cell.length_a',
    '_cell_length_b': '_cell.length_b',
    '_cell_length_c': '_cell.length_c',
    '_cell_angle_alpha': '_cell.angle_alpha',
    '_cell_angle_beta': '_cell.angle_beta',
    '_cell_angle_gamma': '_cell.angle_gamma',
    '_atom_site_label': '_atom_site.label',
    '_atom_site_type_symbol': '_atom_site.type_symbol',
    '_atom_site_fract_x': '_atom_site.fract_x',
    '_atom_site_fract_y': '_atom_site.fract_y',
    '_atom_site_fract_z': '_atom_site.fract_z',
    '_atom_site_occupancy': '_atom_site.occupancy',
    '_atom_site_occupancy_su': '_atom_site.occupancy_su',
    '_atom_site_calc_flag': '_atom_site.calc_flag',
    '_atom_site_adp_type': '_atom_site.adp_type',
    '_atom_site_B_iso_or_equiv': '_atom_site.B_iso_or_equiv',
    '_atom_site_U_iso_or_equiv': '_atom_site.U_iso_or_equiv',
    '_atom_site_aniso_label': '_atom_site_aniso.label',
    **{f'_atom_site_aniso_{unit}_{ij}': f'_atom_site_aniso.{unit}_{ij}'
       for unit in ('U', 'B', 'beta') for ij in ANISO_KEYS},
    '_space_group_IT_number': '_space_group.IT_number',
    '_symmetry_space_group_name_H-M': '_space_group.name_H-M_full',
    '_space_group_name_H-M_alt': '_space_group.name_H-M_alt',
    '_space_group_symop_operation_xyz': '_space_group_symop.operation_xyz',
}

# Other names of the same data items, read as the names above are: the dictionary's older DDL1
# names and their dotted forms, and two spellings pyEMAPS has always read, though no dictionary
# defines them (_atom_site_Uiso_or_equiv and _symmetry_IT_number)
CIF_OLD_NAMES = {
    '_atom_site_adp_type': ('_atom_site_thermal_displace_type',
                            '_atom_site.thermal_displace_type'),
    '_atom_site_U_iso_or_equiv': ('_atom_site_Uiso_or_equiv',),
    '_space_group_IT_number': ('_symmetry_Int_Tables_number', '_symmetry.Int_Tables_number',
                               '_symmetry_IT_number'),
    '_symmetry_space_group_name_H-M': ('_symmetry.space_group_name_H-M',),
    '_space_group_symop_operation_xyz': ('_symmetry_equiv_pos_as_xyz',
                                         '_symmetry_equiv.pos_as_xyz'),
}

# The values of _atom_site_adp_type (cif_core), matched ignoring case: an anisotropic tensor
# of U, B or beta; an isotropic U or B; an overall U or B; U from a multipole expansion
ADP_TYPES = ('Uani', 'Bani', 'betaani', 'Uiso', 'Biso', 'Uovl', 'Bovl', 'Umpe')

# The values of _atom_site_calc_flag (cif_core): d, determined from the diffraction data;
# calc (or c), calculated, as from the molecular geometry; dum, a dummy site, whose
# coordinates have no meaning. Matched ignoring case.
CALC_FLAGS = ('d', 'calc', 'c', 'dum')


def _cif_text(value):
    '''A CIF value as written, for an error message.'''
    if isinstance(value, list):
        return '[' + ' '.join(_cif_text(v) for v in value) + ']'
    if getattr(value, 'quoted', False):
        return repr(str(value))
    return str(value)


def _same_cif_value(a, b):
    '''Whether two spellings of a data item give the same value: the same text, or numbers
    with the same value and uncertainty.'''
    if isinstance(a, list) or isinstance(b, list):
        a, b = _as_list(a), _as_list(b)
        return len(a) == len(b) and all(_same_cif_value(x, y) for x, y in zip(a, b))
    if str(a) == str(b) and getattr(a, 'quoted', False) == getattr(b, 'quoted', False):
        return True
    x, y = _cif_number(a), _cif_number(b)
    return isinstance(x, CifNumber) and isinstance(y, CifNumber) and x[:2] == y[:2]


def _cif_field(block, tag, filename, same=None, what=None):
    '''
    A data item under its DDL1 name, an older name or its DDLm name: (the name found, its
    value), or (None, None) if none is in the block. Several may be given if their values
    agree: as _same_cif_value compares them, or as *same* does, for *what* (in a message).
    '''
    names = [n for n in (tag, *CIF_OLD_NAMES.get(tag, ()), CIF_ALIASES.get(tag))
             if n and n in block]
    if not names:
        return None, None
    value = block[names[0]]
    for other in names[1:]:
        if same is not None:
            if not same(value, block[other]):
                raise CIFError(filename, f'data_{block.name}: {names[0]} and {other} list '
                               f'different {what}. Give one of them, or the same {what} '
                               'under both.')
        elif not _same_cif_value(value, block[other]):
            raise CIFError(filename, f'data_{block.name}, {names[0]} = {_cif_text(value)} and '
                           f'{other} = {_cif_text(block[other])} differ. Give one of them, or '
                           'the same value under both.')
    return names[0], value


def _cif_where(block, tag, token, site=None):
    '''Where a value is, for an error message: block, site, data name, value and line.'''
    where = f'data_{block.name}, '
    if site:
        where += f'{site}, '
    where += f'{tag} = {_cif_text(token)}'
    line = getattr(token, 'line', 0)
    return where + (f' (line {line})' if line else '')


def _cif_floats(block, tag, values, filename, sites=None, what='value'):
    '''
    Read a column (or one value) of CIF numbers as floats. An unknown (?) or inapplicable
    (.) value, or one that isn't a finite number, raises CIFError, naming the site.
    '''
    return [n.value for n in _cif_numbers(block, tag, values, filename, sites, what)]


def _cif_numbers(block, tag, values, filename, sites=None, what='value'):
    '''As _cif_floats, but each value as a CifNumber, with its uncertainty and its text.'''
    out = []
    for i, token in enumerate(values):
        number = _cif_number(token)
        if isinstance(number, CifNumber):
            out.append(number)
            continue
        site = sites[i] if sites else None
        if number == UNKNOWN:
            problem = (f'unknown {what}. Supply a measured or explicitly assumed value before '
                       'simulation.')
        elif number == INAPPLICABLE:
            problem = (f'{what} marked inapplicable (.), but the simulation needs it. Supply '
                       'a measured or explicitly assumed value.')
        elif getattr(token, 'quoted', False):
            problem = (f'a quoted value is text in CIF, not a number. Write the {what} '
                       'without quotes.')
        else:
            problem = (f'not a number. Write the {what} as a number, such as 0.5 or 0.5(1), or '
                       '? if it is unknown.')
        raise CIFError(filename, f'{_cif_where(block, tag, token, site)}: {problem}')
    return out


def _site_rows(block, columns, sites, filename):
    '''
    The rows of the atom site table that are atoms: every row but the dummy sites
    (_atom_site_calc_flag dum), whose coordinates have no meaning. Their other values aren't
    read, and one PyemapsWarning names them. A site with no flag, or ? or ., is an atom.

    :raise CIFError: for a flag that isn't one of CALC_FLAGS, or if every site is a dummy.
    '''
    if '_atom_site_calc_flag' not in columns:
        return list(range(len(sites)))
    tag, flags = columns['_atom_site_calc_flag']
    keep, dummies = [], []
    for i, flag in enumerate(flags):
        known = isinstance(flag, str) and flag.lower() in CALC_FLAGS
        null = _cif_number(flag) in (UNKNOWN, INAPPLICABLE)
        if not (known or null):
            raise CIFError(filename, f'{_cif_where(block, tag, flag, sites[i])}: not a '
                           f'calculation flag. Use {", ".join(CALC_FLAGS)}, or ? if unknown.')
        (dummies if known and flag.lower() == 'dum' else keep).append(i)
    if not keep:
        raise CIFError(filename, f'data_{block.name}: every atom site is a dummy site ({tag} '
                       'dum), so there are no atoms to simulate.')
    if dummies:
        names = ', '.join(sites[i] for i in dummies)
        if len(dummies) == 1:
            what = (f'site {names} ({tag} dum). Its coordinates have no meaning, so the model '
                    'has no atom for it.')
        else:
            what = (f'sites {names} ({tag} dum). Their coordinates have no meaning, so the '
                    'model has no atoms for them.')
        warnings.warn(f'data_{block.name}: leaving out dummy {what}', PyemapsWarning,
                      stacklevel=3)
    return keep


def _cif_occupancies(block, columns, keep, sites, filename):
    '''
    The occupancies of the sites in rows *keep* of the site table (named *sites*), as
    CifNumber values. The uncertainty comes from the value, as in 0.65(3), or from
    _atom_site_occupancy_su; if both give one, they must agree.

    Without an occupancy column, every site is fully occupied (1.0, the default of the CIF
    core dictionary), with one PyemapsWarning. A simulation needs a weight from 0 to 1, so
    any other value raises CIFError, even one within 3 standard uncertainties of that range,
    which the dictionary allows for a refined value (-3u <= x <= 1 + 3u). No value is
    clamped or rescaled.
    '''
    if '_atom_site_occupancy' not in columns:
        warnings.warn(f'data_{block.name}: no _atom_site_occupancy, so every site is taken as '
                      'fully occupied (1.0, the CIF core dictionary\'s default). Give the '
                      'occupancies if any site is partly occupied.', PyemapsWarning,
                      stacklevel=3)
        return [CifNumber(1.0, None, '1')] * len(keep)
    tag, values = columns['_atom_site_occupancy']
    tokens = [values[i] for i in keep]
    occ = _cif_numbers(block, tag, tokens, filename, sites, 'occupancy')

    if '_atom_site_occupancy_su' in columns:
        su_tag, su_values = columns['_atom_site_occupancy_su']
        for k, i in enumerate(keep):
            token = su_values[i]
            su = _cif_number(token)
            if su in (UNKNOWN, INAPPLICABLE):
                continue
            if not isinstance(su, CifNumber) or su.value < 0:
                raise CIFError(filename, f'{_cif_where(block, su_tag, token, sites[k])}: not a '
                               'standard uncertainty. Give a number of 0 or more, or ? if it '
                               'is unknown.')
            inline = occ[k].su
            if inline is not None and not math.isclose(inline, su.value, rel_tol=1e-9):
                raise CIFError(filename, f'{_cif_where(block, tag, tokens[k], sites[k])} has '
                               f'a standard uncertainty of {inline:g}, but {su_tag} = '
                               f'{_cif_text(token)} gives {su.value:g}. Give one of them, or '
                               'the same in both.')
            occ[k] = occ[k]._replace(su=su.value)

    for k, number in enumerate(occ):
        x, u = number.value, number.su
        if 0.0 <= x <= 1.0:
            continue
        if x > 1:
            side, bound, fix = 'above 1', 1, 'Write 1 if the site is fully occupied.'
        else:
            side, bound, fix = 'below 0', 0, 'Write 0 if the site is empty, or leave it out.'
        if u is not None and -3 * u <= x <= 1 + 3 * u:
            problem = (f'the occupancy is {side}. That is within 3 standard uncertainties of '
                       f'{bound}, which the CIF core dictionary allows for a refined value, '
                       f'but a simulation needs a weight from 0 to 1. {fix}')
        else:
            beyond = ', by more than 3 standard uncertainties' if u is not None else ''
            problem = f'the occupancy is {side}{beyond}; it must be from 0 to 1. {fix}'
        raise CIFError(filename, f'{_cif_where(block, tag, tokens[k], sites[k])}: {problem}')
    return occ


# Sites whose fractional coordinates agree to within this, after a lattice translation or a
# symmetry operator, are at one position. It allows for coordinates rounded as written, such
# as 0.3333 for 1/3, not for split positions, which are tenths of an angstrom apart.
SAME_POSITION_TOL = 2e-3


def _rounding(number):
    '''Half a unit in the last decimal place of a CIF number as written; 0 for an integer.'''
    exponent = Decimal(number.text).as_tuple().exponent
    return 0.5 * 10.0 ** exponent if exponent < 0 else 0.0


def _cif_operators(block):
    '''
    The file's symmetry operators that parse, as (text, (rotation, translation)), the
    identity first; only the identity if the file lists none. They are read under any of
    their names; _cif_symmetry_operators checks that the names agree.
    '''
    identity = ('x,y,z', (_SYMOP_IDENTITY, (0.0, 0.0, 0.0)))
    ops = []
    key = '_space_group_symop_operation_xyz'
    for tag in (key, *CIF_OLD_NAMES[key], CIF_ALIASES[key]):
        if tag in block:
            for text in _as_list(block[tag]):
                op = _parseSymop(str(text))
                if op is not None and op != identity[1]:
                    ops.append((str(text), op))
            break
    return [identity] + ops


def _same_positions(block, atoms):
    '''
    The groups of atoms at one position: their coordinates agree, to within
    SAME_POSITION_TOL, after a lattice translation or one of the file's symmetry operators,
    which a CIF lists in full, with the centring translations. Without an operator list, only
    lattice translations are used.

    :param atoms: the atoms, with their fractional coordinates.
    :return: ``(groups, copies)``: the groups of two or more atoms, as lists of their indices
        in order, and for the pairs joined by a symmetry operator rather than a lattice
        translation, ``copies[a, b] = (i, j, operator)``, where the operator, as written,
        takes atom i to atom j.
    '''
    n = len(atoms)
    if n < 2:
        return [], {}
    pos = np.array([[a['x'], a['y'], a['z']] for a in atoms], dtype=float) % 1.0
    parent = list(range(n))

    # Each image is compared only with the sites near it along one axis, the one along which
    # the sites spread most, found by a binary search of their sorted coordinates; the copies
    # one lattice translation either side take care of the ends of the cell
    tol = SAME_POSITION_TOL
    axis = max(range(3), key=lambda k: len(np.unique(np.round(pos[:, k] / tol))))
    order = np.argsort(pos[:, axis], kind='stable')
    line = pos[order, axis]
    line = np.concatenate([line - 1, line, line + 1])
    order = np.tile(order, 3)

    def matches(images):
        '''The pairs (a, b) of different sites with image a at site b.'''
        q = images[:, axis] % 1.0
        low = np.searchsorted(line, q - tol, 'left')
        counts = np.searchsorted(line, q + tol, 'right') - low
        a = np.repeat(np.arange(n), counts)
        offsets = np.arange(counts.sum()) - np.repeat(np.cumsum(counts) - counts, counts)
        b = order[np.repeat(low, counts) + offsets]
        d = images[a] - pos[b]
        d -= np.round(d)
        same = np.all(np.abs(d) <= tol, axis=1) & (a != b)
        return zip(a[same].tolist(), b[same].tolist())

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # The operators that join two groups, other than the identity (lattice translations),
    # which comes first: (a, b, text), for an operator that takes site a to site b
    copies = {}
    for k, (text, (rotation, translation)) in enumerate(_cif_operators(block)):
        images = pos @ np.array(rotation, dtype=float).T + np.array(translation)
        for a, b in matches(images):
            if root(a) != root(b):
                parent[root(a)] = root(b)
                if k:
                    copies[min(a, b), max(a, b)] = (a, b, text)

    groups = {}
    for i in range(n):
        groups.setdefault(root(i), []).append(i)
    return [g for g in groups.values() if len(g) > 1], copies


def _check_shared_sites(block, atoms, occ, sites, filename):
    '''
    The occupancies at one position (see _same_positions) must add up to at most 1, allowing
    for the rounding of the values as written (half a unit in their last decimal place): a
    position holds at most one atom. So a site listed again as a symmetry copy of another is
    refused too.

    :param atoms: the atoms, with their fractional coordinates.
    :param occ: their occupancies, as CifNumber values.
    :param sites: their names, for the message.
    '''
    groups, copies = _same_positions(block, atoms)
    for members in groups:
        total = sum(occ[i].value for i in members)
        if total <= 1 + sum(_rounding(occ[i]) for i in members) + 1e-9:
            continue
        listed = ', '.join(f'{sites[i]} ({occ[i].text})' for i in members)
        moved = [f'{sites[b]} is {sites[a]} moved by the symmetry operator {text}'
                 for (a, b, text) in (copies[p] for p in sorted(copies))
                 if a in members]
        how = f' ({"; ".join(moved)})' if moved else ''
        raise CIFError(filename, f'data_{block.name}: sites {listed} are at the same '
                       f'position{how}, and their occupancies add up to {total:.6g}, more than '
                       '1. A position holds at most one atom: correct the occupancies, or list '
                       'each site once.')


def _cif_int(block, tag, filename):
    '''An integer CIF value, or None if it is unknown (?) or inapplicable (.).'''
    token = block[tag]
    if getattr(token, 'quoted', False):
        raise CIFError(filename, f'{_cif_where(block, tag, token)}: a quoted value is text in '
                       'CIF, not a number. Write it without quotes.')
    if token in (UNKNOWN, INAPPLICABLE):
        return None
    if not isinstance(token, str) or not _CIF_INTEGER.fullmatch(token):
        raise CIFError(filename, f'{_cif_where(block, tag, token)}: not an integer.')
    return int(token)

_SYMOP_TERM_RX = re.compile(r'[+-]?[^+-]+')
_SYMOP_COEF_RX = re.compile(r'^(\d+(?:\.\d*)?|\.\d+)?\*?([xyz])$')
_SYMOP_AXES = {'x': 0, 'y': 1, 'z': 2}
_SYMOP_TOL = 2e-3   # translations given as decimals, e.g. 0.333 for 1/3


def _parseSymopNumber(s):
    if '/' in s:
        num, den = s.split('/', 1)
        return float(num) / float(den)
    return float(s)


def _parseSymop(op):
    '''
    Parse one symmetry operator such as ``-x+1/2,y+1/2,-z+1/2`` into its rotation
    (a tuple of three integer rows) and translation (three numbers reduced to [0, 1)).

    Case, spaces, quotes, term order, an explicit ``+`` and decimal or fractional
    translations don't matter, so ``1/2-X, +Y, 0.5-Z`` parses the same as ``-x+1/2,y,-z+1/2``.
    A trailing comma is ignored. Returns None if *op* isn't a valid operator.
    '''
    s = re.sub(r'\s+', '', op).strip('\'"').lower().rstrip(',')
    parts = s.split(',')
    if len(parts) != 3:
        return None

    rot = []
    trans = []
    for p in parts:
        if not p or ''.join(_SYMOP_TERM_RX.findall(p)) != p:
            return None
        row = [0, 0, 0]
        t = 0.0
        for term in _SYMOP_TERM_RX.findall(p):
            sign = -1 if term[0] == '-' else 1
            body = term.lstrip('+-')
            m = _SYMOP_COEF_RX.match(body)
            try:
                if m:
                    coef = float(m.group(1)) if m.group(1) else 1.0
                    if coef != int(coef):
                        return None
                    row[_SYMOP_AXES[m.group(2)]] += sign * int(coef)
                else:
                    t += sign * _parseSymopNumber(body)
            except (ValueError, ZeroDivisionError):
                return None
        rot.append(tuple(row))
        trans.append(t % 1.0)

    # A rotation or rotoinversion maps the lattice onto itself: its determinant is 1 or -1
    # (a row without x, y or z, as in 1/2,y,z, isn't one)
    (a, b, c), (d, e, f), (g, h, i) = rot
    if abs(a*(e*i - f*h) - b*(d*i - f*g) + c*(d*h - e*g)) != 1:
        return None

    return tuple(rot), tuple(trans)


_SYMOP_IDENTITY = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def _same_operators(a, b):
    '''Whether two lists of symmetry operators are the same operators, in any order and
    however written. Lists with an operator that doesn't parse must be the same text.'''
    a, b = _as_list(a), _as_list(b)
    pa, pb = [_parseSymop(str(op)) for op in a], [_parseSymop(str(op)) for op in b]
    if None in pa or None in pb:
        return [str(op) for op in a] == [str(op) for op in b]
    return (all(any(_isSymopEquivalent(x, y) for y in pb) for x in pa)
            and all(any(_isSymopEquivalent(y, x) for x in pa) for y in pb))


def _cif_symmetry_operators(block, filename):
    '''
    The block's symmetry operators: (the name found, the operators as written), or
    (None, []). Each must be an operator, such as -x+1/2,y,-z.

    :raise CIFError: for a value that isn't an operator, or names that list different ones.
    '''
    tag, ops = _cif_field(block, '_space_group_symop_operation_xyz', filename,
                          same=_same_operators, what='symmetry operators')
    if tag is None:
        return None, []
    ops = _as_list(ops)
    for op in ops:
        if not isinstance(op, str) or _parseSymop(op) is None:
            raise CIFError(filename, f'{_cif_where(block, tag, op)}: not a symmetry operator. '
                           'Write it with x, y and z and fractions or decimals, such as '
                           '-x+1/2,y,-z.')
    return tag, ops


def _check_cell(block, cell, tokens, filename):
    '''
    A cell must have positive lengths, angles between 0 and 180 degrees, and a positive
    volume: each angle less than the sum of the other two, and all three less than 360
    degrees. *tokens* gives each parameter's (data name, value as written), for messages.
    '''
    for key in ('a', 'b', 'c'):
        if cell[key] <= 0:
            raise CIFError(filename, f'{_cif_where(block, *tokens[key])}: a cell length must '
                           'be positive.')
    for key in ('alpha', 'beta', 'gamma'):
        if not 0 < cell[key] < 180:
            raise CIFError(filename, f'{_cif_where(block, *tokens[key])}: a cell angle must be '
                           'more than 0 and less than 180 degrees.')
    ca, cb, cg = (math.cos(math.radians(cell[key])) for key in ('alpha', 'beta', 'gamma'))
    # The volume of a cell of unit lengths, squared; a flat cell, such as 60, 60, 120, has 0
    if 1 - ca*ca - cb*cb - cg*cg + 2*ca*cb*cg < 1e-9:
        angles = ', '.join(f'{tokens[key][0]} = {_cif_text(tokens[key][1])}'
                           for key in ('alpha', 'beta', 'gamma'))
        raise CIFError(filename, f'data_{block.name}: the cell angles ({angles}) make no '
                       'cell. Each angle must be less than the sum of the other two, and the '
                       'three less than 360 degrees together.')


def _isSymopEquivalent(op1, op2, centerings=((0.0, 0.0, 0.0),)):
    '''
    True if two parsed operators are the same: equal rotations, and translations that
    differ by a lattice translation, or by one of the *centerings* plus a lattice translation.
    '''
    if op1[0] != op2[0]:
        return False
    for c in centerings:
        same = True
        for t1, t2, tc in zip(op1[1], op2[1], c):
            d = abs(t1 - t2 - tc) % 1.0
            if min(d, 1.0 - d) > _SYMOP_TOL:
                same = False
                break
        if same:
            return True
    return False


# The space groups whose point group has the inversion, by number (232 and 234 are pyEMAPS'
# F -1 and I -1)
_CENTROSYMMETRIC = frozenset([2, *range(10, 16), *range(47, 75), *range(83, 89),
                              *range(123, 143), 147, 148, *range(162, 168), 175, 176,
                              *range(191, 195), *range(200, 207), *range(221, 231), 232, 234])

# The centring translations of each lattice symbol; R's are those of the obverse setting on
# hexagonal axes (on rhombohedral axes, R is primitive)
_CENTRING = {
    'P': ((0.0, 0.0, 0.0),),
    'A': ((0.0, 0.0, 0.0), (0.0, 0.5, 0.5)),
    'B': ((0.0, 0.0, 0.0), (0.5, 0.0, 0.5)),
    'C': ((0.0, 0.0, 0.0), (0.5, 0.5, 0.0)),
    'I': ((0.0, 0.0, 0.0), (0.5, 0.5, 0.5)),
    'F': ((0.0, 0.0, 0.0), (0.0, 0.5, 0.5), (0.5, 0.0, 0.5), (0.5, 0.5, 0.0)),
    'R': ((0.0, 0.0, 0.0), (2/3, 1/3, 1/3), (1/3, 2/3, 2/3)),
}


class _SpaceGroupSetting(NamedTuple):
    '''A setting in pyEMAPS' space group table: its symbol, space group number and setting
    number, its centring translations, and its other operators, parsed, or None if one of
    the table's operators doesn't parse.'''
    symbol: str
    number: int
    setting: int
    centring: tuple
    operators: Optional[tuple]


@functools.lru_cache(maxsize=1)
def _space_group_settings():
    '''
    The settings in pyEMAPS' space group table, read once. Their operators are the table's,
    which leave out the centring translations. For a centrosymmetric group, the table also
    leaves out the products with the inversion when the inversion is at the origin, and
    they are added.
    '''
    inversion = ((-1, 0, 0), (0, -1, 0), (0, 0, -1))
    settings = []
    for i in range(SPG_ENTRY_MAX):
        symbol, number, setting = lookuphm(i + 1)
        symbol = symbol.decode().strip()
        coords = farray(np.empty((SPG_SYMMETRY_MAXCOL, SPG_SYMMETRY_MAXLEN), dtype='c'))
        coords, n = getsymmetryxyz((number, setting), coords)
        ops = [_parseSymop(''.join(coords[j][m].decode() for m in range(SPG_SYMMETRY_MAXLEN)))
               for j in range(n)]
        if not ops or None in ops or symbol[:1] not in _CENTRING:
            ops = None
        elif number in _CENTROSYMMETRIC and not any(r == inversion for r, _ in ops):
            ops += [(tuple(tuple(-x for x in row) for row in r), tuple(-x % 1.0 for x in t))
                    for r, t in ops]
        centring = _CENTRING.get(symbol[:1], _CENTRING['P'])
        # On hexagonal axes, an R group's operators mix the axes, as -y,x-y,z does
        if symbol[:1] == 'R' and not (ops and any(sum(map(bool, row)) > 1
                                                  for r, _ in ops for row in r)):
            centring = _CENTRING['P']
        settings.append(_SpaceGroupSetting(symbol, number, setting, centring,
                                           tuple(ops) if ops else None))
    return tuple(settings)


def _same_translation(a, b):
    return _isSymopEquivalent((_SYMOP_IDENTITY, a), (_SYMOP_IDENTITY, b))


def _is_setting(operators, setting):
    '''
    Whether a CIF's operators, parsed, are exactly a setting's: the same centring
    translations, which a CIF lists as operators with the identity rotation, and each
    operator of either one of the other's, to within a centring and a lattice translation.
    So an operator list that has more or fewer operators, another centring or another origin
    is another setting.
    '''
    if setting.operators is None:
        return False
    centring = [t for r, t in operators if r == _SYMOP_IDENTITY]
    if not (all(any(_same_translation(a, b) for b in setting.centring) for a in centring)
            and all(any(_same_translation(a, b) for b in centring) for a in setting.centring)):
        return False
    return (all(any(_isSymopEquivalent(op, other, setting.centring) for other in operators)
                for op in setting.operators)
            and all(any(_isSymopEquivalent(op, other, setting.centring)
                        for other in setting.operators) for op in operators))


def _symbol_key(symbol):
    '''
    A Hermann-Mauguin symbol for comparison: its first run of symbol characters, so without
    a suffix such as :2 or :H, without spaces or underscores, in capitals. None if it has no
    such characters, as ? has none.
    '''
    run = HM_RX.search(symbol) if isinstance(symbol, str) else None
    key = re.sub(r'[\s_]+', '', run[0]).upper() if run else ''
    return key or None


def _settings_text(settings):
    '''Settings for a message, such as "space group 14, settings 2 (P 21/n), 5 (P 21/n)".'''
    numbers = sorted({s.number for s in settings})
    return '; '.join(
        f'space group {n}, setting{"s" if len(group) > 1 else ""} '
        + ', '.join(f'{s.setting} ({s.symbol})' for s in group)
        for n in numbers for group in [[s for s in settings if s.number == n]])


# The data names of the space group's symbol, in the order they are read; the DDL1 names
# stand for their other names, as _cif_field reads them
SPG_SYMBOL_NAMES = ('_symmetry_space_group_name_H-M', '_space_group_name_H-M_alt',
                    '_space_group.name_H-M_ref', '_cod_original_sg_symbol_H-M')
SPG_SETTING_NAME = '_symmetry_space_group_setting'


def _cif_space_group(block, filename):
    '''
    Identify the block's space group setting in pyEMAPS' table: ``(number, setting)``.

    When the file lists its symmetry operators, they decide. They must be exactly the
    operators of a setting (see _is_setting): one of the settings of the space group number,
    if the file gives one, or else any setting. Without operators, the number, or else the
    first Hermann-Mauguin symbol that pyEMAPS knows, must name the setting. A symbol is
    compared with pyEMAPS' own symbols, ignoring spaces, underscores, case and a suffix such
    as :2, and may narrow the number's settings. In each case, _symmetry_space_group_setting
    (pyEMAPS' own data name) can choose among the settings found.

    :raise CIFError: for no space group data; a number, symbol or operators that name no
        setting in the table; or a setting that isn't one of theirs.
    :raise SPGError: if the data leave more than one setting.
    '''
    settings = _space_group_settings()

    number_tag, number = _cif_field(block, '_space_group_IT_number', filename)
    if number_tag is not None:
        # An unknown (?) or inapplicable (.) number: the operators or symbol decide
        number = _cif_int(block, number_tag, filename)
        if number is not None and not 1 <= number <= 230:
            raise CIFError(filename, f'{_cif_where(block, number_tag, block[number_tag])}: not '
                           'a space group number. Space groups are numbered from 1 to 230.')

    # The symbols given, in order of preference, with the settings each names
    symbols = []
    for tag in SPG_SYMBOL_NAMES:
        name, symbol = _cif_field(block, tag, filename)
        key = _symbol_key(symbol)
        if key:
            symbols.append((name, symbol, [s for s in settings if _symbol_key(s.symbol) == key]))

    ops_tag, ops = _cif_symmetry_operators(block, filename)

    if number is not None:
        candidates = [s for s in settings if s.number == number]
    elif ops:
        candidates = list(settings)
    elif any(named for _, _, named in symbols):
        candidates = next(named for _, _, named in symbols if named)
    elif symbols:
        name, symbol, _ = symbols[0]
        raise CIFError(filename, f'{_cif_where(block, name, symbol)}: not a space group symbol '
                       'pyEMAPS knows. It reads its own short symbols, such as P 21/c or '
                       'F d -3 m, but not full ones, such as P 1 21/c 1. Give the space group '
                       'number (_space_group_IT_number) or the symmetry operators '
                       '(_space_group_symop_operation_xyz) instead.')
    else:
        raise CIFError(filename, f'data_{block.name}: no space group. Give its number '
                       '(_space_group_IT_number), its symmetry operators '
                       '(_space_group_symop_operation_xyz) or its Hermann-Mauguin symbol '
                       '(_symmetry_space_group_name_H-M).')

    if ops:
        parsed = [_parseSymop(str(op)) for op in ops]
        matched = [s for s in candidates if _is_setting(parsed, s)]
        if not matched:
            remedy = (" A structure must be in one of pyEMAPS' settings, with its axes, origin "
                      "and centring translations.")
            if number is None:
                problem = "aren't those of any space group setting in pyEMAPS"
            else:
                problem = f"aren't those of {_settings_text(candidates)}, in pyEMAPS"
                others = [s for s in settings if s.number != number and _is_setting(parsed, s)]
                if others:
                    remedy = f' They are those of {_settings_text(others)}: check {number_tag}.'
                elif len(candidates) == 1 and candidates[0].operators is not None:
                    # Each operator once with each centring translation
                    full = len(candidates[0].operators) * len(candidates[0].centring)
                    if len(ops) != full:
                        problem += (f': the file lists {len(ops)} operators, and the setting '
                                    f'has {full}')
            raise CIFError(filename, f'data_{block.name}: the symmetry operators ({ops_tag}) '
                           f'{problem}.{remedy}')
        candidates = matched
    else:
        print(f'Info: no symmetry infomation provided in {filename}')
        if len(candidates) > 1:
            # The first symbol that names some of the settings narrows them
            candidates = next(([s for s in candidates if s in named] for _, _, named in symbols
                               if any(s in named for s in candidates)), candidates)

    if SPG_SETTING_NAME in block and _cif_int(block, SPG_SETTING_NAME, filename) is not None:
        setting = _cif_int(block, SPG_SETTING_NAME, filename)
        chosen = [s for s in candidates if s.setting == setting]
        if not chosen:
            where = _cif_where(block, SPG_SETTING_NAME, block[SPG_SETTING_NAME])
            if ops:
                raise CIFError(filename, f'{where}: the symmetry operators ({ops_tag}) are '
                               f'those of {_settings_text(candidates)}. Give that setting, or '
                               f'leave {SPG_SETTING_NAME} out.')
            raise CIFError(filename, f'{where}: not one of the settings the space group data '
                           f'name: {_settings_text(candidates)}.')
        candidates = chosen

    if len(candidates) > 1:
        remedy = ('Choose ' if ops else
                  'Give the symmetry operators (_space_group_symop_operation_xyz), or choose ')
        raise SPGError(f'{filename}, data_{block.name}: the space group data name '
                       f'{_settings_text(candidates)} in pyEMAPS. {remedy}one with '
                       f'{SPG_SETTING_NAME}.')

    return candidates[0].number, candidates[0].setting


def _validAtomSiteLabel(l):
    try:
        from .scattering.sct_dec import sct_symbtable, sct_cifsymbtable
    except:
        raise CIFError(f"pyemaps scattering database module must be available")
    
    ll = l.strip().upper()

    # cover most of the cases hopefully      
    if ll in sct_symbtable or ll in sct_cifsymbtable:
        return True, ll

    # remove one character from the back until it appears in pyemaps element table
    ellen = len(ll)
    
    for i in range(ellen-2, -1, -1):
        lll = ll[0:i+1]
        
        if lll in sct_symbtable or lll in sct_cifsymbtable:
            return True, lll
    
    return False, l

    
def _tensor_factors(cell):
    """Isotropic-to-tensor and beta-to-B factors in CIF order 11,22,33,12,13,23."""
    a, b, c, alpha, beta, gamma = (float(cell[k]) for k in cell_keys)
    angles = np.array([alpha, beta, gamma])
    if (not np.isfinite([a, b, c, *angles]).all() or min(a, b, c) <= 0
            or np.any((angles <= 0) | (angles >= 180))):
        raise ValueError('invalid cell for displacement parameters')
    ca, cb, cg = np.where(angles == 90, 0., np.cos(np.radians(angles)))
    metric = np.array([[a*a, a*b*cg, a*c*cb],
                       [a*b*cg, b*b, b*c*ca],
                       [a*c*cb, b*c*ca, c*c]])
    if not np.isfinite(metric).all() or np.linalg.slogdet(metric)[0] != 1:
        raise ValueError('invalid cell for displacement parameters')
    reciprocal = np.linalg.inv(metric)
    lengths = np.sqrt(reciprocal.diagonal())
    products = np.outer(lengths, lengths)
    indices = ([0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2])
    # An isotropic displacement in a non-orthogonal cell has nonzero
    # cross terms. The normalized reciprocal metric gives the cosines.
    isotropic = reciprocal / products
    np.fill_diagonal(isotropic, 1.0)
    return isotropic[indices], 4.0 / products[indices]


def _adp_row(columns, row, scale, filename, site, diagonal=None):
    """
    Read a scalar or tensor, reconciling redundant units at their printed precision.
    A tensor given by its three diagonal columns alone is added to *diagonal*, so the
    caller can warn once for the whole structure.
    """
    result = None
    for unit, fields in columns.items():
        # Mixed-unit loops can leave a whole set of columns unused for a site.
        if all(_cif_number(col[row]) in (UNKNOWN, INAPPLICABLE) for col in fields.values()):
            continue
        values, rounding = [], []
        for tag, col in fields.items():
            token = col[row]
            number = _cif_number(token)
            if not isinstance(number, CifNumber):
                if getattr(token, 'quoted', False):
                    raise CIFError(filename, f'{site}, {tag} = {token!r}: a quoted value is text in '
                                   'CIF, not a number. Write it without quotes.')
                raise CIFError(filename, f'{site}, {tag} = {token!r}. Supply a finite displacement value.')
            value = number.value
            values.append(value)
            if len(columns) > 1:
                # Half a unit in the last printed place, separate from any
                # parenthesized experimental uncertainty. Keep exact zeros.
                exponent = Decimal(number.text).as_tuple().exponent
                rounding.append(0.5 * 10.0**exponent if value else 0.0)
        if len(values) == 3:
            if diagonal is not None and site not in diagonal:
                diagonal.append(site)
            values.extend([0.0] * 3)
            rounding.extend([0.0] * 3)
        converted = np.array(values) * scale[unit]
        if not np.isfinite(converted).all():
            raise CIFError(filename, f'{site}, {unit} displacement conversion overflowed')
        if len(columns) == 1:
            return converted
        tolerance = np.array(rounding) * scale[unit]
        if result is None:
            result, error, source = converted, tolerance, unit
        elif not np.allclose(result, converted, rtol=1e-12, atol=error + tolerance):
            raise CIFError(filename, f'{site}, conflicting {source} and {unit} displacements')
    return result


def _adp_labels(block, tag, filename):
    """Index a CIF table once, without guessing how ambiguous rows correspond."""
    _, labels = _cif_field(block, tag, filename)
    if labels is None:
        raise CIFError(filename, f'data_{block.name} requires {tag} to match displacement tensors')
    index = {}
    for i, label in enumerate(_as_list(labels)):
        if not isinstance(label, str) or label in ('', '?', '.'):
            raise CIFError(filename, f'data_{block.name}, invalid {tag} in row {i+1}')
        if label in index:
            raise CIFError(filename, f'data_{block.name}, duplicate {tag} {label!r}')
        index[label] = i
    return index


def _adp_columns(block, filename):
    """Collect complete tensor columns in CIF order. Only a whole unit may be absent."""
    from .cifreader import _name_key
    label, _ = _cif_field(block, '_atom_site_aniso_label', filename)
    loop = next((tags for tags in block.loops if label and _name_key(label) in tags), ())
    columns = {}
    for unit in ('U', 'B', 'beta'):
        tags = [f'_atom_site_aniso_{unit}_{k}' for k in ANISO_KEYS]
        found = {tag: _cif_field(block, tag, filename) for tag in tags}
        if not any(name for name, _ in found.values()):
            continue
        if label is None:
            raise CIFError(filename, f'data_{block.name} requires _atom_site_aniso_label for '
                           'anisotropic displacements')
        if not any(found[tag][0] for tag in tags[3:]):
            tags = tags[:3]
        for tag in tags:
            name, value = found[tag]
            if name is None:
                raise CIFError(filename, f'data_{block.name}, incomplete tensor. Supply {tag}.')
            if (loop and _name_key(name) not in loop) or (not loop and isinstance(value, list)):
                raise CIFError(filename, f'data_{block.name}, {name} must be in the same table as {label}')
        columns[unit] = {found[tag][0]: _as_list(found[tag][1]) for tag in tags}
    if not columns and label is not None:
        raise CIFError(filename, f'data_{block.name}, missing anisotropic U, B or beta components')
    return columns


def _check_adp_types(block, types, site_rows, labels, rows, filename):
    '''
    Check each atom's declared displacement type (_atom_site_adp_type) against its data: an
    anisotropic type (Uani, Bani, betaani) needs a row in the tensor table, and an isotropic
    one (Uiso, Biso) can't have one. Uovl, Bovl and Umpe aren't checked, and an unknown (?)
    or inapplicable (.) type declares nothing.

    :param types: (the name found, its values for every row of the site table).
    :param rows: the tensor table's rows by label.
    :raise CIFError: for a value that isn't a type, or a type the data contradicts.
    '''
    tag, values = types
    known = {t.lower(): t for t in ADP_TYPES}
    tensor_needed, tensor_found = [], []
    for i in site_rows:
        token = values[i]
        if _cif_number(token) in (UNKNOWN, INAPPLICABLE):
            continue
        kind = str(token).lower() if isinstance(token, str) else None
        if kind not in known:
            raise CIFError(filename, f'{_cif_where(block, tag, token, labels[i])}: not a '
                           f'displacement type. Use {", ".join(ADP_TYPES)}, or ? if unknown.')
        has_row = labels[i] in rows
        if kind.endswith('ani') and not has_row:
            tensor_needed.append(i)
        elif kind in ('uiso', 'biso') and has_row:
            tensor_found.append(i)

    def where(found):
        others = ', '.join(str(labels[i]) for i in found[1:])
        also = f' The same holds for {others}.' if others else ''
        return _cif_where(block, tag, values[found[0]], labels[found[0]]), also

    if tensor_needed:
        first, also = where(tensor_needed)
        raise CIFError(filename, f'{first}: the site is declared anisotropic, but the tensor '
                       f'table (_atom_site_aniso_label) has no row for it.{also} Add the '
                       'tensor, or set the type to Uiso or Biso to use the equivalent '
                       'isotropic value.')
    if tensor_found:
        first, also = where(tensor_found)
        raise CIFError(filename, f'{first}: the site is declared isotropic, but the tensor '
                       f'table (_atom_site_aniso_label) has a row for it.{also} Correct the '
                       'type (Uani, Bani or betaani for a tensor), or remove the row.')


def _cif_displacements(block, cell, atoms, filename, site_rows=None, nsites=None,
                       types=None):
    """
    Keep a common convention per crystal, matching tensor rows by site label. *site_rows*
    gives each atom's row in the site table of *nsites* rows (default: one atom per row), so
    left-out sites, such as dummy sites, don't shift the scalar columns. *types*, if given,
    is _atom_site_adp_type: (the name found, its values for every row).
    """
    if site_rows is None:
        site_rows, nsites = list(range(len(atoms))), len(atoms)
    columns = _adp_columns(block, filename)
    b_key, b_values = _cif_field(block, '_atom_site_B_iso_or_equiv', filename)
    u_key, u_values = _cif_field(block, '_atom_site_U_iso_or_equiv', filename)

    _, labels = _cif_field(block, '_atom_site_label', filename)
    labels = (_as_list(labels) if labels is not None
              else [f'row {i+1}' for i in range(nsites)])
    if len(labels) != nsites:
        raise CIFError(filename, f'data_{block.name}, incorrect number of _atom_site_label values')

    rows = {}
    if columns:
        by_label = _adp_labels(block, '_atom_site_label', filename)
        rows = _adp_labels(block, '_atom_site_aniso_label', filename)
        unmatched = [label for label in rows if label not in by_label]
        if unmatched:
            warnings.warn(f'data_{block.name}: ignoring the tensor row{"s" * (len(unmatched) > 1)} '
                          f'of {", ".join(unmatched)} (_atom_site_aniso_label), not in the atom '
                          'site table.', PyemapsWarning, stacklevel=3)
    if types is not None:
        _check_adp_types(block, types, site_rows, labels, rows, filename)

    if not columns and not u_key and not b_key:
        warnings.warn(f'data_{block.name}: no displacement parameters (B, U or a tensor) for '
                      'any site, so every site gets pyEMAPS\' default isotropic B of 0.05 Å², '
                      'not a value of the crystal. Give the sites\' B or U '
                      '(_atom_site_B_iso_or_equiv or _atom_site_U_iso_or_equiv) for accurate '
                      'intensities.', PyemapsWarning, stacklevel=3)
        for atom in atoms:
            atom['d-w'] = 0.05
        return 'iso'

    scalars = {}
    for unit, key, values in [('U', u_key, u_values), ('B', b_key, b_values)]:
        if key:
            values = _as_list(values)
            if len(values) != nsites:
                raise CIFError(filename, f'data_{block.name}, incorrect number of values for {key}')
            scalars[unit] = {key: values}

    # Preserve scalar B as iso, U-only imports as uij and B or beta tables as bij.
    if 'U' in (columns or scalars):
        dw = 'uij'
        scale = {'U': 1.0, 'B': 1 / (8*np.pi**2)}
    else:
        dw = 'bij' if columns else 'iso'
        scale = {'U': 8*np.pi**2, 'B': 1.0}
    if dw != 'iso':
        try:
            isotropic, beta_to_b = _tensor_factors(cell)
        except (ValueError, np.linalg.LinAlgError) as exc:
            raise CIFError(filename, str(exc)) from exc
        scale['beta'] = beta_to_b * scale['B']

    diagonal = []
    for i, atom in zip(site_rows, atoms):
        label = labels[i]
        site = f'data_{block.name}, {label}'
        if rows and label in rows:
            tensor = _adp_row(columns, rows[label], scale, filename, site, diagonal)
            if tensor is None:
                raise CIFError(filename, f'{site}, supply a complete displacement tensor')
        else:
            scalar = _adp_row(scalars, i, scale, filename, site)
            if scalar is None:
                raise CIFError(filename, f'{site}, supply a displacement tensor or isotropic B or U value')
            if dw == 'iso':
                atom['d-w'] = float(scalar[0])
                continue
            tensor = scalar[0] * isotropic
        for key, value in zip(ANISO_KEYS, tensor):
            atom['b' + key] = float(value)
    if diagonal:
        sites = ', '.join(s.split(', ', 1)[1] for s in diagonal)
        warnings.warn(f'data_{block.name}, assuming zero cross terms for {sites}: all three '
                      'cross-term columns are omitted. Supply explicit zeros to silence this '
                      'warning.', PyemapsWarning, stacklevel=3)
    return dw


def loadCrystalCIFData(fn):
    """
    Read crystal data from a CIF file.

    Used by :py:meth:`~pyemaps.crystals.Crystal.from_cif`, which most code should call instead.

    :param fn: the file's path. If it isn't found, it's looked for in the ``crystals`` folder
        of the pyEMAPS data folder.
    :type fn: str
    :return: ``(name, data)``: the crystal name, and its data as a dictionary with the keys
        ``cell``, ``atoms``, ``spg`` and ``dw``, as taken by
        :py:meth:`~pyemaps.crystals.Crystal.from_dict`.
    :rtype: tuple
    :raise ~pyemaps.errors.CIFError: if the file can't be found or read, or the data is missing
        or invalid, including a site whose element pyEMAPS doesn't know.
    :raise ~pyemaps.errors.SPGError: if the space group data name more than one setting.

    The space group setting is found in pyEMAPS' space group database. The symmetry
    operators, when the file lists them, decide: they must be exactly those of one setting,
    with its centring translations, among the settings of the space group number if the file
    gives one. Without operators, the number, or else the first Hermann-Mauguin symbol that is
    one of pyEMAPS' own (ignoring spaces, case, underscores and a suffix such as ``:2``), must
    name one setting. A symbol can choose among the number's settings, and
    ``_symmetry_space_group_setting`` among those the data name.

    Each data item is read under its DDL1 name, its DDLm name or an older name
    (``CIF_ALIASES`` and ``CIF_OLD_NAMES`` list them); two names of one item must give the
    same value, and symmetry operators the same operators. The cell must exist: positive
    lengths, and angles between 0 and 180 degrees that make a cell. Each site's label must be
    its own, every symmetry operator must parse, and the space group number must be from 1 to
    230.

    Dummy sites, flagged ``dum`` by ``_atom_site_calc_flag``, have coordinates without
    meaning, so they are left out, with a :py:class:`~pyemaps.errors.PyemapsWarning` that
    names them; their values aren't read. Sites flagged ``d``, ``calc`` or ``c``, or not
    flagged, are atoms.

    Each atom's occupancy is used as written, and must be from 0 to 1. That includes a
    refined value within 3 standard uncertainties of that range, such as ``1.01(2)``, which
    the CIF core dictionary allows: no value is clamped or rescaled, so correct it in the file.
    The uncertainty comes from the value or from ``_atom_site_occupancy_su``. Without
    ``_atom_site_occupancy``, every site is fully occupied (the dictionary's default), with a
    :py:class:`~pyemaps.errors.PyemapsWarning`. The occupancies of sites at one position add up
    to at most 1, allowing for the rounding of the values as written. Sites are at one
    position if their coordinates agree after a lattice translation or one of the file's
    symmetry operators, so a site listed twice, as a symmetry copy, is an error too.

    A site's declared displacement type (``_atom_site_adp_type``, or the older
    ``_atom_site_thermal_displace_type``) must agree with its data: ``Uani``, ``Bani`` and
    ``betaani`` need a row in the tensor table, and ``Uiso`` and ``Biso`` can't have one. A
    file without any displacement parameters gets pyEMAPS' default isotropic B of 0.05 Å² for
    every site, with a :py:class:`~pyemaps.errors.PyemapsWarning`. A tensor row whose label
    isn't in the site table is ignored, with a warning too.
    """
    from .cifreader import read_cif, CifSyntaxError

    # check for full path
    cfn = fn
    if not os.path.exists(fn):
        
        # pyemaps_home = os.getenv('PYEMAPS_CRYSTALS')
        datahome = find_pyemaps_datahome(home_type = 'crystals')
        cfn = os.path.join(datahome, fn)
        
        if not os.path.exists(cfn):
            raise CIFError(cfn, 'file not found')
    
    try:
        blocks = read_cif(cfn)
    except (OSError, CifSyntaxError) as e:
        raise CIFError(cfn, str(e)) from e

    if len(blocks) == 0:
        raise CIFError(cfn, 'missing required data keys')

    # Data block names are case-insensitive; pyEMAPS has always named the crystal in lower case
    name = blocks[0].name.lower()
    if not isinstance(name, str) or len(name) == 0:
        raise CIFError(cfn, 'missing required data name')

    # retirving cell constants data
    data = {}

    cell = {}
    
    c_dict = blocks[0]

    # Data items are read under their DDL1 names (CIF_ALIASES and CIF_OLD_NAMES give the
    # others); the cell must be a real one
    cell_tokens = {}
    for key in cell_keys:
        tag = f'_cell_length_{key}' if len(key) == 1 else f'_cell_angle_{key}'
        found, value = _cif_field(c_dict, tag, cfn)
        if found is None:
            raise CIFError(cfn, f'missing required cell parameters data keys: {tag}')
        if isinstance(value, list):
            raise CIFError(cfn, f'data_{c_dict.name}, {found} must have one value, not a loop')
        cell[key] = _cif_floats(c_dict, found, [value], cfn, what='cell parameter')[0]
        cell_tokens[key] = (found, value)
    _check_cell(c_dict, cell, cell_tokens, cfn)

    data['cell'] = cell

    # Atom sites: every column of the site table must have one value per site
    columns = {}
    for tag in ('_atom_site_label', '_atom_site_type_symbol', '_atom_site_fract_x',
                '_atom_site_fract_y', '_atom_site_fract_z', '_atom_site_occupancy',
                '_atom_site_occupancy_su', '_atom_site_calc_flag', '_atom_site_adp_type'):
        found, value = _cif_field(c_dict, tag, cfn)
        if found is not None:
            columns[tag] = (found, _as_list(value))

    missing = [t for t in ('_atom_site_fract_x', '_atom_site_fract_y', '_atom_site_fract_z')
               if t not in columns]
    if missing:
        raise CIFError(cfn, f'data_{c_dict.name}, missing atom site coordinates: '
                       f'{", ".join(missing)}')
    if '_atom_site_label' not in columns and '_atom_site_type_symbol' not in columns:
        raise CIFError(cfn, 'missing unit cell keys for atom site label')

    # Chemistry from the type symbol when given, else from the label
    species_tag = ('_atom_site_type_symbol' if '_atom_site_type_symbol' in columns
                   else '_atom_site_label')
    atlabels = columns[species_tag][1]
    at_len = len(atlabels)
    for tag, (found, values) in columns.items():
        if len(values) != at_len:
            raise CIFError(cfn, f'data_{c_dict.name}, {found} has {len(values)} values for '
                           f'{at_len} atom sites ({columns[species_tag][0]}). Give every '
                           'site a value in each column of the site table.')

    # Sites are named by their labels in messages (the type symbol, or the row, without one)
    if '_atom_site_label' in columns:
        sites = [str(s) for s in columns['_atom_site_label'][1]]
        # A label names one site: the tensor table, for one, finds sites by their labels
        found, labels = columns['_atom_site_label']
        first = {}
        for token in labels:
            if _cif_number(token) in (UNKNOWN, INAPPLICABLE):
                continue
            if str(token) in first:
                earlier = getattr(first[str(token)], 'line', 0)
                raise CIFError(cfn, f'{_cif_where(c_dict, found, token)}: another site'
                               f'{f" (line {earlier})" if earlier else ""} has this label. '
                               'Give each site its own label.')
            first[str(token)] = token
    else:
        sites = [f'{s} (row {i+1})' for i, s in enumerate(atlabels)]

    # Classify the sites before reading their values: dummy sites are left out, and only
    # the rows that are atoms are read and checked from here on
    keep = _site_rows(c_dict, columns, sites, cfn)
    kept_sites = [sites[i] for i in keep]

    # Every atom's element must be known: none is dropped
    elements = []
    for i in keep:
        valid, element = _validAtomSiteLabel(str(atlabels[i]))
        if not valid:
            where = _cif_where(c_dict, columns[species_tag][0], atlabels[i],
                               sites[i] if species_tag == '_atom_site_type_symbol' else None)
            raise CIFError(cfn, f'{where}: not a chemical element pyEMAPS knows. Give the '
                           'element symbol, which an ion\'s charge may follow (as in Fe3+), in '
                           '_atom_site_type_symbol; if the site isn\'t an atom, flag it '
                           '_atom_site_calc_flag dum.')
        elements.append(element)

    def kept(tag):
        found, values = columns[tag]
        return found, [values[i] for i in keep]

    xx, yy, zz = (_cif_floats(c_dict, *kept(t), cfn, kept_sites, 'coordinate')
                  for t in ('_atom_site_fract_x', '_atom_site_fract_y', '_atom_site_fract_z'))

    # Occupancies: each a weight from 0 to 1, and at most 1 in all at any one position
    occ = _cif_occupancies(c_dict, columns, keep, kept_sites, cfn)

    atoms = [dict(symb=elements[k], x=xx[k], y=yy[k], z=zz[k], occ=occ[k].value)
             for k in range(len(keep))]
    _check_shared_sites(c_dict, atoms, occ, kept_sites, cfn)

    dw = _cif_displacements(c_dict, cell, atoms, cfn, keep, at_len,
                            columns.get('_atom_site_adp_type'))

    data['dw'] = dw
    data['atoms'] = atoms

    number, setting = _cif_space_group(c_dict, cfn)
    print(f'\nInfo: closest matching space group information found in pyemaps: '
          f'{[(number, setting)]}')
    data['spg'] = {'number': number, 'setting': setting}
    
    for key in required_keys:
        if key not in data:
            raise CIFError(cfn, 'parsing and extraction failed to produce valid crystal data')

    return name, data
 
_XTL_HEADER = re.compile(
    r'crystal\s+([^:]+?)\s*:\s*dw\s*=\s*(iso|uij|bij|beta)'
    r'(?:\s+occ\s*=\s*(1|par))?', re.IGNORECASE)


def _xtl_atom(fields, keys, per_site, filename, line_no):
    """Validate the site weight before the XTL row becomes an Atom."""
    where = f'line {line_no}'
    if len(fields) == len(keys) - 1:
        if per_site:
            raise XTLError(filename, f'{where}: occ = par requires an occupancy on every atom row')
        occupancy = 1.0
    elif len(fields) == len(keys):
        try:
            occupancy = float(fields[-1])
        except ValueError as exc:
            raise XTLError(filename, f'{where}: invalid occupancy {fields[-1]!r}') from exc
        if not 0.0 <= occupancy <= 1.0:
            raise XTLError(filename, f'{where}: occupancy must be finite and between 0 and 1')
        if not per_site and occupancy != 1.0:
            raise XTLError(filename, f'{where}: full occupancy requires 1.0. '
                           'Use occ = par in the crystal header for partial occupancies')
    else:
        raise XTLError(filename, f'{where}: wrong number of fields in atom row')

    atom = dict(zip(keys, fields))
    for key in keys[4:-1]:
        try:
            value = float(atom[key])
        except ValueError as exc:
            raise XTLError(filename, f'{where}: invalid displacement {atom[key]!r}') from exc
        if not np.isfinite(value):
            raise XTLError(filename, f'{where}: displacement values must be finite')
    atom['occ'] = occupancy
    return atom


def loadCrystalData(fn, cn=None):
    """
    Read crystal data from a pyEMAPS crystal data (``.xtl``) file.

    Used by :py:meth:`~pyemaps.crystals.Crystal.from_xtl` and
    :py:meth:`~pyemaps.crystals.Crystal.from_builtin`, which most code should call instead.

    :param fn: the file's path.
    :type fn: str
    :param cn: the expected crystal name. If given, the name in the file must match it, ignoring
        case.
    :type cn: str, optional
    :return: ``(name, data)``: the crystal name, and its data as a dictionary with the keys
        ``cell``, ``atoms``, ``spg`` and ``dw``, as taken by
        :py:meth:`~pyemaps.crystals.Crystal.from_dict`.
    :rtype: tuple
    :raise ~pyemaps.errors.XTLError: if the file can't be read, or its data is missing or
        invalid.
    """

    data = {}
    
    name = ""
    atom_keys = None
    per_site = False
    
    try:
        with open(fn) as f:
            atoms = []
            for line_no, line in enumerate(f, 1):
                ln = line.strip().lower()
                if ln.startswith('crystal'):
                    if atom_keys is not None:
                        raise XTLError(fn, f'line {line_no}: duplicate crystal header')
                    header = _XTL_HEADER.fullmatch(line.partition('#')[0].strip())
                    if not header:
                        raise XTLError(fn, f'line {line_no}: expected crystal name, dw = iso, uij, '
                                       'bij or beta and optional occ = 1 or occ = par')
                    name, dw, occ = header.groups()
                    if cn and name.lower() != cn.lower():
                        raise XTLError(fn, 'mismatch of input name with builtin crystal name, only in builtin files')
                    data['dw'] = dw.lower()
                    atom_keys = at_iso_keys if data['dw'] == 'iso' else at_noniso_keys
                    per_site = (occ or '1').lower() == 'par'

                if ln.startswith('cell'):
                    
                    cellStr = ln[4:].strip()
                    tokens = np.array([n for n in re.split(' +', cellStr)])
                    if tokens.size != len(cell_keys):
                        raise XTLError(fn, 'invalid cell parameters input')

                    cell = {}
                    for k, t in zip(np.array(cell_keys), tokens):
                        cell[k] = t
                    data['cell'] = cell

                if ln.startswith('atom'):
                    if atom_keys is None:
                        raise XTLError(fn, f'line {line_no}: crystal header required before atom rows')
                    atoms.append(_xtl_atom(ln[4:].split(), atom_keys, per_site, fn, line_no))

                if ln.startswith('spg'):

                    sStr = ln[3:].strip()
                    if not sStr:
                        raise ValueError("Space group data missing")

                    tokens = np.array([n for n in re.split(' +', sStr)])
                    if tokens.size != 2:
                        raise XTLError(fn, 'invalid space group input')
                        
                    spg = {}
                    for k, t in zip(np.array(spg_keys), tokens):
                        spg[k] = t
                    
                    # validateSPG(tokens)

                    data['spg'] = spg
            new_atoms = []
            for a in atoms:
                symb = a['symb']
                valided, new_symb = _validAtomSiteLabel(symb)
                if not valided:
                    print(f'Warning: invalid unit cell symbol {symb}, removing corresponding unit cell')
                    continue
                a['symb'] = new_symb
                new_atoms.append(a)

            if len(new_atoms) == 0:
                raise XTLError(fn, 'missing unit cell data')

            data['atoms'] = new_atoms
            
            for key in required_keys:
                if key not in data:
                    raise XTLError(fn, str(f'missing data for {key}'))

            # The original XTL reader uses "bij" for dimensionless beta.
            # Python's DW.bij stores CIF B in square angstroms.
            if data['dw'] in ('bij', 'beta'):
                try:
                    _, beta_to_b = _tensor_factors(data['cell'])
                    for atom in new_atoms:
                        for key, factor in zip(ANISO_KEYS, beta_to_b):
                            value = float(atom['b' + key]) * float(factor)
                            if not np.isfinite(value):
                                raise ValueError('beta displacement conversion overflowed')
                            atom['b' + key] = value
                except (ValueError, np.linalg.LinAlgError) as exc:
                    raise XTLError(fn, str(exc)) from exc
                data['dw'] = 'bij'

    except (FileNotFoundError,IOError) as e:
        raise XTLError(fn, str(e))

    return name, data

    
       
