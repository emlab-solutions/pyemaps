Assistant (experimental)
========================

``pyemaps -a`` starts a chat in the terminal with a language model that runs on your computer.
Ask it about crystals and electron diffraction, or about your 4D-STEM scans, and it answers by
running real pyEMAPS calculations. For a "how do I ..." question about a 4D-STEM feature, it
shows the steps and the pyEMAPS code to do it, tested code from pyEMAPS rather than code the
model writes. When the chat ends, it is saved as a Jupyter notebook whose code runs without the
assistant.

.. important::

   **pyEMAPS calculates; the model doesn't.** The model chooses which pyEMAPS calculation to
   run and explains its result, and it is told that every number it gives must come from one
   of them. Each calculation is listed as it runs, and the notebook has its code, so you can
   check any number by running pyEMAPS yourself. See `Where the numbers come from`_.

.. warning::

   The assistant is experimental. A language model can misread a question, restate a number
   wrongly or describe a result wrongly. Check anything that matters with pyEMAPS itself: the
   notebook has the code of every calculation. See `Limitations`_.

.. code-block:: text

   pyEMAPS> What is the d-spacing of the silicon (111) planes, in Å?
     > pyEMAPS d_spacing(crystal='Silicon', hkl=[1, 1, 1])

   Assistant · 2.4 s ─────────────────────────────────────────────
   The d-spacing of the silicon (111) planes is 3.13542 Å.

The line starting with ``> pyEMAPS`` is the calculation pyEMAPS ran; 3.13542 Å is its result.

Where the numbers come from
---------------------------

The model has no calculator of its own: to calculate, it can only ask pyEMAPS, through the
tools listed in `What it can do`_, and it is told never to give a number from what it learned in
its training. The numbers it should report are pyEMAPS' results, or simple arithmetic on them,
such as a ratio of two intensities.

* **You see every calculation.** Each one is listed, dimmed, as it runs, with its inputs, such
  as ``d_spacing(crystal='Silicon', hkl=[1, 1, 1])``.
* **You can repeat every calculation.** The notebook saved at the end has the pyEMAPS code of
  each one, and it runs without the assistant.
* **The steps and code for "how do I ..." come from pyEMAPS**, tested with the samples, and are
  shown word for word. The model writes only the lead-in.
* **A number that isn't from a listed calculation is the model's own**, and you shouldn't trust
  it. In pyEMAPS' tests, 5 of 321 answers had one: three restated how far the central beam
  moves wrongly, one counted 18 4D-STEM features where pyEMAPS lists 17, and one suggested
  "10 to 20 pixels" for a detector from the model's general knowledge. The tools now give the
  first two themselves (how far the beam moves, in two named measures, and how many features
  there are), and the model repeated them correctly in all 23 answers to those questions since.

What you need
-------------

The model is Qwen3.5 9B, a 6.6 GB download, run by `Ollama <https://ollama.com>`_, a free
program (MIT license) that serves language models on your own computer. For answers in seconds:

* an **NVIDIA GPU with 8 GB of memory** or more, with a current NVIDIA driver;
* **16 GB of memory** in the computer;
* about **10 GB of free disk space**: 6.6 GB for the model, and about 3.4 GB for Ollama, most
  of it GPU libraries;
* 64-bit Windows, as for pyEMAPS, and an internet connection once, to download Ollama and the
  model. After that, the assistant works offline.

Below that, the assistant still runs, after a warning, but each answer takes minutes: the model
then runs partly or wholly on the CPU. On a 2019 laptop with a 4 GB GPU, answers took about
100 seconds. On a desktop with an NVIDIA GeForce RTX 5070 Ti (16 GB), most took 2 to 4 seconds,
and the slowest under 20.

The 4D-STEM tools need an activated pyEMAPS license, like the 4D-STEM features themselves (see
:doc:`../free_and_licensed`). The crystal tools are free.

Install
-------

#. Install the ``assistant`` extra, which formats the chat: a command-line prompt with
   examples and history, and answers with headings, lists and coloured code. It adds the
   packages rich (MIT) and prompt_toolkit (BSD) and the packages they use, about 10 MB, less
   if IPython or Jupyter is installed, since they use some of the same ones. Without the
   extra the chat works in plain text. The assistant itself is part of pyEMAPS, and adds
   about 50 KB to it.

   .. code-block:: console

      pip install "pyemaps[assistant]"

