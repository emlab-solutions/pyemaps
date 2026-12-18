# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Checks for pyEMAPS' CIF reader (pyemaps/cifreader.py), on small CIF texts that each exercise
one CIF 1.1 syntax rule, and on CIF errors.

    python test/regression/run_cifreader.py

Needs no license; runs in CI. Exits 1 if any check fails. Reading real crystal files is
checked by run_features.py, whose CIF corpus results are compared with a baseline.
'''
import os
import sys
import tempfile
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parents[1]
RESULTS = []


def check(name, fn):
    try:
        out = fn()
        RESULTS.append((name, True, out or ''))
    except AssertionError as e:
        RESULTS.append((name, False, str(e) or 'assertion failed'))
    except Exception as e:
        RESULTS.append((name, False, f'{type(e).__name__}: {e}'))


def parse(text):
    from pyemaps.cifreader import parse_cif
    return parse_cif(text, 'test.cif')


def refused(text, *words):
    from pyemaps.cifreader import CifSyntaxError
    try:
        parse(text)
    except CifSyntaxError as e:
        missing = [w for w in words if w not in str(e)]
        assert not missing, f'message lacks {missing}: {e}'
        return str(e)
    raise AssertionError('not refused')


def c_items():
    b = parse('data_Si\n_cell_length_a 5.4307(2)\n_cell_angle_alpha 90\n'
              '_symmetry_space_group_name_H-M \'F d -3 m\'\n_unknown ?\n_inapplicable .\n')[0]
    assert b.name == 'Si', b.name
    assert b['_cell_length_a'] == '5.4307(2)' and b['_cell_angle_alpha'] == '90'
    assert b['_symmetry_space_group_name_H-M'] == 'F d -3 m'
    assert b['_unknown'] == '?' and b['_inapplicable'] == '.'
    return 'values, standard uncertainty kept, ? and .'


def c_case():
    b = parse('DATA_x\n_Cell_Length_A 1\n')[0]
    assert b.name == 'x' and '_cell_length_a' in b and b['_CELL_LENGTH_A'] == '1'
    return 'data names and reserved words case-insensitive'


def c_quotes():
    b = parse("data_q\n_a 'it's here'\n_b \"x\"y z\"\n_c 'x'\n_d\t'tab'\n")[0]
    assert b['_a'] == "it's here", b['_a']            # a quote not followed by space continues
    assert b['_b'] == 'x"y z', b['_b']
    assert b['_c'] == 'x' and b['_d'] == 'tab'
    return "'it's here' -> it's here"


def c_text_field():
    b = parse('data_t\n_title\n;Line one\n  line two\n;\n_next 3\n')[0]
    assert b['_title'] == 'Line one\n  line two', repr(b['_title'])
    assert b['_next'] == '3'
    b = parse('data_t\r\n_title\r\n;\r\nA\r\n;\r\n')[0]
    assert b['_title'] == '\nA', repr(b['_title'])
    return 'text field between ";" lines, CRLF line endings'


def c_comments():
    b = parse('# a comment\ndata_c # after the header\n_a 1 # after a value\n'
              "_b 'not # a comment'\n_c x#y\n")[0]
    assert b['_a'] == '1' and b['_b'] == 'not # a comment' and b['_c'] == 'x#y', b.keys()
    return '# outside values only'


def c_loop():
    b = parse('data_l\nloop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n'
              "Si1 0.125 0.125\nO1 0.5 'x y'\n_after 7\n")[0]
    assert b['_atom_site_label'] == ['Si1', 'O1']
    assert b['_atom_site_fract_y'] == ['0.125', 'x y'] and b['_after'] == '7'
    assert b.loops == [['_atom_site_label', '_atom_site_fract_x', '_atom_site_fract_y']]
    b = parse('data_l\nloop_\n_s\n;text\nvalue\n;\nnext\n')[0]
    assert b['_s'] == ['text\nvalue', 'next'], b['_s']
    return 'columns, quoted and text-field values in loops'


def c_blocks():
    blocks = parse('data_one\n_a 1\ndata_two\n_a 2\n')
    assert [b.name for b in blocks] == ['one', 'two'] and blocks[1]['_a'] == '2'
    b = parse('data_d\nsave_frame\n_x 1\nsave_\n_y 2\n')[0]
    assert '_x' not in b and b['_y'] == '2'
    b = parse('global_\n_g 1\ndata_d\n_y 2\n')[0]
    assert b['_y'] == '2' and '_g' not in b
    return 'several blocks; save frames and global_ skipped'


CIF2 = '#\\#CIF_2.0\n'


def c_cif2():
    b = parse(CIF2 + "data_c2\n_a 'it'\n_b '''multi\nline'''\n_c 4\n_d \"\"\"x\"\"\"\n")[0]
    assert b['_a'] == 'it' and b['_b'] == 'multi\nline' and b['_c'] == '4', b.keys()
    assert b['_d'] == 'x'
    refused(CIF2 + "data_c2\n_a 'it's'\n", 'has no data name')   # ends at the 2nd quote
    refused(CIF2 + "data_c2\n_a 'open\nnext'\n", 'never closed on its line')
    return 'quotes end at the next quote, on their line; triple quotes span lines'


def c_cif2_lists():
    from pyemaps.cifreader import CifList, CifTable
    b = parse(CIF2 + 'data_l\n'
              "_list [1 2 [3 4] 'five six' ?]\n"
              '_table {"a":1 \'b\':[x y] "c":{"d":.}}\n'
              '_multiline [\n  1\n  2 # a comment\n]\n'
              '_empty [ ]\n_empty_table {}\n'
              '_tight [[1][2]{"k":v}]\n'
              '_text\n;\nnot [a list]\n;\n')[0]
    assert b['_list'] == ('1', '2', ('3', '4'), 'five six', '?'), b['_list']
    assert isinstance(b['_list'], CifList) and isinstance(b['_list'][2], CifList)
    assert b['_table'] == {'a': '1', 'b': ('x', 'y'), 'c': {'d': '.'}}, b['_table']
    assert isinstance(b['_table'], CifTable) and isinstance(b['_table']['c'], CifTable)
    assert b['_multiline'] == ('1', '2') and b['_empty'] == () and b['_empty_table'] == {}
    assert b['_tight'] == (('1',), ('2',), {'k': 'v'}), b['_tight']
    assert b['_text'] == '\nnot [a list]', repr(b['_text'])
    return 'nested lists and tables, over lines, without spaces; brackets in text fields are text'


def c_cif2_loops():
    b = parse(CIF2 + 'data_l\nloop_\n_k\n_v\nk1 [1 2]\nk2 {"z":0}\nk3 plain\n')[0]
    assert b['_k'] == ['k1', 'k2', 'k3'], b['_k']
    assert b['_v'] == [('1', '2'), {'z': '0'}, 'plain'], b['_v']
    assert isinstance(b['_v'], list) and not isinstance(b['_v'], tuple)
    return 'lists and tables as looped values; the column is still a plain list'


def c_cif2_errors():
    msgs = [refused(CIF2 + 'data_e\n_a [1 2\n', 'never closed'),
            refused(CIF2 + 'data_e\n_a {"k":1\n', 'never closed'),
            refused(CIF2 + 'data_e\n_a {k:1}\n', 'quoted key'),
            refused(CIF2 + 'data_e\n_a {"k" :1}\n', 'quoted key'),
            refused(CIF2 + 'data_e\n_a {"k":}\n', 'has no value'),
            refused(CIF2 + 'data_e\n_a ["k":1]\n', 'in a list'),
            refused(CIF2 + 'data_e\n_a 1 ]\n', 'never started'),
            refused(CIF2 + 'data_e\n_a x[1]\n', 'has no data name')]   # "[" ends "x"
    return f'{len(msgs)} errors, each with its line'


def c_cif2_crystal():
    '''A crystal written in CIF 2.0, with lists elsewhere, reads as its CIF 1.1 twin.'''
    body = (CELL + 'loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n'
            '_atom_site_fract_z\n_atom_site_U_iso_or_equiv\nFe 0 0 0 0.011\nO 0.5 0.5 0.5 0.022\n')
    _, cif1, _ = load('data_twin\n' + body)
    _, cif2, _ = load(CIF2 + 'data_twin\n' + body +
                      '_audit_conform_dict_list [\'cif_core.dic\' "cif_ms.dic"]\n'
                      '_extra {"note":"""a CIF 2.0 table"""}\n')
    assert cif1 == cif2, (cif1, cif2)
    return 'same crystal data as the CIF 1.1 file'


def c_cif1_brackets():
    b = parse("data_c1\n_a x[1]\n_c {k}\n_d x]\n_e '[1'\n")[0]    # CIF 1.1: brackets are text
    assert (b['_a'], b['_c'], b['_d'], b['_e']) == ('x[1]', '{k}', 'x]', '[1'), b.keys()
    refused('data_c1\n_b [1\n', 'line 2', "'[1'", 'delimiter', 'Quote the value')
    refused('data_c1\nloop_\n_a\n1\n]2\n', 'line 5', "']2'", 'delimiter')
    return 'brackets are ordinary characters, but an unquoted value can\'t start with one'


def c_reserved_lead():
    '''"$" can't start an unquoted value: CIF 1.1 paragraph 32, CIF 2.0's lead-char.'''
    for head in ('', CIF2):
        line = 2 + bool(head)
        b = parse(head + "data_d\n_a '$x'\n_b x$\n_c \"$\"\n_t\n;\n$ in text\n;\n")[0]
        assert (b['_a'], b['_b'], b['_c'], b['_t']) == ('$x', 'x$', '$', '\n$ in text'), b.keys()
        refused(head + 'data_d\n_a $x\n', f'line {line}', "'$x'", 'save frame', 'Quote the value')
        refused(head + 'data_d\nloop_\n_a\n1\n$2\n', f'line {line + 3}', "'$2'")
    refused(CIF2 + 'data_d\n_a [1 $x]\n', 'line 3', "'$x'")
    return 'quoted, inside a value and in text fields it is text, in CIF 1.1 and 2.0'


def c_cif2_heading():
    '''Only "#\\#CIF_2.0" followed by whitespace marks a CIF 2.0 file (section 3.3).'''
    b = parse('#\\#CIF_2.0x\ndata_h\n_a x[1]\n')[0]
    assert b['_a'] == 'x[1]', b['_a']                       # CIF 1.1: "[" is text
    b = parse('#\\#CIF_2.0 \t\ndata_h\n_a [1 2]\n')[0]
    assert b['_a'] == ('1', '2'), b['_a']
    b = parse('\ufeff#\\#CIF_2.0\r\ndata_h\r\n_a [1]\r\n')[0]
    assert b['_a'] == ('1',), b['_a']
    assert parse('#\\#CIF_2.0') == []
    return 'a longer code is CIF 1.1; spaces, CRLF and a byte-order mark after or before it'


def c_cif2_text_fields():
    '''The CIF 2.0 text prefix (section 5.2) and line folding (5.3) protocols, with the spec's
    examples; the combined example's first line ends in two backslashes, as its prose says.'''
    b = parse(CIF2 + 'data_t\n_example\n;CIF>\\\nCIF>data_example\nCIF>_text\n'
              'CIF>;This is an embedded text field\nCIF>;\n; # here the field terminates.\n'
              '_example.long_line\n;prefix:\\\\\nprefix:data_example\nprefix:_text\n'
              'prefix:;This line was\\\nprefix: folded.\nprefix:;\n; # here the field terminates.\n'
              '_folded\n;\\\nA long line \\  \nthat was folded.\\\n;\n'
              '_mixed\n;\\\nfolded \\\nline\nplain line\\x\n;\n'
              '_other_prefix\n;P>\\\nP>one\nQ>two\n;\n'
              '_path\n;C:\\dir\\\nnext\n;\n'
              '_next 1\n')[0]
    assert b['_example'] == 'data_example\n_text\n;This is an embedded text field\n;', \
        repr(b['_example'])
    assert b['_example.long_line'] == 'data_example\n_text\n;This line was folded.\n;', \
        repr(b['_example.long_line'])
    assert b['_folded'] == 'A long line that was folded.', repr(b['_folded'])
    assert b['_mixed'] == 'folded line\nplain line\\x', repr(b['_mixed'])
    assert b['_other_prefix'] == 'P>\\\nP>one\nQ>two', repr(b['_other_prefix'])
    assert b['_path'] == 'C:\\dir\\\nnext', repr(b['_path'])
    assert b['_next'] == '1' and b['_example'].quoted
    text = '_a\n;CIF>\\\nCIF>x\n;\n_b\n;\\\nfolded \\\nline\n;\n'
    b = parse('data_t\n' + text)[0]                         # CIF 1.1: read as written
    assert (b['_a'], b['_b']) == ('CIF>\\\nCIF>x', '\\\nfolded \\\nline'), (b['_a'], b['_b'])
    return 'prefixes removed, folds joined; other text fields, and CIF 1.1 ones, as written'


