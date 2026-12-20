# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.
"""Check and update CITATION.cff and .zenodo.json, the citation metadata for pyEMAPS.

    python .github/citation/citation.py check [--version X.Y.Z] [--days N]
    python .github/citation/citation.py set X.Y.Z [--date YYYY-MM-DD]
    python .github/citation/citation.py zenodo

CITATION.cff, at the top of the repository, gives GitHub's "Cite this repository" box its
citation. .zenodo.json, next to it, gives Zenodo the metadata of the record it makes from each
GitHub Release: Zenodo reads it instead of CITATION.cff when it's there. This script writes it
from CITATION.cff, with what CITATION.cff can't give Zenodo: the language, and links under the
record's "Related works" to the release's code on GitHub ("Is supplement to", which Zenodo adds
by itself only without a .zenodo.json), the documentation ("Is documented by") and the papers
about pyEMAPS ("Is described by", PAPERS). Zenodo archives the
release's commit as it is, and publishes nothing from an invalid file, so both files have to
be right before the release is built.

check   reads CITATION.cff as YAML, as GitHub does, and checks each field against the rules of
        the Citation File Format 1.2.0 schema, and against pyEMAPS' own: the license is
        GPL-3.0-or-later, the version looks like 2.16.0, and no keyword has swallowed the lines
        after it. (A list item indented one space more than the one above it joins that item:
        "A - B - C" instead of three keywords.) The file may hold only the fields this script
        knows; a new field needs its rules added here first. Then it checks that .zenodo.json
        holds exactly what zenodo would write.
        With --version, as in the Release workflow, the file must also name that version, with
        a date-released within --days days of today (7 by default).
set     writes the version and date-released (today by default) into CITATION.cff, and
        .zenodo.json from it, for the release-prep pull request, then checks both.
zenodo  writes .zenodo.json from CITATION.cff, after a change to CITATION.cff other than the
        version and date, then checks both.

Exit 0 when the files pass, 1 when they don't. Needs PyYAML (pip install pyyaml).
"""

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit('citation.py needs PyYAML: python -m pip install pyyaml')

CFF = Path(__file__).resolve().parents[2] / 'CITATION.cff'
# Zenodo's legacy metadata format (zenodo-rdm's legacy/deserializers), which Zenodo reads from
# the .zenodo.json at the release's tag.
ZENODO_JSON = '.zenodo.json'
# Published papers about pyEMAPS, listed on each Zenodo record under "Related works" as
# "Is described by": (DOI, Zenodo resource type).
#   X. R. Zhu and J.-M. Zuo, "PyEMAPS: An Open Source Python Package for Transmission Electron
#   Diffraction Simulations and Crystallographic Computing", Microscopy and Microanalysis 29
#   (Supplement 1), 717-718 (2023), Microscopy & Microanalysis 2023, Minneapolis.
#   X. Zhu and J.-M. Zuo, "PyEMAPS: an open source Python package for transmission electron
#   diffraction simulations and crystallographic computing", Acta Crystallographica Section A
#   79 (a2), C1083 (2023), abstract of the IUCr 2023 Congress.
PAPERS = [('10.1093/micmic/ozad067.353', 'publication-conferencepaper'),
          ('10.1107/s2053273323085388', 'publication-conferencepaper')]
# The language of the documentation and messages, ISO 639-3, as the record's "Languages"
LANGUAGE = 'eng'

# pyEMAPS' license. The exception for emaps is in license-exception.txt, which every archived
# release holds; the Citation File Format takes only a standard (SPDX) license identifier.
LICENSE = 'GPL-3.0-or-later'

# The patterns of the Citation File Format 1.2.0 schema (schema.json), matched in full here.
DATE = re.compile(r'[0-9]{4}-(0[1-9]|1[012])-(0[1-9]|[12][0-9]|3[01])')
URL = re.compile(r'(https|http|ftp|sftp)://.+')
ORCID = re.compile(r'https://orcid\.org/[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X]')
DOI = re.compile(r'10\.\d{4,9}(\.\d+)?/[A-Za-z0-9:/_;\-.()\[\]\\]+')
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+')

# The fields the file must have, and the ones it may have. doi is Zenodo's concept DOI (all
# versions), from the first record, v2.17.0. .zenodo.json takes only title, authors, abstract,
# keywords, license and message from the file, plus the version and url for its links, so the
# doi never sets a record's own DOI.
REQUIRED = ['cff-version', 'message', 'title', 'type', 'version', 'date-released', 'abstract',
            'keywords', 'license', 'repository-code', 'url', 'authors', 'doi']
