# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Whether this computer's NVIDIA GPU can make dynamic diffraction (Bloch) images.

emaps does all the GPU work, and it checks the GPU even before the ``gpu`` extra is installed;
pyEMAPS only reports what emaps finds. Bloch images choose their device through the *device*
argument of :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` and
:py:meth:`~pyemaps.crystals.Crystal.generateBloch`.
'''

import os
import re
import sys
from dataclasses import dataclass

# The devices Bloch images can be asked to run on
_DEVICES = ('auto', 'cpu', 'gpu')

# emaps' answers (bloch.get_gpu_info, the GPU_* codes in gpuload.c): 0 if Bloch images can run
# on the GPU, or the first reason they can't
_OK, _NO_DRIVER, _NO_DEVICE, _OLD_DRIVER, _OLD_GPU, _NOT_BUILT, _NO_CUDA_LIBS, \
    _LIB_FAILED, _DRIVER_ERROR = range(9)

# Reasons the person can fix, which the long-run warning passes on
_FIXABLE = (_OLD_DRIVER, _NO_CUDA_LIBS)

# The one reason the gpu extra fixes. GPUInfo's text then says what to run rather than that the
# GPU can't be used, since nothing is wrong with the GPU or its driver.
_EXTRA_REASON = 'NVIDIA\'s CUDA libraries aren\'t installed; pip install "pyemaps[gpu]" adds them'
_EXTRA_STEP = ('To use it for Bloch images, add NVIDIA\'s CUDA libraries to your installed '
               'pyEMAPS: pip install "pyemaps[gpu]"')


@dataclass(frozen=True)
class GPUInfo:
    '''
    What :py:func:`~pyemaps.gpu.gpu_info` finds out about this computer's NVIDIA GPU.

    .. code-block:: python

        from pyemaps import gpu_info

        info = gpu_info()
        print(info)             # NVIDIA GeForce RTX 5070 Ti, 16 GB, driver 610.60. Bloch ...
        if not info.usable:
            print(info.reason)  # why Bloch images can't use it
    '''

    #: ``True`` if Bloch images can run on the GPU.
    usable: bool
    #: Why they can't, such as an old driver or the ``gpu`` extra not installed; empty if they
    #: can.
    reason: str
    #: The GPU's name, empty if no NVIDIA GPU was found.
    name: str = ''
    #: The GPU's memory in bytes, 0 if unknown.
    memory: int = 0
    #: Its free memory in bytes when it was checked, 0 unless it's usable.
    free_memory: int = 0
    #: Its CUDA compute capability, such as ``(12, 0)``; ``None`` if no GPU was found.
    compute_capability: tuple = None
    #: The NVIDIA driver's version, such as ``'610.60'``; empty if unknown.
    driver: str = ''
    #: The newest CUDA version the driver supports, such as ``'13.3'``; empty if unknown.
    cuda: str = ''

    def __str__(self):
        if not self.name:
            return self.reason or 'no NVIDIA GPU'
        parts = [self.name]
        if self.memory:
            parts.append(f'{max(1, round(self.memory / 1024**3))} GB')
        if self.driver:
            parts.append(f'driver {self.driver}')
        if self.usable:
            return ', '.join(parts) + '. Bloch images can use it.'
        if self.reason == _EXTRA_REASON:
            return ', '.join(parts) + f'. {_EXTRA_STEP}'
        return ', '.join(parts) + f". Bloch images can't use it: {self.reason}."


def _text(b):
    return (b.decode(errors='replace') if isinstance(b, bytes) else str(b)).strip()


def _cuda_version(v):
    '''13030 -> '13.3', as the CUDA driver numbers its versions.'''
    v = int(v)
    return f'{v // 1000}.{v % 1000 // 10}' if v > 0 else ''


def _reason(stat, name, ccmaj, ccmin, driver, cuda, msg):
    '''Why Bloch images can't use the GPU, for a person to read.'''
    if stat == _NO_DRIVER:
        return 'there is no NVIDIA driver, so no NVIDIA GPU'
    if stat == _NO_DEVICE:
        hidden = os.environ.get('CUDA_VISIBLE_DEVICES')
        return 'the NVIDIA driver sees no GPU' + \
            ('' if hidden is None else f' (CUDA_VISIBLE_DEVICES is {hidden!r})')
    if stat == _OLD_DRIVER:
        which = f'NVIDIA driver {driver}' if driver else \
            f'the NVIDIA driver (CUDA {cuda})' if cuda else 'the NVIDIA driver'
        return f'{which} is too old; update it to version 580 or newer, from nvidia.com'
    if stat == _OLD_GPU:
        return (f'the GPU is too old; Bloch images need an NVIDIA GPU from 2018 (Turing, compute '
                f'capability 7.5) or newer, and this one has {ccmaj}.{ccmin}')
    if stat == _NOT_BUILT:
        return 'this emaps was built without GPU support'
    if stat == _NO_CUDA_LIBS:
        return _EXTRA_REASON
    if stat == _LIB_FAILED:
        return f"emaps' GPU library failed ({msg})"
    if stat == _DRIVER_ERROR:
        return f'the NVIDIA driver reported an error ({msg})'
    return msg or f'emaps gave the unknown answer {stat}'


def _gpu_status():
    '''(emaps' answer, GPUInfo) for this computer's GPU.'''
    from emaps import bloch
    if not hasattr(bloch, 'get_gpu_info'):
        return _NOT_BUILT, GPUInfo(False, _reason(_NOT_BUILT, '', 0, 0, '', '', ''))
    stat, _, gname, ccmaj, ccmin, totmem, freemem, cudaver, _, drvver, msg = \
        bloch.get_gpu_info()
    stat, name, driver, cuda = int(stat), _text(gname), _text(drvver), _cuda_version(cudaver)
    reason = '' if stat == _OK else _reason(stat, name, ccmaj, ccmin, driver, cuda, _text(msg))
    return stat, GPUInfo(usable=stat == _OK,
                         reason=reason,
                         name=name,
                         memory=int(totmem),
                         free_memory=int(freemem),
                         compute_capability=(int(ccmaj), int(ccmin)) if name else None,
                         driver=driver,
                         cuda=cuda)


def gpu_info():
    '''
    Whether this computer's NVIDIA GPU can make dynamic diffraction (Bloch) images, and if not,
    why. It works before the ``gpu`` extra is installed, so check first and install the extra
    (``pip install "pyemaps[gpu]"``) if the GPU qualifies: if it's usable, or the only reason
    given is that the extra is missing. ``pyemaps --device`` prints the same.

    Bloch images need an NVIDIA GPU from 2018 (Turing: GeForce GTX 16 and RTX 20 series) or
    newer, and NVIDIA driver 580 or newer. Intel and AMD GPUs aren't used. Of several NVIDIA
    GPUs, the first is used; set ``CUDA_VISIBLE_DEVICES`` to choose another.

    :return: the GPU's name, memory and driver, and whether Bloch images can use it.
    :rtype: :py:class:`~pyemaps.gpu.GPUInfo`
    '''
    return _gpu_status()[1]


def _requested_device(device):
    '''
    The device Bloch images are asked for: *device* ('auto', 'cpu' or 'gpu'), unless emaps'
    testing variable EMAPS_BLOCH_DEVICE (cpu or gpu) says otherwise, as it does to emaps.
    '''
    env = os.environ.get('EMAPS_BLOCH_DEVICE', '').strip().lower()
    if env.startswith('c'):
        return 'cpu'
    if env.startswith('g'):
        return 'gpu'
    return device


def _cpu_name():
    '''The processor's name, such as "Intel Core Ultra 9 285", or "unknown".'''
    name = ''
    if sys.platform == 'win32':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                name = str(winreg.QueryValueEx(key, 'ProcessorNameString')[0])
        except OSError:
            pass
    elif sys.platform.startswith('linux'):
        try:
            with open('/proc/cpuinfo') as f:
                name = next((line.split(':', 1)[1] for line in f
                             if line.startswith('model name')), '')
        except OSError:
            pass
    if not name:
        import platform
        name = platform.processor()
    name = re.sub(r'\((R|TM|tm)\)', '', name)       # Intel(R) Core(TM) i7 -> Intel Core i7
    name = re.sub(r'\s*(CPU\s*)?@.*$', '', name)     # ... CPU @ 2.60GHz
    return ' '.join(name.split()) or 'unknown'


def _device_lines():
    '''
    What ``pyemaps --device`` prints: the CPU and the threads Bloch images use on it, and what
    :py:func:`gpu_info` finds when the computer has an NVIDIA driver.
    '''
    from .diffract import _resources
    lines = [f'CPU: {_cpu_name()}, {_resources.openmp_threads()} threads']
    try:
        stat, info = _gpu_status()
    except Exception as e:          # the report itself never fails
        return lines + [f'GPU: not checked ({type(e).__name__}: {e})']
    if stat != _NO_DRIVER and (info.name or stat != _NOT_BUILT):
        lines.append(f'GPU: {info}')
    return lines