def c_cif2_utf8():
    '''A CIF 2.0 file must be UTF-8 (section 3.1); CIF 1.1 files may be Latin-1.'''
    from pyemaps.cifreader import read_cif, CifSyntaxError
    body = b"data_u\n_x [1 2]\n_name '\xc5ngstr\xf6m'\n"           # Latin-1
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 'u.cif')
        with open(fn, 'wb') as f:
            f.write(b'#\\#CIF_2.0\n' + body)
        try:
            read_cif(fn)
        except CifSyntaxError as e:
            for word in ('line 4', 'must be UTF-8', '0xc5'):
                assert word in str(e), f'message lacks {word!r}: {e}'
        else:
            raise AssertionError('a Latin-1 CIF 2.0 file was read')
        with open(fn, 'wb') as f:
            f.write(b'\xef\xbb\xbf#\\#CIF_2.0\n' + body.decode('latin-1').encode('utf-8'))
        b = read_cif(fn)[0]
        assert b['_x'] == ('1', '2') and b['_name'] == '\xc5ngstr\xf6m', (b['_x'], b['_name'])
        with open(fn, 'wb') as f:
            f.write(body.replace(b'[1 2]', b'1'))                    # CIF 1.1, Latin-1
        assert read_cif(fn)[0]['_name'] == '\xc5ngstr\xf6m'
    return 'Latin-1 CIF 2.0 refused with its line; UTF-8 with a BOM read; Latin-1 CIF 1.1 read'


def c_unicode_names():
    '''Data names match by Unicode canonical caseless matching (CIF 2.0 section 3.4).'''
    nfc, nfd = '_caf\u00e9', '_cafe\u0301'                  # composed and decomposed e-acute
    b = parse(CIF2 + f'data_u\n{nfc} 1\n_Stra\u00dfe 2\nloop_\n{nfd}_x\n_y\n3 4\n')[0]
    assert b[nfd] == '1' and b['_CAF\u00c9'] == '1', b.keys()
    assert b['_STRASSE'] == '2', b.keys()                   # full case folding: sharp s is ss
    assert b[nfc + '_X'] == ['3'] and b.loops == [[nfd + '_x', '_y']], b.loops
    assert b.keys() == [nfc, '_Stra\u00dfe', nfd + '_x', '_y'], b.keys()   # as written
    refused(CIF2 + f'data_u\n{nfc} 1\n{nfd} 2\n', 'appears twice')
    return 'composed and decomposed, upper and lower case are one name; duplicates refused'


def c_block_names():
    '''No two data blocks may share a name: CIF 1.1 paragraphs 6 and 26, CIF 2.0 section 3.4.'''
    refused('data_Si\n_a 1\ndata_x\n_a 2\ndata_si\n_a 3\n', 'line 5', 'data_si', 'on line 1',
            'unique')
    refused(CIF2 + 'data_caf\u00e9\n_a 1\ndata_CAFE\u0301\n_a 2\n', 'line 4', 'on line 2')
    blocks = parse('data_a\n_x 1\nsave_a\n_y 2\nsave_\ndata_b\n_x 2\n')
    assert [b.name for b in blocks] == ['a', 'b'], [b.name for b in blocks]
    return 'Si and si, and composed and decomposed names in CIF 2.0, refused; a save frame ' \
           'may share a block\'s name'


def c_lengths():
    '''Lines have at most 2048 characters in CIF 1.1 (paragraph 28) and 2.0 (section 4); data
    names, block codes and frame codes at most 75 in CIF 1.1 (paragraphs 29, 30), any number
    in CIF 2.0 (section 3.4).'''
    name75, name76 = '_' + 'n' * 74, '_' + 'n' * 75
    code75, code76 = 'c' * 75, 'c' * 76
    value = 'v' * (2048 - 3)                                # "_a " + value: 2048 characters
    for head in ('', CIF2):
        b = parse(head + f'data_{code75}\n_a {value}\n{name75} 1\nsave_{code75}\n_x 1\nsave_\n'
                  f'_t\n;\n{name76} in a text field is text\n;\n')[0]
        assert b.name == code75 and b['_a'] == value and b[name75] == '1', b.keys()
        line = 2 + bool(head)
        refused(head + f'data_d\n_a {value}x\n', f'line {line}', 'has 2049 characters', '2048')
        refused(head + f'data_d\r\n_t\r\n;\r\n{"t" * 2049}\r\n;\r\n', f'line {line + 2}', '2049')
    refused(f'data_d\n{name76} 1\n', 'line 2', 'data name', '76 characters', 'paragraph 29')
    refused(f'data_d\nloop_\n{name76}\n1\n', 'line 3', 'data name', '...')
    refused(f'data_{code76}\n_a 1\n', 'line 1', 'data block code', '76 characters', 'paragraph 30')
    refused(f'data_d\nsave_{code76}\n_x 1\nsave_\n', 'line 2', 'save frame code', 'paragraph 30')
    b = parse(CIF2 + f'data_{code76 * 3}\n{name76 * 3} 1\nsave_{code76}\n_x 1\nsave_\n')[0]
    assert len(b.name) == 228 and b[name76 * 3] == '1', b.keys()
    return '2048-character lines in both, refused at 2049; 75-character names in CIF 1.1, ' \
           'refused at 76; CIF 2.0 names of any length'


def c_cif2_bom():
    '''A CIF 2.0 file may have a byte-order mark (U+FEFF) only at its start (section 3.1).'''
    from pyemaps.cifreader import read_cif, CifSyntaxError
    bom = chr(0xFEFF)
    assert parse(bom + CIF2 + 'data_b\n_a [1]\n')[0]['_a'] == ('1',)
    refused(CIF2 + f'data_b\n_a x{bom}y\n', 'line 3, column 5', 'U+FEFF', 'section 3.1')
    refused(CIF2 + f"data_b\n_a 'x'\n_t\n;\n{bom}\n;\n", 'line 6, column 1')
    refused(bom + bom + CIF2 + 'data_b\n_a 1\n', 'line 1, column 1')
    assert parse(f'data_b\n_a x{bom}y\n')[0]['_a'] == f'x{bom}y'      # CIF 1.1: not checked
    with tempfile.TemporaryDirectory() as tmp:                      # a file starting with two
        fn = os.path.join(tmp, 'bom2.cif')
        with open(fn, 'wb') as f:
            f.write(b'\xef\xbb\xbf' * 2 + b'#\\#CIF_2.0\ndata_b\n_a 1\n')
        try:
            read_cif(fn)
        except CifSyntaxError as e:
            assert 'line 1, column 1' in str(e), e
        else:
            raise AssertionError('a CIF 2.0 file starting with two byte-order marks was read')
    return 'one at the start read; one in a value, a text field or a second at the start ' \
           'refused, with line and column; CIF 1.1 unchanged'


def c_errors():
    msgs = [refused("data_e\n_a 'open\n", 'line 2', 'never closed'),
            refused('data_e\n_a\n;never closed\n', 'text field'),
            refused('data_e\nloop_\n_a\n_b\n1 2 3\n', 'not a whole number of rows'),
            refused('data_e\n_a 1\n_a 2\n', 'appears twice'),
            refused('data_e\nstray\n', 'has no data name'),
            refused('_a 1\n', 'before the first data block'),
            refused('data_e\n_a\n_b 2\n', '_a has no value'),
            refused('data_e\nsave_x\n_a 1\n', 'never closed')]
    return f'{len(msgs)} errors, each with its line'


def c_file():
    from pyemaps.cifreader import read_cif
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 'latin.cif')
        with open(fn, 'wb') as f:
            f.write(b'data_l\n_name \'\xc5ngstr\xf6m\'\n')        # Latin-1, not UTF-8
        b = read_cif(fn)[0]
        assert b['_name'] == '\xc5ngstr\xf6m', b['_name']
        fn = os.path.join(tmp, 'bom.cif')
        with open(fn, 'wb') as f:
            f.write(b'\xef\xbb\xbfdata_b\n_x 1\n')
        assert read_cif(fn)[0].name == 'b'
    return 'UTF-8 with BOM and Latin-1 files'


