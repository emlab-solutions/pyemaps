# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
``pyemaps -a``: the assistant's chat in the terminal.

With the ``assistant`` extra (prompt_toolkit, BSD, and rich, MIT), the prompt is a command line,
``pyEMAPS>``, with an example question in grey until you type (Tab takes it), the earlier
questions on the up arrow, and the rest of a question asked before offered in grey as you type
(the right arrow takes it). Answers are formatted text: headings, lists, tables and
colour-highlighted code. Without the extra, with ``--plain``, or when the input is piped, the
prompt is ``You:`` and the answers plain text.

A diffraction pattern, Bloch calculation, virtual image, orientation map or indexed pattern also
opens pyEMAPS' picture of it in a window of its own (:py:mod:`.pictures`), and the chat is saved
as a notebook when it ends.
'''
import contextlib
import json
import os
import subprocess
import sys
import time
import urllib.error

from . import pictures, state_folder
from .agent import DEFAULT_MODEL, AssistantError, Conversation, save_notebook
from .ollama import check_ready, hardware, speed_note, warnings
from .tools import Toolset

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.auto_suggest import AutoSuggest, Suggestion
    from prompt_toolkit.formatted_text import HTML
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings
    from prompt_toolkit.styles import Style
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.panel import Panel
    from rich.text import Text
    HAVE_RICH = True
except ImportError:
    HAVE_RICH = False

CRYSTAL_EXAMPLES = [
    'What is the d-spacing of Silicon (111)?',
    'Show the diffraction pattern of Copper along [1, 1, 0].',
    'What are the strongest Bloch beams of Silicon along [0, 0, 1] at 200 kV and 50 nm?',
    'What is the Bragg angle of Germanium (2, 2, 0) at 300 kV?',
]
STEM_EXAMPLES = [
    'How do I make a bright field image from my 4D-STEM scan?',
    'What 4D-STEM analyses can pyEMAPS do?',
    'Where is the central beam in adftest900, and how much does it move?',
    r'My scan is C:\data\scan.mib. How do I map the strain in it?',
    'At what radii are the diffraction rings in adftest900?',
]
COMMANDS = [('/new', 'start a new conversation'),
            ('/pictures', 'turn the picture windows off or on'),
            ('/save', 'save the notebook now'), ('/help', 'show this list'),
            ('/quit', 'end, and save the notebook (Ctrl+C too)')]
QUIT = ('/quit', '/exit', 'quit', 'exit', 'bye')
EXTRA_HINT = 'pip install "pyemaps[assistant]" gives the formatted prompt and answers.'


class PlainUI:
    '''The plain prompt and text: no packages needed, and it works with piped input.'''

    def banner(self, title, lines):
        print(title)
        for line in lines:
            print(line)
        print()

    def ask(self):
        return input('You: ').replace('\ufeff', '').strip()   # a piped BOM

    @contextlib.contextmanager
    def working(self):
        yield

    def tool(self, line, ok=True):
        print(f'  [pyEMAPS] {line}', flush=True)

    def note(self, text):
        print(f'({text})\n', flush=True)

    def progress(self, text):
        print(f'  ({text})', flush=True)

    def answer(self, text, seconds):
        print(f'\nAssistant ({seconds:.1f} s):\n{text}\n', flush=True)

    def help(self):
        for cmd, what in COMMANDS:
            print(f'  {cmd:10s} {what}')
        print()


def _escape(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _markup(text):
    return text.replace('[', r'\[')


if HAVE_RICH:
    class _Examples(AutoSuggest):
        '''As you type, the rest of an earlier question or an example that starts the same way,
        in grey; the right arrow takes it.'''

        def __init__(self, examples):
            self.examples = examples

        def get_suggestion(self, buffer, document):
            text = document.text
            if not text.strip() or '\n' in text:
                return None
            for s in list(buffer.history.get_strings())[::-1] + self.examples:
                if s.lower().startswith(text.lower()) and len(s) > len(text):
                    return Suggestion(s[len(text):])
            return None

    class RichUI(PlainUI):
        '''The formatted prompt and answers (the assistant extra).'''

        STYLE = Style.from_dict({'prompt': 'ansicyan bold', 'placeholder': '#7a7a7a italic',
                                 'auto-suggestion': '#7a7a7a',
                                 'bottom-toolbar': 'noreverse #8a8a8a'})

        def __init__(self, examples, history_file, model, console=None, pt_input=None,
                     pt_output=None):
            # console, pt_input and pt_output: for tests
            self.console = console or Console(highlight=False)
            self.examples = examples
            self.turn = 0
            self.model = model
            keys = KeyBindings()

            @keys.add('tab')
            def _(event):
                '''Tab: the example question when the line is empty, else the grey rest.'''
                buf = event.current_buffer
                if not buf.text:
                    buf.insert_text(self.example())
                elif buf.suggestion:
                    buf.insert_text(buf.suggestion.text)

            self.session = PromptSession(history=FileHistory(history_file),
                                         auto_suggest=_Examples(examples), key_bindings=keys,
                                         style=self.STYLE, input=pt_input, output=pt_output)

        def example(self):
            return self.examples[self.turn % len(self.examples)]

        def banner(self, title, lines):
            self.console.print(Panel(Text('\n'.join(lines)), title=f'[bold]{_markup(title)}[/]',
                                     title_align='left', border_style='cyan', expand=False))
            self.console.print('[dim]Type a question, or Tab for the grey example; /help lists '
                               'the commands.[/]\n')

        def ask(self):
            q = self.session.prompt(
                HTML('<prompt>pyEMAPS&gt; </prompt>'),
                placeholder=HTML(f'<placeholder>{_escape(self.example())}</placeholder>'),
                bottom_toolbar=HTML(f' {_escape(self.model)}  |  Tab: the example  |  '
                                    'Up arrow: earlier questions  |  /help'))
            self.turn += 1
            return q.strip()

        @contextlib.contextmanager
        def working(self):
            with self.console.status('[dim]thinking...[/]', spinner='line'):
                yield

        def tool(self, line, ok=True):
            self.console.print(Text(f'  > pyEMAPS {line}', style='dim' if ok else 'yellow'))

        def note(self, text):
            self.console.print(f'[dim]({_markup(text)})[/]\n')

        def progress(self, text):
            self.console.print(f'  [dim]({_markup(text)})[/]')

        def answer(self, text, seconds):
            self.console.print()
            self.console.rule(f'[bold cyan]Assistant[/] [dim]· {seconds:.1f} s[/]',
                              align='left', style='dim')
            self.console.print(Markdown(text, code_theme='monokai'))
            self.console.print()

        def help(self):
            for cmd, what in COMMANDS:
                self.console.print(f'  [cyan]{cmd:10s}[/] {what}')
            self.console.print()


def make_ui(plain, stem4d, history_file, model):
    '''RichUI in a terminal with the assistant extra, else PlainUI.'''
    if plain or not HAVE_RICH or not sys.stdin.isatty() or not sys.stdout.isatty():
        return PlainUI()
    return RichUI(STEM_EXAMPLES + CRYSTAL_EXAMPLES if stem4d else CRYSTAL_EXAMPLES,
                  history_file, model)


class _Pictures:
    '''The picture windows: on by default, /pictures turns them off or on.'''

    def __init__(self, ui, log_folder):
        self.ui = ui
        self.show = True
        self.log = os.path.join(log_folder, 'pictures.log')
        self.folder = os.path.join(log_folder, 'pictures')      # images and maps for them
        pictures.clean(self.folder)

    def __call__(self, name, line, result, ok):
        '''Conversation's on_tool: shows the call and, for a pattern, a Bloch calculation, a
        virtual image, an orientation map or an indexed pattern, opens its picture. Returns
        the notebook cell that draws it, if the tool's own doesn't.'''
        self.ui.tool(line, ok)
        data = None
        stem = sys.modules.get('pyemaps.assistant.stem')    # loaded if a 4D-STEM tool ran
        if name in pictures.STEM_TOOLS and stem is not None:
            data = stem.PICTURES.pop(name, None)
        if not ok:
            return None
        if name == 'kinematic_pattern':
            job = {'kind': 'pattern', 'crystal': result['crystal'], 'zone': result['zone'],
                   'kv': result['kv']}
            code = pictures.pattern_code(result['crystal'])
        elif name == 'bloch_beams':
            ang = int(round(result['thickness_nm'] * 10))     # as bloch_beams rounds it
            job = {'kind': 'bloch', 'thickness_angstrom': ang, 'crystal': result['crystal'],
                   'zone': result['zone'], 'kv': result['kv']}
            code = pictures.bloch_code(result['crystal'], result['zone'], result['kv'], ang)
        elif data is not None:
            job = None          # made below, only when the windows are on
            code = pictures.stem_code(data)
        else:
            return None
        opens = pictures.OPENS[job['kind'] if job else data['kind']]
        if self.show:
            try:
                if job is None:
                    job = pictures.prepare(data, self.folder)
                os.makedirs(os.path.dirname(self.log), exist_ok=True)
                with open(self.log, 'a', encoding='utf-8') as log:
                    subprocess.Popen([sys.executable, '-m', 'pyemaps.assistant.pictures',
                                      json.dumps(job)],
                                     stdin=subprocess.DEVNULL, stdout=log,
                                     stderr=subprocess.STDOUT,
                                     # Ctrl+C in the chat leaves the windows open
                                     creationflags=getattr(subprocess,
                                                           'CREATE_NEW_PROCESS_GROUP', 0))
                self.ui.progress(opens)
            except (OSError, ValueError) as e:
                self.ui.progress(f'the picture could not open: {e}')
        return code


def _banner_lines(stem4d):
    lines = ['Ask about the built-in crystals: d-spacings, diffraction patterns, structure',
             'factors, Bloch-wave intensities. Patterns and Bloch images open in windows of',
             'their own.']
    if stem4d:
        lines += ['',
                  '4D-STEM (needs an activated pyEMAPS license): the sample scans adftest900,',
                  "al_grains and al_pattern, or your own: give its file's path (and the scan",
                  "rows and columns if the file doesn't record them). Beam centre, virtual",
                  'images, rings, FEM, PCA, orientation maps and indexing; virtual images,',
                  'maps and indexed patterns open in windows too. "how do I ..." gives the',
                  'steps and the pyEMAPS code for every 4D-STEM feature.']
    lines += ['',
              'pyEMAPS does every calculation, listed as it runs; the model chooses them and',
              "explains the results, and can get that wrong. A number that isn't from a",
              "listed calculation is the model's own: check it. The notebook saves the code",
              'of every calculation. The model runs on this computer and sees numbers, not',
              'pictures.',
              '',
              '/new starts over, /pictures turns the windows off or on, /save saves the',
              'notebook, /quit ends. The first answer takes longer while the model loads.']
    return lines


def run(model=DEFAULT_MODEL, plain=False, stem4d=None):
    '''
    The chat, until /quit or Ctrl+C.

    :param model: the model's name on the model server.
    :param plain: True for the plain prompt and text.
    :param stem4d: True for the 4D-STEM tools; by default, when this pyEMAPS has them.
    :return: the exit code: 0, or 1 if the chat couldn't start.
    '''
    try:
        sys.stdout.reconfigure(errors='replace')
    except AttributeError:
        pass
    hw = hardware()
    for w in warnings(hw):          # below the minimum: warn, then go on
        print(f'Warning: {w}.')
    try:
        check_ready(model)
    except AssistantError as e:
        print(e)
        return 1

    toolset = Toolset(stem4d)
    folder = state_folder()
    os.makedirs(folder, exist_ok=True)
    ui = make_ui(plain, toolset.stem4d, os.path.join(folder, 'question_history.txt'), model)
    pics = _Pictures(ui, folder)
    conv = Conversation(model, toolset, on_tool=pics, on_progress=ui.progress)
    path = None

    def save():
        nonlocal path
        if path is None:
            from pyemaps.fileutils import find_pyemaps_datahome
            path = os.path.join(find_pyemaps_datahome('assistant'),
                                time.strftime('chat-%Y%m%d-%H%M%S.ipynb'))
        save_notebook(conv.answers, path, toolset.imports, pictures.NOTEBOOK_IMPORTS)
        return path

    ui.banner(f'pyEMAPS assistant (experimental) · {model} · on this computer',
              _banner_lines(toolset.stem4d))
    if not plain and not HAVE_RICH:
        ui.note(EXTRA_HINT)
    checked_speed = False
    while True:
        try:
            question = ui.ask()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower().rstrip('.!') in QUIT:
            break
        if question == '/help':
            ui.help()
            continue
        if question == '/new':
            conv.new()
            ui.note('new conversation')
            continue
        if question == '/pictures':
            pics.show = not pics.show
            ui.note(f"picture windows {'on' if pics.show else 'off'}")
            continue
        if question == '/save':
            ui.note(f'saved {save()}')
            continue
        try:
            with ui.working():
                a = conv.ask(question)
        except KeyboardInterrupt:
            ui.note('stopped')
            continue
        except AssistantError as e:
            ui.note(str(e))
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            ui.note(f'the request to the model failed: {e}')
            continue
        ui.answer(a.text, a.seconds)
        if not checked_speed:
            checked_speed = True
            note = speed_note(model)
            if note:
                ui.note(note)
    if conv.answers:
        ui.note(f'chat saved as {save()}')
    return 0
