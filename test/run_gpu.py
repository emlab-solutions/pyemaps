# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Bloch images on an NVIDIA GPU, against the CPU, and how pyEMAPS chooses the device.

    python run_gpu.py -bc     # run every check (other arguments are ignored)
    python run_gpu.py -t      # time three runs on the CPU, on the GPU and as device='auto' picks

Exits 1 if any check fails, 0 if all pass. Without a usable NVIDIA GPU, or with an emaps that
can't make Bloch images on one, it says why and exits 0.

-t times paracetamol form I (about 550 strong beams), SiAlONa (about 700) and paracetamol
form II (about 1,300) end to end, each in a new process: the timing point, the GPU's start and
the images. device='auto' sends a run to the GPU from 400 strong beams and 2 s estimated on the
CPU, which assumes the GPU is faster there; -t says where it isn't. It checks nothing and exits 0.

Each run is a child process, so a crash in the native code fails that check instead of the
whole run. Most runs choose the device with emaps' testing variable EMAPS_BLOCH_DEVICE (cpu or
gpu), which pyEMAPS follows too; the device checks use getBlochImages' device argument.

The GPU propagates the beams through the thicknesses (Chebyshev), as the CPU does for large
runs. For small or thick runs the CPU solves the eigenproblem instead, and its two methods
differ by up to about 2e-4 of the image's peak on their own (Silicon, 1 um thick), so the
GPU is measured against both:

- accuracy: the GPU's images are within 1e-5 of each image's peak, and their total
  intensities within 1e-6, of the CPU's propagation (EMAPS_BLOCH_PROPAGATION=chebyshev), and
  no further from the CPU's default than the CPU's two methods are from each other. LACBED
  images, one per beam, are measured against their thickness's brightest beam: a forbidden
  beam's image is rounding noise around zero.
- repeats: a second GPU run gives the same images, bit for bit.
- host mode: with the GPU's memory capped (EMAPS_BLOCH_GPU_MEM) just above what one point
  needs, the beam matrix stays on the host and the points go in batches cut short to fit
  their strong beams; the images are the same, bit for bit.
- failures: points whose propagation fails are solved on the CPU (EMAPS_BLOCH_GPU_FAULT=k
  fails every k-th point), and when the GPU fails partway (EMAPS_BLOCH_GPU_FAULT=-b, before
  batch b), the CPU does the rest and pyEMAPS warns; both within tolerance, with the points
  counted on each.
- device='gpu' when the GPU can't make the images, with too little GPU memory for one point,
  no GPU visible (CUDA_VISIBLE_DEVICES=-1) or NVIDIA's libraries missing (the gpu extra not
  installed): BlochError gives the reason, the .im3 file it opened is gone, and the same
  session's images with device='cpu' then match a CPU run exactly.
- device='auto': a short run stays on the CPU and never starts the GPU (nvcuda.dll isn't
  loaded); a long one (paracetamol form II) goes to the GPU, the same images as
  device='gpu'; and when the GPU can't make them, the CPU does, without a warning, the same
  images as a CPU run.