def c_from_cif():
    from pyemaps import Crystal
    si = Crystal.from_cif(TEST_DIR / 'cifdata' / '1010100.cif')
    assert si.name == '1010100', si.name
    return f'{si.name}: {len(si.atoms)} atoms'


CELL = '''_cell_length_a 4.0
_cell_length_b 4.0
_cell_length_c 4.0
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
_symmetry_Int_Tables_number 221
'''


def load(text):
    '''loadCrystalCIFData on CIF text: (name, data, printed output).'''
    import io
    from contextlib import redirect_stdout
    from pyemaps import fileutils
    with tempfile.TemporaryDirectory() as tmp:
        fn = os.path.join(tmp, 't.cif')
        with open(fn, 'w', encoding='utf-8') as f:
            f.write(text)
        buf = io.StringIO()
        with redirect_stdout(buf):
            name, data = fileutils.loadCrystalCIFData(fn)
    return name, data, buf.getvalue()


def c_crystal_name():
    name, _, _ = load('data_188459-ICSD\n' + CELL + 'loop_\n_atom_site_label\n'
                      '_atom_site_fract_x\n_atom_site_fract_y\n_atom_site_fract_z\nFe 0 0 0\n')
    assert name == '188459-icsd', name
    return 'data_188459-ICSD -> 188459-icsd, as in earlier versions'


def c_uiso_variant():
    _, data, _ = load('data_v\n' + CELL + 'loop_\n_atom_site_label\n_atom_site_fract_x\n'
                      '_atom_site_fract_y\n_atom_site_fract_z\n_atom_site_Uiso_or_equiv\n'
                      'Fe 0 0 0 0.011\nO 0.5 0.5 0.5 0.022\n')
    fe, o = data['atoms']
    assert data['dw'] == 'uij', data['dw']
    assert (fe['b11'], fe['b22'], fe['b33'], fe['b12']) == (0.011, 0.011, 0.011, 0.0), fe
    assert o['b33'] == 0.022, o
    return '_atom_site_Uiso_or_equiv read like _atom_site_U_iso_or_equiv'


def c_aniso_by_label():
    text = ('data_a\n' + CELL +
            'loop_\n_atom_site_label\n_atom_site_type_symbol\n_atom_site_fract_x\n'
            '_atom_site_fract_y\n_atom_site_fract_z\n_atom_site_U_iso_or_equiv\n'
            'Fe1 Fe 0 0 0 0.010\nO1 O 0.5 0.5 0.5 0.020\nH1 H 0.25 0.25 0.25 0.050\n'
            # the anisotropic table lists O1 then Fe1, and not H1
            'loop_\n_atom_site_aniso_label\n_atom_site_aniso_U_11\n_atom_site_aniso_U_22\n'
            '_atom_site_aniso_U_33\n_atom_site_aniso_U_12\n_atom_site_aniso_U_13\n'
            '_atom_site_aniso_U_23\n'
            'O1 0.021 0.022 0.023 0.001 0.002 0.003\n'
            'Fe1 0.011 0.012 0.013 0.004 0.005 0.006\n'
            'X9 0.9 0.9 0.9 0 0 0\n')
    _, data, warned = load_warned(text)
    fe, o, h = data['atoms']
    assert data['dw'] == 'uij', data['dw']
    assert [fe[k] for k in ('b11', 'b22', 'b33', 'b12', 'b13', 'b23')] == \
        [0.011, 0.012, 0.013, 0.004, 0.005, 0.006], fe
    assert [o[k] for k in ('b11', 'b22', 'b33', 'b12', 'b13', 'b23')] == \
        [0.021, 0.022, 0.023, 0.001, 0.002, 0.003], o
    assert [h[k] for k in ('b11', 'b22', 'b33', 'b12', 'b13', 'b23')] == \
        [0.05, 0.05, 0.05, 0.0, 0.0, 0.0], h                  # its isotropic U, not 0
    rows = [w for w in warned if 'tensor row' in w]      # (the other: no occupancy column)
    assert len(rows) == 1 and 'ignoring the tensor row of X9' in rows[0], warned
    return 'Fe1, O1 by label (listed in another order); H1 keeps its U_iso; unknown X9 ' \
           'ignored, with a warning'


def c_aniso_b():
    import warnings
    from pyemaps.errors import PyemapsWarning

    text = ('data_b\n' + CELL +
            'loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n'
            '_atom_site_fract_z\n_atom_site_B_iso_or_equiv\n'
            'Fe 0 0 0 0.5\nO 0.5 0.5 0.5 0.7\nN 0.25 0.25 0.25 0.6\n'
            'loop_\n_atom_site_aniso_label\n_atom_site_aniso_B_11\n_atom_site_aniso_B_22\n'
            '_atom_site_aniso_B_33\nO 0.61 0.62 0.63\nN 0.41 0.42 0.43\n')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always', PyemapsWarning)
        _, data, _ = load(text)
    # One warning for the structure, naming every diagonal-only site
    cross = [str(w.message) for w in caught
             if w.category is PyemapsWarning and 'assuming zero cross terms' in str(w.message)]
    assert len(cross) == 1 and 'for O, N:' in cross[0], caught
    fe, o, n = data['atoms']
    assert (n['b11'], n['b22'], n['b33'], n['b12']) == (0.41, 0.42, 0.43, 0), n
    assert data['dw'] == 'bij', data['dw']
    assert (o['b11'], o['b22'], o['b33']) == (0.61, 0.62, 0.63), o
    assert (o['b12'], o['b13'], o['b23']) == (0, 0, 0), o
    assert (fe['b11'], fe['b22'], fe['b33']) == (0.5, 0.5, 0.5), fe
    return 'B tables matched by label too; Fe keeps its B_iso; one cross-term warning for O and N'


def c_single_atom():
    _, data, _ = load('data_s\n' + CELL + '_atom_site_label Fe\n_atom_site_fract_x 0\n'
                      '_atom_site_fract_y 0\n_atom_site_fract_z 0\n_atom_site_occupancy 1.0\n'
                      '_atom_site_B_iso_or_equiv 0.4\n')
    assert len(data['atoms']) == 1, data['atoms']
    at = data['atoms'][0]
    assert at['symb'] == 'FE' or at['symb'].upper() == 'FE', at
    assert at['d-w'] == 0.4 and at['occ'] == 1.0, at
    return 'one atom written without loop_'


def symop_cif(itnum, ops):
    '''CIF text with a space group number and these symmetry operators, one atom.'''
    return ('data_s\n_cell_length_a 5.1\n_cell_length_b 11.9\n_cell_length_c 5.5\n'
            '_cell_angle_alpha 90\n_cell_angle_beta 111.7\n_cell_angle_gamma 90\n'
            f'_symmetry_Int_Tables_number {itnum}\n'
            'loop_\n_space_group_symop_id\n_space_group_symop_operation_xyz\n' +
            ''.join(f"{i} '{op}'\n" for i, op in enumerate(ops, 1)) +
            'loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n'
            '_atom_site_fract_z\nC1 0.1 0.2 0.3\n')


def c_symop_parse():
    from pyemaps.fileutils import _parseSymop
    ref = _parseSymop('-x+1/2,y+1/2,-z+1/2')
    assert ref == (((-1, 0, 0), (0, 1, 0), (0, 0, -1)), (0.5, 0.5, 0.5)), ref
    for op in ("1/2-X,1/2+Y,1/2-Z", "'+1/2 - x, y+0.5, -z+1/2'", "-x-1/2, y-1/2, -z+3/2",
               "y+1/2-x+0-y, 1/2+y, -z+1/2"):
        got = _parseSymop(op)
        assert got is not None and got[0] == ref[0], (op, got)
        assert all(abs(a - b) % 1.0 < 1e-9 for a, b in zip(got[1], ref[1])), (op, got)
    hexop = _parseSymop('-x+y,-x,z+1/3')
    assert hexop == (((-1, 1, 0), (-1, 0, 0), (0, 0, 1)), (0.0, 0.0, 1 / 3)), hexop
    assert _parseSymop('x,-z,-y+1/2,') is not None              # a trailing comma is ignored
    for bad in ('x,y', 'x,y,z,w', 'x,y,q', 'x,,z', 'x,y,1/0', 'x,y,1.5z',
                '1/2,y,z', 'x,x,z', 'x+y,y,2z'):            # determinant 0 or 2: not operators
        assert _parseSymop(bad) is None, bad
    return ('case, spaces, quotes, +, term order, fractions, decimals, hexagonal; invalid and '
            'singular refused')


def c_symop_match():
    '''The operators pick the setting of P21/c (No. 14) however they're written.'''
    p21n = ['x,y,z', '-x+1/2,y+1/2,-z+1/2', '-x,-y,-z', 'x+1/2,-y+1/2,z+1/2']
    cases = {
        'lowercase': (p21n, 2),
        'uppercase, explicit + (glycine, COD 2310002)':
            (['+X,+Y,+Z', '1/2-X,1/2+Y,1/2-Z', '-X,-Y,-Z', '1/2+X,1/2-Y,1/2+Z'], 2),
        'other lattice translations (paracetamol, COD 2104364)':
            (['x, y, z', '-x+1/2, y+1/2, -z+1/2', '-x, -y, -z', 'x-1/2, -y-1/2, z-1/2'], 2),
        'decimals and spaces':
            (['x,y,z', '0.5 - x, 0.5 + y, 0.5 - z', '-x,-y,-z', 'x+0.5,-y+0.5,z+0.5'], 2),
        'P21/c stays setting 1':
            (['x,y,z', '-x,y+1/2,-z+1/2', '-x,-y,-z', 'x,-y+1/2,z+1/2'], 1),
        'P21/a stays setting 3':
            (['x,y,z', '-x+1/2,y+1/2,-z', '-x,-y,-z', 'x+1/2,-y+1/2,z'], 3),
    }
    for name, (ops, setting) in cases.items():
        _, data, _ = load(symop_cif(14, ops))
        got = (data['spg']['number'], data['spg']['setting'])
        assert got == (14, setting), f'{name}: {got}, expected (14, {setting})'
    # C2/c listing the 2-fold only with the C-centering translation added
    c2c = ['x,y,z', 'x+1/2,y+1/2,z', '-x+1/2,y+1/2,-z+1/2', '-x,-y,-z',
           '-x+1/2,-y+1/2,-z', 'x,-y,z+1/2', 'x+1/2,-y+1/2,z+1/2']
    _, data, _ = load(symop_cif(15, c2c))
    got = (data['spg']['number'], data['spg']['setting'])
    assert got == (15, 1), f'C2/c with a centered operator: {got}'
    return f'{len(cases) + 1} ways of writing the operators, each gives its own setting'


