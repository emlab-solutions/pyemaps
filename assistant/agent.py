# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
The assistant's conversation with a model on this computer: the OpenAI-style chat API that
Ollama serves (llama.cpp and LM Studio serve it too), the pyEMAPS tools run in this process
(:py:class:`~.tools.Toolset`), and the chat saved as a notebook.

Nothing leaves the computer: :py:func:`base_url` accepts only a server on this computer.
'''
import ipaddress
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

#: The model the assistant uses unless told otherwise: Qwen3.5 9B with a 16k context, which
#: ``pyemaps -a setup`` makes. It answered 47 of 48 test questions on 4D-STEM and all 33 on
#: crystals in pyEMAPS' trial (2027-01-01).
DEFAULT_MODEL = 'qwen3-5-9b-16k'

#: Where the chat API is, unless the environment variable PYEMAPS_ASSISTANT_URL names another
#: server on this computer.
DEFAULT_URL = 'http://127.0.0.1:11434/v1'

URL_VARIABLE = 'PYEMAPS_ASSISTANT_URL'

#: The most a reply may generate: a model that loops in its thinking stops after a minute or so
#: instead of running to the timeout. The longest real reply in the trial was about 3,900 tokens.
MAX_TOKENS = 8192

#: Model requests for one question, tool rounds included.
MAX_ROUNDS = 10

#: Seconds to wait for one model request.
TIMEOUT = 600

SYSTEM = (
    'You are the pyEMAPS assistant. You help students and researchers with electron '
    'diffraction by running real pyEMAPS calculations through your tools.\n'
    '- Never invent a number: every number in your answer must come from a tool result, or '
    'simple arithmetic on tool results.\n'
    '- Crystals are pyEMAPS built-in names; call list_builtin_crystals if you are unsure. If '
    "the crystal the user names isn't built in, say so and stop: don't give another crystal's "
    'numbers in its place.\n'
    '- Miller indices and zone axes are three integers, such as [1, 1, 0].\n'
    '- If a tool returns an error, correct the call or tell the user what is wrong.\n'
    "- Only you can call your tools; the user can't. If you need something from the user, such "
    "as a file's path, ask for it.\n"
    '- Keep answers short, and give units.')

#: Sent when a model's reply has no text (Qwen3.5 sometimes ends with its thinking alone).
EMPTY_NUDGE = ('Your reply was empty. Answer my question above in words, using the tool results '
               'you already have.')
EMPTY_RETRIES = 2

# A "how do I" question gets the steps and the code (how_to), not a run of the analysis: the
# question says so, since the models ran the analysis when the question named the user's file.
HOWTO_RE = re.compile(r"(?:^|[.?!:;]\s+)\W*(?:how\s+(?:do|can|could|should|would|might)\s+"
                      r"(?:i|we|one|you)\b|how\s+to\b|what\s+are\s+the\s+steps|show\s+me\s+how|"
                      r"(?:give|tell)\s+me\s+the\s+steps)", re.I)
HOWTO_NOTE = ('\n\n(pyEMAPS app: this is a "how do I" question. Call how_to for it, with my '
              "file's path and scan shape if I gave them, and don't run the analysis unless I "
              'ask you to.)')
#: Sent once when a "how do I" question was answered without a how_to call.
HOWTO_NUDGE = ('You answered without calling how_to. If one of its topics fits my question, call '
               'how_to now and write a short lead-in to its steps; if none fits, answer my '
               'question as before.')
# A reply that says it will call a tool and stops there: Qwen3.5 once ended "Let me call
# structure_factor for silicon with [1, 1, 1] ..." without calling it.
CALL_RE = re.compile(r"\b(?:let\s+me|i\s*(?:'ll|will))\s+(?:now\s+|first\s+|also\s+)?"
                     r"(?:call|use|run|check|calculate|compute|look\s+up)\b", re.I)
#: Sent once after such a reply.
CALL_NUDGE = ('You said you would call a tool but did not call it. Call it now, then answer my '
              'question in full.')
NUDGES = (EMPTY_NUDGE, HOWTO_NUDGE, CALL_NUDGE)


class AssistantError(Exception):
    '''The assistant can't run: no model server, a server that isn't on this computer, or a
    missing model. The message says what to do.'''


def _is_local(host):
    if host in ('localhost', 'localhost.'):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def base_url():
    '''
    The chat API's address: :py:data:`DEFAULT_URL`, or the environment variable
    ``PYEMAPS_ASSISTANT_URL``, such as ``http://127.0.0.1:1234/v1`` for LM Studio.

    :raise AssistantError: if the address isn't on this computer (localhost or a loopback
        address): the assistant never sends a question, or a file's path, to another computer.
    '''
    url = os.environ.get(URL_VARIABLE, '').strip() or DEFAULT_URL
    p = urllib.parse.urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname or not _is_local(p.hostname):
        raise AssistantError(f'{URL_VARIABLE} is {url!r}, which is not on this computer. The '
                             'assistant only talks to a model server on this computer, such as '
                             'http://127.0.0.1:11434/v1 (Ollama).')
    return url.rstrip('/')


#: Connects straight to the model server. urllib's own urlopen uses the proxy that Windows or
#: HTTP_PROXY names even for 127.0.0.1, which would send the questions to another computer.
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def open_local(req, timeout):
    '''Open *req*, an address of the model server or a request to it, without any proxy.'''
    return _DIRECT.open(req, timeout=timeout)


def request(model, messages, schemas, timeout=TIMEOUT):
    '''One request to the chat API: the reply as the API gives it.'''
    body = {'model': model, 'messages': messages, 'tools': schemas, 'max_tokens': MAX_TOKENS}
    req = urllib.request.Request(base_url() + '/chat/completions',
                                 data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    with open_local(req, timeout) as r:
        return json.load(r)


def strip_thinking(text):
    '''The reply without the model's thinking, if the server left it in.'''
    return re.sub(r'<think>.*?</think>', '', text or '', flags=re.S).strip()