OPTIONAL = []
# An author is a person, with family-names and given-names, or an organization (an "entity" in
# the Citation File Format), with a name. Zenodo records every author as a person, and splits a
# name with one comma into family and given names (zenodo-rdm's legacy PersonSchema), so an
# organization's name can't have a comma: "EMLab Solutions, Inc." would be cited as
# "EMLab Solutions, I.". A version's record can be corrected by hand on Zenodo, but the next
# version takes its authors from .zenodo.json, and so from this file, again.
AUTHOR_FIELDS = ['family-names', 'given-names', 'orcid', 'affiliation']
ORGANIZATION_FIELDS = ['name']


class _Loader(yaml.SafeLoader):
    """PyYAML's safe loader, except that a key given twice in one mapping is an error.

    PyYAML keeps the last value without a word, so a second "version:" line would hide the
    first."""


def _mapping(loader, node):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f'{key!r} is given twice', key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node)


_Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load(path):
    """Return (fields, problems): the file's fields as a dict, or None and why not."""
    raw = Path(path).read_bytes()
    if raw.startswith(b'\xef\xbb\xbf'):
        return None, ['starts with a byte order mark: save it as UTF-8 without one']
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as e:
        return None, [f'is not UTF-8: {e}']
    try:
        data = yaml.load(text, Loader=_Loader)
    except yaml.YAMLError as e:
        return None, [f'is not valid YAML: {e}']
    except ValueError as e:
        # PyYAML reads 2026-02-30 as a date, then can't make one
        return None, [f'holds a value that can\'t be read, such as an impossible date: {e}']
    if not isinstance(data, dict):
        return None, ['must be a list of "field: value" lines']
    return data, []


def _date(value):
    """The date in value (YAML reads an unquoted 2026-12-16 as a date), or None."""
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return value
    if isinstance(value, str) and DATE.fullmatch(value):
        try:
            return datetime.date.fromisoformat(value)
        except ValueError:
            return None
    return None


def _is_text(value):
    return isinstance(value, str) and value.strip() != ''


def check_fields(data):
    """Return the problems with the fields, an empty list when there are none."""
    problems = []
    unknown = [k for k in data if k not in REQUIRED + OPTIONAL]
    if unknown:
        problems.append(f'unknown field(s) {", ".join(map(str, unknown))}: add their rules to '
                        '.github/citation/citation.py first')
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        problems.append(f'missing field(s) {", ".join(missing)}')

    if 'cff-version' in data and data['cff-version'] != '1.2.0':
        problems.append(f'cff-version: must be 1.2.0, not {data["cff-version"]!r}')
    for key in ('message', 'title', 'abstract'):
        if key in data and not _is_text(data[key]):
            problems.append(f'{key}: must be text, not {data[key]!r}')
    if 'type' in data and data['type'] != 'software':
        problems.append(f'type: must be software, not {data["type"]!r}')
    if 'version' in data:
        v = data['version']
        if not (isinstance(v, str) and VERSION.fullmatch(v)):
            problems.append(f'version: must look like 2.16.0, not {v!r}')
    if 'date-released' in data and _date(data['date-released']) is None:
        problems.append(f'date-released: must be a date such as 2026-12-16, '
                        f'not {data["date-released"]!r}')
    if 'license' in data and data['license'] != LICENSE:
        problems.append(f'license: must be {LICENSE}, pyEMAPS\' license, '
                        f'not {data["license"]!r}')
    for key in ('repository-code', 'url'):
        if key in data and not (isinstance(data[key], str) and URL.fullmatch(data[key])):
            problems.append(f'{key}: must be a URL, not {data[key]!r}')
    if 'doi' in data and not (isinstance(data['doi'], str) and DOI.fullmatch(data['doi'])):
        problems.append(f'doi: must be a DOI such as 10.5281/zenodo.1003150, without '
                        f'https://doi.org/, not {data["doi"]!r}')

    keywords = data.get('keywords')
    if 'keywords' in data:
        if not isinstance(keywords, list) or not keywords:
            problems.append(f'keywords: must be a list of keywords, not {keywords!r}')
        else:
            seen = set()
            for k in keywords:
                if not _is_text(k) or k != k.strip() or '\n' in k:
                    problems.append(f'keywords: {k!r} must be one line of text')
                elif ' - ' in k:
                    problems.append(f'keywords: {k!r} holds several keywords: line up each '
                                    '"- " with the one above it')
                elif k.casefold() in seen:
                    problems.append(f'keywords: {k!r} is listed twice')
                else:
                    seen.add(k.casefold())

    authors = data.get('authors')
    if 'authors' in data:
        if not isinstance(authors, list) or not authors:
            problems.append(f'authors: must be a list of authors, not {authors!r}')
        else:
            for i, a in enumerate(authors, 1):
                if not isinstance(a, dict):
                    problems.append(f'authors: author {i} must be a person (family-names, '
                                    f'given-names and so on) or an organization (name), '
                                    f'not {a!r}')
                    continue
                if 'name' in a:
                    extra = [k for k in a if k not in ORGANIZATION_FIELDS]
                    if extra:
                        problems.append(f'authors: author {i} is an organization (name), so '
                                        f'it can\'t have {", ".join(map(str, extra))}')
                    if not _is_text(a['name']):
                        problems.append(f'authors: author {i}\'s name must be text')
                    elif ',' in a['name']:
                        problems.append(f'authors: author {i}\'s name {a["name"]!r} has a comma: '
                                        'Zenodo would record it as a person, with the text '
                                        'after the comma as given names, so leave it out')
                    continue
                extra = [k for k in a if k not in AUTHOR_FIELDS]
                if extra:
                    problems.append(f'authors: author {i} has unknown field(s) '
                                    f'{", ".join(map(str, extra))}: add their rules to '
                                    '.github/citation/citation.py first')
                for key in ('family-names', 'given-names'):
                    if not _is_text(a.get(key)):
                        problems.append(f'authors: author {i} needs {key}')
                    elif ',' in a[key]:
                        problems.append(f'authors: author {i}\'s {key} has a comma: Zenodo '
                                        'gets a person\'s name as "family-names, given-names" '
                                        'and splits it at its only comma')
                if 'affiliation' in a and not _is_text(a['affiliation']):
                    problems.append(f'authors: author {i}\'s affiliation must be text')
                if 'orcid' in a and not (isinstance(a['orcid'], str)
                                         and ORCID.fullmatch(a['orcid'])):
                    problems.append(f'authors: author {i}\'s orcid must look like '
                                    f'https://orcid.org/0000-0000-0000-0000, not {a["orcid"]!r}')
            if len({repr(sorted(a.items())) if isinstance(a, dict) else repr(a)
                    for a in authors}) != len(authors):
                problems.append('authors: an author is listed twice')
    return problems


