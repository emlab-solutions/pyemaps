# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
Check pyemaps -cp, which copies the sample scripts and the notebooks into the current folder.

Each case runs the installed pyemaps command in a fresh temporary folder and checks what lands
where:

- pyemaps -cp copies both sets, -cp samples and -cp notebooks one each, the samples in their
  folders (kinematic, dynamic, ...);
- the notebooks are copied without their outputs;
- copying again asks before it replaces the files that differ from this version's: y, or no
  answer at all, replaces them, n keeps them, and the files that are the same are left alone;
- files that aren't this version's, such as an earlier version's samples, are listed and kept;
- answering n to the first question copies nothing, and an unknown choice is an error.

Run it after installing the pyEMAPS wheel, as test/ci_sanity.py does:

    python run_copy.py

Exits with status 1 if any case fails. The wheel's build takes the notebooks' outputs out, so
that case is skipped when pyemaps is imported from its source folder.
"""
import json
import os
import subprocess
import sys
import tempfile

from importlib.util import find_spec

PKG_DIR = os.path.dirname(find_spec('pyemaps').origin)
FROM_SOURCE = os.path.isfile(os.path.join(PKG_DIR, 'setup.py'))


def files_in(folder):
    """The files in *folder* and its subfolders, as sorted paths relative to it."""
    return sorted(os.path.relpath(os.path.join(root, f), folder)
                  for root, _, names in os.walk(folder) for f in names
                  if os.path.basename(root) != '__pycache__')


# si_pyemaps.py is the sample that pyemaps -s runs; it isn't copied
SAMPLES = [f for f in files_in(os.path.join(PKG_DIR, 'samples')) if f != 'si_pyemaps.py']
NOTEBOOKS = files_in(os.path.join(PKG_DIR, 'notebooks'))

# a sample in a folder, and a notebook, for the cases that edit files
SAMPLE = os.path.join('kinematic', 'si_dif.py')
NOTEBOOK = 'si_dif.ipynb'

FOLDERS = {'samples': ('pyemaps_samples', SAMPLES),
           'notebooks': ('pyemaps_notebooks', NOTEBOOKS)}


def run_copy(work, args, answers='y'):
    """
    Run pyemaps -cp *args* in *work* and return (status, output). Each letter of *answers*
    answers one question; the input then ends, which takes the default answer, yes.
    """
    p = subprocess.run([sys.executable, '-m', 'pyemaps', '-cp', *args], cwd=work,
                       input=''.join(a + '\n' for a in answers), capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def check_copied(work, wanted):
    """Problems with the folders in *work*, when the sets in *wanted* should have been copied."""
    problems = []
    for name, (folder, files) in FOLDERS.items():
        path = os.path.join(work, folder)
        if name not in wanted:
            if os.path.exists(path):
                problems.append(f'{folder} was created')
            continue
        got = files_in(path)
        missing, extra = sorted(set(files) - set(got)), sorted(set(got) - set(files))
        if missing:
            problems.append(f'{folder} is missing {missing}')
        if extra:
            problems.append(f'{folder} also has {extra}')
    return problems


def case_copy(args, wanted):
    with tempfile.TemporaryDirectory() as work:
        status, out = run_copy(work, args)
        problems = [f'exit status {status}'] if status else []
        return problems + check_copied(work, wanted), out


def case_no_outputs():
    with tempfile.TemporaryDirectory() as work:
        status, out = run_copy(work, ['notebooks'])
        problems = [f'exit status {status}'] if status else []
        folder = os.path.join(work, 'pyemaps_notebooks')
        copied = [f for f in files_in(folder) if f.endswith('.ipynb')]
        if not copied:
            problems.append('no notebook was copied')
        for f in copied:
            with open(os.path.join(folder, f), encoding='utf-8') as fp:
                nb = json.load(fp)
            if any(c.get('outputs') for c in nb['cells'] if c['cell_type'] == 'code'):
                problems.append(f'{f} has outputs')
        return problems, out


def read(path):
    with open(path, 'rb') as fp:
        return fp.read()


def case_again(answers, replaced):
    """
    Copy both sets, edit one file of each, and copy again with *answers*: the first is for the
    copy, the others for replacing each set's edited file. *replaced* says whether the edited
    files should be this version's again.
    """
    with tempfile.TemporaryDirectory() as work:
        run_copy(work, [])
        edited = [(os.path.join(work, 'pyemaps_samples', SAMPLE),
                   os.path.join(PKG_DIR, 'samples', SAMPLE)),
                  (os.path.join(work, 'pyemaps_notebooks', NOTEBOOK),
                   os.path.join(PKG_DIR, 'notebooks', NOTEBOOK))]
        for path, _ in edited:
            with open(path, 'ab') as fp:
                fp.write(b'\nedited')

        status, out = run_copy(work, [], answers)
        problems = [f'exit status {status}'] if status else []
        for path, original in edited:
            name = os.path.basename(path)
            if replaced and read(path) != read(original):
                problems.append(f'{name} was not replaced')
            if not replaced and not read(path).endswith(b'\nedited'):
                problems.append(f'{name} was overwritten')

        # each set asks about its edited file, says what it did with it, and leaves the rest
        did = 'Copied 1 file into' if replaced else 'Kept your file: '
        for text in ('1 file in ', 'Replacing it loses any changes', did):
            if out.count(text) != 2:
                problems.append(f'{text!r} is printed {out.count(text)} times, expected 2')
        for files in (SAMPLES, NOTEBOOKS):
            text = f'{len(files) - 1} files were there already'
            if text not in out:
                problems.append(f'{text!r} is not printed')
        return problems + check_copied(work, ('samples', 'notebooks')), out


def case_other_files():
    """Before 2.14.0 the samples were copied without folders: those copies are left alone."""
    with tempfile.TemporaryDirectory() as work:
        old = os.path.join(work, 'pyemaps_samples', 'si_dif.py')
        os.makedirs(os.path.dirname(old))
        with open(old, 'wb') as fp:
            fp.write(b'an earlier version')
        status, out = run_copy(work, ['samples'])
        problems = [f'exit status {status}'] if status else []
        if not os.path.exists(old) or read(old) != b'an earlier version':
            problems.append('the earlier version\'s si_dif.py was changed')
        if 'left alone: si_dif.py.' not in out:
            problems.append('the earlier version\'s si_dif.py is not listed')
        if not os.path.exists(os.path.join(work, 'pyemaps_samples', SAMPLE)):
            problems.append(f'{SAMPLE} was not copied')
        return problems, out


def case_declined():
    with tempfile.TemporaryDirectory() as work:
        status, out = run_copy(work, [], answers='n')
        problems = [] if status == 1 else [f'exit status {status}, expected 1']
        return problems + check_copied(work, ()), out


def case_unknown():
    with tempfile.TemporaryDirectory() as work:
        status, out = run_copy(work, ['examples'])
        problems = [] if status == 2 else [f'exit status {status}, expected 2']
        return problems + check_copied(work, ()), out


def case_old_name():
    with tempfile.TemporaryDirectory() as work:
        p = subprocess.run([sys.executable, '-m', 'pyemaps', '--copysamples', 'samples'],
                           cwd=work, input='y\n', capture_output=True, text=True)
        problems = [f'exit status {p.returncode}'] if p.returncode else []
        return problems + check_copied(work, ('samples',)), p.stdout + p.stderr


CASES = [
    ('pyemaps -cp copies both', lambda: case_copy([], ('samples', 'notebooks'))),
    ('pyemaps -cp samples', lambda: case_copy(['samples'], ('samples',))),
    ('pyemaps -cp notebooks', lambda: case_copy(['notebooks'], ('notebooks',))),
    ('notebooks have no outputs', case_no_outputs),
    ('copying again, answering y, replaces edited files', lambda: case_again('yyy', True)),
    ('copying again without an answer replaces them too', lambda: case_again('', True)),
    ('copying again, answering n, keeps edited files', lambda: case_again('ynn', False)),
    ('an earlier version\'s files are left alone', case_other_files),
    ('answering n copies nothing', case_declined),
    ('an unknown choice is an error', case_unknown),
    ('--copysamples still works', case_old_name),
]


def main():
    if not NOTEBOOKS:
        print('FAILED  the installed pyEMAPS has no notebooks')
        sys.exit(1)

    failed = skipped = 0
    for name, case in CASES:
        if FROM_SOURCE and case is case_no_outputs:
            print(f'SKIPPED {name}: pyemaps is imported from its source folder, {PKG_DIR}')
            skipped += 1
            continue
        try:
            problems, out = case()
        except OSError as e:        # such as a file that should have been copied
            problems, out = [f'{type(e).__name__}: {e}'], ''
        print(f'{"FAILED" if problems else "PASSED"}  {name}')
        for p in problems:
            print(f'        {p}')
        if out and problems:
            print('        output:')
            for line in out.splitlines():
                print('          ' + line)
        failed += bool(problems)

    print(f'{len(CASES) - failed - skipped} of {len(CASES)} cases passed'
          + (f', {skipped} skipped' if skipped else ''))
    if failed:
        sys.exit(1)
    print('Copy checks SUCCEEDED')


if __name__ == '__main__':
    main()
