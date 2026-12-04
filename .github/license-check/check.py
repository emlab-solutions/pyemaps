# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.
'''
License check of pyEMAPS, which is GPL-3.0-or-later with an exception for emaps.

    python .github/license-check/check.py headers   # every file carries the license header
    python .github/license-check/check.py deps      # every dependency is GPL-compatible

headers: every tracked .py file, and each script in policy.toml's "scripts", must begin
(within its first lines) with the license header of license-exception.txt's templates, and
each notebook's first cell must give the same license. No file may carry another license or
someone else's copyright, unless policy.toml accepts it with a reason.

deps: pip resolves pyEMAPS with all its extras, without installing anything, and every
package it would install must be under a license compatible with the GPL v3, or be accepted
in policy.toml with a reason (emaps, under the exception, and NVIDIA's packages, which only
emaps loads). A package whose license metadata changed since it was accepted fails too.

The license-check workflow runs both on each pull request, after each push to main and
weekly. Exits 0 if everything passes, 1 if not, 2 if it couldn't run.
'''
import argparse
import fnmatch
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
POLICY = HERE / 'policy.toml'

HEADER_LINES = 15                 # the header must start within a file's first lines
HEADER = [                        # (pattern, what it is, for the report)
    (re.compile(r'This (file|notebook) is part of pyEMAPS\.'), '"This file is part of pyEMAPS."'),
    (re.compile(r'Copyright \(C\) 20\d\d(-20\d\d)? EMLab Solutions, Inc\.'),
     '"Copyright (C) <years> EMLab Solutions, Inc."'),
    (re.compile(r'SPDX-License-Identifier: GPL-3\.0-or-later'),
     '"SPDX-License-Identifier: GPL-3.0-or-later"'),
    (re.compile(r'license-exception\.txt'), 'the pointer to license-exception.txt'),
]
# Another license, or someone else's copyright, anywhere in a file.
SPDX_LINE = re.compile(r'SPDX-License-Identifier:\s*([A-Za-z0-9.+\-]+)')
COPYRIGHT_LINE = re.compile(r'(Copyright\s*(\(c\)|©|\d{4})|©\s*\d{4})', re.I)


def tracked():
    out = subprocess.run(['git', 'ls-files'], cwd=ROOT, check=True, capture_output=True,
                         text=True).stdout
    return [f for f in out.splitlines() if f]


def accepted_here(policy, path, text):
    '''The accepted entry for a finding in a file, or None.'''
    for a in policy.get('accepted_text', []):
        if fnmatch.fnmatchcase(path, a['path']) and a['text'] in text:
            return a
    return None


def check_headers(policy, lines):
    files = tracked()
    scripts = set(policy.get('scripts', []))
    skip = policy.get('skip', [])
    todo = [f for f in files if (f.endswith(('.py', '.ipynb')) or f in scripts)
            and not any(fnmatch.fnmatchcase(f, s['path']) for s in skip)]
    for s in scripts:
        if s not in files:
            lines.append(f'   FAIL  {s}: in policy.toml "scripts" but not tracked')
    failures = 0
    for f in sorted(todo):
        text = (ROOT / f).read_text(encoding='utf-8', errors='replace')
        if f.endswith('.ipynb'):
            try:
                cells = json.loads(text).get('cells', [])
            except ValueError as e:
                lines.append(f'   FAIL  {f}: not a valid notebook ({e})')
                failures += 1
                continue
            head = ''.join(cells[0]['source']) if cells else ''
            missing = [w for p, w in HEADER if not p.search(' '.join(head.split()))]
            where = 'its first cell'
        else:
            head = '\n'.join(text.splitlines()[:HEADER_LINES])
            missing = [w for p, w in HEADER if not p.search(head)]
            where = f'its first {HEADER_LINES} lines'
        if missing:
            lines.append(f'   FAIL  {f}: no license header in {where} (missing: '
                         + ', '.join(missing) + ')')
            failures += 1
        for n, line in enumerate(text.splitlines(), 1):
            m = SPDX_LINE.search(line)
            other = (m and m.group(1) != 'GPL-3.0-or-later') or \
                (COPYRIGHT_LINE.search(line) and 'EMLab Solutions' not in line)
            if not other:
                continue
            a = accepted_here(policy, f, line)
            shown = ' '.join(line.split())[:140]
            if a:
                lines.append(f'   ok    {f}:{n}  "{shown}"  (accepted: {a["reason"]})')
            else:
                lines.append(f'   FAIL  {f}:{n}: another license or copyright: "{shown}"')
                failures += 1
    lines.append(f'   {len(todo)} files checked')
    return failures


