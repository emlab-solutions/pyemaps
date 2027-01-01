# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
A reader for Crystallographic Information Files (CIF), the IUCr's open standard, in Python
only.

It follows the CIF 1.1 syntax (https://www.iucr.org/resources/cif/spec/version1.1/cifsyntax):

- a file holds data blocks, each started by ``data_<name>``; no two blocks may have the same
  name, ignoring case (paragraphs 6 and 26);
- a data item is a data name (a tag starting with ``_``, case-insensitive) and its value;
- ``loop_`` starts a table: its data names, then their values, row by row;
- values are unquoted (ending at whitespace), quoted with ``'`` or ``"`` (a closing quote
  must be followed by whitespace or the end of the line), or text fields between lines that
  start with ``;``;
- ``#`` starts a comment, outside values; ``data_``, ``loop_``, ``save_``, ``global_`` and
  ``stop_`` are reserved words; save frames (dictionaries) and global blocks are skipped;
- an unquoted value can't start with ``$`` (reserved for save frame references, paragraph
  32), ``[`` or ``]`` (reserved for future delimiters, paragraph 19): quote it;
- a line has at most 2048 characters, its ending not counted (paragraph 28), and a data
  name, block code or save frame code at most 75 (paragraphs 29 and 30).

A file that isn't UTF-8 is read as Latin-1.