# Real structures: cifcases holds the displacement-parameter cases; cifdata/organic the organic
# (molecular) crystals, outside the run_features.py corpus, which reads only cifdata itself
CIFCASES = TEST_DIR / 'cifcases'
ORGANIC = TEST_DIR / 'cifdata' / 'organic'


def c_symop_cod():
    '''Real COD structures whose symmetry operators pyEMAPS 2.9 couldn't match.'''
    from pyemaps import Crystal
    import io
    from contextlib import redirect_stdout
    folder = ORGANIC
    notes = []
    for name, spg, natoms in (('2310002.cif', (14, 2), 10),     # glycine, P 1 21/n 1
                              ('7105574.cif', (61, 1), 20)):    # paracetamol II, P b c a
        with redirect_stdout(io.StringIO()):
            cr = Crystal.from_cif(os.path.join(folder, name))
        got = (cr.spg.number, cr.spg.setting)
        assert got == spg and len(cr.atoms) == natoms, (name, got, len(cr.atoms))
        notes.append(f'{name[:-4]} {spg[0]}/{spg[1]}')
    return ', '.join(notes)


def c_mxtal_axes():
    '''generateMxtal's structure keeps its bond lengths whatever the axes: in monoclinic
    glycine (beta 112 degrees) the default directions, a and c, aren't perpendicular.'''
    import io
    import importlib.metadata as md
    from contextlib import redirect_stdout
    import numpy as np
    from pyemaps import Crystal

    def bonds(xz):
        with redirect_stdout(io.StringIO()):
            cr = Crystal.from_cif(os.path.join(ORGANIC, '2310002.cif'))
            mx = cr.generateMxtal(cellbox=[[0, 0, 0], [2, 2, 2]], xz=xz)
        el = [''.join(c for c in a.symb if c.isalpha()).upper() for a in mx.acoordList]
        x = np.array([a.coord for a in mx.acoordList], dtype=float)
        d = np.linalg.norm(x[:, None] - x[None], axis=2)
        np.fill_diagonal(d, 99.0)
        wrong = []
        # every pair closer than the window's top must be a bond of the right length: a shear
        # stretches or squeezes some (glycine's C-O came out 1.18 and 1.55 A)
        for a, b, top, lo, hi in (('C', 'O', 1.7, 1.24, 1.28), ('N', 'H', 1.4, 1.01, 1.05),
                                  ('C', 'H', 1.4, 1.07, 1.11)):
            ia = [i for i, e in enumerate(el) if e == a]
            ib = [i for i, e in enumerate(el) if e == b]
            near = d[np.ix_(ia, ib)]
            near = near[near < top]
            if not len(near) or near.min() < lo or near.max() > hi:
                wrong.append(f'{a}-{b} {np.round(near.min(), 3) if len(near) else None} to '
                             f'{np.round(near.max(), 3) if len(near) else None} A')
        return wrong

    wrong = bonds([[0, 1, 0], [0, 0, 1]])               # b and c, perpendicular
    assert not wrong, f'b and c: {wrong}'
    version = md.version('emaps')
    if tuple(int(p) for p in version.split('.')[:2]) < (2, 8):
        return f'b and c: bond lengths right (default axes not checked: emaps {version} shears them)'
    wrong = bonds([[1, 0, 0], [0, 0, 1]])               # the default, a and c
    assert not wrong, f'default axes: {wrong}'
    return 'default axes (a, c) and b, c: C-O 1.24-1.28, N-H 1.01-1.05, C-H 1.07-1.11 A'


def c_real_cod():
    '''Real COD structures: every atom's displacement values, by its own label.'''
    import re
    import math
    from pyemaps.cifreader import read_cif
    num = re.compile(r'[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?')

    def value(v):
        m = num.search(v)
        return float(m.group(0)) if m else 0.0

    def col(b, key):
        v = b[key]
        return v if isinstance(v, list) else [v]

    names = sorted(f for f in os.listdir(CIFCASES) if f.endswith('.cif'))
    assert len(names) == 3, names
    # and paracetamol form I, an organic crystal whose table lists only its 11 non-hydrogen atoms
    files = [os.path.join(CIFCASES, n) for n in names] + [os.path.join(ORGANIC, '2104364.cif')]
    notes = []
    for fn in files:
        name = os.path.basename(fn)
        b = read_cif(fn)[0]
        labels = col(b, '_atom_site_label')
        iso = [value(v) for v in col(b, '_atom_site_U_iso_or_equiv')]
        # Compute reciprocal angles independently of the reader's metric inversion.
        a, b_angle, g = (math.radians(value(b['_cell_angle_' + k]))
                         for k in ('alpha', 'beta', 'gamma'))

        def reciprocal_cos(x, y, z):
            return ((math.cos(y)*math.cos(z) - math.cos(x)) /
                    (math.sin(y)*math.sin(z)))

        c12 = reciprocal_cos(g, a, b_angle)
        c13 = reciprocal_cos(b_angle, a, g)
        c23 = reciprocal_cos(a, b_angle, g)
        expected = [[x, x, x, x*c12, x*c13, x*c23] for x in iso]
        aniso = col(b, '_atom_site_aniso_label')
        for r, lab in enumerate(aniso):
            for c, k in enumerate(('11', '22', '33', '12', '13', '23')):
                expected[labels.index(lab)][c] = value(col(b, f'_atom_site_aniso_U_{k}')[r])
        _, data, _ = load(open(fn, encoding='utf-8').read())
        got = [[a[f'b{k}'] for k in ('11', '22', '33', '12', '13', '23')] for a in data['atoms']]
        assert data['dw'] == 'uij' and len(got) == len(labels), (name, data['dw'], len(got))
        wrong = [labels[i] for i in range(len(labels))
                 if any(not math.isclose(x, y, rel_tol=1e-13, abs_tol=1e-15)
                        for x, y in zip(got[i], expected[i]))]
        assert not wrong, f'{name}: wrong displacement parameters for {wrong[:5]}'
        notes.append(f'{name[:-4]} ({len(aniso)} of {len(labels)} atoms anisotropic)')
    return ', '.join(notes)


def load_refused(text, *words):
    '''loadCrystalCIFData must refuse this CIF text with a CIFError naming every word.'''
    from pyemaps.errors import CIFError
    try:
        load(text)
    except CIFError as e:
        missing = [w for w in words if w not in str(e)]
        assert not missing, f'message lacks {missing}: {e}'
        return str(e)
    raise AssertionError(f'not refused: {words}')


SITES = ('loop_\n_atom_site_label\n_atom_site_type_symbol\n_atom_site_fract_x\n'
         '_atom_site_fract_y\n_atom_site_fract_z\n_atom_site_occupancy\n')


def c_value_source():
    import pickle
    from pyemaps.cifreader import CifValue
    b = parse("data_v\n_a ?\n_b '?'\n_c .\n_d \".\"\n_e\n;text\n;\n"
              'loop_\n_x\n1\n"2"\n')[0]
    assert all(isinstance(b[t], CifValue) for t in ('_a', '_b', '_c', '_d', '_e'))
    assert [b[t].quoted for t in ('_a', '_b', '_c', '_d', '_e')] == \
        [False, True, False, True, True]
    assert (b['_a'], b['_b']) == ('?', '?') and isinstance(b['_b'], str)   # still strings
    lines = [b[t].line for t in ('_a', '_b', '_e')]
    assert lines == [2, 3, 7], lines                      # a text field: its opening ";" line
    assert [(v.quoted, v.line) for v in b['_x']] == [(False, 11), (True, 12)], b['_x']
    b2 = parse(CIF2 + "data_v\n_a ?\n_b '''?'''\n_c [? '?']\n")[0]
    assert (b2['_a'].quoted, b2['_b'].quoted) == (False, True)
    assert [v.quoted for v in b2['_c']] == [False, True]
    copy = pickle.loads(pickle.dumps(b['_b']))
    assert copy == '?' and copy.quoted and copy.line == 3
    return "bare ? and . kept apart from quoted '?' and \".\", with their lines, in CIF 1.1 and 2.0"


def c_numbers():
    from pyemaps.cifreader import CifValue
    from pyemaps.fileutils import _cif_number, CifNumber, UNKNOWN, INAPPLICABLE
    good = {'0.65(3)': (0.65, 0.03), '-1.5e-2': (-0.015, None), '3.45E1(12)': (34.5, 1.2),
            '+.5': (0.5, None), '1.': (1.0, None), '12': (12.0, None), '5.4307(2)': (5.4307, 2e-4),
            '1.01(2)': (1.01, 0.02), '-0.0': (-0.0, None)}
    for text, (value, su) in good.items():
        n = _cif_number(CifValue(text))
        assert isinstance(n, CifNumber) and n.value == value, (text, n)
        assert (n.su is None) if su is None else abs(n.su - su) < 1e-15, (text, n)
    # CIF 1.1 syntax, paragraphs 10 and 13 (kept by CIF 2.0): a quoted number is text
    for quoted in ('0.5', '12', '0.65(3)', '?', '.'):
        assert _cif_number(CifValue(quoted, quoted=True)) is None, quoted
    for text in ('1/2', '0.5junk', 'NaN', 'nan', 'inf', 'par', '1e999', '-1e999', '0.5(', '0.5()',
                 '0.5(1)x', '(1)', '1,5', '', ' 0.5', '0x10', '1e', 'e5', '..5', '1.2.3'):
        assert _cif_number(CifValue(text)) is None, (text, _cif_number(CifValue(text)))
    assert _cif_number(CifValue('?')) == UNKNOWN and _cif_number(CifValue('.')) == INAPPLICABLE
    assert _cif_number('?') == UNKNOWN                                    # a plain str is bare
    assert _cif_number(['1']) is None and _cif_number(None) is None
    return (f'{len(good)} numbers with their uncertainties; 1/2, 0.5junk, NaN, par, 1e999 and '
            "others refused; bare ? and . are null markers; quoted values, such as '0.5' and "
            "'?', are text")