def is_howto(question):
    '''Whether *question* asks how to do something ("how do I ...", "what are the steps ...").'''
    return bool(HOWTO_RE.search(question))


def announces_call(reply, tool_names):
    '''Whether *reply* ends by saying it will call one of the tools ("Let me call
    structure_factor ...").'''
    tail = reply[-400:]
    for m in CALL_RE.finditer(tail):
        if any(re.search(rf'\b{re.escape(n)}\b', tail[m.start():]) for n in tool_names):
            return True
    return False


def cards(cells):
    '''
    What the chat shows the user word for word after the model's reply: the cards of one
    question's tool calls (how_to's steps and code, list_4dstem_features' list), the last one of
    each kind; the feature list only when there is no recipe.
    '''
    found = {}
    for c in cells:
        if isinstance(c, dict) and c.get('card'):
            found.pop(c['card'], None)
            found[c['card']] = c['markdown']
    if any(k.startswith('how_to:') for k in found):
        found.pop('features', None)
    return list(found.values())


def shown(reply, cells):
    '''The answer the user sees: the model's reply, then the cards.'''
    return '\n\n'.join(t for t in [reply] + cards(cells) if t)


class Answer:
    '''One question's answer.'''

    def __init__(self, question, reply, cells, calls, seconds, requests, stopped):
        #: The question as the user asked it.
        self.question = question
        #: The model's own reply.
        self.reply = reply
        #: The notebook cells of the tool calls that ran: code, or cards.
        self.cells = cells
        #: Each tool call: ``{'tool', 'args', 'error'}``.
        self.calls = calls
        #: Seconds the answer took.
        self.seconds = seconds
        #: Requests made to the model.
        self.requests = requests
        #: 'answer', or why there is none.
        self.stopped = stopped

    @property
    def text(self):
        '''What the user sees: the reply, then the cards.'''
        return shown(self.reply, self.cells)


