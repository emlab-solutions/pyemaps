# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
The pyEMAPS calculations the assistant's model can ask for, and :py:class:`Toolset`, which runs
them.

Each tool returns ``(result, cell)``: a small JSON-able result for the model, and the pyEMAPS
code it stands for, so that a chat can be saved as a notebook that runs without the assistant.
A cell is code, or a *card*, ``{'markdown': text, 'card': key}``, that the chat shows the user
word for word after the model's reply (the 4D-STEM steps and code, :py:mod:`.stem`).

The model writes no numbers of its own: every number in an answer comes from one of these
tools, and the code a user copies comes from pyEMAPS, never from the model.
'''
import difflib
import json
import math
import re

import numpy as np

from pyemaps import EMC, Crystal

IMPORTS = 'import math\n\nimport numpy as np\nfrom pyemaps import EMC, Crystal'


class ToolError(Exception):
    '''A problem the model can fix, such as a crystal's name or an index out of range.'''


def _crystal(name):
    names = Crystal.list_all_builtin_crystals()
    if not isinstance(name, str) or not name:
        raise ToolError('crystal must be the name of a built-in crystal')
    if name not in names:
        low = {n.lower(): n for n in names}
        if name.lower() in low:
            name = low[name.lower()]
        else:
            near = [n for n in names if name.lower() in n.lower()]
            near += difflib.get_close_matches(name, names, n=3, cutoff=0.5)
            near = list(dict.fromkeys(near))[:4]
            hint = (f' Did you mean {", ".join(near)}?' if near
                    else ' Call list_builtin_crystals for the names.')
            raise ToolError(f"No built-in crystal is named '{name}'.{hint}")
    return name, Crystal.from_builtin(name)


def _ints(v, what):
    if isinstance(v, str):
        # some models send a list as text, such as "[1, 1, 1]", "(111)" or "1 1 1"; "111" is
        # read as three digits
        s = v.strip()
        v = re.findall(r'-?\d+', s)
        if len(v) == 1 and re.fullmatch(r'\d{3}', s.strip('[]() ')):
            v = list(v[0])
    try:
        t = tuple(int(x) for x in v)
    except (TypeError, ValueError):
        raise ToolError(f'{what} must be three integers, such as [1, 1, 0]') from None
    if len(t) != 3 or t == (0, 0, 0):
        raise ToolError(f'{what} must be three integers, not all zero')
    return t


def _kv(kv):
    try:
        kv = float(kv)
    except (TypeError, ValueError):
        raise ToolError('kv must be a number, in kV') from None
    if not 10 <= kv <= 1000:
        raise ToolError('kv must be between 10 and 1000')
    return kv


def list_builtin_crystals():
    names = Crystal.list_all_builtin_crystals()
    code = 'names = Crystal.list_all_builtin_crystals()\nprint(len(names), names)'
    return {'count': len(names), 'crystals': names}, code


def crystal_info(crystal):
    name, cr = _crystal(crystal)
    cell = [float(x) for x in str(cr.cell).split(':')[1].split()]
    spg = int(str(cr.spg).split(':')[1].split()[0])
    atoms = []
    for atom in cr.atoms:
        symbol = re.match('[A-Za-z]*', atom.symb.strip())[0]        # Cd of cd#1, O of O2-
        values = atom.prepare()     # x, y, z, one or six displacement values, the occupancy
        atoms.append({'element': symbol.capitalize(), 'x': values[0], 'y': values[1],
                      'z': values[2], 'occupancy': values[-1]})
    res = {'crystal': name, 'a_angstrom': cell[0], 'b_angstrom': cell[1],
           'c_angstrom': cell[2], 'alpha_deg': cell[3], 'beta_deg': cell[4],
           'gamma_deg': cell[5], 'space_group_number': spg,
           'atoms_in_asymmetric_unit': atoms}
    code = f"cr = Crystal.from_builtin('{name}')\nprint(cr)"
    return res, code