def c_site_values():
    '''Unknown, inapplicable and invalid site values stop the import, naming the site.'''
    row = 'Fe1 Fe 0 0 0 1\nO1 O {x} 0.5 0.5 {occ}\n'
    good = 'data_s\n' + CELL + SITES + row.format(x='0.5', occ='0.8')
    _, data, _ = load(good)
    assert [a['occ'] for a in data['atoms']] == [1.0, 0.8], data['atoms']
    msgs = [load_refused('data_s\n' + CELL + SITES + row.format(x='?', occ='1'),
                         'O1', '_atom_site_fract_x = ?', 'line 17', 'unknown coordinate'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='0.5', occ='?'),
                         'O1', '_atom_site_occupancy = ?', 'unknown occupancy'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='0.5', occ="'?'"),
                         'O1', "_atom_site_occupancy = '?'", 'quoted value is text'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='0.5', occ="'0.5'"),
                         'O1', "_atom_site_occupancy = '0.5'", 'quoted value is text',
                         'without quotes'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='"0.5"', occ='1'),
                         'O1', "_atom_site_fract_x = '0.5'", 'quoted value is text'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='0.5', occ='\n;0.5\n;\n'),
                         'O1', '_atom_site_occupancy', 'quoted value is text'),
            load_refused('data_s\n' + CELL.replace('_cell_length_a 4.0', "_cell_length_a '4.0'") +
                         SITES + row.format(x='0.5', occ='1'),
                         "_cell_length_a = '4.0'", 'quoted value is text'),
            load_refused('data_s\n' + CELL + SITES.replace('_atom_site_occupancy\n',
                                                           '_atom_site_U_iso_or_equiv\n') +
                         row.format(x='0.5', occ="'0.02'"),
                         "_atom_site_U_iso_or_equiv = '0.02'", 'quoted value is text'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='0.5', occ='.'),
                         'O1', '_atom_site_occupancy = .', 'inapplicable'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='1/2', occ='1'),
                         'O1', '_atom_site_fract_x = 1/2', 'not a number'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='0.5', occ='0.5junk'),
                         'O1', '0.5junk', 'not a number'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='0.5', occ='par'),
                         'O1', 'par', 'not a number'),
            load_refused('data_s\n' + CELL + SITES + row.format(x='1e999', occ='1'),
                         'O1', '1e999', 'not a number'),
            load_refused('data_s\n' + CELL.replace('4.0\n_cell_length_c', '?\n_cell_length_c') +
                         SITES + row.format(x='0.5', occ='1'),
                         '_cell_length_b = ?', 'unknown cell parameter'),
            load_refused('data_s\n' + CELL.replace('_cell_angle_beta 90', '_cell_angle_beta 90x') +
                         SITES + row.format(x='0.5', occ='1'),
                         '_cell_angle_beta = 90x', 'not a number')]
    return f'{len(msgs)} refused, each naming the site or cell parameter, the data name and the value'


def c_site_columns():
    '''Every site column has one value per site, even across separate tables.'''
    head = 'data_c\n' + CELL
    loop = ('loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n'
            '_atom_site_fract_z\nFe 0 0 0\nO 0.5 0.5 0.5\n')
    msgs = [load_refused(head + loop + 'loop_\n_atom_site_occupancy\n1\n',
                         '_atom_site_occupancy has 1 values for 2 atom sites'),
            load_refused(head + loop.replace('_atom_site_fract_x\n', '').replace(' 0 0 0', ' 0 0')
                         .replace(' 0.5 0.5 0.5', ' 0.5 0.5') + '_atom_site_fract_x 0\n',
                         '_atom_site_fract_x has 1 values for 2 atom sites'),
            load_refused(head + loop + 'loop_\n_atom_site_type_symbol\nFe\nO\nN\n',
                         '_atom_site_label has 2 values for 3 atom sites')]
    _, data, _ = load(head + loop + 'loop_\n_atom_site_occupancy\n1\n0.5\n')
    assert [a['occ'] for a in data['atoms']] == [1.0, 0.5], data['atoms']
    return f'{len(msgs)} short columns refused; a separate occupancy table with every site is read'


DDL1_SITES = ('loop_\n_atom_site_label\n_atom_site_type_symbol\n_atom_site_fract_x\n'
              '_atom_site_fract_y\n_atom_site_fract_z\n_atom_site_occupancy\n'
              '_atom_site_U_iso_or_equiv\n'
              'Fe1 Fe 0 0 0 1 0.011\nO1 O 0.5 0.5 0.5 0.75 0.022\n')


def ddlm(text):
    '''The data names pyEMAPS reads, as CIF_ALIASES lists them, in DDLm spelling.'''
    from pyemaps.fileutils import CIF_ALIASES
    for ddl1, dotted in CIF_ALIASES.items():
        text = text.replace(ddl1 + '\n', dotted + '\n').replace(ddl1 + ' ', dotted + ' ')
    return text


ANISO_TABLE = ('loop_\n_atom_site_aniso_label\n_atom_site_aniso_U_11\n_atom_site_aniso_U_22\n'
               '_atom_site_aniso_U_33\n_atom_site_aniso_U_12\n_atom_site_aniso_U_13\n'
               '_atom_site_aniso_U_23\nO1 0.021 0.022 0.023 0.001 0.002 0.003\n')


def c_ddlm_names():
    _, ddl1, _ = load('data_d\n' + CELL + DDL1_SITES + ANISO_TABLE)
    text = ddlm('data_d\n' + CELL + DDL1_SITES + ANISO_TABLE)
    for name in ('_cell.length_a 4.0', '_atom_site.occupancy\n', '_atom_site.U_iso_or_equiv\n',
                 '_atom_site_aniso.label\n', '_atom_site_aniso.U_23\n'):
        assert name in text, (name, text)
    _, dotted, _ = load(text)
    assert dotted == ddl1, (dotted, ddl1)
    _, cif2, _ = load(CIF2 + text)
    assert cif2 == ddl1, (cif2, ddl1)
    assert [a['occ'] for a in ddl1['atoms']] == [1.0, 0.75]          # read, not defaulted to 1
    fe, o = ddl1['atoms']
    assert ddl1['dw'] == 'uij' and fe['b11'] == 0.011 and o['b23'] == 0.003, ddl1  # U and tensor
    _, by_number, _ = load(text.replace('_symmetry_Int_Tables_number 221',
                                        '_space_group.IT_number 221'))
    assert by_number == ddl1, by_number
    # mixed spellings: both may be given when they agree (as numbers)
    both = ('data_d\n' + CELL + DDL1_SITES + 'loop_\n_atom_site.occupancy\n1.0\n0.750\n')
    _, mixed, _ = load(both)
    assert mixed == load('data_d\n' + CELL + DDL1_SITES)[1], mixed
    msgs = [load_refused(both.replace('0.750', '0.5'), '_atom_site_occupancy', '_atom_site.occupancy',
                         'differ'),
            load_refused('data_d\n' + CELL + '_cell.length_a 4.1\n' + DDL1_SITES,
                         '_cell_length_a = 4.0', '_cell.length_a = 4.1', 'differ'),
            load_refused(text + '_space_group_IT_number 225\n', '_space_group_IT_number = 225',
                         '_symmetry_Int_Tables_number = 221', 'differ'),
            # the tensor's U_11 under both names, in one table
            load_refused(text.replace('_atom_site_aniso.U_23\n',
                                      '_atom_site_aniso.U_23\n_atom_site_aniso_U_11\n')
                         .replace(' 0.003\n', ' 0.003 0.5\n'),
                         '_atom_site_aniso_U_11 = [0.5]', '_atom_site_aniso.U_11 = [0.021]',
                         'differ')]
    return (f'DDLm names of the cell, site table and displacements read like DDL1 (CIF 1.1 and '
            f'2.0), agreeing duplicates read; {len(msgs)} conflicts refused')


def c_space_group_number():
    sites = 'loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n_atom_site_fract_z\nFe 0 0 0\n'
    hm = "_symmetry_space_group_name_H-M 'P m -3 m'\n"
    _, by_number, _ = load('data_g\n' + CELL + sites)
    _, unknown, _ = load('data_g\n' + CELL.replace('number 221', 'number ?') + hm + sites)
    assert unknown['spg'] == by_number['spg'] == {'number': 221, 'setting': 1}, unknown['spg']
    load_refused('data_g\n' + CELL.replace('number 221', 'number 221x') + hm + sites,
                 '_symmetry_Int_Tables_number = 221x', 'not an integer')
    load_refused('data_g\n' + CELL.replace('number 221', "number '221'") + hm + sites,
                 "_symmetry_Int_Tables_number = '221'", 'quoted value is text')
    # Space groups are numbered 1 to 230; another number used to fall back to the symbol
    for number in ('0', '231', '999', '-14'):
        load_refused('data_g\n' + CELL.replace('number 221', f'number {number}') + hm + sites,
                     f'_symmetry_Int_Tables_number = {number} (line 8)',
                     'not a space group number', '1 to 230')
    # The symbol under a DDLm name, and the two names of one symbol must agree
    _, dotted, _ = load('data_g\n' + CELL.replace('number 221', 'number ?') +
                        hm.replace('_symmetry_space_group_name_H-M', '_space_group.name_H-M_full')
                        + sites)
    assert dotted['spg'] == by_number['spg'], dotted['spg']
    load_refused('data_g\n' + CELL.replace('number 221', 'number ?') + hm +
                 "_space_group.name_H-M_full 'P m -3'\n" + sites,
                 "_symmetry_space_group_name_H-M = 'P m -3 m'",
                 "_space_group.name_H-M_full = 'P m -3'", 'differ')
    return ("an unknown (?) number falls back to the H-M symbol; 221x, '221', 0, 231, 999 and -14 "
            'refused; a DDLm symbol name read, and two names of a symbol must agree')


# CIF import plan, phase 5: cross-field checks, and every data name in its DDLm spelling

ONE_SITE = 'loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n_atom_site_fract_z\nFe 0 0 0\n'


