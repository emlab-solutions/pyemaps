# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
The pyEMAPS assistant (experimental): a chat in the terminal, ``pyemaps -a``, with a language
model that runs on this computer (Ollama) and answers by running real pyEMAPS calculations.

* :py:mod:`.tools`: the crystal tools the model calls, and :py:class:`~.tools.Toolset`, which
  runs them.
* :py:mod:`.stem` and :py:mod:`.recipes`: the 4D-STEM tools, and the steps and code for every
  4D-STEM feature (the full pyEMAPS, with an activated license).
* :py:mod:`.agent`: the conversation with the model, and the chat saved as a notebook.
* :py:mod:`.ollama`: the checks of this computer and of Ollama, and ``pyemaps -a setup``.
* :py:mod:`.chat`: the chat in the terminal; :py:mod:`.pictures` draws its patterns.

The formatted prompt and answers need the ``assistant`` extra (``pip install
"pyemaps[assistant]"``); without it the chat is plain text. Nothing is sent to another
computer: the model server must be on this one.
'''
import os

#: The least that answers in seconds rather than minutes: an NVIDIA GPU with 8 GB of memory,
#: and 16 GB of memory in the computer (pyEMAPS' trial, 2026-12-13). Setup stops below it.
MIN_GPU_GB = 8
MIN_RAM_GB = 16


def state_folder():
    '''
    The folder for the assistant's own files: the questions asked (for the up arrow), the
    synthetic sample scan it makes, and the picture windows' log. That's the ``assistant``
    folder of the pyEMAPS data folder when ``PYEMAPS_DATA`` is set, and otherwise of your own
    pyEMAPS folder (``%LOCALAPPDATA%\\EMLabSolutionsInc\\pyEMAPS`` on Windows).
    '''
    from pyemaps.fileutils import sample_data_folder
    return os.path.join(os.path.dirname(sample_data_folder()), 'assistant')