def d_spacing(crystal, hkl, kv=None):
    name, cr = _crystal(crystal)
    hkl = _ints(hkl, 'hkl')
    d = 1.0 / cr.vlen(hkl, 1)
    res = {'crystal': name, 'hkl': list(hkl), 'd_angstrom': round(d, 5)}
    code = (f"cr = Crystal.from_builtin('{name}')\n"
            f'd = 1 / cr.vlen({hkl}, 1)   # in Å\nprint(d)')
    if kv is not None:
        kv = _kv(kv)
        lam = Crystal.wavelength(kv)
        theta = math.asin(lam / (2 * d))
        res.update({'kv': kv, 'wavelength_angstrom': round(lam, 6),
                    'bragg_angle_mrad': round(theta * 1000, 4),
                    'two_theta_mrad': round(2 * theta * 1000, 4)})
        code += (f'\nlam = Crystal.wavelength({kv:g})   # in Å\n'
                 'theta = math.asin(lam / (2 * d))   # the Bragg angle, in radians\n'
                 'print(lam, theta * 1000)')
    return res, code


def kinematic_pattern(crystal, zone, kv=200):
    name, cr = _crystal(crystal)
    zone = _ints(zone, 'zone')
    kv = _kv(kv)
    emc, dp = cr.generateDP(em_controls=EMC(zone=zone, vt=kv))
    seen = {}
    for disk in dp.disks:
        h = tuple(int(round(x)) for x in disk.idx)
        if h != (0, 0, 0):
            seen[h] = 1.0 / cr.vlen(h, 1)
    order = sorted(seen, key=lambda h: (-seen[h], h))
    res = {'crystal': name, 'zone': list(zone), 'kv': kv, 'reflections_in_pattern': len(seen),
           'nearest_to_centre': [{'hkl': list(h), 'd_angstrom': round(seen[h], 4)}
                                 for h in order[:12]]}
    code = (f"cr = Crystal.from_builtin('{name}')\n"
            f'emc, dp = cr.generateDP(em_controls=EMC(zone={zone}, vt={kv:g}))\n'
            'for disk in dp.disks:\n    print(disk.idx)')
    return res, code


def _equivalents(cr, hkl):
    '''The reflections that the crystal's symmetry relates to *hkl*, which have the same
    amplitude, and their opposites (Friedel's law), as a set of tuples.'''
    from pyemaps.fileutils import _space_group_settings
    images = [hkl]
    for s in _space_group_settings():
        if (s.number, s.setting) == (cr.spg.number, cr.spg.setting) and s.operators:
            images = [np.array(hkl) @ np.array(r) for r, _ in s.operators]
    return {tuple(sign * int(v) for v in h) for h in images for sign in (1, -1)}


def structure_factor(crystal, hkl, kv=200):
    name, cr = _crystal(crystal)
    hkl = _ints(hkl, 'hkl')
    kv = _kv(kv)
    d = 1.0 / cr.vlen(hkl, 1)
    smax = 1.0 / (2 * d) + 0.02
    if smax > 2.0:
        raise ToolError('that reflection is beyond the structure factor range (d < 0.25 Å)')
    el = cr.generateCSF(kv=kv, smax=smax, sftype=2, aptype=1)[1:]
    xr = cr.generateCSF(kv=kv, smax=smax, sftype=1, aptype=1)[1:]
    # One reflection of each set related by symmetry is listed. The same indices in another order
    # can be another set: in FeS2_Pyrite, (1, 2, 0) is weak and (2, 1, 0) is strong.
    same = _equivalents(cr, hkl)
    pick = next((i for i, e in enumerate(el) if tuple(int(v) for v in e['hkl']) in same), None)
    if pick is None:
        raise ToolError(f'no reflection equivalent to {tuple(hkl)}, d = {d:.4f} Å, was listed: '
                        "the crystal's lattice centring forbids some, such as (1, 0, 0) in "
                        'a face-centred lattice')
    e, x = el[pick], xr[pick]
    biggest = max(abs(v['amp_re']) for v in el)
    res = {'crystal': name, 'hkl': list(hkl), 'listed_as': list(e['hkl']),
           'd_angstrom': round(d, 5), 'kv': kv,
           'electron_amplitude_volts': round(float(e['amp_re']), 6),
           'electron_phase_deg': round(float(e['phase_im']), 2),
           'xray_amplitude': round(float(x['amp_re']), 6),
           'largest_electron_amplitude_volts': round(float(biggest), 4),
           'kinematically_forbidden': bool(abs(e['amp_re']) < 1e-4 * biggest)}
    code = (f"cr = Crystal.from_builtin('{name}')\n"
            f'sfs = cr.generateCSF(kv={kv:g}, smax={smax:.3f}, sftype=2, aptype=1)'
            '   # electron, in volts\ncr.printCSF(sfs)')
    return res, code


