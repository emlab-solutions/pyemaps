# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Sanity tests for CI: run the samples, features and unit test suites with -bc (compare
with the stored baselines) and fail if any of them fails.

    python test/ci_sanity.py          # from the pyemaps folder, with pyemaps installed

The suites print each baseline mismatch and exit with status 1 if there was one. This
script checks their output too, so a check that stops running is caught as well. A suite
passes when it exits 0, prints none of the failure messages, and prints the expected
number of success lines. Each suite's
output is saved to sanity-logs/<suite>.log.

The performance test isn't run: its timings depend on the machine, so it means
nothing on a shared CI runner. Run it locally (performance/run_perf_test.py -r all).
The stem4d checks (run_stem4d.py) need an activated license, so they aren't run here.
The image reading checks (run_expimage.py) need no license and no other package.
The probe checks (run_probe.py) need no license; they're skipped with an emaps that has no
probe module. The Bloch memory and long-run checks (run_bloch_resources.py) fake the free
memory, so they behave the same on any runner. The assistant checks (run_assistant.py) need no
model; without a license their 4D-STEM checks are skipped, and without the assistant extra the
prompt's.
'''
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOGS = Path.cwd() / 'sanity-logs'

# suite name, script, success-line pattern, number of success lines a full pass prints
SUITES = [
    ('samples', 'run_samples.py', r'Baseline match SUCCEEDED', 8),
    ('features', 'run_features.py', r'Baseline comparison SUCCEEDED \+\+\+', 8),
    ('unittests', 'run_unittests.py', r'Unit tests SUCCEEDED', 1),
    ('im3 header', 'regression/run_im3_header.py', r'(?m)^OK$', 1),
    ('output names', 'regression/run_output_names.py', r'(?m)^OK$', 1),
    ('switching', 'run_crystal_switch.py', r'Crystal switching checks SUCCEEDED', 1),
    ('occupancy', 'regression/run_occupancy.py', r'(?m)^OK$', 1),
    ('displacements', 'regression/run_displacements.py', r'(?m)^OK$', 1),
    ('crystal reload', 'regression/run_crystal_reload.py', r'(?m)^OK$', 1),
    ('images', 'run_expimage.py', r'Image reading checks SUCCEEDED', 1),
    ('cif', 'regression/run_cifreader.py', r'CIF reader checks SUCCEEDED', 1),
    ('orientmap', 'run_orientmap.py', r'Orientation map checks SUCCEEDED', 1),
    ('powder inputs', 'regression/run_powder_inputs.py', r'(?m)^OK$', 1),
    ('cell and mxtal inputs', 'regression/run_cell_mxtal_inputs.py', r'(?m)^OK$', 1),
    ('stereo axis', 'regression/run_stereo_axis.py', r'(?m)^OK$', 1),
    ('horizontal axis', 'regression/run_horizontal_axis.py', r'(?m)^OK$', 1),
    ('whole numbers', 'regression/run_whole_numbers.py', r'(?m)^OK$', 1),
    ('bloch image lists', 'regression/run_bloch_robustness.py', r'(?m)^OK$', 1),
    ('bloch session', 'regression/run_bloch_session.py', r'(?m)^OK$', 1),
    ('bloch inputs', 'regression/run_bloch_inputs.py', r'(?m)^OK$', 1),
    ('lists and points', 'regression/run_lists_points.py', r'(?m)^OK$', 1),
    ('controls values', 'regression/run_controls_values.py', r'(?m)^OK$', 1),
    ('crystal data', 'regression/run_crystal_data.py', r'(?m)^OK$', 1),
    ('scan cleanup', 'regression/run_scan_cleanup.py', r'(?m)^OK$', 1),
    # OK (skipped=1) with an emaps that doesn't yet say when a run is over the beam limit
    ('size limits', 'regression/run_size_limits.py', r'(?m)^OK( \(skipped=1\))?$', 1),
    ('bloch resources', 'run_bloch_resources.py', r'Bloch resource checks SUCCEEDED', 1),
    ('license messages', 'run_license_messages.py', r'License message checks SUCCEEDED', 1),
    ('copy', 'run_copy.py', r'Copy checks SUCCEEDED', 1),
    # SKIPPED with an emaps that has no probe module (before emaps' first release with it)
    ('probe', 'run_probe.py', r'Probe checks (SUCCEEDED|SKIPPED)', 1),
    # no model needed; the 4D-STEM checks are skipped without a license
    ('assistant', 'run_assistant.py', r'Assistant checks SUCCEEDED', 1),
]
FAILURE = re.compile(r'FAILED|There are failures|does not compare with baseline|'
                     r'Failed to load|test failed|Traceback', re.IGNORECASE)


def run_suite(name, script, ok_pattern, expected):
    print(f'::group::{name}', flush=True)
    proc = subprocess.run([sys.executable, str(HERE / script), '-bc', 'all'],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    out = proc.stdout + proc.stderr
    (LOGS / f'{name}.log').write_text(out, encoding='utf-8')
    print(out, flush=True)
    print('::endgroup::', flush=True)

    problems = []
    if proc.returncode != 0:
        problems.append(f'exited with status {proc.returncode}')
    failures = [l.strip() for l in out.splitlines() if FAILURE.search(l)]
    if failures:
        problems.append(f'{len(failures)} failure line(s), first: {failures[0][:160]}')
    found = len(re.findall(ok_pattern, out))
    if found != expected:
        problems.append(f'{found} of {expected} expected success lines')
    return problems


def main():
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    os.environ.setdefault('MPLBACKEND', 'Agg')
    LOGS.mkdir(exist_ok=True)

    results = [(name, run_suite(name, script, ok, n)) for name, script, ok, n in SUITES]

    print('\n------------------ sanity test summary ------------------')
    for name, problems in results:
        print(f'{name:10s} {"PASS" if not problems else "FAIL: " + "; ".join(problems)}')
    failed = [name for name, problems in results if problems]
    if failed:
        for name in failed:
            print(f'::error title=Sanity tests::{name} failed, see sanity-logs/{name}.log')
        return 1
    print('All sanity suites passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
