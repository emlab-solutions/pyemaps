# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Checks for the memory checks and the long-run warning of dynamic diffraction (Bloch) sessions
(pyemaps/diffract/_resources.py, used by beginBloch and getBlochImages): a run that needs more
memory than is free stops with BlochError before allocating it, a long run gets a warning, and
the session is freed either way. The free memory and the time limit are faked, so the checks
run on Silicon in seconds. The images' own array must take their memory once, not twice.

It also checks the images' device argument (device='auto', 'cpu' or 'gpu'), gpu_info() and
pyemaps --device, which pass with or without a GPU that can make the images: on one, the GPU
makes them; without, device='gpu' stops with the reason. run_gpu.py checks the GPU's images.

    python run_bloch_resources.py      # any arguments (such as ci_sanity's "-bc all") are ignored

Needs no license; runs in CI. Exits 1 if any check fails.
'''
import io
import os
import subprocess
import sys
import tracemalloc
import warnings
from contextlib import contextmanager, redirect_stdout

RESULTS = []


def check(name, fn):
    try:
        out = fn()
        RESULTS.append((name, True, out or ''))
    except AssertionError as e:
        RESULTS.append((name, False, str(e) or 'assertion failed'))
    except Exception as e:
        RESULTS.append((name, False, f'{type(e).__name__}: {e}'))


@contextmanager
def device_env(value=None):
    '''EMAPS_BLOCH_DEVICE set to *value*, or unset, inside: a test suite may have set it.'''
    saved = os.environ.pop('EMAPS_BLOCH_DEVICE', None)
    if value is not None:
        os.environ['EMAPS_BLOCH_DEVICE'] = value
    try:
        yield
    finally:
        os.environ.pop('EMAPS_BLOCH_DEVICE', None)
        if saved is not None:
            os.environ['EMAPS_BLOCH_DEVICE'] = saved


def bloch(free=None, long_run=None, pilot_min=None, gpu_min=None, **kw):
    '''
    Silicon's default Bloch run, with the free memory faked as *free* (a function returning
    bytes, or None), the long-run limit set to *long_run* seconds, the fewest beams
    diagonalized for the timing point set to *pilot_min*, the shortest run device='auto' puts
    on the GPU set to *gpu_min* seconds, and *kw* passed to generateBloch (device). Returns
    (result or BlochError, warning messages).
    '''
    from pyemaps import Crystal, BlochError
    from pyemaps.diffract import _resources as R
    saved = R.available_memory, R.LONG_RUN_SECONDS, R.PILOT_MIN_NDIAG, R.GPU_MIN_SECONDS
    if free is not None:
        R.available_memory = free
    if long_run is not None:
        R.LONG_RUN_SECONDS = long_run
    if pilot_min is not None:
        R.PILOT_MIN_NDIAG = pilot_min
    if gpu_min is not None:
        R.GPU_MIN_SECONDS = gpu_min
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            try:
                with redirect_stdout(io.StringIO()):
                    result = Crystal.from_builtin('Silicon').generateBloch(sampling=4, **kw)
            except BlochError as e:
                result = e
    finally:
        R.available_memory, R.LONG_RUN_SECONDS, R.PILOT_MIN_NDIAG, R.GPU_MIN_SECONDS = saved
    return result, [str(w.message) for w in caught]


def c_formats():
    from pyemaps.diffract import _resources as R
    assert R.gb(8 * 1024**3 + 600 * 1024**2) == '8.6 GB', R.gb(8 * 1024**3 + 600 * 1024**2)
    assert R.gb(250 * 1024**2) == '250 MB' and R.gb(3528) == '3 KB' and R.gb(10) == '1 KB'
    assert R.duration(1.2) == 'about 1 second'
    assert R.duration(30) == 'about 30 seconds' and R.duration(200) == 'about 3 minutes'
    assert R.duration(7200) == 'about 2.0 hours'
    assert R.duration_range(20, 80) == '20 to 80 seconds', R.duration_range(20, 80)
    assert R.duration_range(75, 300) == '1 to 5 minutes', R.duration_range(75, 300)
    assert R.duration_range(1800, 7200) == '0.5 to 2.0 hours', R.duration_range(1800, 7200)
    assert R.duration_range(0.01, 0.04) == 'about 1 second', R.duration_range(0.01, 0.04)
    assert R.beam_matrix_bytes(23219) == 8 * 23219 ** 2
    return 'sizes and durations, the beam matrix 8 bytes per pair of beams'


def c_system():
    from pyemaps.diffract import _resources as R
    free = R.available_memory()
    assert free is None or free > 0, free
    saved = os.environ.get('OMP_NUM_THREADS')
    try:
        os.environ['OMP_NUM_THREADS'] = '3'
        assert R.openmp_threads() == 3
        os.environ['OMP_NUM_THREADS'] = 'x'
        assert R.openmp_threads() == (os.cpu_count() or 1)
    finally:
        if saved is None:
            os.environ.pop('OMP_NUM_THREADS', None)
        else:
            os.environ['OMP_NUM_THREADS'] = saved
    return f'free memory {R.gb(free) if free else "unknown"}, OMP_NUM_THREADS read'


def c_normal():
    result, warns = bloch()
    assert not isinstance(result, Exception), result
    assert len(result.blochList) == 1, len(result.blochList)
    assert not [w for w in warns if 'memory' in w or 'will take' in w], warns
    return 'a small run: images, no warnings'


def live_beam_matrix():
    """The beam matrix's size for the session being started, read when its check runs."""
    from pyemaps.diffract import _resources as R
    from pyemaps.diffract import dif
    return R.beam_matrix_bytes(dif.get_nbeams())


def c_beam_matrix():
    result, _ = bloch(free=lambda: live_beam_matrix() // 2)
    msg = str(result)
    assert isinstance(result, Exception), 'no BlochError'
    assert 'beams, which need' in msg and 'gmax' in msg, msg
    # the stopped run left nothing behind: a normal run still works
    after, _ = bloch()
    assert not isinstance(after, Exception), after
    return 'half the memory the beam matrix needs: BlochError before the session allocates it'


def c_images():
    calls = []

    def free():         # plenty for the beam matrix, then 1 MB for the images
        calls.append(1)
        return 10 * 1024**3 if len(calls) == 1 else 1024**2

    result, _ = bloch(free=free)
    msg = str(result)
    assert isinstance(result, Exception), 'no BlochError'
    assert 'The images need' in msg and 'threads' in msg, msg
    after, _ = bloch()
    assert not isinstance(after, Exception), after
    return 'images bigger than the free memory: BlochError before they are made'


def c_images_once():
    # the images' array was made in C order and copied to Fortran order: twice their memory
    tracemalloc.start()
    try:
        result, _ = bloch(sample_thickness=(100, 1000, 100), det_size=512)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert not isinstance(result, Exception), result
    size = sum(image.nbytes for _, image in result.blochList)
    assert size == 10 * 512 * 512 * 4, size
    assert peak < 1.5 * size, f'{peak / 2**20:.1f} MB at the peak for {size / 2**20:.1f} MB of images'
    return f'{size / 2**20:.0f} MB of images, at most {peak / 2**20:.1f} MB of arrays'


def c_half():
    calls = []

    def free():         # 1.5 x the beam matrix for its check, then plenty for the images
        calls.append(1)
        return int(1.5 * live_beam_matrix()) if len(calls) == 1 else 10 * 1024**3

    result, warns = bloch(free=free)
    assert not isinstance(result, Exception), result
    half = [w for w in warns if 'more than half' in w]
    assert len(half) == 1 and 'beams' in half[0], warns
    return 'the beam matrix above half of the free memory: a warning, and the run goes ahead'


def c_long_run():
    result, warns = bloch(long_run=-1, pilot_min=0)
    assert not isinstance(result, Exception), result
    long = [w for w in warns if 'will take' in w]
    assert long and 'sampling points' in long[0] and 'lower sampling' in long[0], warns
    return long[0][:90] + '...'


def c_short_run():
    # Silicon diagonalizes 21 beams, below PILOT_MIN_NDIAG: no timing point is solved, so even
    # with the long-run limit below zero there's no warning
    from pyemaps.diffract import _resources as R
    result, warns = bloch(long_run=-1)
    assert not isinstance(result, Exception), result
    assert not [w for w in warns if 'will take' in w], warns
    return f'fewer than {R.PILOT_MIN_NDIAG} beams diagonalized: no timing point, no warning'


def c_unknown_memory():
    result, warns = bloch(free=lambda: None)
    assert not isinstance(result, Exception), result
    assert not [w for w in warns if 'memory' in w], warns
    return 'free memory unknown: no memory checks, the run goes ahead'


def c_gpu_info():
    from pyemaps import gpu_info, GPUInfo
    info = gpu_info()
    assert isinstance(info, GPUInfo), type(info)
    assert info.usable == (info.reason == ''), info
    if info.usable:
        assert info.name and info.memory > 0 and info.compute_capability >= (7, 5), info
    assert str(info)
    return str(info)


def c_device_lines():
    res = subprocess.run([sys.executable, '-m', 'pyemaps', '--device'], capture_output=True,
                         text=True)
    lines = res.stdout.splitlines()
    assert res.returncode == 0, f'exit {res.returncode}: {(res.stdout + res.stderr)[-500:]}'
    assert lines and lines[0].startswith('CPU: ') and 'threads' in lines[0], lines
    assert all(l.startswith('GPU: ') for l in lines[1:]) and len(lines) <= 2, lines
    return ' | '.join(lines)


def c_device_cpu():
    with device_env():
        result, _ = bloch(device='cpu')
    assert not isinstance(result, Exception), result
    assert (result.device, result.gpu_name, result.device_note) == ('cpu', None, ''), \
        (result.device, result.gpu_name, result.device_note)
    return "device='cpu': the CPU"


def c_device_auto():
    # Silicon diagonalizes 21 beams: a short run, which never starts the GPU
    with device_env():
        result, _ = bloch()
    assert not isinstance(result, Exception), result
    assert result.device == 'cpu' and result.gpu_name is None, result.device
    assert result.device_note, 'no note on why the CPU made them'
    return f"device='auto', a short run: the CPU ({result.device_note})"


def c_device_auto_long():
    # with the timing point solved and any run long enough for the GPU, 'auto' takes the GPU
    # if it can make the images, and says why not otherwise
    from pyemaps import gpu_info
    info = gpu_info()
    with device_env():
        result, _ = bloch(pilot_min=0, gpu_min=0)
    assert not isinstance(result, Exception), result
    if info.usable:
        assert result.device == 'gpu' and result.gpu_name == info.name, \
            (result.device, result.gpu_name, result.device_note)
        return f"device='auto' on a long run: the GPU ({info.name})"
    assert result.device == 'cpu' and result.device_note, (result.device, result.device_note)
    return f"device='auto' on a long run, no usable GPU: the CPU ({result.device_note})"


def c_device_gpu():
    from pyemaps import gpu_info
    info = gpu_info()
    with device_env():
        result, _ = bloch(device='gpu')
    if info.usable:
        assert not isinstance(result, Exception), result
        assert result.device == 'gpu' and result.gpu_name == info.name, \
            (result.device, result.gpu_name)
        return f"device='gpu': the GPU ({info.name})"
    msg = str(result)
    assert isinstance(result, Exception), f'no BlochError: made on the {result.device}'
    assert info.reason in msg and "device='cpu'" in msg, msg
    with device_env():
        after, _ = bloch()      # the stopped run left nothing behind
    assert not isinstance(after, Exception), after
    return f"device='gpu' without a usable GPU: BlochError ({info.reason})"


def c_device_invalid():
    with device_env():
        result, _ = bloch(device='tpu')
    msg = str(result)
    assert isinstance(result, Exception) and "'auto', 'cpu' or 'gpu'" in msg, result
    return "device='tpu': BlochError"


def c_device_forced():
    # emaps' testing variable overrides the argument, in pyEMAPS as in emaps
    with device_env('cpu'):
        result, _ = bloch(device='gpu')
    assert not isinstance(result, Exception), result
    assert result.device == 'cpu', result.device
    return "EMAPS_BLOCH_DEVICE=cpu with device='gpu': the CPU"


def main():
    for name, fn in (('sizes and durations', c_formats),
                     ('free memory and threads', c_system),
                     ('a normal run', c_normal),
                     ('beam matrix bigger than the free memory', c_beam_matrix),
                     ('images bigger than the free memory', c_images),
                     ("the images' memory", c_images_once),
                     ('more than half the free memory', c_half),
                     ('the long-run warning', c_long_run),
                     ('short runs skip the timing point', c_short_run),
                     ('free memory unknown', c_unknown_memory),
                     ('gpu_info', c_gpu_info),
                     ('pyemaps --device', c_device_lines),
                     ("device='cpu'", c_device_cpu),
                     ("device='auto', short run", c_device_auto),
                     ("device='auto', long run", c_device_auto_long),
                     ("device='gpu'", c_device_gpu),
                     ('an unknown device', c_device_invalid),
                     ('EMAPS_BLOCH_DEVICE', c_device_forced)):
        check(name, fn)
    for name, ok, msg in RESULTS:
        print(f'{"PASS" if ok else "FAIL"}  {name}: {msg}')
    failed = [r for r in RESULTS if not r[1]]
    if failed:
        print(f'------ Bloch resource checks FAILED: {len(failed)} of {len(RESULTS)} ------')
        return 1
    print(f'++++++ Bloch resource checks SUCCEEDED: {len(RESULTS)} checks ++++++')
    return 0


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    sys.exit(main())
