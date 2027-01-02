# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
.. Author:     EMLab Solutions, Inc.
.. Date:       July 17, 2022    
'''

from numbers import Integral

import numpy as np

from . import EMC
from . import BlochListError

BLOCH_TOLERANCE = 1.0e-04

class BlochImgs:

    """
    A list of dynamic diffraction (Bloch) images, each paired with the microscope controls it
    was simulated with, including its sample thickness. Returned by
    :py:meth:`~pyemaps.crystals.Crystal.generateBloch` and
    :py:meth:`~pyemaps.crystals.Crystal.getBlochImages`, and displayed by
    :py:func:`~pyemaps.display.showBloch`. It's also available as ``BImgList``.

    .. code-block:: python

        for emc, img in bloch_imgs:
            print(emc.simc.sth, img.shape)     # thickness (Å) and image size
        print(bloch_imgs.device)               # 'cpu' or 'gpu': where they were made
    """
    def __init__(self, name):

        """
        :param name: the crystal's name.
        :type name: str, required
        :raise ~pyemaps.errors.BlochListError: if *name* is empty.
        """
        setattr(self, 'name', name)
        setattr(self, 'blochList', [])
        self._set_device(None)

    @property
    def name(self):
        """
        The crystal's name.
        """
        return self._name

    @property
    def device(self):
        """
        Where the images were made: ``'cpu'`` or ``'gpu'``. ``None`` for a list that
        :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` or
        :py:meth:`~pyemaps.crystals.Crystal.generateBloch` didn't make.
        """
        return self._device

    @property
    def gpu_name(self):
        """
        The name of the GPU that made the images, such as ``'NVIDIA GeForce RTX 5070 Ti'``;
        ``None`` if the CPU made them.
        """
        return self._gpu_name

    @property
    def device_note(self):
        """
        Why ``device='auto'`` chose the CPU, such as a short run or the GPU's reason, or how the
        GPU shared the work with the CPU; empty if there's nothing to say.
        """
        return self._device_note

    def _set_device(self, device, gpu_name=None, note=''):
        self._device, self._gpu_name, self._device_note = device, gpu_name, note

    @property
    def blochList(self):
        """
        The images, as a shallow copy of the list of ``(controls, image)`` tuples.
        Each image is a 2-D numpy array. Use :meth:`add` to append images;
        assigning a new list resets its beam indices. The arrays and controls are shared.
        """
        return list(self._blochList)

    @name.setter
    def name(self, n):
        if not isinstance(n, str) or len(n) == 0:
            raise BlochListError('crystal name invalid')
        
        self._name = n

    @blochList.setter
    def blochList(self, bl):
        if not isinstance(bl, list):
            raise BlochListError('invalid input DP list')

        validated = []
        for item in bl:
            try:
                emc, b = item
            except (TypeError, ValueError) as exc:
                raise BlochListError('invalid Bloch image pair') from exc
            if not isinstance(emc, EMC) or not isinstance(b, np.ndarray) or b.ndim != 2:
                raise BlochListError('invalid data found in bloch image list')
            validated.append((emc, b))

        beams = [None] * len(validated)
        self._blochList = validated
        self._beams = beams

    @property
    def beams(self):
        """
        The Miller indices ``(h, k, l)`` of the diffracted beam each LACBED image shows, in the
        order of :py:attr:`blochList`; ``None`` for an image that isn't one beam's, such as a
        CBED image.
        """
        return list(self._beam_list())

    def _beam_list(self):
        '''Each image's beam. Lists pickled before pyEMAPS kept the beams have none.'''
        return self.__dict__.get('_beams', [None] * len(self._blochList))

    # for lists pickled before pyEMAPS recorded the device
    _device, _gpu_name, _device_note = None, None, ''

    # Adding new diffraction patterns
    def add(self, emc, b, beam=None):
        """
        Add an image, with the controls it was simulated with.

        :param emc: the controls.
        :type emc: :py:class:`~pyemaps.emcontrols.EMControl`, required
        :param b: the image.
        :type b: 2-D numpy.ndarray, required
        :param beam: for a LACBED image, the Miller indices of its diffracted beam.
        :type beam: tuple of 3 int, optional
        :raise ~pyemaps.errors.BlochListError: if *emc* isn't an EMControl, *b* isn't a
            2-D array, or *beam* isn't None or a sequence of three integer indices.
        """
        if not isinstance(emc, EMC) or not isinstance(b, np.ndarray) or b.ndim != 2:
            raise BlochListError('failed to add Bloch image object')

        if beam is not None:
            try:
                beam = tuple(beam)
            except TypeError as exc:
                raise BlochListError('invalid Miller indices') from exc
            if len(beam) != 3 or any(
                    isinstance(i, (bool, np.bool_)) or not isinstance(i, Integral)
                    for i in beam):
                raise BlochListError('beam must contain three integer Miller indices')
            beam = tuple(int(i) for i in beam)

        # Validate the entire record before changing either list.
        self._beams = self._beam_list()
        self._blochList.append((emc, b))
        try:
            self._beams.append(beam)
        except BaseException:
            self._blochList.pop()
            raise

    def sort(self):

        """
        Sort the images by their controls.
        """
        # stable, as before; each image keeps its beam
        order = sorted(range(len(self._blochList)), key=lambda i: self._blochList[i][0])
        beams = self._beam_list()
        self._blochList = [self._blochList[i] for i in order]
        self._beams = [beams[i] for i in order]
                
    def __getitem__(self, key):

        """
        Return the ``(controls, image)`` tuple at *key*.
        """
        
        return self._blochList[key]
    
    def __contains__(self, item):
        """
        ``(emc, b) in bimgs``: return ``True`` if the list has an image with controls equal to
        *emc* and pixels matching *b* under the existing NumPy tolerance.
        Membership does not compare beam indices.
        """
        if not isinstance(item, tuple) or len(item) != 2:
            raise BlochListError('invalid Bloch image object: expected an (emc, image) tuple')

        emc, b = item
        if not isinstance(emc, EMC) or not isinstance(b, np.ndarray) or b.ndim != 2:
            raise BlochListError('invalid Bloch image object')
        
        shape_given = b.shape
        
        for (e,c) in self._blochList:
            if e != emc or c.shape != shape_given:
                continue
            if np.allclose(c, b, atol=BLOCH_TOLERANCE): 
                return True
        
        return False
    
    def __eq__(self, other):
        """
        Compare controls, beam indices and image pixels.
        """
        if not isinstance(other, BlochImgs):
            return NotImplemented
        return self.matches(other)

    def matches(self, other, *, compare_beams=True):
        """
        Compare images one-to-one, independent of list order.

        Set compare_beams=False only when comparing image data
        without beam identity, such as historical baselines
        created before beam metadata was stored.
        """
        if not isinstance(other, BlochImgs):
            return False

        n = len(self._blochList)
        if n != len(other._blochList):
            print('Dimension of bloch image differs')
            return False
        if self._name != other._name:
            print('Name of bloch image differs')
            return False

        # Old pickled CBED lists may predate beam metadata. Treat missing
        # metadata as None, not as a wildcard for a known LACBED beam.
        left_beams = getattr(self, '_beams', [None] * n)
        right_beams = getattr(other, '_beams', [None] * n)
        if len(left_beams) != n or len(right_beams) != n:
            return False

        # Cache candidate edges on demand. Checking allclose in both directions
        # retains its existing absolute and relative tolerances while making
        # the matching predicate symmetric.
        candidates = {}

        def close(b, c):
            # A few pixels tell most different images apart, much faster than all of them.
            some = (slice(None, None, 29),) * 2
            return all(np.allclose(x[part], y[part], atol=BLOCH_TOLERANCE)
                       for part in (some, slice(None)) for x, y in ((b, c), (c, b)))

        def matches(i):
            if i not in candidates:
                e, b = self._blochList[i]
                candidates[i] = [
                    j for j, (f, c) in enumerate(other._blochList)
                    if (not compare_beams or
                        left_beams[i] == right_beams[j])
                    and b.shape == c.shape and close(b, c)
                    and e == f and f == e
                ]
            return candidates[i]

        # Find a perfect bipartite matching using iterative augmenting paths.
        # Unlike greedy matching, this can reassign an earlier match when
        # approximate pixel equality gives multiple possible partners.
        left_match = [-1] * n
        right_match = [-1] * n
        for root in range(n):
            queue = [root]
            seen_left = {root}
            parent = {}
            free = -1
            for i in queue:
                for j in matches(i):
                    if j in parent:
                        continue
                    parent[j] = i
                    if right_match[j] == -1:
                        free = j
                        break
                    k = right_match[j]
                    if k not in seen_left:
                        seen_left.add(k)
                        queue.append(k)
                if free != -1:
                    break
            if free == -1:
                print('Current bloch image differs from baseline')
                return False

            while free != -1:
                i = parent[free]
                previous = left_match[i]
                left_match[i] = free
                right_match[free] = i
                free = previous

        return True