#. Install Ollama from https://ollama.com/download and start it. It runs in the background,
   with an icon in the notification area, and starts with Windows.

#. Set up the model:

   .. code-block:: console

      pyemaps -a setup

   It checks your computer and Ollama, asks before downloading the model (qwen3.5:9b, about
   6.6 GB), makes the assistant's copy of it, *qwen3-5-9b-16k*, which reads up to 16,384 tokens
   of conversation at a time, and asks a first question to show that everything works. It
   warns if part of the model runs on the CPU.

Chat
----

.. code-block:: console

   pyemaps -a

Type a question and press Enter. While the model works, each pyEMAPS calculation it asks for is
listed, dimmed. A diffraction pattern, Bloch calculation, virtual image or orientation map also
opens pyEMAPS' picture of it in a window of its own, and indexing a pattern opens the indexing's
pictures one after another, as the *al_ediom.py* sample does; the chat goes on meanwhile. The
first answer takes longer while Ollama loads the model into the GPU.

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Key or command
     - What it does
   * - Tab
     - On an empty line, takes the example question shown in grey. Once you've typed, takes
       the rest of an earlier question or example that starts the same way.
   * - Right arrow
     - Takes the grey rest of an earlier question or example.
   * - Up and down arrows
     - Your earlier questions, kept between chats.
   * - Ctrl+C
     - While the model works: stops this question. At the prompt: ends the chat.
   * - ``/new``
     - Starts a new conversation: the model forgets the questions so far.
   * - ``/pictures``
     - Turns the picture windows off or on. The notebook draws the pictures either way.
   * - ``/save``
     - Saves the notebook now.
   * - ``/help``
     - Lists the commands.
   * - ``/quit``
     - Ends the chat and saves the notebook.

``pyemaps -a --plain`` gives a plain prompt and plain-text answers, as without the extra, and
``pyemaps -a --model <name>`` uses another model that Ollama has; ``pyemaps -a setup --model
qwen3-8b-16k`` sets up the alternative, Qwen3 8B. When the chat ends, it is saved as
*chat-<date>-<time>.ipynb* in the *assistant* folder of the pyEMAPS data folder (see
:doc:`configuration`), or of the current folder if ``PYEMAPS_DATA`` isn't set.

What it can do
--------------

The model can only run pyEMAPS through these tools, and it is told to say so rather than guess
when a question needs something else.

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Tool
     - What it runs
   * - Built-in crystals
     - The names of the built-in crystals, and a crystal's lattice parameters, space group and
       atoms.
   * - d-spacing
     - A reflection's d-spacing, and at a voltage, the electron wavelength and the Bragg angle.
   * - Kinematic pattern
     - The reflections in a zone axis pattern, nearest the centre first; the pattern opens in
       a window.
   * - Structure factor
     - A reflection's electron and X-ray structure factors, and whether it is kinematically
       forbidden.
   * - Bloch beams
     - The strongest beams of a Bloch-wave calculation at a zone axis for a thickness, and any
       beams you name (for one outside the zone, such as (111) along [110], the beams of its
       kind that are in it); the Bloch image opens in a window.
   * - 4D-STEM features (licensed)
     - The list of pyEMAPS' 4D-STEM features, and for each one, the steps and code
       ("how do I ...").
   * - Scans (licensed)
     - Opens your own scan file (any format pyEMAPS reads, see :doc:`stem4d/data`), gives a
       scan's size, finds the central beam and how far it moves, makes bright field, dark field
       and annular dark field images, finds ring radii, the FEM variance spectrum, PCA, and
       orientation maps of the sample scans, or indexes the sample pattern *al.img*. Virtual
       images, orientation maps and the indexing open in windows; the beam centre, rings, FEM
       and PCA give numbers only.

The sample scans are *adftest900*, the 4D-STEM test scan (472 MB; the *adf.py* sample
downloads it), *al_grains*, the four aluminium grains of the *al_orientmap.py* sample, and
*al_pattern*, the aluminium pattern *al.img*. Give the full path of a file of yours, and its scan
rows and columns if the file doesn't record them.

