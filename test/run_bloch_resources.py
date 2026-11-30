'''
Checks for the memory checks and the long-run warning of dynamic diffraction (Bloch) sessions
(pyemaps/diffract/_resources.py, used by beginBloch and getBlochImages): a run that needs more
memory than is free stops with BlochError before allocating it, a long run gets a warning, and
the session is freed either way. The free memory and the time limit are faked, so the checks
run on Silicon in seconds.

    python run_bloch_resources.py      # any arguments (such as ci_sanity's "-bc all") are ignored

Needs no license; runs in CI. Exits 1 if any check fails.
'''
import io
import os
import sys
import warnings
from contextlib import redirect_stdout

RESULTS = []


def check(name, fn):
    try:
        out = fn()
        RESULTS.append((name, True, out or ''))
    except AssertionError as e:
        RESULTS.append((name, False, str(e) or 'assertion failed'))
    except Exception as e:
        RESULTS.append((name, False, f'{type(e).__name__}: {e}'))


def bloch(free=None, long_run=None, pilot_min=None):
    '''
    Silicon's default Bloch run, with the free memory faked as *free* (a function returning
    bytes, or None), the long-run limit set to *long_run* seconds, and the fewest beams
    diagonalized for the timing point set to *pilot_min*. Returns (result or BlochError, warning
    messages).
    '''
    from pyemaps import Crystal, BlochError
    from pyemaps.diffract import _resources as R
    saved = R.available_memory, R.LONG_RUN_SECONDS, R.PILOT_MIN_NDIAG
    if free is not None:
        R.available_memory = free
    if long_run is not None:
        R.LONG_RUN_SECONDS = long_run
    if pilot_min is not None:
        R.PILOT_MIN_NDIAG = pilot_min
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            try:
                with redirect_stdout(io.StringIO()):
                    result = Crystal.from_builtin('Silicon').generateBloch(sampling=4)
            except BlochError as e:
                result = e
    finally:
        R.available_memory, R.LONG_RUN_SECONDS, R.PILOT_MIN_NDIAG = saved
    return result, [str(w.message) for w in caught]


def c_formats():
    from pyemaps.diffract import _resources as R
    assert R.gb(8 * 1024**3 + 600 * 1024**2) == '8.6 GB', R.gb(8 * 1024**3 + 600 * 1024**2)
    assert R.gb(250 * 1024**2) == '250 MB' and R.gb(3528) == '3 KB' and R.gb(10) == '1 KB'
    assert R.duration(1.2) == 'about 1 second'
    assert R.duration(30) == 'about 30 seconds' and R.duration(200) == 'about 3 minutes'
    assert R.duration(7200) == 'about 2.0 hours'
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


def main():
    for name, fn in (('sizes and durations', c_formats),
                     ('free memory and threads', c_system),
                     ('a normal run', c_normal),
                     ('beam matrix bigger than the free memory', c_beam_matrix),
                     ('images bigger than the free memory', c_images),
                     ('more than half the free memory', c_half),
                     ('the long-run warning', c_long_run),
                     ('short runs skip the timing point', c_short_run),
                     ('free memory unknown', c_unknown_memory)):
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