def c_cell():
    '''A cell has positive lengths, angles from 0 to 180 degrees and a positive volume.'''
    p1 = CELL.replace('number 221', 'number 1')

    def cell(text, **values):
        for key, value in values.items():
            tag = f'_cell_length_{key}' if len(key) == 1 else f'_cell_angle_{key}'
            old = next(line for line in text.splitlines() if line.startswith(tag + ' '))
            text = text.replace(old, f'{tag} {value}')
        return 'data_c\n' + text + ONE_SITE

    msgs = [load_refused(cell(p1, b='0'), '_cell_length_b = 0 (line 3)', 'length must be positive'),
            load_refused(cell(p1, c='-4.0'), '_cell_length_c = -4.0', 'length must be positive')]
    for angle in ('0', '180', '200', '-90'):
        msgs.append(load_refused(cell(p1, beta=angle), f'_cell_angle_beta = {angle} (line 6)',
                                 'more than 0 and less than 180 degrees'))
    for alpha, beta, gamma in (('60', '60', '150'), ('120', '120', '120'), ('60', '60', '120'),
                               ('100', '30', '50')):
        msgs.append(load_refused(cell(p1, alpha=alpha, beta=beta, gamma=gamma),
                                 f'_cell_angle_alpha = {alpha}, _cell_angle_beta = {beta}, '
                                 f'_cell_angle_gamma = {gamma}', 'make no cell',
                                 'less than the sum of the other two'))
    # Oblique cells that exist load, the flattest of them too
    for alpha, beta, gamma in (('60', '60', '60'), ('120', '100', '100'), ('60', '60', '119.9')):
        _, data, _ = load(cell(p1, alpha=alpha, beta=beta, gamma=gamma))
        assert data['cell']['gamma'] == float(gamma), data['cell']
    return f'{len(msgs)} impossible cells refused, naming the values; three oblique cells load'


def c_duplicate_labels():
    '''A label names one site, a dummy site too; an unknown (?) label names none.'''
    head = 'data_l\n' + CELL + FLAGGED
    fe, o, third = (head.count('\n') + k for k in (1, 2, 3))           # the rows' lines
    again = FE1.replace(' 0 0 0 ', ' 0.25 0.25 0.25 ')
    msgs = [load_refused(head + FE1 + O1 + again, f'data_l, _atom_site_label = Fe1 (line {third})',
                         f'another site (line {fe}) has this label', 'its own label'),
            load_refused(head + FE1 + O1 + Q1.replace('Q1', 'O1'),
                         f'_atom_site_label = O1 (line {third})', f'another site (line {o})')]
    unknown = FE1.replace('Fe1 ', '? ') + O1.replace('O1 ', '? ')
    _, data, _ = load(head + unknown)
    assert len(data['atoms']) == 2, data['atoms']
    return f'{len(msgs)} repeated labels refused (one on a dummy site); two ? labels load'


def c_symmetry_operators():
    '''Every operator must parse; operators under two names must be the same operators.'''
    ops = ['x,y,z', '-x,y+1/2,-z+1/2', '-x,-y,-z', 'x,-y+1/2,z+1/2']       # P21/c, setting 1
    text = symop_cif(14, ops)
    _, ref, _ = load(text)
    assert ref['spg'] == {'number': 14, 'setting': 1}, ref['spg']
    # DDLm names, and both names with the same operators, in another order and spelling
    dotted = text.replace('_space_group_symop_operation_xyz', '_space_group_symop.operation_xyz')
    older = ('loop_\n_symmetry_equiv_pos_as_xyz\n'
             "'-X,-Y,-Z'\n'X, -Y+0.5, Z+0.5'\n'x,y,z'\n'-x, 1/2+y, 1/2-z'\n")
    for variant in (dotted, text + older, dotted + older,
                    text.replace('_space_group_symop_operation_xyz', '_symmetry_equiv.pos_as_xyz')):
        assert load(variant)[1] == ref, variant
    msgs = [load_refused(text + older.replace("'-X,-Y,-Z'\n", ''),
                         '_space_group_symop_operation_xyz and _symmetry_equiv_pos_as_xyz list '
                         'different symmetry operators')]
    for bad in ('x,y,q', 'x,y', '1/2,y,z', 'x+1/0,y,z', '?'):
        quoted = bad if bad == '?' else f"'{bad}'"
        msgs.append(load_refused(text.replace("'-x,-y,-z'", quoted),
                                 f'_space_group_symop_operation_xyz = {quoted} (line 14)',
                                 'not a symmetry operator'))
    return f'DDLm, older and both names read alike; {len(msgs)} refused'


# Space group identification: exact operators, exact symbols, and named settings

HM = '_symmetry_space_group_name_H-M'
P21N = ['x,y,z', '-x+1/2,y+1/2,-z+1/2', '-x,-y,-z', 'x+1/2,-y+1/2,z+1/2']     # 14, setting 2
P2M = ['x,y,z', '-x,y,-z', '-x,-y,-z', 'x,-y,z']                            # 10, unique axis b


def spg_cif(number=None, symbols=(), ops=(), setting=None):
    '''CIF text with this space group data, each part only if given, and one atom.'''
    text = ('data_s\n_cell_length_a 5.1\n_cell_length_b 11.9\n_cell_length_c 5.5\n'
            '_cell_angle_alpha 90\n_cell_angle_beta 111.7\n_cell_angle_gamma 90\n')
    if number is not None:
        text += f'_symmetry_Int_Tables_number {number}\n'
    text += ''.join(f"{tag} '{symbol}'\n" for tag, symbol in symbols)
    if setting is not None:
        text += f'_symmetry_space_group_setting {setting}\n'
    if ops:
        text += 'loop_\n_symmetry_equiv_pos_as_xyz\n' + ''.join(f"'{op}'\n" for op in ops)
    return text + ('loop_\n_atom_site_label\n_atom_site_fract_x\n_atom_site_fract_y\n'
                   '_atom_site_fract_z\nC1 0.1 0.2 0.3\n')


def spg(text):
    '''The (number, setting) the loader finds.'''
    data = load(text)[1]['spg']
    return data['number'], data['setting']


def spg_refused(text, *words):
    '''The loader must refuse this CIF text with an SPGError (more than one setting) naming
    every word.'''
    from pyemaps.errors import SPGError
    try:
        load(text)
    except SPGError as e:
        missing = [w for w in words if w not in str(e)]
        assert not missing, f'message lacks {missing}: {e}'
        return str(e)
    raise AssertionError(f'not refused: {words}')


def centred(ops, *translations):
    '''The operators, each again with each centring translation added.'''
    out = list(ops)
    for t in translations:
        out += [','.join(f'{part}+{shift}' if shift else part
                         for part, shift in zip(op.split(','), t)) for op in ops]
    return out


def c_space_group_symbol():
    '''Without operators or a number, a symbol must be one of pyEMAPS' own.'''
    # Symbols that begin a longer one crashed the old prefix match with an IndexError
    for symbol, number in (('P 3', 143), ('I -4', 82), ('F m -3', 202), ('P 4', 75)):
        assert spg(spg_cif(symbols=[(HM, symbol)])) == (number, 1), symbol
    # Spaces, case, underscores and a suffix such as :b don't matter
    for symbol in ('P 21/c', 'p21/C', 'P2_1/c', 'P 21/c :b'):
        assert spg(spg_cif(symbols=[(HM, symbol)])) == (14, 1), symbol
    # A full symbol isn't pyEMAPS' own. It used to give P 1 (No. 1) without a word
    msgs = [load_refused(spg_cif(symbols=[(HM, 'P 1 21/c 1')]),
                         f"data_s, {HM} = 'P 1 21/c 1' (line 8)",
                         'not a space group symbol pyEMAPS knows', '_space_group_IT_number')]
    # The next symbol that pyEMAPS knows is read
    assert spg(spg_cif(symbols=[(HM, 'P 1 21/c 1'), ('_space_group_name_H-M_alt', 'P 21/c')])) \
        == (14, 1)
    assert spg(spg_cif(symbols=[('_space_group.name_H-M_ref', 'P 21/c')])) == (14, 1)
    # A symbol of several settings needs the setting, or the operators
    msgs.append(spg_refused(spg_cif(symbols=[(HM, 'P 21/n')]),
                            'space group 14, settings 2 (P 21/n), 5 (P 21/n)',
                            'Give the symmetry operators', '_symmetry_space_group_setting'))
    msgs.append(spg_refused(spg_cif(symbols=[(HM, 'I 41/a')]), 'space group 88, settings 1'))
    assert spg(spg_cif(symbols=[(HM, 'P 21/n')], setting=5)) == (14, 5)
    assert spg(spg_cif(symbols=[(HM, 'I 41/a')], setting=2)) == (88, 2)
    msgs.append(load_refused(spg_cif(symbols=[(HM, 'P 21/n')], setting=1),
                             '_symmetry_space_group_setting = 1 (line 9)',
                             'not one of the settings', 'settings 2 (P 21/n), 5 (P 21/n)'))
    msgs.append(load_refused(spg_cif(symbols=[(HM, '?')]), 'data_s: no space group'))
    msgs.append(load_refused(spg_cif(), 'data_s: no space group', '_space_group_IT_number',
                             '_space_group_symop_operation_xyz', HM))
    return (f'4 short symbols that crashed, 4 spellings of P 21/c and 2 later names read; '
            f'{len(msgs)} refused, P 1 21/c 1 among them')


def c_space_group_settings():
    '''A number without operators: one setting, or a symbol or a setting to choose one.'''
    msgs = [spg_refused(spg_cif(14), 'data_s: the space group data name space group 14, '
                        'settings 1 (P 21/c), 2 (P 21/n), 3 (P 21/a), 4 (P 21/a), 5 (P 21/n), '
                        '6 (P 21/b) in pyEMAPS')]
    assert spg(spg_cif(14, symbols=[(HM, 'P 21/c')])) == (14, 1)
    msgs.append(spg_refused(spg_cif(14, symbols=[(HM, 'P 21/n')]), 'settings 2 (P 21/n), 5'))
    assert spg(spg_cif(14, symbols=[(HM, 'P 21/n')], setting=5)) == (14, 5)
    assert spg(spg_cif(14, setting=3)) == (14, 3)
    assert spg(spg_cif(221)) == (221, 1)
    msgs.append(load_refused(spg_cif(221, setting=2), '_symmetry_space_group_setting = 2',
                             'not one of the settings', 'space group 221, setting 1 (P m -3 m)'))
    return f'a symbol or a setting chooses among the settings; {len(msgs)} refused'