def check_release(data, version, days, today):
    """Return the problems with the file for releasing version, today."""
    problems = []
    if data.get('version') != version:
        problems.append(f'version: is {data.get("version")!r}, not the release\'s {version}')
    released = _date(data.get('date-released'))
    if released is not None and abs((released - today).days) > days:
        problems.append(f'date-released: {released} is more than {days} days from today, '
                        f'{today}')
    if problems:
        problems.append('release prep sets both: python .github/citation/citation.py set '
                        f'{version} --date YYYY-MM-DD')
    return problems


def zenodo_metadata(data):
    """The .zenodo.json for CITATION.cff's fields, which must pass check_fields.

    Zenodo reads only .zenodo.json when the release has one, so it gets everything it took from
    CITATION.cff before: title, abstract, authors, keywords, license and message. Its related
    identifiers replace the link to the release's code that Zenodo adds by itself, so that link
    is here too, next to the documentation's and the papers' (PAPERS). The language is
    LANGUAGE. The record's version stays the release's tag, vX.Y.Z, as without the file.

    Zenodo drops the file's imprint and conference fields (custom fields; it keeps only the
    repository URL it sets itself), so a paper about pyEMAPS goes in as a related work."""
    creators = []
    for a in data['authors']:
        if 'name' in a:
            creators.append({'name': a['name']})
            continue
        creator = {'name': f'{a["family-names"]}, {a["given-names"]}'}
        if 'affiliation' in a:
            creator['affiliation'] = a['affiliation']
        if 'orcid' in a:
            creator['orcid'] = a['orcid'].rsplit('/', 1)[-1]
        creators.append(creator)
    code = f'{data["repository-code"].rstrip("/")}/tree/v{data["version"]}'
    return {
        'title': data['title'],
        'upload_type': 'software',
        'description': data['abstract'],
        'creators': creators,
        'keywords': data['keywords'],
        'license': data['license'],
        'notes': data['message'],
        'language': LANGUAGE,
        'related_identifiers': [
            {'identifier': code, 'relation': 'isSupplementTo', 'resource_type': 'software'},
            {'identifier': data['url'], 'relation': 'isDocumentedBy',
             'resource_type': 'publication-softwaredocumentation'},
        ] + [{'identifier': doi, 'relation': 'isDescribedBy', 'resource_type': kind}
             for doi, kind in PAPERS],
    }


def write_zenodo(path, data):
    """Write .zenodo.json from CITATION.cff's fields, which must pass check_fields."""
    text = json.dumps(zenodo_metadata(data), indent=2, ensure_ascii=False) + '\n'
    path.write_text(text, encoding='utf-8', newline='\n')