Steps and code
~~~~~~~~~~~~~~

Ask "how do I ..." about a 4D-STEM feature, such as "How do I map the strain in my scan?", and
the answer is a short lead-in from the model, then the steps and the code from pyEMAPS, as in
the samples. Name your file, as in "My scan is C:\\data\\scan.mib, 64 x 64. How do I make an
annular dark field image?", and the code opens that file, with the beam position and the
detector radii found in it; otherwise the code has a placeholder file and numbers, marked with
``#``, for you to change. Every 4D-STEM feature has its steps and code, including those the
assistant can't run itself, such as strain, symmetry, phase maps and Cepstral STEM.

Privacy
-------

The model runs on your computer, and the assistant sends questions, file paths and results to
no other computer. It talks only to a model server on this computer (``127.0.0.1`` or
``localhost``); the environment variable ``PYEMAPS_ASSISTANT_URL`` can name another one there,
such as ``http://127.0.0.1:1234/v1`` for LM Studio, and pyEMAPS refuses an address elsewhere.
It also refuses Ollama's cloud models (names ending in ``-cloud``), which Ollama passes on to its
own servers.

The model never sees your images, only the numbers the tools return: a scan's size, the beam's
position, a ring's radius, and so on.

Limitations
-----------

* **It can be wrong.** pyEMAPS' tests ask 11 crystal and 16 4D-STEM questions, three times each.
  On an RTX 5070 Ti, Qwen3.5 9B answered 30 or 31 of the 33 crystal questions and 46 or 47 of
  the 48 4D-STEM questions correctly in its first runs, and all of them once the tools and
  instructions were changed for those misses. The misses included an empty answer, a detector
  too large for a bright field image, a "how do I" question answered by running the analysis,
  another crystal's numbers given for one that isn't built in, and the (111) beam along [110]
  reported as missing instead of by the {111} beams that are in that zone. Questions unlike the
  tests can still go wrong in such ways. It can also add a wrong remark to a right number, such
  as that a d-spacing was "calculated at 200 kV".
* **It sees numbers, not pictures.** It doesn't look at the pattern windows, your images or the
  plots; it can't tell you what a picture shows beyond the numbers its tools return.
* **Only what its tools do.** Built-in crystals only, not CIF files; patterns and Bloch beams at
  a zone axis, not tilted; up to the 30 strongest Bloch beams, and up to ten named ones, for
  samples up to 1000 nm thick. Orientation maps run on the
  sample scans only: your own need the camera constant, the spots' width and the pattern
  centre, so ask how to make one instead. Anything else, ask for the steps and code.
* **A short memory.** The model reads up to 16,384 tokens, so in a long chat it loses the
  start; ``/new`` starts afresh.
* **Speed depends on the GPU.** The model takes about 6 GB of GPU memory. Programs that use the
  GPU at the same time, such as Bloch images on the GPU (see :doc:`dynamic`), leave it less,
  and then part of the model runs on the CPU: the chat says so, and answers are slower.
* **Tested in English**, on Windows, with Ollama 0.40 and the two models above. Other models may
  call the tools badly or not at all.

The model and Ollama
--------------------

Qwen3.5 9B is made by the Qwen team at Alibaba Cloud and is under the Apache License 2.0; Qwen3
8B is too. Ollama downloads it from its own library. Neither the model nor Ollama is part of
pyEMAPS, and their licenses are theirs.

Troubleshooting
---------------

``No model server answers at http://127.0.0.1:11434/v1``
   Ollama isn't running. Start it from the Start menu; the first time, install it and run
   ``pyemaps -a setup``.

``The model server has no model named 'qwen3-5-9b-16k'``
   Run ``pyemaps -a setup``.

``Warning: ... runs on the CPU``
   Close other programs that use the GPU, or check with ``pyemaps --device`` that the computer
   has an NVIDIA GPU with 8 GB or more.

A 4D-STEM question says a license is needed
   Activate one, or start the free trial with ``pyemaps -l trial``; see
   :doc:`../free_and_licensed`.

The answers are plain text
   Install the extra: ``pip install "pyemaps[assistant]"``. Piped input, and ``--plain``,
   always give plain text.