def _asked_beam(cr, h, zone, index, inten):
    '''One of the beams bloch_beams was asked for. A beam outside the calculation, such as (1, 1,
    1) along [1, 1, 0], is reported with the beams of the same kind that are in it, such as (1,
    -1, 1): the same indices up to sign and order, and the same d-spacing.'''
    if h in index:
        return {'hkl': list(h), 'intensity': round(float(inten[index[h]]), 5)}
    res = {'hkl': list(h), 'intensity': None}
    dot = sum(a * b for a, b in zip(h, zone))
    name = '(' + ', '.join(str(v) for v in h) + ')'
    res['note'] = (f'{name} itself is not in the zone: h*u + k*v + l*w = {dot}, not 0' if dot
                   else 'not one of the beams in the calculation')
    key = sorted(abs(v) for v in h)
    g = cr.vlen(h, 1) if any(h) else 0.0
    same = [k for k in index if k != (0, 0, 0) and sorted(abs(v) for v in k) == key and
            abs(cr.vlen(k, 1) - g) <= 1e-4 * g]
    if same:
        same.sort(key=lambda k: (-inten[index[k]], [-v for v in k]))
        res['same_kind_in_calculation'] = [
            {'hkl': list(k), 'intensity': round(float(inten[index[k]]), 5)} for k in same[:4]]
        # Qwen3.5 reported only that (1, 1, 1) was not in zone [1, 1, 0], ignoring the list:
        # the note gives the beam and its intensity, as a reader of "(111)" means the kind
        k = same[0]
        res['note'] += ('. Beams of the same kind are in it, listed in same_kind_in_calculation: '
                        f"answer with those, such as ({', '.join(str(v) for v in k)}), intensity "
                        f'{inten[index[k]]:.5f}, saying which beam it is')
    return res


