# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Checks for reading experimental images from files (pyemaps.expimage, pyemaps.tiffreader,
StackImage.from_file).

    python run_expimage.py        # any arguments (such as ci_sanity's "-bc all") are ignored

Needs no license, so it runs in CI. The EMD checks need h5py (pip install "pyemaps[emd]");
without it they're skipped and reported. Exits 1 if any check fails.

What it checks:
- Every TIFF in tiffdata/ that tifffile wrote (see tiffdata/make_fixtures.py) reads exactly
  as written, with the right scan shape: all data types and byte orders, strips and tiles,
  PackBits, LZW and Deflate with and without predictors, stacks, ImageJ and BigTIFF files,
  ImageJ's layout for stacks over 4 GB, and a stack with a thumbnail. Both the raw reader
  (pyemaps.tiffreader, in the file's data type) and read_image (int16 or float32).
- Files to refuse (RGB, palette, 1-bit, JPEG, Zstandard, complex, mixed sizes), a truncated
  file and a file that isn't a TIFF: each a ValueError that says what's wrong.
- pyEMAPS' small-header files (.im3, .img) and samples/stem4d/al.img read back exactly.
- binning, scan_roi (only those pages are read), scan_shape, and the files are closed after
  reading.
- DigitalMicrograph files in dmdata/ (see dmdata/make_fixtures.py): DM3 and DM4, 8 data
  types, big-endian, stacks with Gatan's 4D-STEM scan tags, datacubes with the pattern axes
  first or last, a crop of a real 4D-STEM file (CC BY 4.0) with its microscope settings;
  thumbnails skipped; spectrum images, RGB, truncated and fake files refused; image choice,
  scan_roi and closed files.
- MRC, Merlin (.mib), picture (PNG, BMP, JPEG) and NumPy files in imgdata/ (see
  imgdata/make_fixtures.py): MRC written by mrcfile (5 modes, big-endian, extended header,
  volume), Merlin single and quad frames in 3 pixel types plus real frames (CC BY 4.0),
  grayscale pictures (8/16-bit, RGB with equal channels, gray palette), 2-D/3-D/4-D arrays;
  complex MRC, raw Merlin, colour and 1-bit pictures and 1-D arrays refused; truncated files;
  Merlin scan_shape, .hdr settings, scan_roi and closed files.
- EMD files in emddata/ (see emddata/make_fixtures.py): Velox series with their settings, a
  real Velox image (CC BY 4.0) whose orientation matches Velox's thumbnail, a Velox
  spectrum-image layout with elemental maps and the titles Velox displays images under,
  Berkeley EMD 1.0 and 0.2, py4DSTEM datacubes with calibration; dataset choice (by number,
  name and title; the default passes over elemental maps and empty images), scan_roi,
  binning, refused files, closed files, and the message when h5py is missing.
- The default dataset choice the DM and EMD readers share (pyemaps.readerbase).
- The camera constant a file's calibration gives: every unit against the same calibration in 1/Å,
  angles with the high voltage, binning, and None where the file doesn't tell.
- The direct beam in an average pattern: found to a small fraction of a pixel, and refused where
  it isn't the one bright spot near the middle.
- The width of the diffraction spots (pyemaps.peakwidth): spots and disks of known widths, bright
  and at a few counts, beside a direct beam and noise; refused where no spots stand out.
- StackImage.from_file and convertImage(E_FILE), on full builds: single patterns, stacks
  through a temporary .im3 (byte-exact, removed afterwards), the scan width, and the size
  checks that ask for binning or scan_roi.
'''
import gc
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE / 'tiffdata'
MANIFEST = json.loads((DATA / 'manifest.json').read_text(encoding='utf-8'))['files']
EXPECTED = np.load(DATA / 'expected.npz')

RESULTS = []


def check(name):
    def wrap(fn):
        def run(*args):
            try:
                out = fn(*args)
                ok, msg = True, out or ''
            except AssertionError as e:
                ok, msg = False, str(e) or 'assertion failed'
            except Exception as e:
                ok, msg = False, f'{type(e).__name__}: {e}'
            RESULTS.append((name, ok, msg))
        return run
    return wrap


def raises(exc, fn, *words):
    try:
        fn()
    except exc as e:
        text = str(e)
        missing = [w for w in words if w not in text]
        assert not missing, f'{exc.__name__} raised, but the message lacks {missing}: {text}'
        return text
    raise AssertionError(f'{exc.__name__} not raised')


def as_read_image(a):
    '''What read_image returns for these pixels: int16 where they fit, else float32.'''
    if a.dtype.kind == 'f':
        return a.astype(np.float32)
    if a.dtype == np.int16 or (a.min() >= -32768 and a.max() <= 32767):
        return a.astype(np.int16)
    return a.astype(np.float32)


# ------------------------------------------------------------------ TIFF files

GOOD = sorted(n for n, m in MANIFEST.items() if 'error' not in m)
BAD = sorted(n for n, m in MANIFEST.items() if 'error' in m)


@check(f'{len(GOOD)} TIFF files written by tifffile read exactly (raw reader and read_image)')
def c_good():
    from pyemaps import read_image
    from pyemaps.tiffreader import TiffFile
    problems = []
    for name in GOOD:
        m, want = MANIFEST[name], EXPECTED[name]
        fn = DATA / f'{name}.tif'
        try:
            with TiffFile(fn) as t:
                raw, scan = t.read(), t.scan_shape
            if raw.dtype != want.dtype or raw.shape != want.shape or not np.array_equal(raw, want):
                problems.append(f'{name}: raw {raw.dtype}{raw.shape} differs')
            if list(scan) != m['scan_shape']:
                problems.append(f'{name}: scan {scan}, expected {m["scan_shape"]}')
            img = read_image(fn)
            conv = as_read_image(want)
            if img.data.dtype != conv.dtype or not np.array_equal(img.data, conv):
                problems.append(f'{name}: read_image {img.data.dtype} differs')
            if list(img.scan_shape) != m['scan_shape'] or img.reader != 'TIFF':
                problems.append(f'{name}: read_image scan {img.scan_shape}, reader {img.reader}')
        except Exception as e:
            problems.append(f'{name}: {type(e).__name__}: {e}')
    assert not problems, '; '.join(problems)
    kinds = sorted({str(EXPECTED[n].dtype) for n in GOOD})
    return f'dtypes {", ".join(kinds)}'


@check(f'{len(BAD)} TIFF files that must be refused raise ValueError saying why')
def c_bad():
    from pyemaps import read_image
    msgs, problems = [], []
    for name in BAD:
        words = MANIFEST[name]['error']
        try:
            read_image(DATA / f'{name}.tif')
            problems.append(f'{name}: not refused')
        except ValueError as e:
            if not all(w in str(e) for w in words):
                problems.append(f'{name}: message lacks {words}: {e}')
            msgs.append(f'{name}: {str(e).replace(str(DATA / name), "").lstrip(".:, ")[:60]}')
        except Exception as e:
            problems.append(f'{name}: {type(e).__name__}: {e}')
    assert not problems, '; '.join(problems)
    return ' | '.join(msgs)


@check('a truncated TIFF and a non-TIFF .tif raise ValueError')
def c_truncated(tmp):
    from pyemaps import read_image
    src = (DATA / 'stack_i2.tif').read_bytes()
    cut = os.path.join(tmp, 'cut.tif')
    Path(cut).write_bytes(src[:len(src) // 2])
    msg = raises(ValueError, lambda: read_image(cut), 'truncated')
    fake = os.path.join(tmp, 'fake.tif')
    Path(fake).write_bytes(b'this is not a TIFF file at all')
    raises(ValueError, lambda: read_image(fake), 'not a TIFF')
    return msg


@check('ImageJ and tifffile metadata are reported')
def c_metadata():
    from pyemaps import read_image
    ij = read_image(DATA / 'stack_imagej.tif').metadata
    assert ij.get('imagej', {}).get('images') == 5, ij
    sh = read_image(DATA / 'stack_scan_2x3.tif').metadata
    assert sh.get('shaped', {}).get('shape') == [2, 3, 37, 41], sh
    lzw = read_image(DATA / 'lzw_u2.tif').metadata
    assert lzw.get('compression') == 'LZW', lzw
    return f'imagej images=5, shaped {sh["shaped"]["shape"]}, {lzw["compression"]}'


# ------------------------------------------------------------------ options

@check('binning averages blocks, drops the remainder and scales the axes')
def c_binning():
    from pyemaps import read_image
    want = EXPECTED['stack_i2'].astype(np.float64)                 # 6 x 37 x 41
    img = read_image(DATA / 'stack_i2.tif', binning=4)
    ref = want[:, :36, :40].reshape(6, 9, 4, 10, 4).mean(axis=(2, 4)).astype(np.float32)
    assert img.data.shape == (6, 9, 10) and np.array_equal(img.data, ref), img.data.shape
    assert img.data.dtype == np.float32 and img.axes[0]['scale'] == 4.0, img.axes
    return f'{img.data.shape}, scale {img.axes[0]["scale"]}'


@check('scan_roi reads part of a 2-D scan and of a series; scan_shape sets the scan')
def c_roi():
    from pyemaps import read_image
    scan = EXPECTED['stack_scan_2x3']                           # 2 x 3 scan, row by row
    img = read_image(DATA / 'stack_scan_2x3.tif', scan_roi=(0, 1, 2, 2))
    assert img.scan_shape == (2, 2) and np.array_equal(img.data, scan[[1, 2, 4, 5]]), img
    series = EXPECTED['stack_i2']
    img = read_image(DATA / 'stack_i2.tif', scan_roi=(2, 3))
    assert img.scan_shape == (3,) and np.array_equal(img.data, series[2:5])
    img = read_image(DATA / 'stack_i2.tif', scan_shape=(2, 3), scan_roi=(1, 0, 1, 3))
    assert img.scan_shape == (1, 3) and np.array_equal(img.data, series[3:6])
    raises(ValueError, lambda: read_image(DATA / 'stack_i2.tif', scan_shape=(4, 4)), '16 patterns')
    raises(ValueError, lambda: read_image(DATA / 'stack_i2.tif', scan_roi=(0, 0, 1, 1)),
           'scan_roi=(first, count)')
    raises(ValueError, lambda: read_image(DATA / 'dtype_u2_le.tif', scan_roi=(0, 1)),
           'single pattern')
    return 'scan (2, 2) from (2, 3); series (3,); scan_shape (2, 3)'


@check('errors: missing file, unknown format or reader, bad binning')
def c_errors(tmp):
    from pyemaps import read_image
    raises(FileNotFoundError, lambda: read_image(os.path.join(tmp, 'nothere.tif')), 'not found')
    txt = os.path.join(tmp, 'notes.txt')
    Path(txt).write_text('hello')
    raises(ValueError, lambda: read_image(txt), 'TIFF')
    raises(ValueError, lambda: read_image(DATA / 'al.tif', reader='DM4'), 'Unknown reader')
    raises(ValueError, lambda: read_image(DATA / 'al.tif', binning=0), 'binning')
    raises(ValueError, lambda: read_image(DATA / 'al.tif', binning=1.5), 'binning')
    renamed = os.path.join(tmp, 'al_tiff.dat')
    shutil.copy(DATA / 'al.tif', renamed)
    assert read_image(renamed).reader == 'TIFF', 'a TIFF with another extension'
    assert read_image(renamed, reader='tiff').pattern_shape == (200, 200)


@check('files are closed after reading (can be deleted on Windows)')
def c_closed(tmp):
    from pyemaps import read_image, write_im3
    for name in ('stack_scan_2x3_lzw', 'imagej_contiguous', 'bigtiff_stack'):
        fn = os.path.join(tmp, f'{name}.tif')
        shutil.copy(DATA / f'{name}.tif', fn)
        img = read_image(fn, scan_roi=(0, 1) if name != 'stack_scan_2x3_lzw' else None)
        os.remove(fn)
    im3 = os.path.join(tmp, 'closed.im3')
    write_im3(im3, EXPECTED['stack_i2'])
    img = read_image(im3, scan_roi=(1, 2))
    os.remove(im3)
    assert img.npatterns == 2


# ------------------------------------------------------------------ small-header files

@check('small-header stack (.im3) and single image (.img) read back exactly')
def c_im3(tmp):
    from pyemaps import read_image, write_im3
    src = EXPECTED['stack_i2']
    fn = os.path.join(tmp, 'stack.im3')
    write_im3(fn, src)
    img = read_image(fn)
    assert img.reader == 'pyEMAPS' and img.scan_shape == (6,), (img.reader, img.scan_shape)
    assert img.data.dtype == np.int16 and np.array_equal(img.data, src)
    single = EXPECTED['dtype_f4_le'][0]                      # stored as one page
    fn = os.path.join(tmp, 'single.img')
    write_im3(fn, single)
    img = read_image(fn)
    assert img.scan_shape == () and img.npatterns == 1 and np.array_equal(img.data[0], single)


@check('samples/stem4d/al.img reads as the backend file layout, and like al.tif')
def c_alimg():
    from pyemaps import read_image
    al = HERE.parent / 'samples' / 'stem4d' / 'al.img'
    img = read_image(al)
    ref = np.fromfile(al, dtype='<f4', offset=8).reshape(200, 200)
    assert img.pattern_shape == (200, 200) and np.array_equal(img.data[0], ref)
    assert np.array_equal(read_image(DATA / 'al.tif').data[0], ref), 'al.tif differs from al.img'


@check('image_readers lists TIFF, DM, EMD, MRC, MIB, PICTURE, NPY and pyEMAPS')
def c_readers():
    from pyemaps import image_readers
    names = dict(image_readers())
    assert set(names) == {'TIFF', 'DM', 'EMD', 'MRC', 'MIB', 'PICTURE', 'NPY', 'pyEMAPS'}, names
    assert names['MRC'] == ['mrc', 'mrcs', 'st'] and names['MIB'] == ['mib'], names
    return str(names)


# ------------------------------------------------------------------ DigitalMicrograph files

DM = HERE / 'dmdata'
DM_MANIFEST = json.loads((DM / 'manifest.json').read_text(encoding='utf-8'))['files']
DM_EXPECTED = np.load(DM / 'expected.npz')
DM_GOOD = sorted(n for n, m in DM_MANIFEST.items() if 'error' not in m)
DM_BAD = sorted(n for n, m in DM_MANIFEST.items() if 'error' in m)


@check(f'{len(DM_GOOD)} DigitalMicrograph files (DM3, DM4) read exactly, with scan shape, '
       'calibration and settings')
def c_dm_good():
    from pyemaps import read_image
    problems, notes = [], []
    for name in DM_GOOD:
        m, want = DM_MANIFEST[name], DM_EXPECTED[name]
        try:
            img = read_image(DM / name)
            conv = as_read_image(want)
            if img.data.dtype != conv.dtype or not np.array_equal(img.data, conv):
                problems.append(f'{name}: pixels differ ({img.data.shape} {img.data.dtype})')
            if list(img.scan_shape) != m['scan_shape'] or img.reader != 'DM':
                problems.append(f'{name}: scan {img.scan_shape}, reader {img.reader}')
            for k, ax in enumerate(m['axes']):
                for key, v in ax.items():
                    got = img.axes[k][key]
                    same = np.isclose(got, v, rtol=1e-6) if isinstance(v, float) else got == v
                    if not same:
                        problems.append(f'{name}: axis {k} {key} {got!r}, expected {v!r}')
            for key, v in m['meta'].items():
                got = img.metadata.get(key)
                same = np.isclose(got, v) if isinstance(v, float) and got is not None else got == v
                if not same:
                    problems.append(f'{name}: metadata {key} {got!r}, expected {v!r}')
            notes.append(f'{name} {img.scan_shape}')
        except Exception as e:
            problems.append(f'{name}: {type(e).__name__}: {e}')
    assert not problems, '; '.join(problems)
    return ', '.join(notes[-4:])


@check(f'{len(DM_BAD)} DigitalMicrograph files with no grayscale image, a truncated one and a '
       'fake .dm4 raise ValueError saying why')
def c_dm_bad(tmp):
    from pyemaps import read_image
    problems = []
    for name in DM_BAD:
        words = DM_MANIFEST[name]['error']
        try:
            read_image(DM / name)
            problems.append(f'{name}: not refused')
        except ValueError as e:
            if not all(w in str(e) for w in words):
                problems.append(f'{name}: message lacks {words}: {e}')
    src = (DM / 'stack_4dstem.dm4').read_bytes()
    cut = os.path.join(tmp, 'cut.dm4')
    Path(cut).write_bytes(src[:len(src) // 3])
    try:
        read_image(cut)
        problems.append('truncated: not refused')
    except ValueError as e:
        if 'truncated' not in str(e):
            problems.append(f'truncated: {e}')
    fake = os.path.join(tmp, 'fake.dm4')
    Path(fake).write_bytes(b'not a DigitalMicrograph file')
    raises(ValueError, lambda: read_image(fake), 'not a DigitalMicrograph file')
    assert not problems, '; '.join(problems)


@check('a DigitalMicrograph datacube has its pattern axes in 1/nm, mrad or degrees, stored first or '
       'last')
def c_dm_cube_units(tmp):
    from pyemaps import read_image
    sys.path.insert(0, str(DM))
    try:
        from make_fixtures import Writer, image, thumbnail
    finally:
        sys.path.remove(str(DM))
    cube = np.random.default_rng(5).integers(0, 999, (3, 2, 9, 11), dtype=np.int16)  # ry rx qy qx
    for units in ('1/nm', 'nm^-1', 'mrad', 'rad', 'deg'):
        for last in (False, True):
            data = cube.transpose(2, 3, 0, 1) if last else cube
            dims = (2, 3, 11, 9) if last else (11, 9, 2, 3)
            names = ['nm', 'nm', units, units] if last else [units, units, 'nm', 'nm']
            scales = [2.0, 2.0, 0.25, 0.25] if last else [0.25, 0.25, 2.0, 2.0]
            root = {'ImageList': [thumbnail(), image(data, dims, 'cube', names, scales)],
                    'Thumbnails': [{'ImageIndex': 0}]}
            fn = os.path.join(tmp, 'cube.dm4')
            Path(fn).write_bytes(Writer(4).file(root))
            img = read_image(fn)
            what = f'{units}, pattern axes {"last" if last else "first"}'
            assert tuple(img.scan_shape) == (3, 2), f'{what}: scan {img.scan_shape}'
            assert np.array_equal(img.data, cube.reshape(-1, 9, 11)), f'{what}: pixels differ'
            assert all(a['units'] == units and a['scale'] == 0.25 for a in img.axes), img.axes


@check('DigitalMicrograph options: image choice, scan_roi on a stack and a datacube, closed files')
def c_dm_options(tmp):
    from pyemaps import read_image
    fn = DM / 'stack_series.dm3'
    assert read_image(fn).npatterns == 5, 'default: the series, not the overview'
    ov = read_image(fn, dataset='overview')
    assert np.array_equal(ov.data, as_read_image(DM_EXPECTED['stack_series.dm3:overview']))
    assert ov.axes[0]['units'] == 'nm' and ov.axes[0]['scale'] == 0.5, ov.axes
    raises(ValueError, lambda: read_image(fn, dataset='nothere'), 'No image')
    stack = DM_EXPECTED['stack_4dstem.dm4']                      # 3 x 4 scan, row by row
    img = read_image(DM / 'stack_4dstem.dm4', scan_roi=(1, 2, 2, 2))
    assert img.scan_shape == (2, 2) and np.array_equal(img.data, as_read_image(stack[[6, 7, 10, 11]]))
    cube = DM_EXPECTED['cube_qlast.dm4']                         # 3 x 2 scan
    img = read_image(DM / 'cube_qlast.dm4', scan_roi=(1, 0, 2, 1))
    assert img.scan_shape == (2, 1) and np.array_equal(img.data, cube[[2, 4]])
    copy = os.path.join(tmp, 'closed.dm4')
    shutil.copy(DM / 'stack_4dstem.dm4', copy)
    read_image(copy, scan_roi=(0, 0, 1, 2))
    os.remove(copy)
    return 'overview by name; scan_roi (2, 2) from (3, 4); datacube with pattern axes last'


# ------------------------------------------------------------------ MRC, Merlin, pictures, NumPy

IMG = HERE / 'imgdata'
IMG_MANIFEST = json.loads((IMG / 'manifest.json').read_text(encoding='utf-8'))['files']
IMG_EXPECTED = np.load(IMG / 'expected.npz')
IMG_GOOD = sorted(n for n, m in IMG_MANIFEST.items() if 'error' not in m)
IMG_BAD = sorted(n for n, m in IMG_MANIFEST.items() if 'error' in m)
IMG_READER = {'.mrc': 'MRC', '.mrcs': 'MRC', '.mib': 'MIB', '.png': 'PICTURE', '.bmp': 'PICTURE',
              '.jpg': 'PICTURE', '.npy': 'NPY'}


@check(f'{len(IMG_GOOD)} MRC, Merlin, picture and NumPy files read exactly, with scan shape, '
       'calibration and metadata')
def c_img_good():
    from pyemaps import read_image
    problems, readers = [], set()
    for name in IMG_GOOD:
        m, want = IMG_MANIFEST[name], IMG_EXPECTED[name]
        try:
            img = read_image(IMG / name)
            conv = as_read_image(want)
            if img.data.dtype != conv.dtype or not np.array_equal(img.data, conv):
                problems.append(f'{name}: pixels differ ({img.data.shape} {img.data.dtype})')
            expect_reader = IMG_READER[os.path.splitext(name)[1]]
            if list(img.scan_shape) != m['scan_shape'] or img.reader != expect_reader:
                problems.append(f'{name}: scan {img.scan_shape}, reader {img.reader}')
            for k, ax in enumerate(m['axes']):
                for key, v in ax.items():
                    got = img.axes[k][key]
                    same = np.isclose(got, v, rtol=1e-6) if isinstance(v, float) else got == v
                    if not same:
                        problems.append(f'{name}: axis {k} {key} {got!r}, expected {v!r}')
            for key, v in m['meta'].items():
                if img.metadata.get(key) != v:
                    problems.append(f'{name}: metadata {key} {img.metadata.get(key)!r}, expected {v!r}')
            readers.add(img.reader)
        except Exception as e:
            problems.append(f'{name}: {type(e).__name__}: {e}')
    assert not problems, '; '.join(problems)
    return 'readers ' + ', '.join(sorted(readers))


@check(f'{len(IMG_BAD)} MRC, Merlin, picture and NumPy files to refuse raise ValueError saying '
       'why; truncated MRC and Merlin files too')
def c_img_bad(tmp):
    from pyemaps import read_image
    problems = []
    for name in IMG_BAD:
        words = IMG_MANIFEST[name]['error']
        try:
            read_image(IMG / name)
            problems.append(f'{name}: not refused')
        except ValueError as e:
            if not all(w in str(e) for w in words):
                problems.append(f'{name}: message lacks {words}: {e}')
    for name in ('mrc_int16.mrc', 'mib_u16.mib'):
        src = (IMG / name).read_bytes()
        cut = os.path.join(tmp, 'cut_' + name)
        Path(cut).write_bytes(src[:len(src) - 100])
        try:
            read_image(cut)
            problems.append(f'truncated {name}: not refused')
        except ValueError as e:
            if 'truncated' not in str(e):
                problems.append(f'truncated {name}: {e}')
    assert not problems, '; '.join(problems)


def png16(a, colour, interlace=0):
    '''A 16-bit PNG file's bytes: *a* is (rows, columns, channels); each row has the next of the
    five filters.'''
    import struct
    import zlib
    rows, cols, channels = a.shape
    step, packed = 2 * channels, b''
    lines = [[0] * (cols * step)] + [list(r.astype('>u2').tobytes()) for r in a]
    for k in range(rows):
        up, line, kind = lines[k], lines[k + 1], k % 5
        out = bytearray([kind])
        for i, v in enumerate(line):
            left, corner = (line[i - step], up[i - step]) if i >= step else (0, 0)
            p = left + up[i] - corner
            nearest = min((left, up[i], corner), key=lambda q: abs(p - q))
            out.append((v - (0, left, up[i], (left + up[i]) // 2, nearest)[kind]) % 256)
        packed += bytes(out)

    def chunk(name, data):
        return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))
    half = len(packed) // 2
    z = zlib.compress(packed)
    return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB', cols, rows, 16, colour, 0, 0, interlace)) +
            chunk(b'IDAT', z[:half // 4]) + chunk(b'IDAT', z[half // 4:]) + chunk(b'IEND', b''))


@check('16-bit PNG files with equal colour channels, or transparency, keep all 16 bits; different '
       'channels and interlacing are refused')
def c_png16(tmp):
    from pyemaps import read_image
    rng = np.random.default_rng(7)
    # smooth and noisy parts, so that every filter has both small and wrapped differences
    want = (np.add.outer(np.arange(23) * 2100, np.arange(17) * 900) +
            rng.integers(0, 500, (23, 17))).astype(np.uint16)
    fn = os.path.join(tmp, 'gray.png')
    for colour, channels in ((2, 3), (4, 2), (6, 4)):
        a = np.repeat(want[..., None], channels, axis=2)
        if colour != 2:
            a[..., -1] = rng.integers(0, 65536, want.shape)         # the transparency
        Path(fn).write_bytes(png16(a, colour))
        got = read_image(fn).data[0]
        assert np.array_equal(got, as_read_image(want)), f'colour type {colour}: pixels differ'
    a = np.repeat(want[..., None], 3, axis=2)
    Path(fn).write_bytes(png16(a, 2, interlace=1))
    raises(ValueError, lambda: read_image(fn), 'interlaced')
    a[4, 5, 1] += 1         # a difference that 8 bits would hide
    Path(fn).write_bytes(png16(a, 2))
    raises(ValueError, lambda: read_image(fn), 'different red, green and blue')


@check('NumPy files cut short anywhere raise ValueError, and say so')
def c_npy_cut(tmp):
    from pyemaps import read_image
    fn = os.path.join(tmp, 'cut.npy')
    np.save(fn, np.arange(600.0).reshape(20, 30))
    whole = Path(fn).read_bytes()
    for size in (7, 9, 50, 128, 129, 500, len(whole) - 1):
        Path(fn).write_bytes(whole[:size])
        raises(ValueError, lambda: read_image(fn), "can't be read as a NumPy array")
    text = raises(ValueError, lambda: read_image(fn), 'cut short')
    assert 'emory' not in text, text
    Path(fn).write_bytes(whole)
    assert read_image(fn).data.shape == (1, 20, 30), 'the whole file'


@check('Merlin scan_shape and scan_roi, the .hdr settings, MRC and NumPy scan_roi, closed files')
def c_img_options(tmp):
    from pyemaps import read_image
    frames = IMG_EXPECTED['mib_u16.mib']                         # 6 frames
    img = read_image(IMG / 'mib_u16.mib', scan_shape=(2, 3), scan_roi=(0, 1, 2, 2))
    assert img.scan_shape == (2, 2) and np.array_equal(img.data, as_read_image(frames[[1, 2, 4, 5]]))
    hdr = read_image(IMG / 'mib_quad.mib').metadata['hdr']
    assert hdr.get('Counter Depth (number)') == '12', hdr
    stack = IMG_EXPECTED['mrc_int16.mrc']
    img = read_image(IMG / 'mrc_int16.mrc', scan_roi=(1, 2))
    assert np.array_equal(img.data, stack[1:3])
    scan = IMG_EXPECTED['npy_scan.npy']                          # 2 x 3 scan
    img = read_image(IMG / 'npy_scan.npy', scan_roi=(0, 1, 2, 1))
    assert img.scan_shape == (2, 1) and np.array_equal(img.data, as_read_image(scan[[1, 4]]))
    raises(ValueError, lambda: read_image(IMG / 'mrc_int16.mrc', dataset=0), 'dataset is for')
    for name in ('mib_u16.mib', 'mrc_int16.mrc', 'npy_scan.npy', 'pic_gray16.png'):
        copy = os.path.join(tmp, 'closed_' + name)
        shutil.copy(IMG / name, copy)
        read_image(copy)
        gc.collect()
        os.remove(copy)
    return 'Merlin scan (2, 2) from (2, 3); .hdr Counter Depth 12; files closed'


# ------------------------------------------------------------------ EMD files (need h5py)

EMD = HERE / 'emddata'
EMD_MANIFEST = json.loads((EMD / 'manifest.json').read_text(encoding='utf-8'))['files']
EMD_EXPECTED = np.load(EMD / 'expected.npz')
EMD_GOOD = sorted(n for n, m in EMD_MANIFEST.items() if 'error' not in m)
EMD_BAD = sorted(n for n, m in EMD_MANIFEST.items() if 'error' in m)


def emd_file(name):
    m = EMD_MANIFEST[name]
    return EMD / f'{name}.{"h5" if name == "plain_hdf5" else "emd"}'


@check(f'{len(EMD_GOOD)} EMD files (Velox, Berkeley EMD 1.0 and 0.2, py4DSTEM) read exactly, '
       'with calibration and settings')
def c_emd_good():
    from pyemaps import read_image
    problems, notes = [], []
    for name in EMD_GOOD:
        m, want = EMD_MANIFEST[name], EMD_EXPECTED[name]
        try:
            img = read_image(emd_file(name))
            conv = as_read_image(want)
            if img.data.dtype != conv.dtype or not np.array_equal(img.data, conv):
                problems.append(f'{name}: pixels differ ({img.data.shape} {img.data.dtype})')
            if list(img.scan_shape) != m['scan_shape'] or img.reader != 'EMD':
                problems.append(f'{name}: scan {img.scan_shape}, reader {img.reader}')
            for k, ax in enumerate(m['axes']):
                got = img.axes[k]
                for key, v in ax.items():
                    same = np.isclose(got[key], v, rtol=1e-6) if isinstance(v, float) else got[key] == v
                    if not same:
                        problems.append(f'{name}: axis {k} {key} {got[key]!r}, expected {v!r}')
            for key, v in m['meta'].items():
                got = img.metadata.get(key)
                same = np.isclose(got, v) if isinstance(v, float) and got is not None else got == v
                if not same:
                    problems.append(f'{name}: metadata {key} {got!r}, expected {v!r}')
            notes.append(f'{name} {img.scan_shape}')
        except Exception as e:
            problems.append(f'{name}: {type(e).__name__}: {e}')
    assert not problems, '; '.join(problems)
    return ', '.join(notes)


@check(f'{len(EMD_BAD)} EMD/HDF5 files that must be refused raise ValueError saying why')
def c_emd_bad():
    from pyemaps import read_image
    problems = []
    for name in EMD_BAD:
        words = EMD_MANIFEST[name]['error']
        try:
            read_image(emd_file(name))
            problems.append(f'{name}: not refused')
        except ValueError as e:
            if not all(w in str(e) for w in words):
                problems.append(f'{name}: message lacks {words}: {e}')
    assert not problems, '; '.join(problems)


@check('Velox stores rows first: the real DF-S image matches Velox\'s own thumbnail')
def c_emd_velox_orientation():
    import io
    import h5py
    from PIL import Image
    from pyemaps import read_image
    img = read_image(emd_file('velox_iliad_dfs')).data[0].astype(float)
    with h5py.File(emd_file('velox_iliad_dfs'), 'r') as f:
        raw = f['Thumbnail.jpg'][()]
    thumb = np.asarray(Image.open(io.BytesIO(raw.tobytes())).convert('L'), dtype=float)

    def corr(a):
        a = (a - a.min()) / (np.ptp(a) or 1) * 255
        small = np.asarray(Image.fromarray(a.astype(np.uint8)).resize(thumb.shape[::-1]), float)
        return np.corrcoef(small.ravel(), thumb.ravel())[0, 1]
    as_read, transposed = corr(img), corr(img.T)
    assert as_read > 0.95 and transposed < 0.5, (as_read, transposed)
    return f'correlation {as_read:.3f} as read, {transposed:.3f} transposed'


@check('EMD options: dataset choice, scan_roi on a datacube and a Velox series, binning, errors')
def c_emd_options():
    from pyemaps import read_image
    series, overview = EMD_EXPECTED['velox_series'], EMD_EXPECTED['velox_series_overview']
    fn = emd_file('velox_series')
    assert read_image(fn).npatterns == 3, 'default: the series, not the overview'
    ov = read_image(fn, dataset='ffeeddccbbaa99887766554433221100')
    assert np.array_equal(ov.data, overview.astype(np.int16) if overview.max() <= 32767
                          else overview.astype(np.float32)) and ov.metadata['detector'] == 'HAADF'
    assert read_image(fn, dataset=0).pattern_shape in ((37, 41), (64, 48))
    raises(ValueError, lambda: read_image(fn, dataset='nothere'), 'No image dataset')
    raises(ValueError, lambda: read_image(fn, dataset=7), 'dataset must be 0 to 1')
    img = read_image(fn, scan_roi=(1, 2))
    assert np.array_equal(img.data, series[1:3]) and img.scan_shape == (2,)
    cube = EMD_EXPECTED['emd1_datacube']                       # 3 x 4 scan, row by row
    img = read_image(emd_file('emd1_datacube'), scan_roi=(1, 1, 2, 2))
    assert img.scan_shape == (2, 2) and np.array_equal(img.data, cube[[5, 6, 9, 10]])
    img = read_image(emd_file('emd1_datacube'), binning=2)
    assert img.data.shape == (12, 18, 20) and np.isclose(img.axes[0]['scale'], 0.1462)
    raises(ValueError, lambda: read_image(DATA / 'al.tif', dataset=0), 'dataset is for')
    return 'dataset by name and number; scan_roi (2, 2) from (3, 4); binning scales calibration'


@check('Velox titles: images named as Velox displays them, elemental maps marked and passed '
       'over by default, empty images too, datasets chosen by title')
def c_emd_velox_titles():
    from pyemaps import read_image
    from pyemaps.emdreader import EmdFile
    fn = emd_file('velox_maps')
    with EmdFile(fn) as f:
        desc = [d.describe() for d in f.datasets]
        titles = [(d.title, d.spectrum_map) for d in f.datasets]
    assert titles == [('Ta', 'EELS'), ('Eu', 'EELS'), (None, None), ('Dy', 'spectrum'),
                      ('DF-S', None), ('Ref DF-S', None)], titles
    with EmdFile(fn) as f:
        kinds = [d.kind for d in f.datasets]
    assert kinds == ['spectrum map'] * 2 + ['real-space'] + ['spectrum map'] + \
        ['real-space'] * 2, kinds
    assert '(Ta, EELS map)' in desc[0] and '(Dy, spectrum map)' in desc[3] and \
        '(DF-S)' in desc[4], desc
    img = read_image(fn)        # not the empty Ta map, the Eu map, the blank image or the EDS map
    assert img.metadata['title'] == 'DF-S' and img.metadata['spectrum_map'] is None, img.metadata
    assert img.kind == 'real-space' and 'real-space' in repr(img), repr(img)
    eu = read_image(fn, dataset='Eu')
    assert np.array_equal(eu.data, EMD_EXPECTED['velox_maps_eu'].astype(np.float32))
    assert eu.metadata['spectrum_map'] == 'EELS' and eu.axes[0]['units'] == ''
    ref = read_image(fn, dataset='Ref DF-S')
    assert np.array_equal(ref.data, as_read_image(EMD_EXPECTED['velox_maps_ref']))
    ta = read_image(fn, dataset='Ta')
    assert not ta.data.any() and ta.metadata['title'] == 'Ta'
    dy = read_image(fn, dataset='Dy')        # an EDS map: calibrated in metres, still a map
    assert np.array_equal(dy.data, EMD_EXPECTED['velox_maps_dy'].astype(np.float32))
    assert dy.kind == 'spectrum map' and dy.metadata['spectrum_map'] == 'spectrum', dy.metadata
    assert read_image(fn, dataset='1' * 32).metadata['title'] == 'Eu', 'by id'
    raises(ValueError, lambda: read_image(fn, dataset='Fe'), 'No image dataset', '(Ta, EELS map)')
    plain = read_image(emd_file('velox_series'))
    assert plain.metadata['title'] is None and plain.metadata['spectrum_map'] is None
    assert plain.kind == 'diffraction', plain.kind
    return ('default DF-S; by title Eu, Ref DF-S, Ta, Dy (an EDS map, by its detector); by id; '
            'a file without displays has no titles')


class _Stub:
    '''A dataset for default_dataset: npatterns, kind and read only.'''

    def __init__(self, npatterns, zero=False, kind='unknown'):
        self.npatterns, self.zero, self.kind = npatterns, zero, kind

    def read(self, idx):
        assert self.npatterns == 1, 'a scan was read to choose'
        return np.zeros((1, 2, 2)) if self.zero else np.ones((1, 2, 2))


@check('default dataset: diffraction, then unknown, real-space and spectrum maps; most patterns '
       'within a kind; empty single images passed over while another is left; scans not read')
def c_default_dataset():
    from pyemaps.readerbase import default_dataset
    zero, img, img2, scan = _Stub(1, zero=True), _Stub(1), _Stub(1), _Stub(9, zero=True)
    assert default_dataset([zero, scan]) is scan, 'the scan, unread'
    assert default_dataset([zero, img, img2]) is img, 'the first non-empty image'
    assert default_dataset([zero]) is zero, 'the only image, even empty'
    dp = _Stub(1, kind='diffraction')
    stem = _Stub(16, kind='real-space')
    smap = _Stub(1, kind='spectrum map')
    assert default_dataset([stem, dp]) is dp, 'a diffraction pattern before a STEM series'
    assert default_dataset([smap, stem, img]) is img, 'unknown before real-space and maps'
    assert default_dataset([smap, stem]) is stem, 'real-space before a map'
    assert default_dataset([smap, _Stub(1, zero=True, kind='real-space')]) is smap, \
        'a map before an empty image'
    assert default_dataset([smap]) is smap, 'a map when nothing else is left'


@check('image kinds from calibration units: reciprocal lengths and angles are diffraction, '
       'lengths are real-space, anything else unknown')
def c_unit_kinds():
    from pyemaps.readerbase import unit_kind, calibration_kind
    want = {'1/nm': 'diffraction', 'nm^-1': 'diffraction', '1/m': 'diffraction',
            '1/Å': 'diffraction', 'mrad': 'diffraction', 'n_m^-1': 'diffraction',
            'nm': 'real-space', 'm': 'real-space', 'Å': 'real-space', 'µm': 'real-space',
            'pm': 'real-space', '': 'unknown', None: 'unknown', 'counts': 'unknown',
            'frame': 'unknown'}
    wrong = {u: unit_kind(u) for u, k in want.items() if unit_kind(u) != k}
    assert not wrong, wrong
    assert calibration_kind([{'units': '1/nm'}, {'units': '1/nm'}]) == 'diffraction'
    assert calibration_kind([{'units': '1/nm'}, {'units': 'nm'}]) == 'unknown', 'mixed'
    assert calibration_kind([]) == 'unknown'


@check("the camera constant from a file's calibration: units, angles, binning, and None")
def c_camera_constant():
    from pyemaps import read_image
    from pyemaps.readerbase import camera_constant

    def cc(scale, units, kv=None, columns=None):
        return camera_constant([{'scale': scale, 'units': units},
                                {'scale': columns or scale, 'units': units}], kv)
    # 0.02 1/Å a pixel, so 50 pixels per 1/Å, in every unit
    same = {'1/Å': 0.02, 'Å^-1': 0.02, 'A^-1': 0.02, '1/nm': 0.2, 'nm^-1': 0.2, 'n_m^-1': 0.2,
            'nm-1': 0.2, '1/pm': 2e-4, '1/µm': 200, '1/m': 2e8, '1 / nm': 0.2}
    wrong = {u: cc(v, u) for u, v in same.items() if not np.isclose(cc(v, u) or 0, 50)}
    assert not wrong, wrong
    # the wavelength at 200 kV is 0.02508 Å: 1 mrad is 0.03987 1/Å
    for u, v in (('mrad', 1.0), ('rad', 1e-3), ('deg', np.degrees(1e-3))):
        assert np.isclose(cc(v, u, 200.0), 25.08, atol=0.005), (u, cc(v, u, 200.0))
    assert np.isclose(cc(-0.2, '1/nm'), 50), 'an axis the other way round'
    assert np.isclose(cc(0.2, '1/nm', columns=0.201), 49.876, atol=0.001), 'rows and columns'
    for args in ((1.0, 'mrad'), (1.0, ''), (1.0, None), (0.2, 'nm'), (0.0, '1/nm'), (np.nan, '1/nm'),
                 (0.2, '1/s'), (0.2, '1/nm', None, 0.21)):
        assert cc(*args) is None, args
    assert camera_constant([]) is None and camera_constant(None) is None
    # from a file, and binned: two pixels in one
    name = next(n for n in DM_GOOD if all(a.get('units') == '1/nm' for a in DM_MANIFEST[n]['axes']))
    img, half = read_image(DM / name), read_image(DM / name, binning=2)
    want = 10 / DM_MANIFEST[name]['axes'][0]['scale']
    assert np.isclose(camera_constant(img.axes), want), camera_constant(img.axes)
    assert np.isclose(camera_constant(half.axes), want / 2), camera_constant(half.axes)
    return f'{len(same)} ways to write 50 pixels per 1/Å; {name}: {want:.1f}'


@check('StackImage.from_file keeps the camera constant the file gives')
def c_from_calibration():
    from pyemaps import StackImage, expimage
    read = expimage.read_image

    def calibrated(path, **kw):
        img = read(path, **kw)
        for a in img.axes:
            a.update(scale=scale * a['scale'], units=units)
        img.metadata.update(metadata)
        return img
    scale, units, metadata = 0.2, '1/nm', {}
    fn = DATA / 'stem4d_scan.tif'
    assert StackImage.from_file(fn).camera_constant is None, 'a TIFF has none'
    expimage.read_image = calibrated
    try:
        assert np.isclose(StackImage.from_file(fn).camera_constant, 50), 'a scan'
        assert np.isclose(StackImage.from_file(DATA / 'al.tif').camera_constant, 50), 'one pattern'
        scale, units = 0.5, 'mrad'
        assert StackImage.from_file(fn).camera_constant is None, 'mrad without the voltage'
        metadata = {'high_voltage_kV': 200.0}
        got = StackImage.from_file(fn).camera_constant
        assert got is not None and np.isclose(got, 50.16, atol=0.01), f'mrad at 200 kV: {got}'
        # another file or another array in its place isn't calibrated by the first one
        one, scan = StackImage.from_file(DATA / 'al.tif'), StackImage.from_file(fn)
        assert one.camera_constant and scan.camera_constant
        one.data = np.zeros((100, 100), np.float32)
        scan.fname = str(DATA / 'other.im3')
        assert one.camera_constant is None and scan.camera_constant is None, 'a new source'
    finally:
        expimage.read_image = read
    assert StackImage.from_array(np.zeros((2, 100, 100))).camera_constant is None, 'an array'


@check('the direct beam in an average pattern: its center, or why it is refused')
def c_find_beam():
    from pyemaps.stackimg import _find_beam
    yy, xx = np.indices((130, 120)).astype(float)

    def spot(col, row, height, width=3.0):
        return height * np.exp(-((xx - col) ** 2 + (yy - row) ** 2) / (2 * width ** 2))
    rng = np.random.default_rng(5)
    around = sum(spot(57.3 + 30 * np.cos(t), 64.8 + 30 * np.sin(t), 40) for t in np.arange(6) * np.pi / 3)
    beam = 5 + spot(57.3, 64.8, 100) + around + rng.normal(0, 0.5, xx.shape)
    hot = beam.copy()
    hot[20, 100] = 300                          # one pixel, three times the beam's height
    disk = 5.0 + 100 * (np.hypot(xx - 61, yy - 70) < 9)
    worst = 0
    for name, img, center in (('a spot', beam, (57.3, 64.8)), ('a hot pixel', hot, (57.3, 64.8)),
                              ('a disk', disk, (61, 70))):
        col, row, radius = _find_beam(img)
        off = np.hypot(col - center[0], row - center[1])
        assert off < 0.1 and 3 < radius < 11, f'{name}: ({col:.2f}, {row:.2f}), radius {radius:.1f}'
        worst = max(worst, off)
    raises(ValueError, lambda: _find_beam(beam + spot(80, 40, 80)), 'bright spots at both', '(80, 40)')
    raises(ValueError, lambda: _find_beam(5 + spot(20, 64, 100)), 'far from the middle')
    raises(ValueError, lambda: _find_beam(5 + spot(57, 64, 100) + spot(64, 64, 70)), 'smeared')
    raises(ValueError, lambda: _find_beam(np.full((130, 120), 7.0)), 'flat')
    # a ring without its beam, whole and cut by a beam stop
    ring = 5 + 100 * np.exp(-(np.hypot(xx - 57.3, yy - 64.8) - 25) ** 2 / 18)
    raises(ValueError, lambda: _find_beam(ring), 'is a ring')
    raises(ValueError, lambda: _find_beam(np.where((np.abs(yy - 64) < 6) & (xx > 57), 5, ring)), 'is a ring')
    return f'off by at most {worst:.3f} pixels'


@check('the width of the diffraction spots is measured, or refused where none stand out')
def c_spot_width():
    from pyemaps.peakwidth import spot_width, search_sigma, TooFewSpots
    rng = np.random.default_rng(6)
    center = (75.3, 91.8)
    yy, xx = np.indices((190, 160)).astype(float)
    r = np.hypot(xx - center[0], yy - center[1])
    beam = 3000 / (1 + (r / 3) ** 2) ** 1.5             # its shoulder reaches the inner spots

    def patterns(half, count, shape='spot', spacing=26, n=12, beam=beam):
        # *n* square lattices of spots, each turned at random, *count* counts high at most
        out = []
        for turn in rng.uniform(0, np.pi, n):
            p = np.zeros_like(xx)
            for i in range(-4, 5):
                for j in range(-4, 5):
                    if i or j:
                        x, y = (spacing * (i * np.cos(turn) - j * np.sin(turn)),
                                spacing * (i * np.sin(turn) + j * np.cos(turn)))
                        d = np.hypot(xx - center[0] - x, yy - center[1] - y)
                        p += rng.uniform(0.3, 1) * (0.5 ** ((d / half) ** 2) if shape == 'spot'
                                                    else np.clip(half + 0.5 - d, 0, 1))
            out.append(rng.poisson(count * p + beam + 0.02 * count))
        return np.array(out, dtype=np.float32)
    said = []
    for half, count, shape, low, high in (
            (1.0, 300, 'spot', 0.95, 1.1), (2.0, 300, 'spot', 0.95, 1.1), (4.0, 300, 'spot', 0.9, 1.1),
            (4.0, 6, 'spot', 0.85, 1.1), (2.5, 5, 'spot', 0.8, 1.1), (1.2, 10, 'spot', 0.85, 1.15),
            (6.0, 300, 'spot', 0.85, 1.1), (5.0, 300, 'disk', 0.7, 1.0)):
        got, n = spot_width(patterns(half, count, shape), center, 10)
        assert low * half < got < high * half and 20 <= n <= 12 * 16, \
            f'{shape}s of half width {half}, {count} counts: {got:.2f}, from {n}'
        said.append(f'{got:.2f} for {half:g}')
    # one pattern of wide spots, each found once: that needs a larger box than the first
    y, x = np.indices((300, 280)).astype(float)
    wide = sum(300 * 0.5 ** (((x - 140 - 75 * np.cos(t)) ** 2 + (y - 150 - 75 * np.sin(t)) ** 2) / 100)
               for t in np.arange(6) * np.pi / 3)
    got, n = spot_width(rng.poisson(wide + 5)[None].astype(np.float32), (140, 150), 15)
    assert 9.5 < got < 10.5 and n == 6, f'spots of half width 10: {got:.2f}, from {n}'
    # faint ones on almost no background, where a smaller box finds single counts
    got, n = spot_width(patterns(4.0, 2, spacing=30, beam=beam / 1000), center, 15)
    assert 3.2 < got < 4.4, f'spots of half width 4, 2 counts: {got:.2f}, from {n}'
    # at 2 counts on the beam's tail, the few spots that stand out look narrower than they are
    faint = patterns(2.5, 2)
    raises(TooFewSpots, lambda: spot_width(faint, center, 10), 'out from the noise')
    # a few bright spots among many small, faint clumps, as detectors make them
    scan = []
    for _ in range(40):
        p = beam.copy()
        for half, count, k in ((3.0, 100, 2), (0.6, 12, 7)):
            for _ in range(k):
                t, d = rng.uniform(0, 2 * np.pi), rng.uniform(25, 65)
                p += count * 0.5 ** (((xx - center[0] - d * np.cos(t)) ** 2
                                      + (yy - center[1] - d * np.sin(t)) ** 2) / half ** 2)
        scan.append(rng.poisson(p))
    got, n = spot_width(np.array(scan, dtype=np.float32), center, 10)
    assert 2.6 < got < 3.2, f'spots of half width 3 among clumps: {got:.2f}, from {n}'
    # one pattern, and one with fewer spots than indexing needs
    got, n = spot_width(patterns(2.0, 300, n=1), center, 10)
    assert 1.7 < got < 2.3 and n >= 10, (got, n)

    def few(n):
        spots = sum(200 * 0.5 ** (((xx - 30 - 40 * k) ** 2 + (yy - 40) ** 2) / 4) for k in range(n))
        return rng.poisson(spots + beam + 4)[None].astype(np.float32)
    two = few(2)
    raises(TooFewSpots, lambda: spot_width(two, center, 10), 'only 2 stand out')
    # a wide, bright spot within rmin isn't measured
    inner = patterns(2.0, 300) + 3000 * 0.5 ** (((xx - 87) ** 2 + (yy - 92) ** 2) / 36)
    got, _ = spot_width(inner.astype(np.float32), center, 30)
    assert 1.8 < got < 2.2, f'with a wide spot within rmin: {got:.2f}'
    for name, level in (('noise', np.full_like(xx, 5)), ('the direct beam alone', beam + 5)):
        nothing = rng.poisson(level, (12,) + xx.shape).astype(np.float32)
        try:
            raises(TooFewSpots, lambda: spot_width(nothing, center, 10), 'out from the noise')
        except AssertionError as e:
            raise AssertionError(f'{name}: {e}') from e
    raises(TooFewSpots, lambda: spot_width(np.zeros((3, 190, 160)), center, 10), 'none stands out')
    # simulated patterns without noise: nothing but zeros between the spots
    clean = sum(0.5 ** (((xx - x) ** 2 + (yy - y) ** 2) / 9) for x in (45, 105) for y in (50, 80, 110))
    got, n = spot_width(np.where(clean > 1e-4, clean, 0)[None], center, 10)
    assert 2.8 < got < 3.2 and n == 6, f'without noise: {got:.2f}, from {n}'
    sigmas = [search_sigma(x) for x in (0.5, 1.2, 1.9, 2.5, 2.57, 3.23, 10)]
    assert sigmas == [2.0, 2.0, 2.5, 3.0, 3.0, 4.0, 11.0], sigmas
    return 'half widths, in pixels: ' + ', '.join(said)


@check("image_datasets lists an EMD file's images with kinds and titles, and the default")
def c_emd_image_datasets():
    from pyemaps import image_datasets
    ds = image_datasets(emd_file('velox_maps'))
    got = [(d['dataset'], d['title'], d['kind'], d['pattern_shape'], d['default']) for d in ds]
    assert got == [(0, 'Ta', 'spectrum map', (20, 30), False),
                   (1, 'Eu', 'spectrum map', (20, 30), False),
                   (2, None, 'real-space', (20, 30), False),
                   (3, 'Dy', 'spectrum map', (20, 30), False),
                   (4, 'DF-S', 'real-space', (20, 30), True),
                   (5, 'Ref DF-S', 'real-space', (32, 32), False)], got
    ds = image_datasets(emd_file('velox_series'))
    assert [(d['kind'], d['npatterns'], d['scan_shape'], d['default']) for d in ds] == \
        [('diffraction', 3, (3,), True), ('real-space', 1, (), False)], ds
    return 'velox_maps: no diffraction; velox_series: the diffraction series is the default'


@check('EMD files are closed after reading (can be deleted on Windows)')
def c_emd_closed(tmp):
    from pyemaps import read_image
    for name in ('velox_series', 'emd1_datacube'):
        fn = os.path.join(tmp, f'{name}.emd')
        shutil.copy(emd_file(name), fn)
        read_image(fn, scan_roi=(0, 1) if name == 'velox_series' else None)
        os.remove(fn)


MISSING_H5PY = """
import sys
sys.modules['h5py'] = None
from pyemaps import read_image
try:
    read_image({path!r})
except ImportError as e:
    print('IMPORTERROR', e)
"""


@check('without h5py, reading an EMD file says how to install it; TIFF still works')
def c_emd_missing():
    import subprocess
    code = MISSING_H5PY.format(path=str(emd_file('emd1_datacube')))
    code += f"\nprint('TIFF', read_image({str(DATA / 'al.tif')!r}).pattern_shape)\n"
    p = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
    line = next((l for l in p.stdout.splitlines() if l.startswith('IMPORTERROR')), '')
    assert 'pyemaps[emd]' in line, line or p.stderr.strip().splitlines()[-1:]
    assert 'TIFF (200, 200)' in p.stdout, p.stdout + p.stderr
    return line[12:]


def have_h5py():
    try:
        import h5py  # noqa: F401
        return True
    except ImportError:
        return False


# ------------------------------------------------------------------ StackImage (full builds)

def stackimage():
    try:
        from pyemaps import StackImage, E_FILE  # noqa: F401
    except ImportError:
        return None
    return StackImage


@check('image_datasets: one entry for TIFF and small-header files; a DM file with its '
       'default; a missing file')
def c_image_datasets(tmp):
    from pyemaps import image_datasets, write_im3
    (d,) = image_datasets(DATA / 'al.tif')
    assert d['kind'] == 'unknown' and d['default'] and d['npatterns'] == 1, d
    fn = os.path.join(tmp, 'ds.im3')
    write_im3(fn, np.arange(3 * 4 * 5, dtype=np.int16).reshape(3, 4, 5))
    (d,) = image_datasets(fn)
    assert d['npatterns'] == 3 and d['pattern_shape'] == (4, 5) and d['default'], d
    ds = image_datasets(HERE / 'dmdata' / 'stack_4dstem.dm4')
    assert [x['default'] for x in ds].count(True) == 1, ds
    raises(FileNotFoundError, lambda: image_datasets(os.path.join(tmp, 'none.dm4')), 'not found')
    return f"stack_4dstem.dm4: {[(x['kind'], x['npatterns']) for x in ds]}"


@check("StackImage.from_file warns when the image read isn't diffraction patterns, and says "
       'which dataset is; no warning for diffraction patterns or images of unknown kind')
def c_from_not_diffraction():
    import warnings
    from pyemaps import StackImage
    from pyemaps.errors import XDPImageError

    def warned(*args, **kw):
        # The EMD test images are smaller than the 4D-STEM features take, so from_file then
        # refuses them; the warning comes first, so a user learns what the image is.
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter('always')
            try:
                StackImage.from_file(*args, **kw)
            except XDPImageError as e:
                assert 'per side' in str(e), e
        return [str(x.message) for x in w if issubclass(x.category, UserWarning)]
    w = warned(str(emd_file('velox_maps')))
    assert len(w) == 1 and '(DF-S) is a real-space image' in w[0] and 'no diffraction' in w[0], w
    w = warned(str(emd_file('velox_maps')), dataset='Eu')
    assert len(w) == 1 and 'map computed from a spectrum image' in w[0], w
    w = warned(str(emd_file('velox_series')), dataset=1)
    assert len(w) == 1 and 'dataset=0' in w[0], w
    assert warned(str(emd_file('velox_series'))) == [], 'diffraction: no warning'
    assert warned(str(DATA / 'al.tif')) == [], 'unknown kind: no warning'
    return w[0]


@check('StackImage.from_file: a single pattern becomes a numpy image')
def c_from_single():
    from pyemaps import StackImage, E_NPY
    fn = str(DATA / 'al.tif')
    si = StackImage.from_file(fn)
    assert si.nformat == E_NPY and si.scan_shape == () and si.source == fn
    assert np.array_equal(si.data, EXPECTED['al'][0])


@check('StackImage.from_file: a scan is held in memory, or in a temporary file removed after')
def c_from_scan(tmp):
    from pyemaps import StackImage, E_SH, write_im3, stackimg
    expected = EXPECTED['stem4d_scan']
    if not stackimg._memory_scans():
        # emaps 2.11 and earlier: every scan goes through a temporary .im3
        si = StackImage.from_file(DATA / 'stem4d_scan.tif')
        assert si.nformat == E_SH and si.scan_shape == (6, 5), (si.nformat, si.scan_shape)
        ref = os.path.join(tmp, 'ref.im3')
        write_im3(ref, expected)
        tmpfile = si.fname
        assert Path(tmpfile).read_bytes() == Path(ref).read_bytes(), 'temporary .im3 differs'
        assert si._scan_width(0) == 5 and si._scan_width(6) == 6, 'scan width default'
        del si
        gc.collect()
        assert not os.path.exists(tmpfile), 'temporary .im3 not removed'
        return 'emaps 2.11 or earlier: a byte-exact temporary .im3, removed after'
    si = StackImage.from_file(DATA / 'stem4d_scan.tif')
    assert si.nformat == E_SH and si.scan_shape == (6, 5), (si.nformat, si.scan_shape)
    assert getattr(si, '_stack_file', None) is None, 'a small scan went to a file'
    assert np.array_equal(si._stack, expected) and si._stack.dtype == expected.dtype, \
        'scan in memory differs'
    assert si._scan_width(0) == 5 and si._scan_width(6) == 6, 'scan width default'
    si = StackImage.from_file(DATA / 'stem4d_scan.tif', in_memory=False)
    tmpfile = si._stack_file
    assert tmpfile and os.path.exists(tmpfile), 'in_memory=False: no temporary file'
    assert np.array_equal(si._stack, expected), 'scan in the temporary file differs'
    del si
    gc.collect()
    assert not os.path.exists(tmpfile), 'temporary file not removed'
    return 'in memory, exactly; with in_memory=False, in a temporary file, removed after'


@check('StackImage.from_file: oversized patterns ask for binning, too many for scan_roi')
def c_from_limits(tmp):
    from pyemaps import StackImage, XDPImageError, stackimg, write_im3
    big = os.path.join(tmp, 'big.im3')
    write_im3(big, np.zeros((530, 600), np.int16))
    raises(XDPImageError, lambda: StackImage.from_file(big), 'binning=2')
    si = StackImage.from_file(big, binning=2)
    assert si.data.shape == (265, 300), si.data.shape
    raises(XDPImageError, lambda: StackImage.from_file(DATA / 'stack_i2.tif'), '100 to 512')

    # one more than the limit: 5000 with emaps 2.11 and earlier, 1,048,576 after
    n = stackimg.MAX_IMAGESTACK + 1
    class Many:
        source, pattern_shape, npatterns, scan_shape = 'scan.tif', (256, 256), n, (1, n)
    raises(XDPImageError, lambda: stackimg._check_stem4d_size(Many()),
           'scan_roi=(row, column, rows, columns)')


@check('convertImage(E_FILE) writes every pattern of a TIFF to a byte-exact .im3')
def c_convert(tmp):
    from pyemaps import StackImage, E_FILE, write_im3
    fn = os.path.join(tmp, 'scan.tif')
    shutil.copy(DATA / 'stem4d_scan.tif', fn)
    out = StackImage.convertImage(fn, nformat=E_FILE)
    ref = os.path.join(tmp, 'scan_ref.im3')
    write_im3(ref, EXPECTED['stem4d_scan'])
    assert out == os.path.join(tmp, 'sh_converted', 'scan.im3'), out
    assert Path(out).read_bytes() == Path(ref).read_bytes(), 'converted file differs'


def main():
    print(f'Python {sys.version.split()[0]}, numpy {np.__version__}')
    with tempfile.TemporaryDirectory() as tmp:
        c_good()
        c_bad()
        c_truncated(tmp)
        c_metadata()
        c_binning()
        c_roi()
        c_errors(tmp)
        c_closed(tmp)
        c_im3(tmp)
        c_alimg()
        c_readers()
        c_dm_good()
        c_dm_bad(tmp)
        c_dm_cube_units(tmp)
        c_dm_options(tmp)
        c_img_good()
        c_img_bad(tmp)
        c_png16(tmp)
        c_npy_cut(tmp)
        c_img_options(tmp)
        c_default_dataset()
        c_unit_kinds()
        c_camera_constant()
        c_spot_width()
        c_image_datasets(tmp)
        if have_h5py():
            c_emd_good()
            c_emd_bad()
            c_emd_velox_orientation()
            c_emd_options()
            c_emd_velox_titles()
            c_emd_image_datasets()
            c_emd_closed(tmp)
            c_emd_missing()
        else:
            RESULTS.append(('EMD checks', None, 'skipped: h5py not installed '
                            '(pip install "pyemaps[emd]"; no Windows wheels for Python 3.15 yet)'))
        if stackimage() is not None:
            c_from_calibration()
            c_find_beam()
            c_from_single()
            c_from_scan(tmp)
            c_from_limits(tmp)
            c_convert(tmp)
            if have_h5py():
                c_from_not_diffraction()
        else:
            RESULTS.append(('StackImage checks', None, 'skipped: free build, no StackImage'))
        gc.collect()

    for name, ok, msg in RESULTS:
        tag = 'PASS' if ok else 'SKIP' if ok is None else 'FAIL'
        print(f'{tag}  {name}: {msg}')
    failed = [r for r in RESULTS if r[1] is False]
    skipped = [r for r in RESULTS if r[1] is None]
    if failed:
        print(f'------ Image reading checks FAILED: {len(failed)} of {len(RESULTS)} ------')
        return 1
    print(f'++++++ Image reading checks SUCCEEDED: {len(RESULTS) - len(skipped)} checks, '
          f'{len(skipped)} skipped ++++++')
    return 0


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    os.environ.setdefault('MPLBACKEND', 'Agg')
    sys.exit(main())
