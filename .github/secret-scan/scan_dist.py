# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.
"""Look for secrets in the files a release publishes, before they're uploaded.

    python .github/secret-scan/scan_dist.py --gitleaks PATH [--config TOML] FILE...

Each wheel (.whl) and sdist (.tar.gz) is unpacked into a temporary folder, then:
- a file whose name marks it as a secret (a license file, a private key, an .env file, a twine
  or pip config, a cloud credentials file ...) fails the scan, whatever it holds. This catches
  what gitleaks can't read, such as a binary license file;
- gitleaks looks for keys, tokens and passwords in every text file, with --redact so the log
  never shows a value. It skips binaries such as .pyd and .dll files.

Exit 0 when neither finds anything, 1 otherwise. The Release workflow runs it on the wheel
and sdist it built, before they can be published.
"""

import argparse
import fnmatch
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

# File names that mark a secret, matched case-insensitively against each file's name.
SECRET_NAMES = [
    '*.lic', '*.pem', '*.key', '*.p12', '*.pfx', '*.jks', '*.keystore', '*.kdbx',
    '.env', '.env.*', '*.env', '.netrc', '.git-credentials', '.pypirc', '*twine*.cfg',
    'credentials*.json', 'client_secret*.json', 'aws_credential*', 'service-account*.json',
    'id_rsa*', 'id_ecdsa*', 'id_ed25519*',
]


def unpack(archive, dest):
    """Unpack a wheel or sdist into dest, refusing paths that would land outside it."""
    dest = dest.resolve()
    if archive.name.endswith('.whl') or archive.suffix == '.zip':
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not (dest / name).resolve().is_relative_to(dest):
                    sys.exit(f'scan_dist: {archive.name} holds a path outside the archive: {name}')
            z.extractall(dest)
    elif archive.name.endswith(('.tar.gz', '.tgz')):
        with tarfile.open(archive) as t:
            t.extractall(dest, filter='data')
    else:
        sys.exit(f'scan_dist: {archive.name} is neither a wheel nor an sdist')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--gitleaks', required=True, help='the gitleaks executable')
    ap.add_argument('--config', help="gitleaks' configuration (default: its own rules)")
    ap.add_argument('files', nargs='+', type=Path, help='the wheels and sdists to publish')
    args = ap.parse_args()

    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for i, archive in enumerate(args.files):
            unpack(archive, tmp / f'{i}-{archive.name}')
        files = [p for p in tmp.rglob('*') if p.is_file()]
        print(f'scan_dist: {len(files)} files in {", ".join(a.name for a in args.files)}', flush=True)

        named = [p for p in files
                 if any(fnmatch.fnmatch(p.name.lower(), pat) for pat in SECRET_NAMES)]
        for p in named:
            print(f'  a secret by its name: {p.relative_to(tmp).as_posix()}', flush=True)
        bad += len(named)

        cmd = [args.gitleaks, 'dir', str(tmp), '--redact', '--no-banner', '-v',
               '--exit-code', '1']
        if args.config:
            cmd += ['--config', args.config]
        run = subprocess.run(cmd)
        if run.returncode not in (0, 1):
            sys.exit(f'scan_dist: gitleaks failed (exit {run.returncode})')
        if run.returncode:
            print('  gitleaks found secrets (see above)')
            bad += 1

    if bad:
        print('scan_dist: FAILED: remove the secrets above from the package before releasing')
        return 1
    print('scan_dist: no secrets found')
    return 0


if __name__ == '__main__':
    sys.exit(main())
