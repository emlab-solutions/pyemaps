# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
What the assistant needs from this computer and from Ollama: the checks of its memory, GPU and
free disk space, whether the model server runs and has the model, and ``pyemaps -a setup``,
which downloads the model and makes the assistant's copy of it.

Below the minimum (:py:data:`~pyemaps.assistant.MIN_GPU_GB`,
:py:data:`~pyemaps.assistant.MIN_RAM_GB`), setup stops before anything is downloaded: answers
would take minutes. The chat itself only warns, for a model someone installed in Ollama on
their own.
'''
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

from . import MIN_GPU_GB, MIN_RAM_GB
from .agent import DEFAULT_MODEL, AssistantError, Conversation, base_url, open_local
from .tools import Toolset

GB = 1024 ** 3

#: The models ``pyemaps -a setup`` knows how to make: the assistant's name for each, the model
#: in Ollama's library it is made from, and that model's download in GB. The copies differ from
#: the library's models only in their context, 16,384 tokens, which the tools' results need.
MODELS = {
    'qwen3-5-9b-16k': ('qwen3.5:9b', 6.6),
    'qwen3-8b-16k': ('qwen3:8b', 5.2),
}
CONTEXT = 16384

#: GB to leave free on the drive after the model's download.
SPARE_GB = 1

INSTALL_OLLAMA = ('Install Ollama from https://ollama.com/download (free, MIT license), start '
                  'it, then run pyemaps -a setup again.')


# ---------------------------------------------------------------- this computer

def ram_bytes():
    '''The computer's memory in bytes, 0 if unknown.'''
    try:
        if sys.platform == 'win32':
            import ctypes

            class MemoryStatus(ctypes.Structure):
                _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong),
                            ('total', ctypes.c_ulonglong), ('avail', ctypes.c_ulonglong),
                            ('total_page', ctypes.c_ulonglong), ('avail_page', ctypes.c_ulonglong),
                            ('total_virtual', ctypes.c_ulonglong),
                            ('avail_virtual', ctypes.c_ulonglong),
                            ('avail_extended', ctypes.c_ulonglong)]

            m = MemoryStatus()
            m.length = ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return int(m.total)
            return 0
        return int(os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES'))
    except (OSError, ValueError, AttributeError):
        return 0


def _nvidia_smi():
    '''(name, memory in bytes) of the NVIDIA GPU with the most memory, from nvidia-smi;
    ('', 0) if there is none.'''
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total',
                              '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=15)
        gpus = [line.rsplit(',', 1) for line in out.stdout.strip().splitlines()]
        name, mib = max(gpus, key=lambda g: float(g[1]))
        return name.strip(), int(float(mib)) * 1024 ** 2
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return '', 0


def gpu():
    '''(name, memory in bytes) of this computer's NVIDIA GPU; ('', 0) if it has none.'''
    try:
        from pyemaps.gpu import gpu_info
        info = gpu_info()
        if info.name:
            return info.name, int(info.memory)
    except Exception:           # nvidia-smi may still know it
        pass
    return _nvidia_smi()


def hardware():
    '''What the assistant needs to know about this computer: CPU, memory and GPU.'''
    from pyemaps.gpu import _cpu_name
    name, mem = gpu()
    return {'cpu': _cpu_name(), 'ram': ram_bytes(), 'gpu': name, 'gpu_memory': mem}


def _gb(n):
    return f'{n / GB:.0f} GB' if n >= 10 * GB else f'{n / GB:.1f} GB'


def describe(hw):
    '''One line about the computer, such as "Intel Core i9, 32 GB memory, NVIDIA RTX 5070 Ti
    (16 GB)".'''
    parts = [hw['cpu']]
    if hw['ram']:
        parts.append(f"{_gb(hw['ram'])} memory")
    parts.append(f"{hw['gpu']} ({_gb(hw['gpu_memory'])})" if hw['gpu'] and hw['gpu_memory']
                 else hw['gpu'] or 'no NVIDIA GPU')
    return ', '.join(parts)


def warnings(hw):
    '''What the computer lacks to run the assistant: an empty list if it has the minimum. An
    amount that couldn't be read counts as enough.'''
    out = []
    # a card sold as 8 GB reports a little less; a computer's graphics can take up to 2 of 16 GB
    if not hw['gpu']:
        out.append(f'no NVIDIA GPU was found, and the model needs one with {MIN_GPU_GB} GB of '
                   'memory: on the CPU, an answer takes a minute or more')
    elif hw['gpu_memory'] and hw['gpu_memory'] < (MIN_GPU_GB - 0.5) * GB:
        out.append(f"the GPU has {_gb(hw['gpu_memory'])} of memory, and the model needs "
                   f'{MIN_GPU_GB} GB: with less, part of it runs on the CPU, and an answer takes '
                   'a minute or more')
    if hw['ram'] and hw['ram'] < (MIN_RAM_GB - 2) * GB:
        out.append(f"the computer has {_gb(hw['ram'])} of memory, and the assistant needs "
                   f'{MIN_RAM_GB} GB: with less, pyEMAPS and the model can run out of memory')
    return out


def models_folder():
    '''The folder Ollama downloads models into: the environment variable OLLAMA_MODELS, or
    ``.ollama\\models`` in the user's folder.'''
    return (os.environ.get('OLLAMA_MODELS', '').strip() or
            os.path.join(os.path.expanduser('~'), '.ollama', 'models'))


def free_bytes(folder):
    '''The free space, in bytes, on the drive of *folder*, which needn't exist yet; None if
    unknown.'''
    folder = os.path.abspath(folder)
    while not os.path.isdir(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return None


def space_warning(size):
    '''Why a model of *size* GB doesn't fit on the drive Ollama downloads it to: an empty string
    if it does, or if the free space is unknown.'''
    folder = models_folder()
    free = free_bytes(folder)
    if free is None or free >= (size + SPARE_GB) * 1e9:      # Ollama's sizes are in 1e9 bytes
        return ''
    drive = os.path.splitdrive(os.path.abspath(folder))[0] or folder
    return (f'the model takes {size} GB and should leave {SPARE_GB} GB free, but {drive}, where '
            f'Ollama keeps its models, has {free / 1e9:.1f} GB free. Free some space first, or '
            'keep the models on another drive: see "Install" on the Assistant page of the '
            'pyEMAPS user guide')


# ---------------------------------------------------------------- the model server

def _server():
    '''Ollama's own API, next to the chat API: http://127.0.0.1:11434.'''
    url = base_url()
    return url[:-3] if url.endswith('/v1') else url


def _get(url, timeout=10):
    with open_local(url, timeout) as r:
        return json.load(r)


def _post(path, body, timeout=60):
    req = urllib.request.Request(_server() + path, data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    return open_local(req, timeout)


def ollama_version():
    '''Ollama's version, or None if it isn't running (or the server isn't Ollama).'''
    try:
        return _get(_server() + '/api/version', timeout=5).get('version')
    except (urllib.error.URLError, OSError, ValueError):
        return None


def models():
    '''The models the server has, without ":latest"; None if no server answers.'''
    try:
        data = _get(base_url() + '/models', timeout=10).get('data') or []
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return [_name(m.get('id', '')) for m in data]


def _name(model):
    return model[:-len(':latest')] if model.endswith(':latest') else model


def is_remote(model):
    '''Whether *model* runs on another computer although the server is on this one: Ollama's
    cloud models (names such as gpt-oss:120b-cloud) pass the conversation on to Ollama's
    servers.'''
    if re.search(r'(^|[:\-])cloud$', _name(model).lower()):
        return True
    try:
        with _post('/api/show', {'model': model}, timeout=10) as r:
            info = json.load(r)
        return bool(info.get('remote_host') or info.get('remote_model'))
    except (urllib.error.URLError, OSError, ValueError):
        return False        # not Ollama, or no such model: check_ready says so


def check_ready(model):
    '''
    Check that the model server runs and has *model*, and that the model runs on this computer.

    :raise AssistantError: if not; the message says what to do.
    '''
    if is_remote(model):
        raise AssistantError(f"'{model}' is one of Ollama's cloud models, which run on Ollama's "
                             'servers: the assistant only uses a model on this computer.')
    have = models()
    if have is None:
        raise AssistantError(f'No model server answers at {base_url()}. Start Ollama (from the '
                             'Start menu), or, the first time, run pyemaps -a setup: it checks '
                             'this computer and says what to install.')
    if _name(model) not in have:
        hint = ('Run pyemaps -a setup to download it.' if _name(model) in MODELS else
                f"It has: {', '.join(sorted(have)) or 'no models'}.")
        raise AssistantError(f"The model server has no model named '{model}'. {hint}")


def gpu_share(model):
    '''The share of *model* in GPU memory while Ollama has it loaded, from 0 to 1; None if it
    isn't loaded or the server isn't Ollama.'''
    try:
        for m in _get(_server() + '/api/ps', timeout=5).get('models') or []:
            if _name(m.get('name', '')) == _name(model) and m.get('size'):
                return min(1.0, m.get('size_vram', 0) / m['size'])
    except (urllib.error.URLError, OSError, ValueError):
        pass
    return None


def speed_note(model):
    '''A note when part of the loaded model runs on the CPU, else None.'''
    share = gpu_share(model)
    if share is None or share >= 0.95:
        return None
    if share == 0:
        return ('the model runs on the CPU, so answers are slow. Ollama found no GPU it can use, '
                'or not enough free GPU memory.')
    return (f'{100 * (1 - share):.0f}% of the model runs on the CPU, so answers are slow. '
            'Programs using the GPU, such as Bloch images on the GPU, leave it less memory.')


# ---------------------------------------------------------------- pyemaps -a setup

def _ask_yes(question, default=True):
    '''Ask a yes or no question; no answer, or none to read, is *default*.'''
    try:
        answer = input(question).strip().lower()
    except EOFError:
        print()
        answer = ''
    return not answer.startswith('n') if default else answer.startswith('y')


def pull(name):
    '''Download *name* from Ollama's library, showing the progress. True if it succeeded.'''
    shown = -1
    try:
        with _post('/api/pull', {'model': name, 'stream': True}, timeout=600) as r:
            for raw in r:
                msg = json.loads(raw)
                if msg.get('error'):
                    print(f"\nOllama: {msg['error']}")
                    return False
                total, done = msg.get('total'), msg.get('completed')
                if total and done is not None:
                    pct = int(100 * done / total)
                    if pct != shown:
                        shown = pct
                        print(f'\r  {msg.get("status", "")[:30]:30s} {pct:3d}% of {_gb(total)}',
                              end='', flush=True)
                elif msg.get('status') == 'success':
                    print('\n  downloaded')
                    return True
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f'\nThe download failed: {e}')
        return False
    print()
    return True


def create(name, base):
    '''Make *name*: Ollama's *base* with a 16,384-token context. True if it succeeded.'''
    try:
        with _post('/api/create', {'model': name, 'from': base,
                                   'parameters': {'num_ctx': CONTEXT}, 'stream': False}) as r:
            msg = json.load(r)
    except urllib.error.HTTPError as e:
        print(f'Ollama could not make {name}: {e.read().decode(errors="replace").strip()}')
        return False
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f'Ollama could not make {name}: {e}')
        return False
    if msg.get('status') != 'success':
        print(f'Ollama could not make {name}: {msg}')
        return False
    return True


def setup(model=DEFAULT_MODEL):
    '''
    ``pyemaps -a setup``: check this computer, and stop if it's below the minimum; check
    Ollama, download the model and make the assistant's copy of it if they're missing (after
    asking), and ask a first question.

    :return: 0 if the assistant is ready, 1 if not.
    '''
    print('pyEMAPS assistant setup')
    hw = hardware()
    print(f'Computer: {describe(hw)}')
    lacks = warnings(hw)
    if lacks:
        print("The assistant can't be set up on this computer:")
        for w in lacks:
            print(f'  - {w}.')
        if not hw['gpu']:
            print('If the computer has an NVIDIA GPU, install its current driver, then try again.')
        print('Nothing was downloaded. Everything else in pyEMAPS works as usual.')
        return 1

    try:
        base_url()
    except AssistantError as e:
        print(e)
        return 1
    ver = ollama_version()
    if ver is None:
        if models() is None:
            print('Ollama is not running on this computer. ' + INSTALL_OLLAMA)
            return 1
        print(f'The model server at {base_url()} is not Ollama: setup can only check that it '
              f'has {model}.')
    else:
        print(f'Ollama {ver} is running.')

    name = _name(model)
    if is_remote(name):
        print(f"'{name}' is one of Ollama's cloud models, which run on Ollama's servers: the "
              'assistant only uses a model on this computer.')
        return 1
    have = models() or []
    if name in have:
        print(f'The model {name} is installed.')
    elif ver is None:
        print(f'It has no model named {name}; load or download it with the server\'s own tools.')
        return 1
    else:
        base, size = MODELS.get(name, (name, None))
        if base != name and base in have:
            print(f'{base} is downloaded.')
        else:
            what = f'{base} (about {size} GB)' if size else base
            short = space_warning(size) if size else ''
            if short:
                print(f'Warning: {short}.')
                go = _ask_yes(f"Download {what} from Ollama's library anyway? [y/N] ",
                              default=False)
            else:
                go = _ask_yes(f"Download {what} from Ollama's library now? [Y/n] ")
            if not go:
                print('Nothing downloaded.')
                return 1
            print(f'Downloading {base}:')
            if not pull(base):
                return 1
        if base != name:
            print(f'Making {name}: {base} with a {CONTEXT:,}-token context...')
            if not create(name, base):
                return 1
            print(f'  made {name}')

    question = 'What is the d-spacing of Silicon (111)?'
    print(f'Asking a first question, "{question}" (the model loads first: this may take a '
          'minute)...')
    conv = Conversation(name, Toolset(stem4d=False),
                        on_tool=lambda n, line, r, ok: print(f'  [pyEMAPS] {line}'))
    try:
        a = conv.ask(question)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f'The question failed: {e}')
        return 1
    print(f'Answer ({a.seconds:.1f} s): {a.text}')
    note = speed_note(name)
    if note:
        print(f'Warning: {note[0].upper()}{note[1:]}')
    if not a.calls:
        print('Warning: the model answered without running pyEMAPS; check that it supports '
              'tools.')
    print('The assistant is ready: start it with pyemaps -a' +
          (f' --model {name}' if name != DEFAULT_MODEL else ''))
    return 0


if __name__ == '__main__':      # python -m pyemaps.assistant.ollama: the setup
    sys.exit(setup(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL))