- gpu_info() and pyemaps --device, with and without a GPU visible.
'''
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CDATA = HERE.parent / 'cdata'

CASES = {
    # few beams, thick: the CPU solves it by the eigen solution
    'Silicon': dict(builtin='Silicon', omega=10, sampling=10, dsize=0.16,
                    sth=(1000, 10000, 1000)),
    # LACBED, as samples/dynamic/si_lacbed.py: one image per beam
    'Silicon LACBED': dict(builtin='Silicon', omega=10, sampling=10, dsize=0.5,
                           sth=(1000, 1000, 100), lacbed=True),
    # the Bloch stress test's run (stress/bloch/zone.py): about 700 strong beams
    'SiAlONa': dict(xtl='SiAlONa.xtl', gmax=2.0, exc=(0.3, 1.0), zone=(1, 1, 0), cl=400,
                    omega=20, sampling=10, dsize=0.05, sth=(200, 250, 500)),
    # paracetamol form II: about 1,300 strong beams, 13 s on a 24-thread CPU
    'para II': dict(cif=str(HERE / 'cifdata' / 'organic' / '7105574.cif'), zone=(0, 0, 1),
                    cl=400, omega=20, sampling=8, dsize=0.05, sth=(200, 1000, 400)),
    # paracetamol form I: about 550 strong beams, near where device='auto' starts using the GPU
    'para I': dict(cif=str(HERE / 'cifdata' / 'organic' / '2104364.cif'), zone=(0, 1, 0),
                   cl=400, omega=20, sampling=12, dsize=0.05, sth=(200, 1000, 400)),
}
TIMED = ('para I', 'SiAlONa', 'para II')
TESTING = ('EMAPS_BLOCH_DEVICE', 'EMAPS_BLOCH_GPU_TIMING', 'EMAPS_BLOCH_GPU_MEM',
           'EMAPS_BLOCH_GPU_FAULT', 'EMAPS_BLOCH_PROPAGATION', 'CUDA_VISIBLE_DEVICES')
CPU = {'EMAPS_BLOCH_DEVICE': 'cpu'}
CHEB = {'EMAPS_BLOCH_DEVICE': 'cpu', 'EMAPS_BLOCH_PROPAGATION': 'chebyshev'}
GPU = {'EMAPS_BLOCH_DEVICE': 'gpu', 'EMAPS_BLOCH_GPU_TIMING': '1'}
NO_GPU = {'CUDA_VISIBLE_DEVICES': '-1'}
NO_MEM = {'EMAPS_BLOCH_GPU_MEM': '1'}
PEAK_TOL, TOTAL_TOL = 1e-5, 1e-6
FAULT_EVERY, FAIL_BEFORE = 7, 3

RESULTS = []
TMP = None


def check(name, fn):
    try:
        out = fn()
        RESULTS.append((name, True, out or ''))
    except AssertionError as e:
        RESULTS.append((name, False, str(e) or 'assertion failed'))
    except Exception as e:
        RESULTS.append((name, False, f'{type(e).__name__}: {e}'))


def text(s):
    return (s.decode(errors='replace') if isinstance(s, bytes) else str(s)).strip()


# ---------------------------------------------------------------- the child process
def child(case, out, opts):
    '''
    Make CASE's images and save them to OUT (.npy); print a RESULT line. OPTS: device (for
    getBlochImages), retry (with device='cpu' if that fails), save (bSave), gpu_min (for
    device='auto'), noextra (NVIDIA's libraries hidden, as without the gpu extra).
    '''
    import ctypes
    import io
    import warnings
    from contextlib import redirect_stdout
    if opts.get('noextra'):
        # emaps adds the gpu extra's DLL folder at import; without it, there's no cuBLAS
        real = os.add_dll_directory
        os.add_dll_directory = lambda p: None if 'nvidia' in str(p).lower() else real(p)
    from pyemaps import Crystal, EMC, SIMC, TY_LACBED, TY_NORMAL
    from pyemaps.diffract import bloch, _resources
    from pyemaps.fileutils import find_pyemaps_datahome
    if 'gpu_min' in opts:
        _resources.GPU_MIN_SECONDS = opts['gpu_min']

    def device():
        dev, ngpu, ncpu, msg = bloch.get_image_device()
        return dict(dev=int(dev), ngpu=int(ngpu), ncpu=int(ncpu), msg=text(msg))

    def images(dev):
        start = time.perf_counter()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            bl = cr.getBlochImages(sample_thickness=c['sth'], nType=nty,
                                   bSave=bool(opts.get('save')), device=dev)
        seconds = time.perf_counter() - start
        return bl, dict(device(), used=bl.device, gpu=bl.gpu_name, note=bl.device_note,
                        warnings=[str(w.message) for w in caught], seconds=seconds)

    c = CASES[case]
    res = {}
    nty = TY_LACBED if c.get('lacbed') else TY_NORMAL
    with redirect_stdout(io.StringIO()):
        if 'builtin' in c:
            cr = Crystal.from_builtin(c['builtin'])
        elif 'cif' in c:
            cr = Crystal.from_cif(c['cif'])
        else:
            cr = Crystal.from_xtl(str(CDATA / c['xtl']))
        emc = None
        if 'zone' in c:
            simc = SIMC(gmax=c['gmax'], excitation=c['exc']) if 'gmax' in c else SIMC()
            emc = EMC(cl=c['cl'], zone=c['zone'], simc=simc)
        cr.beginBloch(omega=c['omega'], sampling=c['sampling'], dbsize=c['dsize'],
                      em_controls=emc)
        res['ntilt'], res['ndiag'] = int(bloch.ntilt), int(bloch.ndiag_max)
        bl = None
        try:
            bl, res['run'] = images(opts.get('device', 'auto'))
        except Exception as e:
            res['error'] = f'{type(e).__name__}: {e}'
            res['run'] = device()
        if opts.get('save'):
            res['files'] = sorted(os.listdir(find_pyemaps_datahome(home_type='bloch')))
        if bl is None and opts.get('retry'):
            bl, res['retry'] = images('cpu')
        cr.endBloch()
    handle = ctypes.windll.kernel32.GetModuleHandleW
    handle.restype = ctypes.c_void_p
    res['nvcuda'] = bool(handle('nvcuda.dll'))
    if bl is not None:
        np.save(out, np.stack([np.asarray(b) for _, b in bl.blochList]))
    print('RESULT ' + json.dumps(res), flush=True)


def run(case, env_add, **opts):
    '''(images or None, the child's RESULT, the lines emaps printed about the GPU)'''
    env = dict(os.environ, KMP_DUPLICATE_LIB_OK='TRUE')
    for k in TESTING:
        env.pop(k, None)
    env.update(env_add)
    if opts.get('save'):
        env['PYEMAPS_DATA'] = tempfile.mkdtemp(dir=TMP)
    fd, out = tempfile.mkstemp(suffix='.npy', dir=TMP)
    os.close(fd)
    os.remove(out)
    args = [sys.executable, str(Path(__file__).resolve()), '--child', case, out,
            json.dumps(opts)]
    r = subprocess.run(args, env=env, capture_output=True, text=True, cwd=TMP)
    lines = r.stdout.splitlines()
    res = [l for l in lines if l.startswith('RESULT ')]
    assert r.returncode == 0 and res, \
        f'the run failed (exit {r.returncode}): {(r.stdout + r.stderr)[-1500:]}'
    emaps = [l.strip() for l in lines if not l.startswith('RESULT ') and
             ('GPU images:' in l or 'Bloch images:' in l)]
    img = np.load(out) if os.path.exists(out) else None
    return img, json.loads(res[-1][7:]), emaps


# ---------------------------------------------------------------- comparisons
def compare(a, b, case):
    '''(the largest difference over the peak, the largest total's relative difference): each
    image against its own peak and total, or for LACBED, its thickness's brightest beam and
    summed intensity'''
    a = a.astype(np.float64).reshape(a.shape[0], -1)
    b = b.astype(np.float64).reshape(b.shape[0], -1)
    peak, tot = np.abs(b).max(axis=1), b.sum(axis=1)
    if CASES[case].get('lacbed'):
        s, e, st = CASES[case]['sth']
        g = 1 if s == e else len(range(s, e, st)) + 1
        n = a.shape[0] // g
        peak = np.repeat(peak.reshape(g, n).max(axis=1), n)
        tot = np.repeat(tot.reshape(g, n).sum(axis=1), n)
    d = (np.abs(a - b).max(axis=1) / np.where(peak > 0, peak, 1)).max()
    t = (np.abs(a.sum(axis=1) - b.sum(axis=1)) / np.where(tot != 0, np.abs(tot), 1)).max()
    return d, t


REF = {}


def refs(case):
    '''The CPU's images, by its default method and by propagation, and the points'''
    if case not in REF:
        cpu, res, _ = run(case, CPU)
        cheb, _, _ = run(case, CHEB)
        assert cpu is not None and cheb is not None, 'no CPU images'
        REF[case] = (cpu, cheb, res['ntilt'])
    return REF[case]


def within(img, case):
    '''GPU images against the CPU's: the comparison, or AssertionError'''
    cpu, cheb, _ = refs(case)
    d, t = compare(img, cheb, case)
    dd, td = compare(img, cpu, case)
    dm, tm = compare(cheb, cpu, case)
    msg = (f"vs the CPU's propagation {d:.1e} of the peak, totals {t:.1e}; vs its default "
           f"{dd:.1e}, {td:.1e} (its two methods {dm:.1e}, {tm:.1e})")
    assert d <= PEAK_TOL and t <= TOTAL_TOL, 'out of tolerance: ' + msg
    assert dd <= max(PEAK_TOL, 1.1 * dm) and td <= max(TOTAL_TOL, 1.1 * tm), \
        'out of tolerance: ' + msg
    return msg


GPU_RUN = {}


def gpu_run(case):
    if case not in GPU_RUN:
        img, res, _ = run(case, GPU)
        assert img is not None, f'no images: {res.get("error")}'
        GPU_RUN[case] = (img, res)
    return GPU_RUN[case]


# ---------------------------------------------------------------- checks
def c_accuracy(case):
    def fn():
        img, res = gpu_run(case)
        dev, ntilt = res['run'], refs(case)[2]
        assert dev['dev'] == 1 and dev['ngpu'] == ntilt and dev['ncpu'] == 0, dev
        assert dev['used'] == 'gpu' and dev['gpu'], dev
        return f'{ntilt} points on the GPU; ' + within(img, case)
    return fn


def c_repeat(case):
    def fn():
        img, _ = gpu_run(case)
        again, _, _ = run(case, GPU)
        assert again is not None and np.array_equal(img, again), 'the images differ'
        return 'the same images, bit for bit'
    return fn


NEED = {}


def c_unavailable(why):
    '''device='gpu' when the GPU can't make the images: BlochError with the reason, the .im3
    file it opened removed, then the session's images with device='cpu' as a CPU run's'''
    env, opts = {'memory': (NO_MEM, {}), 'device': (NO_GPU, {}),
                 'extra': ({}, {'noextra': True})}[why]

    def fn():
        img, res, _ = run('SiAlONa', env, device='gpu', retry=True, save=True, **opts)
        cpu, _, ntilt = refs('SiAlONa')
        err = res.get('error', '')
        m = re.search(r"can't run on the GPU[^:]*: (.*)\. With device=", err)
        assert err.startswith('BlochError') and m, f'no BlochError with a reason: {res}'
        reason = m.group(1)
        if why == 'memory':
            m = re.search(r'needs (\d+) MB', err)
            assert m, f'no memory needed in the reason: {err!r}'
            NEED['SiAlONa'] = int(m.group(1))
        elif why == 'device':
            assert 'sees no GPU' in err, err
        else:
            assert 'pyemaps[gpu]' in err, err
        assert res['files'] == [], f'files left after the BlochError: {res["files"]}'
        retry = res.get('retry', {})
        assert retry.get('used') == 'cpu' and retry.get('ncpu') == ntilt, res
        assert img is not None and np.array_equal(img, cpu), \
            'the images on the CPU afterwards differ from a CPU run'
        return f'BlochError ("{reason}"), no file, then the same images as a CPU run'
    return fn


def c_host():
    assert 'SiAlONa' in NEED, 'no memory need known: the memory check failed'
    mem = NEED['SiAlONa'] + 20
    img, res, emaps = run('SiAlONa', dict(GPU, EMAPS_BLOCH_GPU_MEM=str(mem)))
    line = next((l for l in emaps if 'GPU images:' in l), '')
    assert 'mode 2,' in line, f'not host mode at {mem} MB: {emaps}'
    assert img is not None, f'no images: {res.get("error")}'
    batches = re.search(r'(\d+) batches', line).group(1)
    same, _ = gpu_run('SiAlONa')
    assert np.array_equal(img, same), 'the images differ from the default GPU run'
    return f'{mem} MB, {batches} batches: the same images, bit for bit'


def c_fault():
    img, res, _ = run('SiAlONa', dict(GPU, EMAPS_BLOCH_GPU_FAULT=str(FAULT_EVERY)))
    dev, ntilt = res['run'], refs('SiAlONa')[2]
    assert img is not None, f'no images: {res.get("error")}'
    nf = ntilt // FAULT_EVERY
    assert dev['ncpu'] == nf and dev['ngpu'] == ntilt - nf, dev
    assert dev['used'] == 'gpu' and f'{nf:,} of the {ntilt:,}' in dev['note'], dev
    assert not dev['warnings'], dev['warnings']
    return f'{nf} of {ntilt} points on the CPU; ' + within(img, 'SiAlONa')


def c_fail():
    img, res, emaps = run('SiAlONa', dict(GPU, EMAPS_BLOCH_GPU_FAULT=str(-FAIL_BEFORE)))
    dev, ntilt = res['run'], refs('SiAlONa')[2]
    assert img is not None, f'no images: {res.get("error")}'
    assert dev['ngpu'] > 0 and dev['ncpu'] > 0 and dev['ngpu'] + dev['ncpu'] == ntilt, dev
    stopped = [w for w in dev['warnings'] if 'the GPU stopped partway' in w]
    assert stopped and 'EMAPS_BLOCH_GPU_FAULT' in stopped[0], dev['warnings']
    assert not [l for l in emaps if 'Bloch images:' in l], f'emaps printed: {emaps}'
    return (f'{dev["ngpu"]} points on the GPU, then {dev["ncpu"]} on the CPU, a warning; ' +
            within(img, 'SiAlONa'))


def c_auto_short():
    img, res, _ = run('Silicon', {}, device='auto')
    dev = res['run']
    assert dev['used'] == 'cpu' and 'a short run' in dev['note'], dev
    assert not res['nvcuda'], 'the NVIDIA driver was loaded for a short run'
    assert np.array_equal(img, refs('Silicon')[0]), 'the images differ from a CPU run'
    return f'the CPU ({dev["note"]}), the GPU not started, the same images as a CPU run'


def c_auto_long():
    img, res, _ = run('para II', {}, device='auto')
    dev = res['run']
    assert dev['used'] == 'gpu' and dev['gpu'] and dev['ngpu'] == res['ntilt'], dev
    assert not dev['warnings'], dev['warnings']
    forced, fres, _ = run('para II', {}, device='gpu')
    assert fres['run']['used'] == 'gpu', fres
    assert np.array_equal(img, forced), "the images differ from device='gpu'"
    return f"the GPU ({dev['gpu']}), the same images as device='gpu', bit for bit"


def c_auto_fallback(why):
    '''device='auto' on a run long enough for the GPU, which can't make it: the CPU, quietly'''
    env, opts, expect = {'memory': (NO_MEM, {}, "couldn't make them: not enough GPU memory"),
                         'device': (NO_GPU, {}, 'sees no GPU'),
                         'extra': ({}, {'noextra': True}, 'pyemaps[gpu]')}[why]

    def fn():
        img, res, _ = run('SiAlONa', env, device='auto', gpu_min=0, **opts)
        dev = res['run']
        assert 'error' not in res, res['error']
        assert dev['used'] == 'cpu' and expect in dev['note'], dev
        # The long-run warning isn't about the fallback: on a slower CPU (a 12-thread laptop)
        # SiAlONa's estimate is near LONG_RUN_SECONDS, so it comes and goes with the pilot's
        # timing. Any other warning would mean the fallback wasn't quiet.
        other = [w for w in dev['warnings'] if not w.startswith('These Bloch images will take')]
        assert not other, other
        assert np.array_equal(img, refs('SiAlONa')[0]), 'the images differ from a CPU run'
        return f'the CPU ({dev["note"]}), the same images as a CPU run, no fallback warning'
    return fn


def c_gpu_info():
    code = ('from pyemaps import gpu_info; i = gpu_info(); '
            'print(i.usable, i.compute_capability, i.memory, i.free_memory); print(i)')
    env = dict(os.environ, KMP_DUPLICATE_LIB_OK='TRUE')
    for k in TESTING:
        env.pop(k, None)
    r = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True,
                       cwd=TMP)
    assert r.returncode == 0, r.stdout + r.stderr
    first, line = r.stdout.splitlines()[:2]
    assert first.startswith('True (') and 'Bloch images can use it' in line, r.stdout
    return line


def c_device_lines(hidden):
    def fn():
        env = dict(os.environ, KMP_DUPLICATE_LIB_OK='TRUE')
        for k in TESTING:
            env.pop(k, None)
        if hidden:
            env.update(NO_GPU)
        r = subprocess.run([sys.executable, '-m', 'pyemaps', '--device'], env=env,
                           capture_output=True, text=True, cwd=TMP)
        lines = r.stdout.splitlines()
        assert r.returncode == 0, f'exit {r.returncode}: {r.stdout + r.stderr}'
        assert len(lines) == 2 and lines[0].startswith('CPU: ') and lines[1].startswith('GPU: '), \
            lines
        want = 'sees no GPU' if hidden else 'Bloch images can use it'
        assert want in lines[1], lines
        return ' | '.join(lines)
    return fn


def timing():
    '''-t: each TIMED case end to end, on the CPU, on the GPU and as device='auto' picks'''
    def secs(res):
        s = res.get('run', {}).get('seconds')
        return f'{s:.2f}' if s is not None else '-'

    print('End to end, each in a new process: the timing point, the GPU\'s start, the images.')
    print(f'{"":<10}{"strong":>8}{"":>8}{"CPU":>8}{"GPU":>8}{"GPU":>8}')
    print(f'{"case":<10}{"beams":>8}{"points":>8}{"s":>8}{"s":>8}{"faster":>8}  device=\'auto\'')
    slower = []
    for case in TIMED:
        try:
            res = {d: run(case, {}, device=d)[1] for d in ('cpu', 'gpu', 'auto')}
        except AssertionError as e:
            print(f'{case:<10}the run failed: {e}')
            continue
        cs, gs = (res[d].get('run', {}).get('seconds') for d in ('cpu', 'gpu'))
        auto = res['auto'].get('run', {})
        chose = auto.get('used', '?')
        if chose == 'cpu' and auto.get('note'):
            chose += f' ({auto["note"]})'
        x = f'{cs / gs:.1f}x' if cs and gs else '-'
        print(f'{case:<10}{res["cpu"]["ndiag"]:>8,}{res["cpu"]["ntilt"]:>8}{secs(res["cpu"]):>8}'
              f'{secs(res["gpu"]):>8}{x:>8}  {chose}')
        for d in ('cpu', 'gpu', 'auto'):
            if 'error' in res[d]:
                print(f'{"":<10}{d}: {res[d]["error"]}')
        if auto.get('used') == 'gpu' and cs and gs and gs >= cs:
            slower.append(f'{case} ({gs:.2f} s on the GPU, {cs:.2f} s on the CPU)')
    if slower:
        print("device='auto' chose the GPU where it was slower here: " + '; '.join(slower))
    return 0


def main():
    global TMP
    from pyemaps.diffract import bloch
    if not hasattr(bloch, 'get_image_device'):
        print('This emaps makes no Bloch images on a GPU: nothing to check.')
        return 0
    st, _, name, ccmaj, ccmin, tot, _, _, _, drv, msg = bloch.get_gpu_info()
    if st != 0:
        print(f'No GPU for Bloch images ({text(msg)}): nothing to check.')
        return 0
    print(f'GPU: {text(name)}, compute capability {ccmaj}.{ccmin}, {tot / 2**30:.1f} GB, '
          f'driver {text(drv)}')
    TMP = tempfile.mkdtemp(prefix='run_gpu_')
    if '-t' in sys.argv[1:]:
        try:
            return timing()
        finally:
            shutil.rmtree(TMP, ignore_errors=True)
    try:
        for case in ('Silicon', 'Silicon LACBED', 'SiAlONa'):
            check(f'{case}: accuracy', c_accuracy(case))
            check(f'{case}: repeat run', c_repeat(case))
        check("SiAlONa, device='gpu': too little GPU memory", c_unavailable('memory'))
        check('SiAlONa: host mode', c_host)
        check('SiAlONa: failed points on the CPU', c_fault)
        check('SiAlONa: the GPU failing partway', c_fail)
        check("SiAlONa, device='gpu': no GPU visible", c_unavailable('device'))
        check("SiAlONa, device='gpu': no gpu extra", c_unavailable('extra'))
        check("Silicon, device='auto': a short run", c_auto_short)
        check("para II, device='auto': a long run", c_auto_long)
        check("SiAlONa, device='auto': too little GPU memory", c_auto_fallback('memory'))
        check("SiAlONa, device='auto': no GPU visible", c_auto_fallback('device'))
        check("SiAlONa, device='auto': no gpu extra", c_auto_fallback('extra'))
        check('gpu_info()', c_gpu_info)
        check('pyemaps --device', c_device_lines(False))
        check('pyemaps --device, no GPU visible', c_device_lines(True))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    for name, ok, msg in RESULTS:
        print(f'{"PASS" if ok else "FAIL"}  {name}: {msg}')
    failed = [r for r in RESULTS if not r[1]]
    if failed:
        print(f'------ GPU checks FAILED: {len(failed)} of {len(RESULTS)} ------')
        return 1
    print(f'++++++ GPU checks SUCCEEDED: {len(RESULTS)} checks ++++++')
    return 0


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    if len(sys.argv) > 1 and sys.argv[1] == '--child':
        child(sys.argv[2], sys.argv[3], json.loads(sys.argv[4]))
        sys.exit(0)
    sys.exit(main())