Files that start with the CIF 2.0 code (``#\\#CIF_2.0``, then whitespace) follow CIF 2.0
(Bernstein et al., J. Appl. Cryst. 49 (2016) 277-284), which changes or adds:

- the file must be UTF-8, with a byte-order mark (U+FEFF) only at its start (section 3.1);
- a single- or double-quoted value ends at the next matching quote, on the same line;
- triple-quoted values (between three single or three double quotes), which may span lines;
- lists, ``[value value ...]``, and tables, ``{"key":value ...}`` (quoted keys, each followed
  directly by ``:``), whose values may be lists and tables in turn, over several lines;
- ``[``, ``]``, ``{`` and ``}`` can't appear in unquoted values: they end them; an unquoted
  value still can't start with ``$``;
- the text prefix protocol (section 5.2) and the line-folding protocol (section 5.3) are
  decoded in text fields. CIF 1.1 text fields are read as written, since line folding is
  only a convention there, not part of the syntax;
- data names and block names match by Unicode canonical caseless matching (section 3.4).
  For the ASCII names of CIF 1.1, that is the same as ignoring case;
- names may be any length; lines still have at most 2048 characters (sections 3.4 and 4).

Values are returned as strings, as written (without their delimiters): ``?`` and ``.`` are
the strings ``'?'`` and ``'.'``. Each is a :py:class:`CifValue`, a ``str`` that also records
whether it was quoted (or a text field) and its line, so a quoted ``'?'``, which is text, can
be told from the null marker ``?``. Looped values are lists of strings. A CIF 2.0 list is a
:py:class:`CifList` (a tuple) and a table a :py:class:`CifTable` (a dict), so they're never
mistaken for looped values.

:py:func:`~pyemaps.fileutils.loadCrystalCIFData` uses this module, through
:py:meth:`Crystal.from_cif <pyemaps.crystals.Crystal.from_cif>`.
'''
import codecs
import os
import re
import unicodedata

RESERVED = ('data_', 'loop_', 'save_', 'global_', 'stop_')
CIF2_MAGIC = '#\\#CIF_2.0'
# The CIF 2.0 code, then whitespace or the end of the file (section 3.3)
_CIF2_HEADING = re.compile(r'#\\#CIF_2\.0(?=[ \t\r\n]|\Z)')
# Characters an unquoted value can't start with, besides the quotes, "_" and "#"
_RESERVED_LEAD = {'$': 'is reserved for save frame references',
                  '[': 'is reserved as a delimiter', ']': 'is reserved as a delimiter'}
MAX_LINE = 2048         # characters in a line, its ending not counted: CIF 1.1 and 2.0
MAX_NAME = 75           # characters in a CIF 1.1 data name, block code or frame code
_BOM = chr(0xFEFF)      # the byte-order mark, as a character


def _name_key(name):
    '''
    The key that data names are matched by: Unicode canonical caseless matching,
    NFD(casefold(NFD(name))), as CIF 2.0 requires. For ASCII names it is name.lower().
    '''
    return unicodedata.normalize('NFD', unicodedata.normalize('NFD', name).casefold())


def _is_cif2(text):
    '''Whether CIF text (after any byte-order mark) starts with the CIF 2.0 code.'''
    return _CIF2_HEADING.match(text) is not None


class CifSyntaxError(ValueError):
    '''A file that doesn't follow the CIF syntax, with the line number and the reason.'''


class CifValue(str):
    '''
    A value as written, without its delimiters. It is a ``str``, with two more attributes:
    ``quoted``, true for a quoted value or a text field, and ``line``, the line it starts on
    (0 if unknown).
    '''

    def __new__(cls, text, quoted=False, line=0):
        value = super().__new__(cls, text)
        value.quoted = quoted
        value.line = line
        return value

    def __getnewargs__(self):
        return (str(self), self.quoted, self.line)


class CifList(tuple):
    '''A CIF 2.0 list value: its values, which are strings, lists or tables.'''


class CifTable(dict):
    '''A CIF 2.0 table value: its values by key; values are strings, lists or tables.'''


class CifBlock:
    '''
    One data block: its data items by name. Names are case-insensitive (Unicode canonical
    caseless matching). A value is a string, or a list of strings for a looped data name.
    ``source`` is the file (or text) it was read from.
    '''

    def __init__(self, name, source=None):
        self.name = name
        self.source = source
        self._items = {}
        self._names = []                       # data names as written, in order
        self.loops = []                        # each loop's data names, as _name_key gives them

    def __contains__(self, tag):
        return _name_key(tag) in self._items

    def __getitem__(self, tag):
        return self._items[_name_key(tag)]

    def get(self, tag, default=None):
        return self._items.get(_name_key(tag), default)

    def keys(self):
        return list(self._names)

    def __len__(self):
        return len(self._items)

    def _set(self, tag, value, where):
        key = _name_key(tag)
        if key in self._items:
            raise CifSyntaxError(f'{where}: data name {tag} appears twice in data block '
                                 f'{self.name}')
        self._items[key] = value
        self._names.append(tag)

    def __repr__(self):
        return f'CifBlock({self.name!r}: {len(self._items)} data names)'


def read_cif(path):
    '''
    Read a CIF file.

    :param path: the file.
    :type path: str or os.PathLike
    :return: the data blocks, in file order.
    :rtype: list of CifBlock
    :raise OSError: if the file can't be read.
    :raise CifSyntaxError: if the file doesn't follow the CIF syntax, including a CIF 2.0
        file that isn't UTF-8.
    '''
    path = os.fspath(path)
    with open(path, 'rb') as f:
        raw = f.read()
    body = raw[len(codecs.BOM_UTF8):] if raw.startswith(codecs.BOM_UTF8) else raw
    try:
        text = raw.decode('utf-8')             # a byte-order mark stays, for _tokens to skip
    except UnicodeDecodeError as e:
        if _is_cif2(body[:16].decode('latin-1')):
            before = raw[:e.start].decode('utf-8')
            line = before.replace('\r\n', '\n').replace('\r', '\n').count('\n') + 1
            raise CifSyntaxError(f'{path}, line {line}: a CIF 2.0 file must be UTF-8, but byte '
                                 f'0x{raw[e.start]:02x} isn\'t valid UTF-8 here. Save the file '
                                 'as UTF-8.') from None
        text = body.decode('latin-1')          # CIF 1.1 written in a single-byte encoding
    return parse_cif(text, path)


def parse_cif(text, source='<string>'):
    '''Parse CIF text into its data blocks; see :py:func:`read_cif`.'''
    tokens = _tokens(text, source)
    return _blocks(tokens, source)


# ------------------------------------------------------------------ tokens

TAG, VALUE, WORD = 'tag', 'value', 'word'          # WORD: a reserved word
KEY = 'key'                                         # a CIF 2.0 table key, with its ":"
OPENERS = {'[': ']', '{': '}'}


def _tokens(text, source):
    '''(kind, text, line number) for every token, comments and whitespace removed.'''
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if text.startswith(_BOM):                          # one byte-order mark, decoded
        text = text[1:]
    lengths = [len(line) for line in text.split('\n')]
    if lengths and max(lengths) > MAX_LINE:
        n = next(n for n, size in enumerate(lengths) if size > MAX_LINE)
        raise CifSyntaxError(f'{source}, line {n + 1}: the line has {lengths[n]} characters, but '
                             f'CIF allows at most {MAX_LINE}, not counting the line ending. '
                             'Break it into shorter lines.')
    if _is_cif2(text.lstrip(_BOM)):
        stray = text.find(_BOM)
        if stray >= 0:
            line_start = text.rfind('\n', 0, stray) + 1
            line = text.count('\n', 0, stray) + 1
            raise CifSyntaxError(f'{source}, line {line}, column {stray - line_start + 1}: a '
                                 'byte-order mark (U+FEFF, an invisible character) is allowed '
                                 'only at the start of a CIF 2.0 file (section 3.1). Delete it.')
        return _tokens_cif2(text, source)
    lines = text.split('\n')
    out = []
    n = 0
    while n < len(lines):
        line = lines[n]
        if line.startswith(';'):                   # a text field, to the next ";" line
            start = n
            body = [line[1:]]
            n += 1
            while n < len(lines) and not lines[n].startswith(';'):
                body.append(lines[n])
                n += 1
            if n == len(lines):
                raise CifSyntaxError(f'{source}, line {start + 1}: a text field (";") is '
                                     'never closed')
            out.append((VALUE, CifValue('\n'.join(body), True, start + 1), start + 1))
            rest = lines[n][1:]
            n += 1
            _line_tokens(rest, n, source, out)
            continue
        _line_tokens(line, n + 1, source, out)
        n += 1
    return out


def _line_tokens(line, lineno, source, out):
    '''CIF 1.1 tokens on one line.'''
    i, size = 0, len(line)
    while i < size:
        c = line[i]
        if c in ' \t':
            i += 1
            continue
        if c == '#':
            return
        if c in '\'"':
            j = i + 1
            while True:
                j = line.find(c, j)
                if j < 0:
                    raise CifSyntaxError(f'{source}, line {lineno}: a quoted value ({c}) is '
                                         'never closed on its line')
                if j + 1 == size or line[j + 1] in ' \t':    # CIF 1.1: quote + space ends it
                    break
                j += 1
            out.append((VALUE, CifValue(line[i + 1:j], True, lineno), lineno))
            i = j + 1
            continue
        j = i
        while j < size and line[j] not in ' \t':
            j += 1
        word = line[i:j]
        low = word.lower()
        if c == '_':
            _check_name_length('data name', word, word, 29, lineno, source)
            out.append((TAG, word, lineno))
        elif low.startswith(RESERVED):
            if low.startswith('data_'):
                _check_name_length('data block code', word[5:], word, 30, lineno, source)
            elif low.startswith('save_'):
                _check_name_length('save frame code', word[5:], word, 30, lineno, source)
            out.append((WORD, word, lineno))
        elif c in _RESERVED_LEAD:
            raise _reserved_lead(word, lineno, source)
        else:
            out.append((VALUE, CifValue(word, False, lineno), lineno))
        i = j


def _reserved_lead(word, line, source):
    '''The error for an unquoted value that starts with a reserved character.'''
    return CifSyntaxError(f'{source}, line {line}: the unquoted value {word!r} starts with '
                          f'"{word[0]}", which {_RESERVED_LEAD[word[0]]}. Quote the value.')


def _check_name_length(what, name, word, paragraph, line, source):
    '''Refuse a CIF 1.1 data name, block code or frame code (*name*, part of *word*) that is
    longer than MAX_NAME characters.'''
    if len(name) > MAX_NAME:
        shown = word if len(word) <= 40 else word[:37] + '...'
        raise CifSyntaxError(f'{source}, line {line}: the {what} {shown} has {len(name)} '
                             f'characters, but CIF 1.1 allows at most {MAX_NAME} (paragraph '
                             f'{paragraph}). Shorten it.')


def _tokens_cif2(text, source):
    '''CIF 2.0 tokens, from a character stream: lists, tables and quoted values may span lines.'''
    out = []
    i, size, line = 0, len(text), 1
    at_line_start = True
    while i < size:
        c = text[i]
        if c == '\n':
            line += 1
            i += 1
            at_line_start = True
            continue
        if c in ' \t':
            i += 1
            at_line_start = False
            continue
        if c == ';' and at_line_start:                     # a text field
            end = text.find('\n;', i)
            if end < 0:
                raise CifSyntaxError(f'{source}, line {line}: a text field (";") is never closed')
            out.append((VALUE, CifValue(_text_field_cif2(text[i + 1:end]), True, line), line))
            line += text.count('\n', i, end + 1)
            i = end + 2
            at_line_start = False
            continue
        at_line_start = False
        if c == '#':
            j = text.find('\n', i)
            i = size if j < 0 else j
            continue
        if text.startswith(("'''", '"""'), i):
            q = text[i:i + 3]
            end = text.find(q, i + 3)
            if end < 0:
                raise CifSyntaxError(f'{source}, line {line}: a triple-quoted value is never closed')
            value, start_line = text[i + 3:end], line
            line += text.count('\n', i, end)
            i = end + 3
            i = _string_token(text, i, value, start_line, out)
            continue
        if c in '\'"':
            end = text.find(c, i + 1)
            nl_at = text.find('\n', i + 1)
            if end < 0 or (0 <= nl_at < end):
                raise CifSyntaxError(f'{source}, line {line}: a quoted value ({c}) is never closed '
                                     'on its line')
            i = _string_token(text, end + 1, text[i + 1:end], line, out)
            continue
        if c in '[]{}':
            out.append((c, c, line))
            i += 1
            continue
        j = i
        while j < size and text[j] not in ' \t\n[]{}':
            j += 1
        word = text[i:j]
        if c == '_':
            out.append((TAG, word, line))
        elif word.lower().startswith(RESERVED):
            out.append((WORD, word, line))
        elif c == '$':                      # "[" and "]" are list delimiters here
            raise _reserved_lead(word, line, source)
        else:
            out.append((VALUE, CifValue(word, False, line), line))
        i = j
    return out


_PREFIX_LINE = re.compile(r'([^\\\n]+)(\\{1,2})[ \t]*')      # prefix, one or two "\"
_FOLD = re.compile(r'\\[ \t]*(?:\n|\Z)')                    # fold separator


def _text_field_cif2(content):
    '''
    A CIF 2.0 text field's value, with the text prefix (section 5.2) and line folding (5.3)
    protocols undone. *content* is everything between the opening ";" and the closing
    newline-";". A field that follows neither protocol is returned as written.
    '''
    lines = content.split('\n')
    m = _PREFIX_LINE.fullmatch(lines[0])
    if m and not m.group(1).startswith(';'):
        prefix = m.group(1)
        if all(ln.startswith(prefix) for ln in lines[1:]):
            lines = [ln[len(prefix):] for ln in lines]
            if m.group(2) == '\\\\':        # "prefix\\": the first line stays, as a fold marker
                lines[0] = lines[0][1:]
            else:
                lines = lines[1:]
            content = '\n'.join(lines)
    if _FOLD.match(content):
        content = _FOLD.sub('', content)
    return content


def _string_token(text, i, value, line, out):
    '''A quoted value, or a table key when ":" follows it directly. Returns the next position.'''
    if i < len(text) and text[i] == ':':
        out.append((KEY, value, line))
        return i + 1
    out.append((VALUE, CifValue(value, True, line), line))
    return i


# ------------------------------------------------------------------ blocks

def _blocks(tokens, source):
    blocks = []
    block = None
    first_line = {}                            # each block name's key: the line it starts on
    k, size = 0, len(tokens)
    while k < size:
        kind, word, line = tokens[k]
        where = f'{source}, line {line}'
        low = word.lower()
        if kind == WORD and low.startswith('data_'):
            name = word[5:]
            if not name:
                raise CifSyntaxError(f'{where}: a data block without a name')
            key = _name_key(name)
            if key in first_line:
                raise CifSyntaxError(f'{where}: data block {word} has the same name as the block '
                                     f'on line {first_line[key]}; block names must be unique '
                                     'in a file')
            first_line[key] = line
            block = CifBlock(name, source)
            blocks.append(block)
            k += 1
        elif kind == WORD and (low.startswith('save_') or low == 'global_'):
            k = _skip_frame(tokens, k, source)
        elif block is None:
            raise CifSyntaxError(f'{where}: {word!r} comes before the first data block '
                                 '("data_...")')
        elif kind == WORD and low == 'loop_':
            k = _loop(tokens, k + 1, block, source)
        elif kind == TAG:
            if k + 1 >= size or tokens[k + 1][0] not in (VALUE, '[', '{'):
                raise CifSyntaxError(f'{where}: data name {word} has no value')
            value, k = _value(tokens, k + 1, source)
            block._set(word, value, where)
        elif kind == WORD and low == 'stop_':
            k += 1
        elif kind in (']', '}'):
            raise CifSyntaxError(f'{where}: "{kind}" closes a list or table that never started')
        elif kind == KEY:
            raise CifSyntaxError(f'{where}: table key {word!r} outside a table')
        else:
            raise CifSyntaxError(f'{where}: value {word!r} has no data name')
    return blocks


def _value(tokens, k, source):
    '''One value from token k: a string, or a CIF 2.0 list or table. Returns (value, next k).'''
    kind, word, line = tokens[k]
    if kind == VALUE:
        return word, k + 1
    if kind not in OPENERS:
        raise CifSyntaxError(f'{source}, line {line}: expected a value, not {word!r}')
    close = OPENERS[kind]
    items = [] if kind == '[' else {}
    k += 1
    while True:
        if k >= len(tokens):
            raise CifSyntaxError(f'{source}, line {line}: a {"list" if kind == "[" else "table"} '
                                 f'("{kind}") is never closed')
        t, w, l = tokens[k]
        if t == close:
            k += 1
            break
        if kind == '[':
            if t == KEY:
                raise CifSyntaxError(f'{source}, line {l}: table key {w!r} in a list')
            v, k = _value(tokens, k, source)
            items.append(v)
        else:
            if t != KEY:
                raise CifSyntaxError(f'{source}, line {l}: a table entry must be a quoted key '
                                     f'followed directly by ":", not {w!r}')
            if k + 1 >= len(tokens) or tokens[k + 1][0] in (']', '}', KEY):
                raise CifSyntaxError(f'{source}, line {l}: table key {w!r} has no value')
            v, k = _value(tokens, k + 1, source)
            items[w] = v
    return (CifList(items) if kind == '[' else CifTable(items)), k


def _loop(tokens, k, block, source):
    size = len(tokens)
    names = []
    while k < size and tokens[k][0] == TAG:
        names.append(tokens[k][1])
        k += 1
    line = tokens[k - 1][2] if k else 0
    if not names:
        raise CifSyntaxError(f'{source}, line {line}: loop_ without data names')
    values = []
    while k < size and tokens[k][0] in (VALUE, '[', '{'):
        value, k = _value(tokens, k, source)
        values.append(value)
    if not values or len(values) % len(names):
        raise CifSyntaxError(f'{source}, line {line}: a loop of {len(names)} data names has '
                             f'{len(values)} values, not a whole number of rows')
    where = f'{source}, line {line}'
    for c, name in enumerate(names):
        block._set(name, values[c::len(names)], where)
    block.loops.append([_name_key(n) for n in names])
    return k


def _skip_frame(tokens, k, source):
    '''Skip a save frame (save_name ... save_) or a global_ block.'''
    _, word, line = tokens[k]
    if word.lower() == 'global_':
        k += 1
        while k < len(tokens) and not (tokens[k][0] == WORD and
                                       tokens[k][1].lower().startswith('data_')):
            k += 1
        return k
    if word.lower() == 'save_':
        raise CifSyntaxError(f'{source}, line {line}: "save_" ends a save frame that never '
                             'started')
    k += 1
    while k < len(tokens):
        if tokens[k][0] == WORD and tokens[k][1].lower() == 'save_':
            return k + 1
        k += 1
    raise CifSyntaxError(f'{source}, line {line}: save frame {word[5:]} is never closed')