class Conversation:
    '''
    A chat with the model: :py:meth:`ask` answers a question, running the tools the model asks
    for, and remembers it for the next.

    :param model: the model's name on the server.
    :param toolset: the tools, a :py:class:`~.tools.Toolset`.
    :param send: the request function, :py:func:`request` by default (tests give their own).
    :param on_tool: called as ``on_tool(name, line, result, ok)`` after each tool call, for the
        chat to show it; it may return a further notebook cell, such as the code that draws the
        pattern, or None.
    :param on_progress: called with a short note when the conversation asks the model again.
    '''

    def __init__(self, model, toolset, send=None, on_tool=None, on_progress=None):
        self.model = model
        self.toolset = toolset
        self.send = send or request
        self.on_tool = on_tool
        self.on_progress = on_progress
        self.answers = []
        self.messages = []
        self.new()

    @property
    def system(self):
        return SYSTEM + self.toolset.system_extra

    def new(self):
        '''Start over: the model forgets the questions so far, and the tools the user's files.'''
        self.messages = [{'role': 'system', 'content': self.system}]
        self.toolset.reset()

    def user_message(self, question):
        '''The question as the model gets it: with a note when it asks how to do something and
        the how_to tool is there.'''
        if 'how_to' in self.toolset and is_howto(question):
            return question + HOWTO_NOTE
        return question

    def _progress(self, text):
        if self.on_progress:
            self.on_progress(text)

    def ask(self, question):
        '''
        Answer *question*.

        :return: the answer, an :py:class:`Answer`.
        :raise urllib.error.URLError, OSError: if a request to the model fails; the
            conversation is then as it was before the question. So it is after Ctrl+C.
        '''
        before = len(self.messages)
        content = self.user_message(question)
        self.messages.append({'role': 'user', 'content': content})
        howto = content != question
        cells, calls = [], []
        empties = requests = 0
        nudged = call_nudged = False
        interim = []        # replies that only announced a tool call: left out afterwards
        t = time.perf_counter()
        try:
            for _ in range(MAX_ROUNDS):
                schemas = self.toolset.schemas
                if howto and any(c['tool'] == 'how_to' and not c['error'] for c in calls):
                    # the steps are there: only how_to from now on, so the model doesn't run
                    # the analysis as well (Qwen3.5 once did, after the note said not to)
                    schemas = [s for s in schemas if s['function']['name'] == 'how_to']
                resp = self.send(self.model, self.messages, schemas)
                requests += 1
                msg = resp['choices'][0]['message']
                tool_calls = msg.get('tool_calls') or []
                if not tool_calls:
                    reply = strip_thinking(msg.get('content'))
                    if not reply and empties < EMPTY_RETRIES:
                        empties += 1
                        self._progress('the reply was empty: asking again')
                        self.messages.append({'role': 'user', 'content': EMPTY_NUDGE})
                        continue
                    if not call_nudged and announces_call(reply, self.toolset.functions):
                        call_nudged = True
                        self._progress('the model said it would run pyEMAPS: asking it to')
                        said = {'role': 'assistant', 'content': msg.get('content') or ''}
                        interim.append(said)
                        self.messages += [said, {'role': 'user', 'content': CALL_NUDGE}]
                        continue
                    done = any(c['tool'] == 'how_to' and not c['error'] for c in calls)
                    if howto and not nudged and not done:
                        nudged = True
                        self._progress('no steps and code yet: asking for them')
                        self.messages.append({'role': 'user', 'content': HOWTO_NUDGE})
                        continue
                    self.messages.append({'role': 'assistant', 'content': msg.get('content') or ''})
                    stopped = 'answer'
                    break
                self.messages.append({'role': 'assistant', 'content': msg.get('content') or '',
                                      'tool_calls': tool_calls})
                for c in tool_calls:
                    fn = c.get('function', {})
                    name, raw = fn.get('name'), fn.get('arguments')
                    result, cell, line, error = self.toolset.run(name, raw)
                    calls.append({'tool': name, 'args': raw, 'error': error})
                    extra = None
                    if self.on_tool:
                        extra = self.on_tool(name, line, result, cell is not None)
                    if cell is not None:
                        cells.append(cell)
                        if extra:
                            cells.append(extra)
                    self.messages.append({'role': 'tool', 'tool_call_id': c.get('id', ''),
                                          'content': json.dumps(result)})
            else:
                reply = f'(no answer after {MAX_ROUNDS} requests to the model)'
                stopped = 'rounds'
        except BaseException:
            del self.messages[before:]
            raise
        finally:
            self.messages[:] = [m for m in self.messages
                                if not (m['role'] == 'user' and m['content'] in NUDGES) and
                                not any(m is i for i in interim)]
        a = Answer(question, reply, cells, calls, time.perf_counter() - t, requests, stopped)
        self.answers.append(a)
        return a


def save_notebook(answers, path, imports, extra_imports=''):
    '''
    Save a chat as a Jupyter notebook: each question, the pyEMAPS code that ran for it, the
    steps and code shown, and the model's reply. The code runs without the assistant.

    :param answers: the :py:class:`Answer` list, as :py:attr:`Conversation.answers`.
    :param path: the notebook's file.
    :param imports: the first cell, the imports the code needs.
    '''
    def md(text):
        return {'cell_type': 'markdown', 'metadata': {}, 'source': text}

    def code(text):
        return {'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [],
                'source': text}

    cells = [code(imports + ('\n' + extra_imports if extra_imports else ''))]
    for a in answers:
        cells.append(md(f'**Question:** {a.question}'))
        cells += [md(c['markdown']) if isinstance(c, dict) else code(c) for c in a.cells]
        cells.append(md(f'**Answer:**\n\n{a.reply}'))
    nb = {'cells': cells,
          'metadata': {'kernelspec': {'name': 'python3', 'display_name': 'Python 3'}},
          'nbformat': 4, 'nbformat_minor': 5}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(nb, f, indent=1, ensure_ascii=False)
