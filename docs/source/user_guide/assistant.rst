Assistant (experimental)
========================

``pyemaps -a`` starts a chat in the terminal with a **local language model**, one that runs on
your own computer. Ask it about crystals and electron diffraction, or about your 4D-STEM scans,
and it answers by running real pyEMAPS calculations. For a "how do I ..." question about a
4D-STEM feature, it shows the steps and the pyEMAPS code to do it, tested code from pyEMAPS
rather than code the model writes. When the chat ends, it is saved as a Jupyter notebook whose
code runs without the assistant.

.. admonition:: A local model: nothing you ask leaves your computer
   :class: important

   The language model runs on your computer, not in the cloud, and so does pyEMAPS. Your
   questions, the answers, your files and your results **stay on your computer**. The internet
   is needed only to set things up, such as to download the model. See `Privacy`_.

.. important::

   **pyEMAPS calculates; the model doesn't.** The model chooses which pyEMAPS calculation to
   run and explains its result, and it is told that every number it gives must come from one
   of them. Each calculation is listed as it runs, and the notebook has its code, so you can
   check any number by running pyEMAPS yourself.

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

Checking an answer
------------------

The assistant uses a language model, which has limitations and can make mistakes. Always verify
its answers, for example by running the code in the saved notebook.

What you need
-------------

The model is Qwen3.5 9B, a 6.6 GB download, run by `Ollama <https://ollama.com>`_, a free
program (MIT license) that serves language models on your own computer. The assistant needs:

* an **NVIDIA GPU with 8 GB of memory** or more, with a current NVIDIA driver (GPUs from other
  makers aren't recognized);
* **16 GB of memory** in the computer;
* about **11 GB of free disk space**: 6.6 GB for the model, and about 4 GB for Ollama, most of
  it GPU libraries. Both go on the drive with your user folder, usually C:, unless you
  :ref:`choose another <assistant-disk>`;
* 64-bit Windows, as for pyEMAPS, and an internet connection once, to download Ollama and the
  model. After that, the assistant works offline.

``pyemaps -a setup`` checks the GPU and the memory first. **If the computer has less, setup
stops**, before anything large is downloaded, and says what is missing. Only the assistant needs
them: everything else in pyEMAPS installs and works as usual.

On a desktop with an NVIDIA GeForce RTX 5070 Ti (16 GB), most answers took 2 to 4 seconds, and
the slowest under 20. With too little GPU memory, the model runs partly or wholly on the CPU: on
a 2019 laptop with a 4 GB GPU, answers took about 100 seconds.

The 4D-STEM tools need an activated pyEMAPS license, like the 4D-STEM features themselves (see
:doc:`../free_and_licensed`). The crystal tools are free.

Install
-------

#. Check your computer, before you install anything else. The assistant is part of pyEMAPS
   2.20.0 and later, so upgrade first if you have an earlier version:

   .. code-block:: console

      pip install --upgrade pyemaps
      pyemaps -a setup

   If it has the GPU and the memory, setup asks you to install Ollama (step 3). If not, it says
   what is missing and stops.

#. Install the ``assistant`` extra, which formats the chat: a command-line prompt with
   examples and history, and answers with headings, lists and coloured code. It adds the
   packages rich (MIT) and prompt_toolkit (BSD) and the packages they use, about 10 MB, less
   if IPython or Jupyter is installed, since they use some of the same ones. Without the
   extra the chat works in plain text. The assistant itself is part of pyEMAPS, and adds
   about 50 KB to it.

   .. code-block:: console

      pip install --upgrade "pyemaps[assistant]"

   You can add it at any time after installing pyEMAPS. Keep ``--upgrade``: with pyEMAPS 2.19.0
   or earlier and without it, pip says "Requirement already satisfied" and installs nothing.

#. Install Ollama from https://ollama.com/download and start it. It runs in the background,
   with an icon in the notification area, and starts with Windows.

#. Run setup again, to set up the model:

   .. code-block:: console

      pyemaps -a setup

   It finds Ollama, asks before downloading the model (qwen3.5:9b, about
   6.6 GB), makes the assistant's copy of it, *qwen3-5-9b-16k*, which reads up to 16,384 tokens
   of conversation at a time, and asks a first question to show that everything works. The copy
   shares the model's file, so it takes no more disk space. Setup warns if the model doesn't fit
   on the drive, before the download, and if part of it runs on the CPU.

.. _assistant-disk:

To keep Ollama and the model off the drive with your user folder:

* for the model, set the environment variable ``OLLAMA_MODELS`` to a folder on another drive in
  your Windows account's settings, then quit Ollama from its icon and start it again, before you
  run ``pyemaps -a setup``;
* for Ollama itself, run its installer from a command prompt with the folder, as in
  ``OllamaSetup.exe /DIR="D:\Ollama"``.

Both are Ollama's own settings; see its `Windows page <https://docs.ollama.com/windows>`_.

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
``#``, for you to change. For indexing, orientation maps and phase maps, the code says whether
your file's calibration gives the camera constant or you have to. The steps and code cover all of
pyEMAPS' main 4D-STEM features, including those the assistant can't run itself, such as strain,
symmetry, grain and phase maps and Cepstral STEM.

Privacy
-------

The assistant is built on a local language model: the model runs on your computer, and so does
pyEMAPS. Your questions, the model's answers, your files and their names, and the results aren't
sent to any other computer. The chat's history and the notebooks are saved on yours.

pyEMAPS makes sure of this:

* It talks only to a model server on this computer (``127.0.0.1`` or ``localhost``), directly,
  even if your network uses a proxy. The environment variable ``PYEMAPS_ASSISTANT_URL`` can name
  another server on this computer, such as ``http://127.0.0.1:1234/v1`` for LM Studio; pyEMAPS
  refuses an address elsewhere.
* It refuses Ollama's cloud models (names ending in ``-cloud``), which Ollama passes on to its
  own servers.

Even on your computer, the model never sees your images, only the numbers the tools return: a
scan's size, the beam's position, a ring's radius, and so on.

The internet is used only for these, and none of them sends your questions, files or results:

* downloading Ollama and the model, once, and Ollama's updates, which it downloads by itself;
* downloading the sample scan *adftest900*, if you want it;
* starting the free trial or activating a license (``pyemaps -l``), for the 4D-STEM tools.

Once these are done, the assistant works without an internet connection.

Limitations
-----------

* **It can be wrong.** pyEMAPS' tests ask 11 crystal and 16 4D-STEM questions, three times each.
  In the latest run, on an RTX 5070 Ti, Qwen3.5 9B answered all 33 crystal questions and 47 of
  the 48 4D-STEM questions correctly. The miss: asked for the orientations in a scan that has no
  spot patterns, it said so, then mapped another sample scan instead. Misses in earlier runs
  included an empty answer, a detector too large for a bright field image, a "how do I" question
  answered by running the analysis, and another crystal's numbers given for one that isn't built
  in. Questions unlike the tests can go wrong in such ways too. It can also add a wrong remark to
  a right number, such as that a d-spacing was "calculated at 200 kV". Check that an answer is
  about the scan and the crystal you asked for.
* **It sees numbers, not pictures.** It doesn't look at the pattern windows, your images or the
  plots; it can't tell you what a picture shows beyond the numbers its tools return.
* **Only what its tools do.** Built-in crystals only, not CIF files; patterns and Bloch beams at
  a zone axis, not tilted; up to the 30 strongest Bloch beams, and up to ten named ones, for
  samples up to 1000 nm thick. Orientation maps run on the
  sample scans only. For your own scan, ask how to make one, and check its settings: pyEMAPS
  takes the camera constant from the file's calibration and measures the pattern centre and the
  spots' width, or says which one to give (see :ref:`scan-calibration`). Anything else, ask for
  the steps and code.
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
   Ollama isn't running. Start it from the Start menu; the first time, run
   ``pyemaps -a setup``, which says what to install.

``The assistant can't be set up on this computer``
   The lines below it say what is missing. If it's the GPU and the computer has an NVIDIA one,
   install its current driver; ``pyemaps --device`` shows the GPU pyEMAPS finds. If you install a
   model in Ollama yourself, ``pyemaps -a --model <name>`` runs it on any computer, after a
   warning, but answers can take minutes.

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
