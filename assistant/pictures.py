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
on while a Bloch image is calculated and the windows stay open after the chat ends.

The chat starts it as::

    python -m pyemaps.assistant.pictures '<json>'

with one of:

* ``{"kind": "pattern" | "bloch", "crystal": ..., "zone": [...], "kv": ...}``, and for
  ``"bloch"`` also ``"thickness_angstrom"``: the pattern or Bloch image is calculated again
  and drawn by :py:func:`~pyemaps.display.showDif` or :py:func:`~pyemaps.display.showBloch`;
* ``{"kind": "image", "file": ..., "title": ...}``: a virtual detector image, saved by the chat
  as ``.npy``, drawn as :py:meth:`~pyemaps.stackimg.StackImage.generateBDF` draws it;
* ``{"kind": "orientation_map", "file": ..., "title": ...}``: an orientation map, saved by the
  chat with :py:meth:`~pyemaps.orientmap.OrientationMap.save`, drawn by its ``show``;
* ``{"kind": "indexing", "image": ..., "database": ..., "params": {...}}``: one pattern,
  indexed again by :py:meth:`~pyemaps.stackimg.StackImage.indexImage`, which draws the
  database's map, the pattern, the indexed pattern and the matches, then the best matching
  database pattern, as the al_ediom.py sample does. It needs the license, as indexing does.

The files the chat saved are deleted once read. With ``"test": true`` no window opens: the
crystal pictures are saved in the pyEMAPS data folder, and the others as PNG files in the folder
``"save_to"``.
'''
import json
import os
import sys
import time
import uuid

#: The imports the notebook's picture cells need, after the tools' own.
NOTEBOOK_IMPORTS = 'from pyemaps import BImgList, DPList, showBloch, showDif'

#: The 4D-STEM tools with a picture: their data is in :py:data:`.stem.PICTURES`.
STEM_TOOLS = ('virtual_image', 'orientation_map')

#: What the chat says as a picture opens, for each kind.
OPENS = {'pattern': 'the diffraction pattern opens in its own window',
         'bloch': 'the Bloch image opens in its own window',
         'image': 'the virtual image opens in its own window',
         'orientation_map': 'the orientation map opens in its own window',
         'indexing': "the indexing's pictures open one after another: close each for the next"}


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


def stem_code(data):
    '''The notebook cell that draws a 4D-STEM tool's picture, after the tool's own cell; None
    for a virtual image, whose cell draws it already (``bShow=True``).'''
    if data['kind'] == 'orientation_map':
        return 'm.show()'
    if data['kind'] == 'indexing':
        args = ', '.join(f'{k}={v!r}' for k, v in data['params'].items())
        return ('image = StackImage(path)\n'
                f'image.indexImage(db, {args})\n'
                'StackImage.showMatchedDBDP()   # the best matching database pattern')
    return None


def prepare(data, folder):
    '''
    The job for a 4D-STEM tool's picture, from :py:data:`.stem.PICTURES`: an image or a map
    is saved in *folder* for the picture's process, which deletes it once read.
    '''
    kind = data['kind']
    if kind == 'indexing':
        return {'kind': kind, 'image': data['image'], 'database': data['database'],
                'params': data['params']}
    os.makedirs(folder, exist_ok=True)
    stem = os.path.join(folder, f'{kind}-{uuid.uuid4().hex}')
    if kind == 'image':
        import numpy as np
        path = stem + '.npy'
        np.save(path, np.asarray(data['image'], np.float32))
    elif kind == 'orientation_map':
        path = stem + '.npz'
        data['map'].save(path)
    else:
        raise ValueError(f'unknown picture kind {kind!r}')
    return {'kind': kind, 'file': path, 'title': data['title']}


def clean(folder, age=3600):
    '''Delete the files in *folder* older than *age* seconds: pictures whose process failed.'''
    if not os.path.isdir(folder):
        return
    now = time.time()
    for f in os.listdir(folder):
        p = os.path.join(folder, f)
        try:
            if os.path.isfile(p) and now - os.path.getmtime(p) > age:
                os.remove(p)
        except OSError:
            pass


def _read(path, load):
    try:
        return load(path)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def main():
    job = json.loads(sys.argv[1])
    test = bool(job.get('test'))
    kind = job['kind']
    if kind in ('pattern', 'bloch'):
        from pyemaps import EMC, BImgList, Crystal, DPList, showBloch, showDif
        name, zone, kv = job['crystal'], tuple(job['zone']), float(job['kv'])
        cr = Crystal.from_builtin(name)
        if kind == 'pattern':
            emc, dp = cr.generateDP(em_controls=EMC(zone=zone, vt=kv))
            dpl = DPList(name)
            dpl.add(emc, dp)
            showDif(dpl, bSave=test, bClose=test)
        else:
            ang = int(job['thickness_angstrom'])
            imgs = BImgList(name)
            for emc, img in cr.generateBloch(sample_thickness=(ang, ang, 100),
                                             em_controls=EMC(zone=zone, vt=kv, cl=200)):
                imgs.add(emc, img)
            showBloch(imgs, bSave=test, bClose=test)
        return
    import matplotlib
    import pyemaps.display
    if test:        # after pyEMAPS' display chose its backend: no windows
        matplotlib.use('Agg', force=True)
    if kind == 'image':
        import numpy as np
        img = _read(job['file'], np.load)
        pyemaps.display.displayXImage(np.ascontiguousarray(img, np.float32), fsize=img.shape,
                                      suptitle=job['title'])
    elif kind == 'orientation_map':
        from pyemaps.orientmap import OrientationMap
        m = _read(job['file'], OrientationMap.load)
        m.show(title=job['title'])
    elif kind == 'indexing':
        from pyemaps import StackImage
        p = dict(job['params'])
        for k in ('img_center', 'scaling_option'):
            if k in p:
                p[k] = tuple(p[k])
        # kept until showMatchedDBDP has drawn: a StackImage, once deleted, frees the indexing
        image = StackImage(job['image'])
        if image.indexImage(job['database'], **p) == 0:
            StackImage.showMatchedDBDP()
        del image
    else:
        sys.exit(f'unknown picture kind {kind!r}')
    if test:
        import matplotlib.pyplot as plt
        for i in plt.get_fignums():
            plt.figure(i).savefig(os.path.join(job['save_to'], f'{kind}-{i}.png'))


if __name__ == '__main__':
    main()
