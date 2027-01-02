# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Checks for the pyEMAPS assistant (pyemaps/assistant, pyemaps -a) that need no model: the
tools' results against pyEMAPS, the code they give, the conversation's handling of the model's
replies (with a stand-in model), the local-only address check, the saved notebook, the chat's
prompt and answers, and the command line.

    python run_assistant.py     # any arguments (such as ci_sanity's "-bc all") are ignored

The 4D-STEM checks need the full pyEMAPS with an activated license, and the checks on a scan of
the user's own also need the adftest900.im3 sample data; without them they are skipped. The
prompt's checks need the assistant extra (pip install "pyemaps[assistant]"). The answers of a
real model are checked by hand (user_guide/assistant.rst gives the trial's results).

Exits 1 if any check fails.
'''
import builtins
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
os.environ.setdefault('MPLBACKEND', 'Agg')

# pyEMAPS' display switches matplotlib to TkAgg on Windows whatever MPLBACKEND says: switch back,
# so that no code run here opens a window and waits
import matplotlib                                   # noqa: E402
import pyemaps.display                              # noqa: E402,F401
matplotlib.use('Agg', force=True)

import numpy as np                                  # noqa: E402

from pyemaps import Crystal                         # noqa: E402
from pyemaps.assistant import agent, ollama, recipes, tools   # noqa: E402
from pyemaps.assistant.tools import ToolError, Toolset        # noqa: E402

RESULTS = []


class Skip(Exception):
    pass


def check(name, fn):
    try:
        out = fn()
        RESULTS.append((name, True, out or ''))
    except Skip as e:
        RESULTS.append((name, None, str(e)))
    except AssertionError as e:
        RESULTS.append((name, False, str(e) or 'assertion failed'))
    except Exception as e:
        RESULTS.append((name, False, f'{type(e).__name__}: {e}'))


def code_blocks(text):
    return '\n'.join(re.findall(r'```[a-zA-Z]*\s*\n(.*?)```', text, re.S))


def run_code(code, name, imports):
    '''Run a notebook cell, as the user would, in a temporary folder and without windows; the
    names it defined come back.'''
    code = code.replace('bShow=True', 'bShow=False').replace('StackImage.showMatchedDBDP()',
                                                             'pass')
    here = os.getcwd()
    ns = {}
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            with contextlib.redirect_stdout(io.StringIO()):     # what the cells print
                exec(compile(imports + '\n' + code, name, 'exec'), ns)
        finally:
            os.chdir(here)
            # the diffraction pattern databases the code made, in the pyEMAPS data folder
            dbs = list(ns['databases'].values()) if isinstance(ns.get('databases'), dict) else []
            remove_databases(dbs + [ns.get('db')])
    return ns


def remove_databases(paths):
    for p in paths:
        if isinstance(p, str) and p.endswith('.bin') and os.path.isfile(p):
            os.remove(p)


# ---------------------------------------------------------------- the crystal tools

def c_crystal_tools():
    cr = Crystal.from_builtin('Silicon')
    d = 1 / cr.vlen((1, 1, 1), 1)
    r, _ = tools.d_spacing('silicon', '(111)', kv=200)
    assert r['crystal'] == 'Silicon' and r['hkl'] == [1, 1, 1], r
    assert abs(r['d_angstrom'] - d) < 1e-5, (r['d_angstrom'], d)
    assert abs(r['wavelength_angstrom'] - Crystal.wavelength(200)) < 1e-6, r
    r, _ = tools.crystal_info('Silicon')
    assert r['space_group_number'] == 227 and abs(r['a_angstrom'] - 5.4307) < 1e-3, r
    # every atom of every crystal: with a tensor, and with symbols such as zn#0
    for name in Crystal.list_all_builtin_crystals():
        atoms = tools.crystal_info(name)[0]['atoms_in_asymmetric_unit']
        listed = Crystal.from_builtin(name).atoms
        assert len(atoms) == len(listed) > 0, f'{name}: {len(atoms)} of {len(listed)} atoms'
        for a, b in zip(atoms, listed):
            assert a['element'].isalpha() and b.symb.lower().startswith(a['element'].lower()), a
            assert [a['x'], a['y'], a['z'], a['occupancy']] == \
                [float(b.loc[i]) for i in (0, 1, 2, -1)], (name, a, b.loc)
    r, _ = tools.kinematic_pattern('Silicon', [1, 1, 0])
    first = r['nearest_to_centre'][0]
    assert sorted(abs(x) for x in first['hkl']) == [1, 1, 1], first
    r200, _ = tools.structure_factor('Silicon', [2, 0, 0])
    r111, _ = tools.structure_factor('Silicon', [1, 1, 1])
    assert r200['kinematically_forbidden'] and not r111['kinematically_forbidden'], (r200, r111)
    # the same indices in another order can be another reflection
    def volts(name, *hkl):
        return tools.structure_factor(name, list(hkl))[0]['electron_amplitude_volts']
    weak, strong = volts('FeS2_Pyrite', 1, 2, 0), volts('FeS2_Pyrite', 2, 1, 0)
    assert weak < 0.1 and strong > 4, (weak, strong)
    # CoSb3 is Im-3: cyclic orders and signs are the same reflection, a swap is another one
    one = [volts('CoSb3_Skutterudite', *h) for h in ((1, 2, 3), (2, 3, 1), (3, 1, 2), (-1, 2, 3))]
    two = [volts('CoSb3_Skutterudite', *h) for h in ((2, 1, 3), (1, 3, 2), (3, 2, 1), (2, -1, 3))]
    assert max(one) - min(one) < 1e-5 and max(two) - min(two) < 1e-5, (one, two)
    assert abs(one[0] - two[0]) > 0.1, (one[0], two[0])
    listed = {tuple(int(v) for v in e['hkl']): e['amp_re'] for e in
              Crystal.from_builtin('CoSb3_Skutterudite').generateCSF(
                  kv=200, smax=0.3, sftype=2, aptype=1)[1:]}
    for hkl, v in listed.items():           # every listed reflection gives its own value
        if max(map(abs, hkl)) < 5:
            assert abs(volts('CoSb3_Skutterudite', *hkl) - v) < 1e-5, (hkl, v)
    r, _ = tools.bloch_beams('Silicon', [0, 0, 1], 50)
    # below 1: the absorption takes some of the electrons
    assert 0.5 < r['total_intensity'] <= 1, r['total_intensity']
    assert r['strongest_beams'][0]['intensity'] >= r['strongest_beams'][-1]['intensity']
    # beams asked for by name, whether among the strongest or not
    r2, _ = tools.bloch_beams('Silicon', [1, 1, 0], 50, top=1,
                              beams=[[1, -1, 1], [0, 0, 2], [9, 9, 9]])
    asked = {tuple(b['hkl']): b['intensity'] for b in r2['beams_asked_for']}
    assert asked[(1, -1, 1)] > 0 and asked[(0, 0, 2)] > 0 and asked[(9, 9, 9)] is None, asked
    r3, _ = tools.bloch_beams('Silicon', [1, 1, 0], 50, beams=[1, -1, 1])     # one beam alone
    assert r3['beams_asked_for'][0]['intensity'] == asked[(1, -1, 1)], r3['beams_asked_for']
    # (1, 1, 1) isn't in zone [1, 1, 0]: the beams of its kind that are come with it
    r4, code = tools.bloch_beams('Silicon', [1, 1, 0], 50, beams=[[1, 1, 1]])
    b = r4['beams_asked_for'][0]
    same = {tuple(s['hkl']): s['intensity'] for s in b['same_kind_in_calculation']}
    assert b['intensity'] is None and 'not in the zone' in b['note'], b
    assert same.get((1, -1, 1)) == asked[(1, -1, 1)] and len(same) == 4, same
    assert '(1, -1, 1)' in code, code
    assert 'same_kind_in_calculation' not in r2['beams_asked_for'][2], 'no (9, 9, 9) kind'
    try:
        tools.crystal_info('Silicn')
        raise AssertionError('no error for a misspelt crystal')
    except ToolError as e:
        assert 'Silicon' in str(e), e
    for bad in ([0, 0, 0], [1, 1], 'abc'):
        try:
            tools.d_spacing('Silicon', bad)
            raise AssertionError(f'no error for hkl {bad!r}')
        except ToolError:
            pass
    return f'Silicon (111) d = {d:.5f} Å; 200 forbidden; Bloch total {r["total_intensity"]}'


def c_crystal_cells():
    calls = [('list_builtin_crystals', {}), ('crystal_info', {'crystal': 'Silicon'}),
             ('d_spacing', {'crystal': 'Copper_FCC', 'hkl': [2, 2, 0], 'kv': 300}),
             ('kinematic_pattern', {'crystal': 'Silicon', 'zone': [1, 1, 0]}),
             ('structure_factor', {'crystal': 'Silicon', 'hkl': [1, 1, 1]}),
             ('bloch_beams', {'crystal': 'Silicon', 'zone': [0, 0, 1], 'thickness_nm': 20}),
             ('bloch_beams', {'crystal': 'Silicon', 'zone': [1, 1, 0], 'thickness_nm': 20,
                              'beams': [[1, -1, 1], [0, 0, 2]]})]
    for name, args in calls:
        _, cell = tools.TOOLS[name](**args)
        run_code(cell, name, tools.IMPORTS)
    return f'{len(calls)} cells ran on their own'


def c_schemas():
    sets = [Toolset(stem4d=False)]
    if tools.has_stem4d():
        sets.append(Toolset(stem4d=True))
    for ts in sets:
        names = [s['function']['name'] for s in ts.schemas]
        assert sorted(names) == sorted(ts.functions), (names, list(ts.functions))
        for s in ts.schemas:
            p = s['function']['parameters']
            missing = set(p['required']) - set(p['properties'])
            assert not missing, (s['function']['name'], missing)
        json.dumps(ts.schemas)
    return ', '.join(f'{len(ts.schemas)} tools' for ts in sets)


def c_toolset_errors():
    ts = Toolset(stem4d=False)
    cases = {'malformed JSON': ('d_spacing', '{"crystal": '),
             'not an object': ('d_spacing', '[1, 2]'),
             'unknown tool': ('make_coffee', '{}'),
             'bad arguments': ('d_spacing', '{"crystal": "Silicon", "colour": "red"}'),
             'tool error': ('d_spacing', '{"crystal": "Unobtainium", "hkl": [1, 1, 1]}')}
    for what, (name, raw) in cases.items():
        result, cell, line, error = ts.run(name, raw)
        assert cell is None and error and 'error' in result, (what, result, cell)
    result, cell, line, error = ts.run('d_spacing', '{"crystal": "Silicon", "hkl": [1, 1, 1]}')
    assert error is None and cell and line.startswith('d_spacing('), (result, line)
    return f'{len(cases)} kinds of failure go back to the model'


# ---------------------------------------------------------------- the conversation

def reply(text):
    return {'choices': [{'message': {'role': 'assistant', 'content': text}}]}


def call(name, args, i=0):
    return {'choices': [{'message': {'role': 'assistant', 'content': '', 'tool_calls': [
        {'id': f'c{i}', 'type': 'function',
         'function': {'name': name, 'arguments': json.dumps(args)}}]}}]}


class Model:
    '''A stand-in model: gives the replies in order, and keeps what it was sent.'''

    def __init__(self, *replies):
        self.replies = list(replies)
        self.sent = []

    def __call__(self, model, messages, schemas):
        self.sent.append([dict(m) for m in messages])
        self.offered = getattr(self, 'offered', []) + [[s['function']['name'] for s in schemas]]
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class HowToTools(Toolset):
    '''The crystal tools and a stand-in how_to, which gives a card as the real one does.'''

    def __init__(self):
        super().__init__(stem4d=False)
        self.schemas.append(tools.schema('how_to', 'Steps and code.',
                                         {'topic': {'type': 'string'}}, ['topic']))
        self.functions['how_to'] = lambda topic: (
            {'topic': topic}, {'markdown': f'**How to: {topic}**\n\n1. Step', 'card': 'how_to:x'})


def c_conversation():
    m = Model(call('d_spacing', {'crystal': 'Silicon', 'hkl': [1, 1, 1]}),
              reply('<think>easy</think>It is 3.1354 Å.'))
    shown = []
    conv = agent.Conversation('m', Toolset(stem4d=False), send=m,
                              on_tool=lambda n, line, r, ok: shown.append((n, ok)) or 'extra')
    a = conv.ask('What is the d-spacing of Silicon (111)?')
    assert a.reply == 'It is 3.1354 Å.' and a.stopped == 'answer', a.reply
    assert shown == [('d_spacing', True)] and len(a.cells) == 2 and a.cells[1] == 'extra', a.cells
    assert [m['role'] for m in conv.messages] == ['system', 'user', 'assistant', 'tool',
                                                  'assistant'], conv.messages
    assert m.sent[0][0]['content'] == agent.SYSTEM

    # an empty reply is asked again, and the request to do so is left out afterwards
    m = Model(reply(''), reply('<think>only thinking</think>'), reply('Now in words.'))
    conv = agent.Conversation('m', Toolset(stem4d=False), send=m)
    a = conv.ask('Hello?')
    assert a.reply == 'Now in words.' and a.requests == 3, (a.reply, a.requests)
    assert m.sent[1][-1]['content'] == agent.EMPTY_NUDGE
    assert not any(x['content'] in agent.NUDGES for x in conv.messages), conv.messages
    m = Model(reply(''), reply(''), reply(''))
    a = agent.Conversation('m', Toolset(stem4d=False), send=m).ask('Hello?')
    assert a.reply == '' and a.requests == 3, 'empty replies are asked again only twice'

    # a failed request, or Ctrl+C, leaves the conversation as it was
    m = Model(call('crystal_info', {'crystal': 'Silicon'}), urllib.error.URLError('refused'))
    conv = agent.Conversation('m', Toolset(stem4d=False), send=m)
    try:
        conv.ask('Tell me about Silicon.')
        raise AssertionError('the failure was not raised')
    except urllib.error.URLError:
        pass
    assert len(conv.messages) == 1 and not conv.answers, conv.messages

    # a model that never stops calling tools is stopped
    m = Model(*[call('list_builtin_crystals', {}, i) for i in range(agent.MAX_ROUNDS)])
    a = agent.Conversation('m', Toolset(stem4d=False), send=m).ask('List them.')
    assert a.stopped == 'rounds' and a.requests == agent.MAX_ROUNDS, a.stopped

    # a reply that says it will call a tool, and doesn't, is asked once to call it
    said = 'The (002) beam is 0.12287. Let me call structure_factor for silicon [1, 1, 1].'
    m = Model(reply(said), call('structure_factor', {'crystal': 'Silicon', 'hkl': [1, 1, 1]}),
              reply('Both in full.'))
    conv = agent.Conversation('m', Toolset(stem4d=False), send=m)
    a = conv.ask('How strong is (002) against (111)?')
    assert a.reply == 'Both in full.' and m.sent[1][-1]['content'] == agent.CALL_NUDGE, a.reply
    assert m.sent[1][-2]['content'] == said, 'the model sees what it said'
    assert not any(x['content'] in (said,) + agent.NUDGES for x in conv.messages), conv.messages
    m = Model(reply(said), reply(said))
    a = agent.Conversation('m', Toolset(stem4d=False), send=m).ask('Again?')
    assert a.requests == 2 and a.reply == said, 'asked only once'
    names = Toolset(stem4d=False).functions
    for text in ('Let me know if you need more.', 'I will check it with you tomorrow.',
                 'Let me call it a day.', 'Use structure_factor first; let me know.'):
        assert not agent.announces_call(text, names), text
    return 'tool rounds, empty replies, failures, runaway and announced tool calls'


def c_howto():
    yes = ['How do I make a bright field image?', 'how can I map the strain in my scan',
           'My scan is C:\\x.mib. How do I find the beam?', 'Show me how to run PCA.',
           'What are the steps to index a pattern?', 'How to open a .mib file']
    no = ['How many scan positions does adftest900 have?', 'How large is each pattern?',
          'Make a bright field image.', 'How far does the beam move?']
    wrong = [q for q in yes if not agent.is_howto(q)] + [q for q in no if agent.is_howto(q)]
    assert not wrong, wrong

    # with how_to: the question gets the note; an answer without how_to gets one nudge
    m = Model(reply('Use generateBDF.'), call('how_to', {'topic': 'virtual_image'}),
              reply('Here are the steps.'))
    conv = agent.Conversation('m', HowToTools(), send=m)
    a = conv.ask(yes[0])
    assert m.sent[0][-1]['content'] == yes[0] + agent.HOWTO_NOTE, m.sent[0][-1]
    assert m.sent[1][-1]['content'] == agent.HOWTO_NUDGE, m.sent[1][-1]
    assert a.text == 'Here are the steps.\n\n**How to: virtual_image**\n\n1. Step', a.text
    assert not any(x['content'] in agent.NUDGES for x in conv.messages)
    # after how_to, only how_to is offered, so the model doesn't run the analysis too
    assert len(m.offered[0]) > 1 and m.offered[2] == ['how_to'], m.offered
    m = Model(call('d_spacing', {'crystal': 'Silicon', 'hkl': [1, 1, 1]}), reply('3.1 Å.'))
    agent.Conversation('m', HowToTools(), send=m).ask('What is d(111) of Silicon?')
    assert m.offered[0] == m.offered[1], 'all tools for other questions'
    # never more than once, and not without how_to
    m = Model(reply('Use generateBDF.'), reply('Still no.'))
    a = agent.Conversation('m', HowToTools(), send=m).ask(yes[1])
    assert a.reply == 'Still no.' and a.requests == 2, (a.reply, a.requests)
    m = Model(reply('Use the tools.'))
    a = agent.Conversation('m', Toolset(stem4d=False), send=m).ask(yes[0])
    assert m.sent[0][-1]['content'] == yes[0] and a.requests == 1

    # the cards: the last of each kind, and no feature list beside a recipe
    feats = {'markdown': 'FEATURES', 'card': 'features'}
    r1 = {'markdown': 'RECIPE 1', 'card': 'how_to:virtual_image'}
    r2 = {'markdown': 'RECIPE 2', 'card': 'how_to:virtual_image'}
    assert agent.cards(['code', feats, r1, r2]) == ['RECIPE 2']
    assert agent.cards(['code', feats]) == ['FEATURES']
    assert agent.shown('Lead-in.', ['code', r1]) == 'Lead-in.\n\nRECIPE 1'
    return f'{len(yes) + len(no)} questions told apart; nudge, cards'


def c_local_only():
    saved = os.environ.pop(agent.URL_VARIABLE, None)
    try:
        assert agent.base_url() == agent.DEFAULT_URL
        for url in ('http://localhost:1234/v1', 'http://127.0.0.1:8080/v1', 'http://[::1]:11434/v1'):
            os.environ[agent.URL_VARIABLE] = url
            assert agent.base_url() == url, url
        for url in ('http://192.168.1.5:11434/v1', 'https://api.example.com/v1',
                    'http://localhost.example.com/v1', 'file:///etc/passwd', 'not a url'):
            os.environ[agent.URL_VARIABLE] = url
            try:
                agent.base_url()
                raise AssertionError(f'{url} was accepted')
            except agent.AssistantError:
                pass
    finally:
        os.environ.pop(agent.URL_VARIABLE, None)
        if saved is not None:
            os.environ[agent.URL_VARIABLE] = saved
    return 'only servers on this computer'


def c_no_proxy():
    '''With a proxy set, as on many company networks, the requests still go straight to the model
    server: two small servers on this computer stand in for the proxy and the model server.'''
    seen = {'proxy': [], 'model': []}

    def serve(name):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen[name].append(self.path)
                self.rfile.read(int(self.headers.get('Content-Length') or 0))
                body = json.dumps({'data': [], 'models': [], 'version': '1'}).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            do_POST = do_GET

            def log_message(self, *args):
                pass
        s = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        return s

    names = ('HTTP_PROXY', 'NO_PROXY', agent.URL_VARIABLE)
    saved = {n: os.environ.pop(n, None) for n in names}
    servers = [serve('proxy'), serve('model')]
    try:
        proxy, model = (f'http://127.0.0.1:{s.server_port}' for s in servers)
        os.environ['HTTP_PROXY'], os.environ[agent.URL_VARIABLE] = proxy, model + '/v1'
        with urllib.request.build_opener().open(model + '/plain', timeout=10):
            assert len(seen['proxy']) == 1, 'the stand-in proxy is not used: nothing is tested'
        seen['proxy'].clear()
        agent.request('m', [{'role': 'user', 'content': 'a question'}], [])
        ollama.ollama_version(), ollama.models(), ollama.is_remote('m'), ollama.speed_note('m')
    finally:
        for s in servers:
            s.shutdown()
            s.server_close()
        for n, v in saved.items():
            os.environ.pop(n, None)
            if v is not None:
                os.environ[n] = v
    assert not seen['proxy'], f"went through the proxy: {seen['proxy']}"
    assert seen['model'] == ['/v1/chat/completions', '/api/version', '/v1/models', '/api/show',
                             '/api/ps'], seen['model']
    return f"{len(seen['model'])} kinds of request, none through the proxy"


def c_notebook():
    m = Model(call('d_spacing', {'crystal': 'Silicon', 'hkl': [2, 2, 0], 'kv': 200}),
              reply('d = 1.92 Å.'), call('how_to', {'topic': 'pca'}), reply('Steps below.'))
    conv = agent.Conversation('m', HowToTools(), send=m)
    conv.ask('What is d(220) of Silicon at 200 kV?')
    conv.ask('How do I run PCA?')
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'sub', 'chat.ipynb')
        agent.save_notebook(conv.answers, path, conv.toolset.imports,
                            'from pyemaps import showDif')
        with open(path, encoding='utf-8') as f:
            nb = json.load(f)
    kinds = [c['cell_type'] for c in nb['cells']]
    assert kinds == ['code', 'markdown', 'code', 'markdown', 'markdown', 'markdown',
                     'markdown'], kinds
    code = '\n'.join(c['source'] for c in nb['cells'] if c['cell_type'] == 'code')
    run_code(code, 'notebook', '')
    assert nb['cells'][-1]['source'] == '**Answer:**\n\nSteps below.', nb['cells'][-1]
    return f'{len(kinds)} cells; its code runs'


def c_computer():
    hw = {'cpu': 'CPU', 'ram': 64 * ollama.GB, 'gpu': 'GPU', 'gpu_memory': 16 * ollama.GB}
    assert ollama.warnings(hw) == []
    assert ollama.warnings(dict(hw, ram=15.7 * ollama.GB, gpu_memory=7.96 * ollama.GB)) == []
    assert ollama.warnings(dict(hw, ram=14.1 * ollama.GB)) == []    # 16 GB, some for graphics
    assert ollama.warnings(dict(hw, ram=0, gpu_memory=0)) == []     # unknown
    assert len(ollama.warnings(dict(hw, ram=8 * ollama.GB, gpu_memory=4 * ollama.GB))) == 2
    w = ollama.warnings(dict(hw, gpu='', gpu_memory=0))
    assert len(w) == 1 and 'no NVIDIA GPU' in w[0], w
    real = ollama.hardware()
    assert real['ram'] > 0, real
    return ollama.describe(real)


def c_refuse():
    '''Setup on a computer below the minimum stops before it looks for Ollama or downloads
    anything, and says what is missing; the minimum goes on.'''
    asked = []
    patched = {n: getattr(ollama, n) for n in ('hardware', 'models', 'ollama_version', 'pull')}
    good = {'cpu': 'CPU', 'ram': 16 * ollama.GB, 'gpu': 'GPU', 'gpu_memory': 8 * ollama.GB}
    cases = (({'gpu': '', 'gpu_memory': 0}, ['no NVIDIA GPU was found', 'current driver']),
             ({'gpu_memory': 6 * ollama.GB}, ['the GPU has 6.0 GB']),
             ({'ram': 8 * ollama.GB}, ['the computer has 8.0 GB']),
             ({'ram': 8 * ollama.GB, 'gpu_memory': 4 * ollama.GB},
              ['the GPU has 4.0 GB', 'the computer has 8.0 GB']))

    def setup(**changes):
        ollama.hardware = lambda: dict(good, **changes)
        asked.clear()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert ollama.setup() == 1
        return out.getvalue()

    try:
        ollama.ollama_version = lambda: asked.append('version')
        ollama.models = lambda: asked.append('models')
        ollama.pull = lambda name: asked.append('pull')
        for changes, says in cases:
            out = setup(**changes)
            assert not asked, (changes, asked)
            for s in says + ["can't be set up on this computer", 'Nothing was downloaded']:
                assert s in out, (changes, s, out)
        out = setup()
        assert "can't be set up" not in out and 'Ollama is not running' in out, out
    finally:
        for n, f in patched.items():
            setattr(ollama, n, f)
    return f'{len(cases)} computers refused before any download; the minimum goes on'


def c_disk():
    '''Setup's check of the free disk space, with made-up amounts and a stand-in download.'''
    gone = os.path.join(tempfile.gettempdir(), 'pyemaps_no_such_folder', 'models')
    assert ollama.free_bytes(gone) == ollama.free_bytes(tempfile.gettempdir()) > 0
    patched = {n: getattr(ollama, n) for n in ('free_bytes', 'hardware', 'models',
                                               'ollama_version', 'pull')}
    saved_input, saved_folder = builtins.input, os.environ.get('OLLAMA_MODELS')
    free, answers, pulled = [0], [], []

    def ask(question):
        print(question)
        if not answers:
            raise EOFError          # nothing to read, as with piped input
        return answers.pop(0)

    def setup(gb, *typed):
        '''What setup prints with *gb* free, and whether it starts the download.'''
        free[0] = None if gb is None else gb * 1e9
        answers[:], pulled[:] = typed, []
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert ollama.setup() == 1          # the stand-in download fails
        return out.getvalue(), pulled == ['qwen3.5:9b']

    try:
        os.environ['OLLAMA_MODELS'] = gone
        assert ollama.models_folder() == gone
        ollama.free_bytes = lambda folder: free[0]
        ollama.hardware = lambda: {'cpu': 'CPU', 'ram': 64 * ollama.GB, 'gpu': 'GPU',
                                   'gpu_memory': 16 * ollama.GB}
        ollama.models, ollama.ollama_version = lambda: [], lambda: '0.40.22'
        ollama.pull = lambda name: pulled.append(name)
        builtins.input = ask
        for gb in (100, 7.7, None):             # enough, or unknown: Enter downloads
            out, went = setup(gb, '')
            assert went and 'now? [Y/n]' in out and 'GB free' not in out, (gb, out)
        assert not setup(100, 'n')[1], 'downloaded after a no'
        for gb in (7.5, 3.0):                   # 6.6 GB and 1 to spare don't fit
            out, went = setup(gb, '')
            assert not went and f'has {gb} GB free' in out and '[y/N]' in out, (gb, out)
            assert not setup(gb)[1], 'downloaded without an answer'
            assert setup(gb, 'y')[1], 'not downloaded after a yes'
    finally:
        builtins.input = saved_input
        for n, f in patched.items():
            setattr(ollama, n, f)
        os.environ.pop('OLLAMA_MODELS', None)
        if saved_folder is not None:
            os.environ['OLLAMA_MODELS'] = saved_folder
    now = ollama.free_bytes(ollama.models_folder())
    return f'asks before a download that does not fit; {now / 1e9:.0f} GB free here'


def c_ui():
    from pyemaps.assistant import chat
    if not chat.HAVE_RICH:
        raise Skip('the assistant extra (rich, prompt_toolkit) is not installed')
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput
    from rich.console import Console

    def typed(ui, keys, *parts):
        # the grey suggestion and the history load in the background: pause as a person does
        def send():
            for p in parts:
                time.sleep(0.3)
                keys.send_text(p)
        t = threading.Thread(target=send)
        t.start()
        try:
            return ui.ask()
        finally:
            t.join()

    ex = chat.STEM_EXAMPLES + chat.CRYSTAL_EXAMPLES
    with tempfile.TemporaryDirectory() as tmp, create_pipe_input() as keys:
        ui = chat.RichUI(ex, os.path.join(tmp, 'history.txt'), 'm',
                         console=Console(file=io.StringIO()), pt_input=keys,
                         pt_output=DummyOutput())
        got = [typed(ui, keys, '\t', '\r'),                 # Tab: the grey example
               typed(ui, keys, 'What 4D', '\x1b[C', '\r'),   # right arrow: the grey rest
               typed(ui, keys, 'Where is', '\t', '\r'),      # Tab, once something is typed
               typed(ui, keys, '\x1b[A', '\r'),              # up arrow: the last question
               typed(ui, keys, '  my own question  ', '\r')]
    want = [ex[0], ex[1], ex[2], ex[2], 'my own question']
    assert got == want, got
    con = Console(record=True, width=100, file=io.StringIO(), highlight=False)
    ui = chat.RichUI(ex, os.path.join(tempfile.gettempdir(), 'pyemaps_ui_history.txt'), 'm',
                     console=con, pt_output=DummyOutput())
    ui.banner('pyEMAPS assistant', chat._banner_lines(True))
    ui.tool("d_spacing(crystal='Silicon', hkl=[1, 1, 1])")
    ui.answer('**Steps**\n\n1. Open it\n\n```python\nscan = StackImage.from_file(path)\n```',
              2.5)
    text = con.export_text()
    assert 'StackImage.from_file(path)' in text and 'Assistant' in text and '1 ' in text, text
    return 'Tab, arrows and history; answers drawn'


def c_command_line():
    py = [sys.executable, '-m', 'pyemaps']
    env = dict(os.environ, PYTHONIOENCODING='utf-8')

    def run(args, **extra):
        r = subprocess.run(py + args, capture_output=True, text=True, encoding='utf-8',
                           env=dict(env, **extra), stdin=subprocess.DEVNULL, timeout=300)
        return r.returncode, r.stdout + r.stderr

    code, out = run(['-a', 'chatty'])
    assert code == 2 and "expected 'setup'" in out, out
    code, out = run(['--model', 'x'])
    assert code == 2 and 'go with -a' in out, out
    code, out = run(['-a'], **{agent.URL_VARIABLE: 'http://10.1.2.3:11434/v1'})
    assert code == 1 and 'not on this computer' in out, out
    # a closed port on this computer: no model server
    code, out = run(['-a', '--plain'], **{agent.URL_VARIABLE: 'http://127.0.0.1:9/v1'})
    assert code == 1 and 'No model server answers' in out, out
    code, out = run(['-a', 'setup'], **{agent.URL_VARIABLE: 'http://127.0.0.1:9/v1'})
    assert code == 1 and ("can't be set up on this computer" if ollama.warnings(
        ollama.hardware()) else 'Ollama is not running') in out, out
    # Ollama's cloud models run on Ollama's servers
    code, out = run(['-a', '--model', 'gpt-oss:120b-cloud'],
                    **{agent.URL_VARIABLE: 'http://127.0.0.1:9/v1'})
    assert code == 1 and 'cloud models' in out, out
    assert ollama.is_remote('qwen3-coder:480b-cloud') and not ollama.is_remote('qwen3.5:9b')
    return 'bad options, remote servers and models, and no server are refused'


# ---------------------------------------------------------------- 4D-STEM (licensed)

_STEM = None


def stem():
    '''The 4D-STEM tools, if this pyEMAPS has them and the license is active.'''
    global _STEM
    if _STEM is None:
        if not tools.has_stem4d():
            _STEM = Skip('this pyEMAPS has no 4D-STEM features (the free emaps)')
        else:
            from pyemaps.assistant import stem as st
            result, cell, line, error = Toolset(stem4d=True).run('scan_info',
                                                                 {'scan': 'al_pattern'})
            _STEM = (st if error is None else
                     Skip('no activated pyEMAPS license' if 'licen' in error.lower() else
                          f'4D-STEM is not usable here: {error}'))
    if isinstance(_STEM, Skip):
        raise _STEM
    return _STEM


_MY_SCAN = None


def my_scan():
    '''A scan of the user's own: 10 x 10 positions of adftest900, binned 2 x 2, as .npy.'''
    global _MY_SCAN
    st = stem()
    if _MY_SCAN is None:
        try:
            adf = st._adf_path()
        except ToolError:
            raise Skip('adftest900.im3 is not downloaded (the adf.py sample downloads it)')
        from pyemaps import read_image
        im = read_image(adf, scan_shape=(30, 30), scan_roi=(0, 0, 10, 10), binning=2)
        d = np.asarray(im.data, np.float32)
        folder = tempfile.mkdtemp(prefix='pyemaps_assistant_')
        _MY_SCAN = os.path.join(folder, 'my_scan.npy')
        np.save(_MY_SCAN, d.reshape(-1, *d.shape[-2:]))
    return _MY_SCAN


_NO_LICENSE = r'''
import json, os
os.environ.setdefault('KMP_DUPLICATE_LIB_OK', 'TRUE')
from pyemaps.assistant.tools import Toolset
result, cell, line, error = Toolset(stem4d=True).run('scan_info', {'scan': 'al_pattern'})
print(json.dumps({'result': result, 'cell': cell, 'line': line}))
'''


def c_stem_no_license():
    if not tools.has_stem4d():
        raise Skip('this pyEMAPS has no 4D-STEM features (the free emaps)')
    # the license is looked for in these folders: empty ones have none (the real license is
    # neither read nor changed)
    with tempfile.TemporaryDirectory() as empty:
        env = dict(os.environ, LOCALAPPDATA=empty, PROGRAMDATA=empty, PYTHONIOENCODING='utf-8')
        env.pop('ProgramData', None)
        r = subprocess.run([sys.executable, '-c', _NO_LICENSE], capture_output=True, text=True,
                           encoding='utf-8', env=env, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out['cell'] is None and 'what_to_do' in out['result'], out
    assert 'pyemaps -l trial' in out['result']['error'], out
    return out['line']


def c_stem_tools():
    st = stem()
    st.forget_user_scans()
    r, _ = st.scan_info('al_grains')
    assert (r['scan_rows'], r['scan_columns']) == (12, 12), r
    r, _ = st.orientation_map('al_grains', 'aluminium')
    assert r['reliable'] >= 100 and len(r['orientations_found']) >= 4, r
    fams = [g['beam_near_zone_family'] for g in r['orientations_found']]
    r1, _ = st.orientation_map('al_pattern', 'Aluminium')
    assert r1['reliable'] == 1, r1
    for name, args in [('scan_info', {'scan': 'gold_tilt.mib'}),
                       ('ring_radii', {'scan': 'al_grains'}),
                       ('fem_spectrum', {'scan': 'al_pattern'}),
                       ('pca', {'scan': 'al_pattern'}),
                       ('virtual_image', {'scan': 'al_grains', 'inner_radius_px': 20,
                                          'outer_radius_px': 10}),
                       ('open_scan', {'path': 'no_such_file.mib'}),
                       ('how_to', {'topic': 'teleportation'})]:
        try:
            st.TOOLS[name](**args)
            raise AssertionError(f'no error for {name} {args}')
        except ToolError:
            pass
    return f'al_grains: {r["reliable"]} reliable patterns, zone families {fams}'


def c_stem_user_scan():
    st = stem()
    path = my_scan()
    st.forget_user_scans()
    try:
        try:
            st.open_scan(path)
            raise AssertionError('a file without its scan shape opened')
        except ToolError as e:
            assert 'scan_rows' in str(e), e
        r, _ = st.open_scan(path, 10, 10)
        assert r['scan'] == 'my_scan' and r['patterns'] == 100, r
        b, _ = st.beam_center(os.path.basename(path))
        radius = b['beam_radius_px']
        v, _ = st.virtual_image('my_scan', 0, radius)
        assert v['image_kind'].startswith('bright field'), v['image_kind']
        v, _ = st.virtual_image('my_scan', 0, 100)
        assert v['image_kind'].startswith('not bright field'), v['image_kind']
        rings, _ = st.ring_radii('my_scan')
        fem, _ = st.fem_spectrum('my_scan')
        p, _ = st.pca('my_scan', 4)
        assert len(p['explained_percent']) == 4, p
        res, card = st.how_to('adf', path, 10, 10)
        md = card['markdown']
        assert path in md and 'SCAN_SHAPE = (10, 10)' in md, md
        assert 'beam' in res['values_in_the_code'], res
        assert not any('code' in s for s in res['steps']) and 'shown_to_user' in res, res
    finally:
        st.forget_user_scans()
    assert 'my_scan' not in st.SCANS
    return (f'beam radius {radius} px; rings {[x["radius_px"] for x in rings["rings"]]}; '
            f'FEM peak {fem["strongest_variance_peaks"][0]["radius_px"]} px')


def c_stem_calibration():
    '''The steps for an orientation map of the user's own file: what they say about the camera
    constant, with a calibration in the file and without one; and the tool itself declines.'''
    st = stem()
    st.forget_user_scans()
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, 'grains.im3')
        shutil.copyfile(st._al_grains_path(), path)
        try:
            _, card = st.how_to('orientation_map', path, 12, 12)
            assert 'CC = None       # CHANGE THIS' in card['markdown'], card['markdown']
            st._scan('grains')._camera_constant = 29.0      # as from_file sets it from a file
            res, card = st.how_to('orientation_map', 'grains')
            assert '29.00 pixels per 1/' in res['values_in_the_code']['cc'], res
            assert "CC = None       # camera constant; None takes the file's" in card['markdown']
            try:
                st.orientation_map('grains', 'Aluminium')
                raise AssertionError("the tool mapped the user's own scan")
            except ToolError as e:
                assert "scan='grains'" in str(e), e
        finally:
            st.forget_user_scans()
    return 'the camera constant of a file with and without a calibration'


def c_stem_cells():
    st = stem()
    calls = [('list_scans', {}), ('scan_info', {'scan': 'al_pattern'}),
             ('beam_center', {'scan': 'al_grains'}),
             ('virtual_image', {'scan': 'al_grains', 'inner_radius_px': 0,
                                'outer_radius_px': 6}),
             ('pca', {'scan': 'al_grains', 'components': 4}),
             ('orientation_map', {'scan': 'al_grains', 'crystal': 'Aluminium'})]
    try:
        path = my_scan()
        calls += [('open_scan', {'path': path, 'scan_rows': 10, 'scan_columns': 10}),
                  ('ring_radii', {'scan': 'my_scan'}), ('fem_spectrum', {'scan': 'my_scan'})]
    except Skip:
        pass
    try:
        for name, args in calls:
            _, cell = st.TOOLS[name](**args)
            run_code(cell, name, st.IMPORTS)
    finally:
        st.forget_user_scans()
    return f'{len(calls)} cells ran on their own'


def c_stem_pictures():
    '''The pictures of virtual images, orientation maps and indexed patterns: each drawn in a
    process of its own, as the chat draws them, but saved instead of shown; and the notebook
    cells that draw them run.'''
    st = stem()
    from pyemaps.assistant import pictures
    st.PICTURES.clear()
    jobs = []
    with tempfile.TemporaryDirectory() as tmp:
        _, cell = st.virtual_image('al_grains', 0, 6)
        data = st.PICTURES.pop('virtual_image')
        assert data['image'].shape == (12, 12) and 'Disk Detector, Radius 6 px' in data['title']
        assert pictures.stem_code(data) is None and 'bShow=True' in cell, 'the cell draws it'
        jobs.append(pictures.prepare(data, tmp))
        for scan, kind in (('al_grains', 'orientation_map'), ('al_pattern', 'indexing')):
            _, cell = st.orientation_map(scan, 'Aluminium')
            data = st.PICTURES.pop('orientation_map')
            assert data['kind'] == kind, (scan, data['kind'])
            run_code(cell + '\n' + pictures.stem_code(data), f'{kind} picture', st.IMPORTS)
            jobs.append(pictures.prepare(data, tmp))
        import matplotlib.pyplot as plt
        plt.close('all')            # the figures the cells drew
        saved = {}
        for job in jobs:
            job.update(test=True, save_to=tmp)
            r = subprocess.run([sys.executable, '-m', 'pyemaps.assistant.pictures',
                                json.dumps(job)], capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=300)
            assert r.returncode == 0, f"{job['kind']}: {r.stdout[-1500:]}{r.stderr[-1500:]}"
            saved[job['kind']] = len([f for f in os.listdir(tmp)
                                      if f.startswith(job['kind'] + '-') and f.endswith('.png')])
            if 'file' in job:
                assert not os.path.exists(job['file']), f'{job["file"]} was left behind'
    # indexing: the database's map, the pattern, the indexed pattern, the matches, the best match
    assert saved == {'image': 1, 'orientation_map': 1, 'indexing': 5}, saved

    # the chat's side: what it starts for each tool call, with the windows on and off
    from pyemaps.assistant import chat

    class UI:
        def __init__(self):
            self.notes = []

        def tool(self, line, ok):
            pass

        def progress(self, text):
            self.notes.append(text)

    started = []
    popen = chat.subprocess.Popen
    chat.subprocess.Popen = lambda args, **kw: started.append(json.loads(args[-1]))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            ts = Toolset(stem4d=True)
            ui = UI()
            pics = chat._Pictures(ui, tmp)

            def call(name, args):
                result, cell, line, error = ts.run(name, json.dumps(args))
                assert error is None, error
                return pics(name, line, result, True)

            code = call('kinematic_pattern', {'crystal': 'Silicon', 'zone': [1, 1, 0]})
            assert code.startswith("dpl = DPList('Silicon')"), code
            assert started[-1] == {'kind': 'pattern', 'crystal': 'Silicon', 'zone': [1, 1, 0],
                                   'kv': 200}, started[-1]
            code = call('virtual_image', {'scan': 'al_grains', 'inner_radius_px': 0,
                                          'outer_radius_px': 6})
            job = started[-1]
            assert code is None and job['kind'] == 'image' and os.path.isfile(job['file']), job
            assert ui.notes[-1] == pictures.OPENS['image'], ui.notes
            call('scan_info', {'scan': 'al_grains'})
            assert len(started) == 2, 'scan_info has no picture'
            pics.show = False
            code = call('orientation_map', {'scan': 'al_pattern', 'crystal': 'Aluminium'})
            assert len(started) == 2 and 'showMatchedDBDP' in code, (started, code)
            assert 'orientation_map' not in st.PICTURES, 'the picture data is taken anyway'
    finally:
        chat.subprocess.Popen = popen
    return ', '.join(f'{k} {v}' for k, v in saved.items()) + ' pictures; cells ran; chat side'


def c_recipes():
    # the steps and code need no license; running them does
    if not tools.has_stem4d():
        raise Skip('this pyEMAPS has no 4D-STEM features (the free emaps)')
    from pyemaps.assistant import stem as st
    for topic in recipes.FEATURES:
        steps, imports = recipes.render(topic)
        text = imports + '\n'.join(c for _, c in steps)
        assert '$' not in text, (topic, text)
        res, card = st.how_to(topic)
        md = card['markdown']
        assert len(re.findall(r'(?m)^\d+\. ', md)) == len(steps), (topic, md)
        compile(code_blocks(md), topic, 'exec')
    _, feats = st.list_4dstem_features()
    assert all(f['title'] in feats['markdown'] for f in recipes.FEATURES.values())
    done = f'{len(recipes.FEATURES)} recipes fill in and compile'
    # each recipe as the user copies it, on a scan that suits it
    try:
        stem()
    except Skip as e:
        return f'{done}; not run: {e}'
    try:
        path = my_scan()
    except Skip:
        path = None
    on = {'database': None, 'index_pattern': 'al_pattern', 'orientation_map': 'al_grains',
          'phase_map': 'al_grains', 'cepstral_stem': 'al_grains', 'similar_patterns': 'al_grains'}
    ran, skipped = [], []
    try:
        if path:
            st.open_scan(path, 10, 10)
        for topic in recipes.FEATURES:
            scan = on.get(topic, 'my_scan' if path else None)
            if topic not in on and not path:
                skipped.append(topic)
                continue
            _, card = st.how_to(topic, scan)
            ns = run_code(code_blocks(card['markdown']), f'how_to {topic}', '')
            ran.append(topic)
            if topic == 'orientation_map':      # with the center and the spots' width measured
                assert ns['m'].reliable().sum() >= 100, ns['m']
            elif topic == 'phase_map':          # the scan is all Aluminium
                assert ns['pm'].fractions()['Aluminium'] > 0.95, ns['pm']
            elif topic == 'similar_patterns':   # four grains
                assert len(ns['big']) == 4, ns['counts']
    finally:
        st.forget_user_scans()
    note = f'; not run without adftest900: {", ".join(skipped)}' if skipped else ''
    return f'{done}; {len(ran)} ran{note}'


def main():
    for name, fn in (('crystal tools against pyEMAPS', c_crystal_tools),
                     ('crystal tools: the code runs', c_crystal_cells),
                     ('tool descriptions', c_schemas),
                     ('tool failures go to the model', c_toolset_errors),
                     ('conversation', c_conversation),
                     ('"how do I" questions and cards', c_howto),
                     ('only a model server on this computer', c_local_only),
                     ('no proxy between pyEMAPS and the model', c_no_proxy),
                     ('saved notebook', c_notebook),
                     ('computer check', c_computer),
                     ('setup refuses a computer below the minimum', c_refuse),
                     ('free disk space', c_disk),
                     ('prompt and answers', c_ui),
                     ('command line', c_command_line),
                     ('4D-STEM without a license', c_stem_no_license),
                     ('4D-STEM tools', c_stem_tools),
                     ("4D-STEM on a scan of the user's own", c_stem_user_scan),
                     ("4D-STEM: the camera constant of the user's file", c_stem_calibration),
                     ('4D-STEM tools: the code runs', c_stem_cells),
                     ('4D-STEM pictures', c_stem_pictures),
                     ('4D-STEM steps and code (how_to)', c_recipes)):
        t = time.perf_counter()
        check(name, fn)
        print(f'{"SKIP" if RESULTS[-1][1] is None else "PASS" if RESULTS[-1][1] else "FAIL"}  '
              f'{name} ({time.perf_counter() - t:.1f} s): {RESULTS[-1][2]}', flush=True)
    if not isinstance(_STEM, (Skip, type(None))):      # the databases the tools made
        remove_databases(_STEM._databases.values())
        _STEM._databases.clear()
    failed = [r for r in RESULTS if r[1] is False]
    skipped = [r for r in RESULTS if r[1] is None]
    if failed:
        print(f'------ Assistant checks FAILED: {len(failed)} of {len(RESULTS)} ------')
        return 1
    note = f', {len(skipped)} skipped' if skipped else ''
    print(f'++++++ Assistant checks SUCCEEDED: {len(RESULTS) - len(skipped)} checks{note} ++++++')
    return 0


if __name__ == '__main__':
    sys.exit(main())