def c_symop_exact():
    '''The operators decide, and must be exactly a setting's: with its centring translations,
    nothing missing and nothing more.'''
    half = '1/2'
    cases = {'C 2/m': (centred(P2M, (half, half, 0)), (12, 1)),
             'A 2/m': (centred(P2M, (0, half, half)), (12, 2)),
             'I 2/m': (centred(P2M, (half, half, half)), (12, 3)),
             'P 21/n': (P21N, (14, 2))}
    for name, (ops, expected) in cases.items():
        for number in (expected[0], '?'):        # with the number, and without
            got = spg(spg_cif(number, ops=ops))
            assert got == expected, f'{name}, number {number}: {got}'
    # The full symbol isn't read, but the operators are
    assert spg(spg_cif(symbols=[(HM, 'P 1 21/c 1')], ops=P21N)) == (14, 2)
    msgs = [
        # P -1's operators, under No. 14, and P 2/m's under No. 2
        load_refused(spg_cif(14, ops=['x,y,z', '-x,-y,-z']),
                     "data_s: the symmetry operators (_symmetry_equiv_pos_as_xyz) aren't those "
                     'of space group 14, settings 1 (P 21/c)',
                     'They are those of space group 2, setting 1 (P -1): check '
                     '_symmetry_Int_Tables_number.'),
        load_refused(spg_cif(2, ops=P2M), 'those of space group 10, setting 1 (P 2/m)'),
        # A centring translation too few, and one too many
        load_refused(spg_cif(12, ops=P2M), "aren't those of space group 12", 'P 2/m'),
        load_refused(spg_cif(10, ops=centred(P2M, (half, half, half))),
                     'those of space group 12, setting 3 (I 2/m)'),
        # Another origin: the inversion centre at 1/8,0,0
        load_refused(spg_cif('?', ops=['x,y,z', '-x+1/4,-y,-z']),
                     "aren't those of any space group setting in pyEMAPS",
                     "one of pyEMAPS' settings, with its axes, origin and centring"),
        # _symmetry_space_group_setting must agree with the operators
        load_refused(spg_cif(14, ops=P21N, setting=1),
                     '_symmetry_space_group_setting = 1', 'the symmetry operators',
                     'are those of space group 14, setting 2 (P 21/n)'),
    ]
    assert spg(spg_cif(14, ops=P21N, setting=2)) == (14, 2)
    return (f'C, A and I centring and P 21/n, with and without the number; {len(msgs)} refused, '
            'naming the setting the operators are')


def c_space_group_cod():
    '''The collection's files: 1010188 is I 2/m, and the four that fail say why.'''
    import io
    from contextlib import redirect_stdout
    from pyemaps import Crystal
    folder = TEST_DIR / 'cifdata'
    # I 1 2/m 1 (No. 12) lists the I-centring translation; it used to load as C 2/m
    assert spg(open(folder / '1010188.cif', encoding='utf-8').read()) == (12, 3)
    with redirect_stdout(io.StringIO()):
        assert (Crystal.from_cif(folder / '1010188.cif').spg.setting) == 3
    failures = {'1010115': ('space group 31, setting 1 (P m n 21)',),
                '1010195': ('space group 225, setting 1 (F m -3 m)',
                            'the file lists 8 operators, and the setting has 192'),
                '1010197': ('space group 74, setting 1 (I m m a)',),
                '1010198': ('space group 74, setting 1 (I m m a)',)}
    for name, words in failures.items():
        load_refused(open(folder / f'{name}.cif', encoding='utf-8').read(),
                     f"data_{name}: the symmetry operators (_symmetry_equiv_pos_as_xyz) aren't "
                     'those of', *words)
    return ('1010188 is setting 3 (I 2/m); 1010115 (P n m 21), 1010195 (8 of 192 operators), '
            '1010197 and 1010198 (I m a m) refused, naming the setting')


def dotted_names():
    '''The data names pyEMAPS reads, and their older DDL1 names, each with its own DDLm form.'''
    from pyemaps.fileutils import CIF_ALIASES, CIF_OLD_NAMES
    names = {k.lower(): v for k, v in CIF_ALIASES.items()}
    for others in CIF_OLD_NAMES.values():
        for old in others:
            dotted = [n for n in others if '.' in n and n.replace('.', '_', 1).lower() == old.lower()]
            if dotted:
                names[old.lower()] = dotted[0]
    return names


def c_ddlm_corpus():
    '''
    Every tracked CIF reads the same, as CIF 1.1 and as CIF 2.0, with every data name pyEMAPS
    reads written in its DDLm spelling: the same crystal, the same warnings and the same
    errors, the data names in them aside.
    '''
    import io
    import re
    import warnings
    from contextlib import redirect_stdout
    from pyemaps.errors import PyemapsWarning
    from pyemaps.fileutils import loadCrystalCIFData
    names = dotted_names()
    back = {v.lower(): k for k, v in names.items()}
    # Every kind of data the loader reads has its DDLm name, and the older names theirs
    required = {'_cell_length_a', '_atom_site_label', '_atom_site_occupancy',
                '_atom_site_b_iso_or_equiv', '_atom_site_u_iso_or_equiv', '_atom_site_aniso_label',
                '_atom_site_aniso_u_11', '_atom_site_aniso_beta_23', '_atom_site_adp_type',
                '_atom_site_thermal_displace_type', '_space_group_it_number',
                '_symmetry_int_tables_number', '_symmetry_space_group_name_h-m',
                '_space_group_symop_operation_xyz', '_symmetry_equiv_pos_as_xyz'}
    assert required <= set(names), sorted(required - set(names))

    def rename(text):
        count = 0

        def one(m):
            nonlocal count
            new = names.get(m[2].lower())
            count += new is not None
            return m[1] + (new or m[2])
        return re.sub(r'(?m)^(\s*)(_\S+)', one, text), count

    def same_names(message):
        return re.sub(r'_[\w.\-\[\]]+', lambda m: back.get(m[0].lower(), m[0]).lower(), message)

    def run(path):
        '''('loaded', name, data, warnings) or (error class, message, None, warnings).'''
        with warnings.catch_warnings(record=True) as caught, redirect_stdout(io.StringIO()):
            warnings.simplefilter('always', PyemapsWarning)
            try:
                result = ('loaded', *loadCrystalCIFData(path))
            except Exception as e:
                result = (type(e).__name__, same_names(str(e).replace(str(path), '<file>')), None)
        return (*result, [same_names(str(w.message)) for w in caught
                          if w.category is PyemapsWarning])

    files = sorted(set(TEST_DIR.glob('cifdata/**/*.cif')) | set(TEST_DIR.glob('cifcases/*.cif'))
                   | set(TEST_DIR.parent.glob('samples/**/*.cif')))
    assert len(files) == 110, len(files)
    renamed = refused = 0
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            dotted, count = rename(f.read_bytes().decode('utf-8'))
            assert count >= 11, (f.name, count)          # the cell, number and site names at least
            renamed += count
            ref = run(f)
            refused += ref[0] != 'loaded'
            for version, text in (('CIF 1.1', dotted), ('CIF 2.0', CIF2 + dotted)):
                path = os.path.join(tmp, f.name)
                with open(path, 'w', encoding='utf-8') as out:
                    out.write(text)
                got = run(path)
                assert got == ref, (f.name, version, got, ref)
    return (f'{len(files)} files read alike ({refused} refused alike), {renamed} data names '
            'renamed; as CIF 1.1 and as CIF 2.0')


# CIF import plan, phase 2: dummy sites and unknown elements

def load_warned(text):
    '''load(), with the PyemapsWarning messages instead of the printed output.'''
    import warnings
    from pyemaps.errors import PyemapsWarning
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always', PyemapsWarning)
        name, data, _ = load(text)
    return name, data, [str(w.message) for w in caught if w.category is PyemapsWarning]


FLAGGED = ('loop_\n_atom_site_label\n_atom_site_type_symbol\n_atom_site_fract_x\n'
           '_atom_site_fract_y\n_atom_site_fract_z\n_atom_site_occupancy\n'
           '_atom_site_U_iso_or_equiv\n_atom_site_calc_flag\n')
FE1, O1, N1 = ('Fe1 Fe 0 0 0 1 0.011 d\n', 'O1 O 0.5 0.5 0.5 1 0.022 calc\n',
               'N1 N 0.25 0.25 0.25 0.5 0.033 c\n')
Q1 = 'Q1 Q ? ? ? ? ? dum\n'          # a dummy site: a peak, of no element, with nothing known


def c_dummy_sites():
    '''Dummy sites (_atom_site_calc_flag dum) are left out, with one warning, wherever they are
    and whatever their values; sites flagged d, calc, c, ? or . are atoms.'''
    head = 'data_flags\n' + CELL + FLAGGED
    _, ref, warned = load_warned(head + FE1 + O1 + N1)
    assert [a['occ'] for a in ref['atoms']] == [1, 1, 0.5] and not warned, (ref, warned)
    for rows in (Q1 + FE1 + O1 + N1, FE1 + O1 + Q1 + N1,
                 FE1 + O1 + N1 + 'Q1 Q 0.1 0.2 0.3 1.25 0.5 DUM\n'):
        _, data, warned = load_warned(head + rows)
        assert data == ref, (rows, data['atoms'])      # the U values stay with their sites
        assert len(warned) == 1 and 'leaving out dummy site Q1 (' in warned[0], warned
    _, data, warned = load_warned(head + Q1 + FE1 + Q1.replace('Q1', 'Q2') + O1 + N1)
    assert data == ref and len(warned) == 1 and 'dummy sites Q1, Q2 (' in warned[0], warned
    ddlm_flag = head.replace('_atom_site_calc_flag', '_atom_site.calc_flag')
    assert load_warned(ddlm_flag + Q1 + FE1 + O1 + N1)[1] == ref
    nulls = FE1.replace(' d\n', ' ?\n') + O1.replace(' calc\n', ' .\n') + N1
    assert load_warned(head + nulls)[1:] == (ref, [])
    load_refused(head + FE1.replace(' 0 0 0 ', ' ? 0 0 '), 'Fe1', 'unknown coordinate')
    load_refused(head + FE1.replace(' d\n', ' x\n'), 'Fe1', '_atom_site_calc_flag = x',
                 'not a calculation flag', 'd, calc, c, dum')
    load_refused(head + FE1.replace(' d\n', " '?'\n"), "_atom_site_calc_flag = '?'",
                 'not a calculation flag')
    load_refused(head + Q1 + Q1.replace('Q1', 'Q2'), 'every atom site is a dummy site')
    # A dummy's row in the tensor table isn't read either, nor reported as unmatched
    aniso = ('loop_\n_atom_site_aniso_label\n_atom_site_aniso_U_11\n_atom_site_aniso_U_22\n'
             '_atom_site_aniso_U_33\n_atom_site_aniso_U_12\n_atom_site_aniso_U_13\n'
             '_atom_site_aniso_U_23\nFe1 0.01 0.012 0.014 0.001 0.002 0.003\n')
    _, with_tensors, _ = load_warned(head + FE1 + O1 + N1 + aniso)
    _, data, out = load(head + FE1 + Q1 + O1 + N1 + aniso + 'Q1 ? ? ? ? ? ?\n')
    assert data == with_tensors and 'atom site list' not in out, (data, out)
    return 'left out, first, middle or last, with ? values or real ones, with or without a ' \
           'tensor row: same model as without them, one warning naming them; DDLm flag name; ' \
           'dummy-only refused'