def bloch_beams(crystal, zone, thickness_nm, kv=200, top=12, beams=None):
    name, cr = _crystal(crystal)
    zone = _ints(zone, 'zone')
    kv = _kv(kv)
    wanted = []
    if beams:
        if isinstance(beams, str) or (isinstance(beams, (list, tuple)) and beams and
                                      not isinstance(beams[0], (list, tuple, str))):
            beams = [beams]         # one beam, given alone
        try:
            wanted = [_ints(b, 'each of beams') for b in beams][:10]
        except TypeError:
            raise ToolError('beams must be a list of Miller indices, such as [[1, 1, 1]]') \
                from None
    try:
        t = float(thickness_nm)
    except (TypeError, ValueError):
        raise ToolError('thickness_nm must be a number, in nm') from None
    if not 1 <= t <= 1000:
        raise ToolError('thickness_nm must be between 1 and 1000')
    try:
        top = max(1, min(int(top or 12), 30))
    except (TypeError, ValueError):
        raise ToolError('top must be a whole number') from None
    ang = int(round(t * 10))
    cr.beginBloch(em_controls=EMC(zone=zone, vt=kv))
    try:
        n, scm, ev, hkls = cr.getSCMatrix(ib_coords=(0, 0), sample_thickness=ang)
    finally:
        cr.endBloch()
    if tuple(hkls[0]) != (0, 0, 0):
        raise ToolError('unexpected beam order')
    inten = np.abs(scm[:, 0]) ** 2
    order = np.argsort(-inten)[:top]
    res = {'crystal': name, 'zone': list(zone), 'kv': kv, 'thickness_nm': t,
           'beams_in_calculation': int(n),
           'note': 'intensities as fractions of the incident beam, at the zone axis',
           'strongest_beams': [{'hkl': [int(v) for v in hkls[i]],
                                'intensity': round(float(inten[i]), 5)} for i in order],
           'total_intensity': round(float(inten.sum()), 5)}
    if wanted:
        index = {tuple(int(v) for v in h): i for i, h in enumerate(hkls)}
        res['beams_asked_for'] = [_asked_beam(cr, h, zone, index, inten) for h in wanted]
    code = (f"cr = Crystal.from_builtin('{name}')\n"
            f'cr.beginBloch(em_controls=EMC(zone={zone}, vt={kv:g}))\n'
            f'n, scm, ev, beams = cr.getSCMatrix(ib_coords=(0, 0), sample_thickness={ang})'
            '   # in Å\ncr.endBloch()\n'
            'intensity = np.abs(scm[:, 0]) ** 2   # beam 0 is the incident beam\n'
            f'for i in np.argsort(-intensity)[:{top}]:\n    print(beams[i], intensity[i])')
    if wanted:
        shown = []
        for b in res['beams_asked_for']:
            for k in [b] + b.get('same_kind_in_calculation', []):
                if k['intensity'] is not None and tuple(k['hkl']) not in shown:
                    shown.append(tuple(k['hkl']))
        if shown:
            code += ('\nfor i, hkl in enumerate(beams):\n'
                     f'    if tuple(int(v) for v in hkl) in {shown}:\n'
                     '        print(hkl, intensity[i])')
    return res, code


def schema(name, desc, props=None, required=()):
    '''A tool's description for the model, in the OpenAI-style chat API's form.'''
    return {'type': 'function', 'function': {
        'name': name, 'description': desc,
        'parameters': {'type': 'object', 'properties': props or {}, 'required': list(required)}}}


_CRYSTAL = {'type': 'string', 'description': "a built-in crystal name, such as 'Silicon'"}
_HKL = {'type': 'array', 'items': {'type': 'integer'},
        'description': 'Miller indices h, k, l, such as [1, 1, 1]'}
_ZONE = {'type': 'array', 'items': {'type': 'integer'},
         'description': 'zone axis u, v, w, such as [1, 1, 0]'}
_KV = {'type': 'number', 'description': 'accelerating voltage in kV (default 200)'}

SCHEMAS = [
    schema('list_builtin_crystals', 'List the names of the crystals built into pyEMAPS.'),
    schema('crystal_info', 'Lattice parameters (Å, degrees), space group number and atoms of a '
           'built-in crystal.', {'crystal': _CRYSTAL}, ['crystal']),
    schema('d_spacing', 'Interplanar spacing d of a reflection, in Å. Given kv, also the '
           'electron wavelength and the Bragg angle in mrad.',
           {'crystal': _CRYSTAL, 'hkl': _HKL, 'kv': _KV}, ['crystal', 'hkl']),
    schema('kinematic_pattern', 'Simulate a kinematic electron diffraction pattern along a zone '
           'axis and list the reflections in it, nearest the centre first.',
           {'crystal': _CRYSTAL, 'zone': _ZONE, 'kv': _KV}, ['crystal', 'zone']),
    schema('structure_factor', 'Electron and X-ray structure factor of one reflection, and '
           'whether it is kinematically forbidden.',
           {'crystal': _CRYSTAL, 'hkl': _HKL, 'kv': _KV}, ['crystal', 'hkl']),
    schema('bloch_beams', 'Dynamical (Bloch wave) calculation at a zone axis: the intensities '
           'of the strongest diffracted beams for a sample thickness.',
           {'crystal': _CRYSTAL, 'zone': _ZONE,
            'thickness_nm': {'type': 'number', 'description': 'sample thickness in nm'},
            'kv': _KV,
            'top': {'type': 'integer', 'description': 'how many beams to list (default 12)'},
            'beams': {'type': 'array', 'items': {'type': 'array', 'items': {'type': 'integer'}},
                      'description': 'optional: particular beams to report too, whether among '
                                     'the strongest or not, such as [[1, 1, 1], [0, 0, 2]]'}},
           ['crystal', 'zone', 'thickness_nm']),
]

