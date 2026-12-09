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
        The images, as a list of ``(controls, image)`` tuples; each image is a 2-D numpy array.
        """
        return self._blochList

    @name.setter
    def name(self, n):
        if not isinstance(n, str) or len(n) == 0:
            raise BlochListError('crystal name invalid')
        
        self._name = n

    @blochList.setter
    def blochList(self, bl):
        if not isinstance(bl, list):
            raise BlochListError('invalid input DP list')

        for emc, b in bl:
            if not isinstance(emc, EMC) or \
                not hasattr(b, "__len__") or \
                b.ndim != 2:
                raise BlochListError('invalid data found in bloch imgage list')

        self._blochList = bl
        self._beams = [None] * len(bl)

    @property
    def beams(self):
        """
        The Miller indices ``(h, k, l)`` of the diffracted beam each LACBED image shows, in the
        order of :py:attr:`blochList`; ``None`` for an image that isn't one beam's, such as a
        CBED image.
        """
        return list(self._beams)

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
        :raise ~pyemaps.errors.BlochListError: if *emc* isn't an EMControl or *b* isn't a 2-D array.
        """
        if not isinstance(emc, EMC) or \
           not hasattr(b, "__len__") or \
           b.ndim != 2:
            raise BlochListError('failed to add Bloch image object')

        self._blochList.append((emc, b))
        self._beams.append(None if beam is None else tuple(int(i) for i in beam))
    
    def sort(self):

        """
        Sort the images by their controls.
        """
        # stable, as before; each image keeps its beam
        order = sorted(range(len(self._blochList)), key=lambda i: self._blochList[i][0])
        self._blochList = [self._blochList[i] for i in order]
        self._beams = [self._beams[i] for i in order]
                
    def __getitem__(self, key):

        """
        Return the ``(controls, image)`` tuple at *key*.
        """
        
        return self._blochList[key]
    
    def __contains__(self, item):
        """
        ``(emc, b) in bimgs``: return ``True`` if the list has an image with controls equal to
        *emc* and pixels within 1e-4 of *b*. Used by ``==``.
        """
        if not isinstance(item, tuple) or len(item) != 2:
            raise BlochListError('invalid Bloch image object: expected an (emc, image) tuple')

        emc, b = item
        if not isinstance(emc, EMC) or \
           not hasattr(b, "__len__") or \
           b.ndim != 2:
            raise BlochListError('invalid Bloch image object')
        
        import numpy as np
        
        shape_given = b.shape
        
        for (e,c) in self._blochList:
            if e != emc or c.shape != shape_given:
                continue
            if np.allclose(c, b, atol=BLOCH_TOLERANCE): 
                return True
        
        return False
    
    def __eq__(self, other):
        """
        Return ``True`` if both lists have the same name and matching images.
        """
        if not isinstance(other, BlochImgs):
            return NotImplemented

        if len(self._blochList) != len(other.blochList):
            print(f'Dimension of bloch image differs')
            return False
        
        if self._name != other._name:
            print(f'Name of bloch image differs')
            return False
        
        if len(self._blochList) != len(other.blochList):
            return False
        
        for (e,b) in self._blochList:
            if (e, b) not in other:
                print(f'Current bloch image differs from baseline')
                return False
        return True