def c_unknown_species():
    '''An atom whose element pyEMAPS doesn't know stops the import; it used to be dropped,
    with only a printed message. A dummy site needs no element.'''
    head = 'data_sp\n' + CELL + FLAGGED
    line = (head + FE1).count('\n') + 1
    load_refused(head + FE1 + 'X1 Xx 0.5 0.5 0.5 1 0.02 d\n', 'data_sp, X1',
                 f'_atom_site_type_symbol = Xx (line {line})', 'not a chemical element',
                 '_atom_site_calc_flag dum')
    no_symbol = ('data_sp\n' + CELL + 'loop_\n_atom_site_label\n_atom_site_fract_x\n'
                 '_atom_site_fract_y\n_atom_site_fract_z\nFe1 0 0 0\nQ1 0.5 0.5 0.5\n')
    load_refused(no_symbol, '_atom_site_label = Q1', 'not a chemical element')
    _, data, warned = load_warned(head + FE1 + Q1)
    assert len(data['atoms']) == 1 and len(warned) == 1, (data, warned)
    return 'Xx (type symbol) and Q1 (label) refused, naming the site and line; Q as a dummy is fine'


# The collection's files with a dummy site, and its label
DUMMY_COD = {'1010136': 'H1', '1010138': 'H1', '1010139': 'H1', '1010140': 'H1',
             '1010141': 'H1', '1010155': 'H1', '1010171': 'O2', '1010172': 'O2'}


def c_dummy_cod():
    '''Each collection file with a dummy site reads exactly as if its dummy row weren't there.
    The dummies sit at -1,-1,-1, an atom's position (the origin), so they used to add a
    fictitious atom there.'''
    for code, label in DUMMY_COD.items():
        text = (TEST_DIR / 'cifdata' / f'{code}.cif').read_bytes().decode('latin-1')
        rows = [r for r in text.splitlines(keepends=True) if r.rstrip().endswith(' dum')]
        assert len(rows) == 1 and rows[0].startswith(label + ' '), (code, rows)
        _, data, warned = load_warned(text)
        _, without, none = load_warned(text.replace(rows[0], ''))
        assert data == without, code
        # The other warnings (these files have no displacement parameters) are the same
        dummy = [w for w in warned if 'dummy' in w]
        assert len(dummy) == 1 and f'dummy site {label} (' in dummy[0], warned
        assert [w for w in warned if 'dummy' not in w] == none, (warned, none)
    return f'{len(DUMMY_COD)} files, each with one dummy-site warning'


def factors(crystal, sftype, smax=0.6):
    '''Complex structure factors by Miller index, as run_occupancy.py computes them.'''
    rows = crystal.generateCSF(kv=100, smax=smax, sftype=sftype)[1:]
    return {r['hkl']: complex(r['amp_re'], r['phase_im']) for r in rows}


def c_dummy_1010139():
    '''
    1010139, (NH4)2VF5.H2O in F m -3: F1 and O1 share a site (0.83 + 0.17), and H1, flagged
    dum, stands for 32 x 1.25 = 40 H a cell, the formula's 10 H times Z = 4, at -1,-1,-1:
    V1's position. Its structure factors, X-ray and electron, equal those of an independent
    model of the four real sites (an XTL file), wherever the dummy row is and whatever it
    says; with H at the origin, they differ.
    '''
    import warnings
    import numpy as np
    from pyemaps import Crystal
    from pyemaps.errors import PyemapsWarning
    text = (TEST_DIR / 'cifdata' / '1010139.cif').read_bytes().decode('latin-1')
    text = text.replace('\r\n', '\n')
    dummy = 'H1 H1+ 32 f -1. -1. -1. 1.25 0 dum\n'
    assert dummy in text
    variants = {'as published': text,
                'dummy row first': text.replace(dummy, '').replace('N1 N3-', dummy + 'N1 N3-'),
                'unknown values': text.replace(dummy, 'H1 H1+ 32 f ? ? ? ? 0 dum\n'),
                'other position': text.replace(dummy, 'H1 H1+ 32 f 0.1 0.2 0.3 1.25 0 dum\n')}
    # The loader keeps the ions pyEMAPS has scattering factors for (F1-, O2-) and reads N3-
    # as N. It keeps V3+ where emaps' table has it: emaps 2.13.0 and earlier list it in lower
    # case, so V3+ was read as V. The XTL reference uses the same scatterers, and no
    # displacement parameters, as the CIF has none (B = 0.05)
    from pyemaps.scattering.sct_dec import sct_cifsymbtable
    v = 'V3+' if 'V3+' in sct_cifsymbtable else 'V'
    xtl = ('crystal ref: dw = iso occ = par\ncell 8.42 8.42 8.42 90 90 90\n'
           f'atom N 0.25 0.25 0.25 0.05 1\natom {v} 0 0 0 0.05 1\n'
           'atom F1- 0.24 0 0 0.05 0.83\natom O2- 0.24 0 0 0.05 0.17\nspg 202 1\n')
    with tempfile.TemporaryDirectory() as tmp, warnings.catch_warnings():
        warnings.simplefilter('ignore', PyemapsWarning)

        def crystal(name, content):
            path = os.path.join(tmp, name)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(content)
            return Crystal.from_cif(path) if name.endswith('.cif') else Crystal.from_xtl(path)

        ref = crystal('ref.xtl', xtl)
        with_h = crystal('h.xtl', xtl.replace('spg', 'atom H 0 0 0 0.05 1\nspg'))
        cifs = {k: crystal(f'v{i}.cif', v) for i, (k, v) in enumerate(variants.items())}
    for sftype in (1, 3):
        expected = factors(ref, sftype)
        hkl = list(expected)
        assert len(hkl) > 50, len(hkl)
        for name, cr in cifs.items():
            got = factors(cr, sftype)
            assert list(got) == hkl, (name, sftype)
            np.testing.assert_allclose([got[h] for h in hkl], [expected[h] for h in hkl],
                                       rtol=1e-6, atol=1e-8, err_msg=f'{name}, sftype {sftype}')
        h = factors(with_h, sftype)
        assert not np.allclose([h[k] for k in hkl], [expected[k] for k in hkl],
                               rtol=1e-6, atol=1e-8), f'H at the origin changes nothing ({sftype})'
    return f'{len(hkl)} reflections, sftype 1 and 3, {len(variants)} versions of the dummy row'


def main():
    for name, fn in (('data items and special values', c_items),
                     ('case-insensitive names and reserved words', c_case),
                     ('quoted values', c_quotes),
                     ('text fields', c_text_field),
                     ('comments', c_comments),
                     ('loops', c_loop),
                     ('several data blocks, save frames, global_', c_blocks),
                     ('CIF 2.0 quoting', c_cif2),
                     ('CIF 2.0 lists and tables', c_cif2_lists),
                     ('CIF 2.0 lists and tables in loops', c_cif2_loops),
                     ('CIF 2.0 syntax errors', c_cif2_errors),
                     ('a CIF 2.0 crystal file', c_cif2_crystal),
                     ('CIF 1.1 files keep brackets as text', c_cif1_brackets),
                     ('"$" can\'t start an unquoted value', c_reserved_lead),
                     ('the CIF 2.0 code', c_cif2_heading),
                     ('CIF 2.0 text prefix and line folding', c_cif2_text_fields),
                     ('CIF 2.0 files are UTF-8', c_cif2_utf8),
                     ('Unicode data names', c_unicode_names),
                     ('data block names are unique in a file', c_block_names),
                     ('line and name length limits', c_lengths),
                     ('CIF 2.0 byte-order mark only at the start', c_cif2_bom),
                     ('syntax errors are refused with their line', c_errors),
                     ('file encodings', c_file),
                     ('Crystal.from_cif reads a corpus file', c_from_cif),
                     ('the crystal name is the data block name in lower case', c_crystal_name),
                     ('_atom_site_Uiso_or_equiv is read (it crashed before)', c_uiso_variant),
                     ('anisotropic U matched to atoms by label', c_aniso_by_label),
                     ('anisotropic B matched to atoms by label', c_aniso_b),
                     ('a single atom written without loop_', c_single_atom),
                     ('real COD structures: displacement parameters by label', c_real_cod),
                     ('symmetry operators parsed into rotation and translation', c_symop_parse),
                     ('symmetry operators pick the setting however written', c_symop_match),
                     ('real COD structures with uppercase symmetry operators', c_symop_cod),
                     ('generateMxtal keeps bond lengths with oblique axes', c_mxtal_axes),
                     ('values keep whether they were quoted, and their line', c_value_source),
                     ('numbers are read whole, with their uncertainty', c_numbers),
                     ('unknown and invalid site values stop the import', c_site_values),
                     ('every site column has one value per site', c_site_columns),
                     ('DDLm names for the cell, the site table and displacements', c_ddlm_names),
                     ('space group number: unknown or invalid', c_space_group_number),
                     ('a cell must exist', c_cell),
                     ('a site label names one site', c_duplicate_labels),
                     ('symmetry operators: valid, and alike under each name', c_symmetry_operators),
                     ('space group symbols: pyEMAPS\' own, exactly', c_space_group_symbol),
                     ('a space group number with several settings', c_space_group_settings),
                     ('symmetry operators are exactly a setting\'s', c_symop_exact),
                     ('the collection\'s files: 1010188 and the four that fail',
                      c_space_group_cod),
                     ('every tracked CIF reads alike in DDLm names, as CIF 1.1 and 2.0',
                      c_ddlm_corpus),
                     ('dummy sites are left out, with one warning', c_dummy_sites),
                     ('an element pyEMAPS doesn\'t know stops the import', c_unknown_species),
                     ('the collection\'s files with a dummy site', c_dummy_cod),
                     ('1010139: structure factors of the four real sites', c_dummy_1010139)):
        check(name, fn)
    for name, ok, msg in RESULTS:
        print(f'{"PASS" if ok else "FAIL"}  {name}: {msg}')
    failed = [r for r in RESULTS if not r[1]]
    if failed:
        print(f'------ CIF reader checks FAILED: {len(failed)} of {len(RESULTS)} ------')
        return 1
    print(f'++++++ CIF reader checks SUCCEEDED: {len(RESULTS)} checks ++++++')
    return 0


if __name__ == '__main__':
    os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
    sys.exit(main())