TOOLS = {'list_builtin_crystals': list_builtin_crystals, 'crystal_info': crystal_info,
         'd_spacing': d_spacing, 'kinematic_pattern': kinematic_pattern,
         'structure_factor': structure_factor, 'bloch_beams': bloch_beams}


def has_stem4d():
    '''Whether this pyEMAPS has the 4D-STEM features (the full emaps; using them needs an
    activated license).'''
    import pyemaps
    return hasattr(pyemaps, 'StackImage')


_LICENSE_NOTE = ("Tell the user that pyEMAPS' 4D-STEM features need an activated license, and "
                 'what the message says to do; do not try another scan or tool in its place.')


class Toolset:
    '''
    The tools one chat uses: the crystal tools, and the 4D-STEM tools when *stem4d* is true
    (by default, when this pyEMAPS has them).

    :py:meth:`run` runs a call the model asked for and never raises: a problem goes back to the
    model as ``{'error': ...}``, for it to correct the call or tell the user.
    '''

    def __init__(self, stem4d=None):
        if stem4d is None:
            stem4d = has_stem4d()
        self.stem4d = bool(stem4d)
        self.schemas = list(SCHEMAS)
        self.functions = dict(TOOLS)
        self.imports = IMPORTS
        self.system_extra = ''
        self._resets = []
        if self.stem4d:
            from . import stem
            self.schemas += stem.SCHEMAS
            self.functions.update(stem.TOOLS)
            self.imports += '\n' + stem.IMPORTS
            self.system_extra = stem.SYSTEM_EXTRA
            self._resets.append(stem.forget_user_scans)

    def __contains__(self, name):
        return name in self.functions

    def reset(self):
        '''Forget what the last conversation opened, such as the user's scans.'''
        for f in self._resets:
            f()

    def run(self, name, raw):
        '''
        Run the tool *name* with the arguments *raw* (JSON text, or a dict).

        :return: ``(result, cell, line, error)``: the result for the model; the notebook cell,
            ``None`` if the call failed; the call as one line, to show while it runs; and what
            went wrong, ``None`` if nothing did.
        '''
        try:
            args = json.loads(raw) if isinstance(raw, str) else (raw or {})
            if not isinstance(args, dict):
                raise ValueError('arguments are not an object')
        except ValueError as e:
            err = f'malformed arguments: {e}'
            return {'error': err}, None, f'{name}: malformed arguments', err
        line = f"{name}({', '.join(f'{k}={v!r}' for k, v in args.items())})"
        if name not in self.functions:
            err = f"there is no tool named '{name}'"
            return {'error': err}, None, f'{line}: no such tool', err
        try:
            result, cell = self.functions[name](**args)
            return result, cell, line, None
        except ToolError as e:
            return {'error': str(e)}, None, f'{line}: {e}', str(e)
        except TypeError as e:
            err = f'bad arguments: {e}'
            return {'error': err}, None, f'{line}: bad arguments', err
        except Exception as e:      # a pyEMAPS failure, such as no activated license
            err = f'pyEMAPS: {e}'
            if _is_license(e):
                return ({'error': err, 'what_to_do': _LICENSE_NOTE}, None,
                        f'{line}: needs an activated license', err)
            err = f'pyEMAPS error: {type(e).__name__}: {e}'
            return {'error': err}, None, f'{line}: {err}', err


def _is_license(e):
    from pyemaps.errors import LicenseError, XDPImageError
    return isinstance(e, LicenseError) or (isinstance(e, XDPImageError) and
                                          'licen' in str(e).lower())