# ---------------------------------------------------------------- dependencies

CLASSIFIERS = {
    'MIT License': 'MIT',
    'Apache Software License': 'Apache-2.0',
    'Python Software Foundation License': 'PSF-2.0',
    'ISC License (ISCL)': 'ISC',
    'Mozilla Public License 2.0 (MPL 2.0)': 'MPL-2.0',
    'GNU General Public License v3 (GPLv3)': 'GPL-3.0-only',
    'GNU General Public License v3 or later (GPLv3+)': 'GPL-3.0-or-later',
    'GNU Lesser General Public License v3 (LGPLv3)': 'LGPL-3.0-only',
    'GNU Lesser General Public License v3 or later (LGPLv3+)': 'LGPL-3.0-or-later',
    'zlib/libpng License': 'Zlib',
    'The Unlicense (Unlicense)': 'Unlicense',
    # Not SPDX licenses: "BSD License" may be BSD-4-Clause, which isn't GPL-compatible, and the
    # rest say nothing. A package declaring only these needs a [[package]] entry.
}
TOKEN = re.compile(r'\(|\)|\bAND\b|\bOR\b|\bWITH\b|[A-Za-z0-9.+\-:]+')


def declared(meta):
    '''The license a package declares: its License-Expression, else a License field that is a
    plain SPDX id, else its license classifiers. Returns (expression or None, what it said).'''
    expr = (meta.get('license_expression') or '').strip()
    if expr:
        return expr, f'License-Expression: {expr}'
    field = (meta.get('license') or '').strip()
    if field and re.fullmatch(r'[A-Za-z0-9.+\-]+( (AND|OR) [A-Za-z0-9.+\-]+)*', field):
        return field, f'License: {field}'
    cls = [c.split(' :: ')[-1] for c in meta.get('classifier', []) if c.startswith('License ::')]
    said = ('License classifiers: ' + '; '.join(cls)) if cls else \
           (f'License: {field.splitlines()[0][:60]}' if field else 'no license metadata')
    known = [CLASSIFIERS[c] for c in cls if c in CLASSIFIERS]
    if cls and len(known) == len(cls):
        return ' OR '.join(known), said
    return None, said


def allowed(expr, ok):
    '''Whether an SPDX expression is satisfied by the licenses in ok: AND needs all its parts,
    OR any one. "X WITH exception" counts as X.'''
    tokens = TOKEN.findall(expr)
    pos = 0

    def term():
        nonlocal pos
        if tokens[pos] == '(':
            pos += 1
            v = disj()
            pos += 1                              # ')'
        else:
            v = tokens[pos] in ok
            pos += 1
        if pos < len(tokens) and tokens[pos] == 'WITH':
            pos += 2
        return v

    def conj():
        nonlocal pos
        v = term()
        while pos < len(tokens) and tokens[pos] == 'AND':
            pos += 1
            v = term() and v
        return v

    def disj():
        nonlocal pos
        v = conj()
        while pos < len(tokens) and tokens[pos] == 'OR':
            pos += 1
            v = conj() or v
        return v

    try:
        return disj() and pos == len(tokens)
    except IndexError:
        return False


