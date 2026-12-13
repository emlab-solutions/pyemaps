# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
The chat's pictures, drawn by pyEMAPS' own display in a process of their own, so the chat goes
on while a Bloch image is calculated and the window stays open after the chat ends.

The chat starts it as::

    python -m pyemaps.assistant.pictures '<json>'

with ``{"kind": "pattern" | "bloch", "crystal": ..., "zone": [...], "kv": ...}``, and for
``"bloch"`` also ``"thickness_angstrom"``. With ``"test": true`` the window closes by itself and
the picture is saved in the pyEMAPS data folder.
'''
import json
import sys

#: The imports the notebook's picture cells need, after the tools' own.
NOTEBOOK_IMPORTS = 'from pyemaps import BImgList, DPList, showBloch, showDif'


def pattern_code(crystal):
    '''The notebook cell that draws a pattern: after kinematic_pattern's, which made `emc` and
    `dp`.'''
    return f"dpl = DPList('{crystal}')\ndpl.add(emc, dp)\nshowDif(dpl)"


def bloch_code(crystal, zone, kv, ang):
    '''The notebook cell that makes and draws the Bloch image: after bloch_beams', which made
    `cr`.'''
    return (f"imgs = BImgList('{crystal}')\n"
            f'for emc, img in cr.generateBloch(sample_thickness=({ang}, {ang}, 100),\n'
            f'                                 em_controls=EMC(zone={tuple(zone)}, vt={kv:g}, '
            'cl=200)):\n'
            '    imgs.add(emc, img)\nshowBloch(imgs)')


def main():
    from pyemaps import EMC, BImgList, Crystal, DPList, showBloch, showDif

    job = json.loads(sys.argv[1])
    test = bool(job.get('test'))
    name, zone, kv = job['crystal'], tuple(job['zone']), float(job['kv'])
    cr = Crystal.from_builtin(name)
    if job['kind'] == 'pattern':
        emc, dp = cr.generateDP(em_controls=EMC(zone=zone, vt=kv))
        dpl = DPList(name)
        dpl.add(emc, dp)
        showDif(dpl, bSave=test, bClose=test)
    elif job['kind'] == 'bloch':
        ang = int(job['thickness_angstrom'])
        imgs = BImgList(name)
        for emc, img in cr.generateBloch(sample_thickness=(ang, ang, 100),
                                         em_controls=EMC(zone=zone, vt=kv, cl=200)):
            imgs.add(emc, img)
        showBloch(imgs, bSave=test, bClose=test)
    else:
        sys.exit(f"unknown picture kind {job['kind']!r}")


if __name__ == '__main__':
    main()