def check_zenodo(path, data):
    """Return the problems with .zenodo.json, which must hold just what write_zenodo writes."""
    fix = 'write it with python .github/citation/citation.py zenodo'
    if not path.exists():
        return [f'{path.name}: missing: {fix}']
    raw = path.read_bytes()
    if raw.startswith(b'\xef\xbb\xbf'):
        return [f'{path.name}: starts with a byte order mark, which Zenodo can\'t read: {fix}']
    try:
        found = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return [f'{path.name}: is not valid JSON ({e}): {fix}']
    expected = zenodo_metadata(data)
    if found == expected:
        return []
    if not isinstance(found, dict):
        return [f'{path.name}: must be a JSON object: {fix}']
    differ = sorted(k for k in set(found) | set(expected) if found.get(k) != expected.get(k))
    return [f'{path.name}: {", ".join(differ)} not as CITATION.cff gives them: {fix}']


def summary(data):
    """The fields that GitHub and Zenodo use, as lines of text."""
    authors = data.get('authors')
    authors = '; '.join((a['name'] if 'name' in a
                         else f'{a.get("given-names", "")} {a.get("family-names", "")}')
                        + (f' ({a["orcid"]})' if a.get('orcid') else '')
                        for a in (authors if isinstance(authors, list) else [])
                        if isinstance(a, dict))
    keywords = data.get('keywords')
    keywords = [repr(k) for k in keywords] if isinstance(keywords, list) else []
    released = _date(data.get('date-released'))
    rows = [('Title', data.get('title')), ('Version', data.get('version')),
            ('Released', released.isoformat() if released else None),
            ('License', data.get('license')), ('Authors', authors),
            ('Keywords', f'{len(keywords)}: ' + ', '.join(keywords)),
            ('Code', data.get('repository-code')), ('URL', data.get('url'))]
    if 'doi' in data:
        rows.append(('DOI', data['doi']))
    return rows


def report(path, data, problems):
    """Print the result, add it to the GitHub Actions job summary if there is one, and
    return the exit code."""
    lines = []
    if problems:
        lines.append(f'{path.name}: {len(problems)} problem(s):')
        lines += [f'- {p}' for p in problems]
    else:
        lines.append(f'{path.name} and {ZENODO_JSON} pass:')
    if data is not None:
        lines += [f'  {name:9} {value}' for name, value in summary(data)]
    print('\n'.join(lines))

    step_summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if step_summary:
        with open(step_summary, 'a', encoding='utf-8') as f:
            f.write(f'### {path.name}: {"fails" if problems else "passes"}\n\n')
            f.writelines(f'- {p}\n' for p in problems)
            if data is not None:
                f.write('\n| Field | Value |\n|---|---|\n')
                for name, value in summary(data):
                    cell = str(value).replace('|', '/').replace('\n', ' ')
                    f.write(f'| {name} | {cell} |\n')
            f.write('\n')
    return 1 if problems else 0


def set_release(path, version, date):
    """Write version and date into the file's version and date-released lines."""
    with open(path, encoding='utf-8', newline='') as f:
        text = f.read()
    for key, value in (('version', version), ('date-released', date.isoformat())):
        # Up to the line's end, without a $: Git for Windows checks the file out with CRLF line
        # endings, and in MULTILINE mode $ matches only before \n, never before \r.
        pattern = re.compile(rf'^{re.escape(key)}:[^\r\n]*', re.MULTILINE)
        found = len(pattern.findall(text))
        if found != 1:
            return f'{path.name} has {found} "{key}:" lines, not 1'
        text = pattern.sub(f'{key}: {value}', text)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--file', type=Path, default=CFF, help='the file (CITATION.cff)')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('check', help='check the file')
    p.add_argument('--version', help='also check for releasing this version')
    p.add_argument('--days', type=int, default=7,
                   help='with --version: how far date-released may be from today')
    p = sub.add_parser('set', help='set the version and date-released, write .zenodo.json, '
                                   'then check')
    p.add_argument('version', help='the release, such as 2.16.0')
    p.add_argument('--date', type=datetime.date.fromisoformat, default=datetime.date.today(),
                   help='the release date, YYYY-MM-DD (today by default)')
    sub.add_parser('zenodo', help='write .zenodo.json from CITATION.cff, then check')
    args = parser.parse_args()

    if args.command == 'set':
        if not VERSION.fullmatch(args.version):
            parser.error(f'the version must look like 2.16.0, not {args.version}')
        error = set_release(args.file, args.version, args.date)
        if error:
            print(error)
            return 1

    data, problems = load(args.file)
    zenodo = args.file.parent / ZENODO_JSON
    if data is not None:
        problems = check_fields(data)
        # .zenodo.json is written and checked only from a CITATION.cff that passes
        if not problems:
            if args.command in ('set', 'zenodo'):
                write_zenodo(zenodo, data)
            problems = check_zenodo(zenodo, data)
        if args.command == 'check' and args.version:
            problems += check_release(data, args.version, args.days, datetime.date.today())
    return report(args.file, data, problems)


if __name__ == '__main__':
    sys.exit(main())