def resolve(extras, report):
    '''Have pip resolve pyEMAPS with its extras, installing nothing; return its report.'''
    cmd = [sys.executable, '-m', 'pip', 'install', '--dry-run', '--ignore-installed', '--quiet',
           '--report', str(report), f'.[{",".join(extras)}]']
    # setup.py reads __version__.py, which build_pyemaps writes and a fresh checkout lacks. The
    # version doesn't matter here, so a placeholder stands in for it while pip runs.
    version_file = ROOT / '__version__.py'
    placeholder = not version_file.exists()
    if placeholder:
        version_file.write_text('__version__ = "0.0.0.dev0"\n', encoding='utf-8')
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    finally:
        if placeholder:
            version_file.unlink()
    if r.returncode != 0:
        print(r.stdout + r.stderr, file=sys.stderr)
        print('license check: pip could not resolve the dependencies', file=sys.stderr)
        sys.exit(2)
    return json.loads(Path(report).read_text(encoding='utf-8'))


def check_deps(policy, lines):
    ok = set(policy['compatible'])
    packages = {p['name'].lower(): p for p in policy.get('package', [])}
    with tempfile.TemporaryDirectory(prefix='license_check_') as tmp:
        report = resolve(policy.get('extras', []), Path(tmp) / 'report.json')
    failures = 0
    seen = set()
    for item in report['install']:
        meta = item['metadata']
        name, version = meta['name'], meta['version']
        if item.get('requested'):
            continue                                 # pyEMAPS itself
        key = re.sub(r'[-_.]+', '-', name).lower()
        seen.add(key)
        expr, said = declared(meta)
        entry = packages.get(key)
        label = f'{name} {version}'
        if entry:
            if entry.get('metadata') and entry['metadata'] != said:
                lines.append(f'   FAIL  {label}: its license metadata changed to "{said}" since '
                             f'policy.toml accepted "{entry["metadata"]}"; check its license again')
                failures += 1
            else:
                lines.append(f'   ok    {label}  {entry["license"]}  (policy: {entry["reason"]})')
            continue
        if expr is None:
            lines.append(f'   FAIL  {label}: no SPDX license in its metadata ({said}); find its '
                         'license and add a [[package]] entry to policy.toml')
            failures += 1
        elif allowed(expr, ok):
            lines.append(f'   ok    {label}  {expr}')
        else:
            lines.append(f'   FAIL  {label}: {expr} is not on the GPL-compatible list ({said})')
            failures += 1
    for key, entry in sorted(packages.items()):
        if key not in seen:
            lines.append(f'   note  [[package]] {entry["name"]} is no longer a dependency '
                         '(on this Python; remove it from policy.toml if no Python needs it)')
    lines.append(f'   {len(seen)} dependencies, with extras {", ".join(policy.get("extras", []))}, '
                 f'on Python {sys.version_info.major}.{sys.version_info.minor}')
    return failures


def main():
    ap = argparse.ArgumentParser(description='License check of pyEMAPS')
    ap.add_argument('what', choices=['headers', 'deps', 'all'])
    ap.add_argument('--report', default=str(ROOT / 'license-check-report.txt'))
    ap.add_argument('--policy', default=str(POLICY), help='another policy file (for testing)')
    args = ap.parse_args()
    with open(args.policy, 'rb') as f:
        policy = tomllib.load(f)
    lines, failures = [f'License check of pyEMAPS: {args.what}'], 0
    if args.what in ('headers', 'all'):
        lines += ['', '== license headers']
        failures += check_headers(policy, lines)
    if args.what in ('deps', 'all'):
        lines += ['', '== dependencies (pip install --dry-run, all extras)']
        failures += check_deps(policy, lines)
    lines.append('')
    lines.append(f'FAILED: {failures} problem(s); see FAIL above' if failures else
                 'PASSED')
    out = '\n'.join(lines) + '\n'
    sys.stdout.write(out)
    Path(args.report).write_text(out, encoding='utf-8')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
