Get Started
===========

.. _installation:

Install
-------

pyEMAPS runs on 64-bit Windows with Python 3.12, 3.13, 3.14 or 3.15. 8 GB of RAM or more is
recommended. Install it in its own environment, so its dependencies don't clash with your
other packages:

.. tip::

   **The core features are free, with no license and no sign-up**: crystals, kinematic and
   dynamical diffraction, structures, probes and lens simulations. The advanced features
   (4D-STEM analysis, diffraction pattern databases, multislice) can be tried free
   with ``pyemaps -l trial``. See :doc:`free_and_licensed`.

.. tab-set::

   .. tab-item:: pip

      .. code-block:: console

         python -m venv .venv
         .venv\Scripts\activate
         pip install pyemaps

   .. tab-item:: conda

      .. code-block:: console

         conda create -n pyemaps python=3.12
         conda activate pyemaps
         pip install pyemaps

pip also installs NumPy (2.0 or later), matplotlib (3.8.4 or later) and *emaps*, the compiled
simulation backend built for your Python version. On Python 3.7, pip installs pyEMAPS 1.1.x.
If the installation fails, see :doc:`faq`.

.. tip::

   **Have an NVIDIA GPU?** Large dynamical diffraction (Bloch) runs are 5 to 11 times faster on
   it, free in every tier. Run ``pyemaps --device`` to see whether pyEMAPS can use it, then see
   :ref:`install_gpu`.

To read EMD files (``.emd``) from Thermo Fisher Velox or in the Berkeley EMD format, install the
``emd`` extra too, which adds the h5py package (Python 3.12 to 3.14 for now):

.. code-block:: console

   pip install "pyemaps[emd]"

See :doc:`user_guide/stem4d/data`.

To chat with the pyEMAPS assistant (experimental), a language model on your computer that
answers by running pyEMAPS (pyEMAPS does the calculations; the model chooses and explains
them), install the ``assistant`` extra, then run ``pyemaps -a setup``. The assistant needs an
NVIDIA GPU with 8 GB of memory, 16 GB of RAM, and about 11 GB of free disk space for Ollama and
the model. Setup checks the GPU and the memory first and stops if the computer has less, before
anything large is downloaded; the rest of pyEMAPS works without them. See
:doc:`user_guide/assistant`.

.. code-block:: console

   pip install --upgrade "pyemaps[assistant]"

You can add the assistant to a pyEMAPS you already have, at any time. ``--upgrade`` matters if
that is version 2.19.0 or earlier, which has no assistant: without it, pip installs nothing.

.. _install_gpu:

Dynamic diffraction on an NVIDIA GPU
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Large dynamic diffraction (Bloch) runs are several times faster on an NVIDIA GPU from 2018 or
newer (Turing: GeForce GTX 16 and RTX 20 series, or later), with NVIDIA driver 580 or newer.
Cepstral STEM images of large scans are too (see :doc:`user_guide/stem4d/cepstral`). First check
that yours qualifies:

.. code-block:: console

   pyemaps --device

It prints the CPU, and on a computer with an NVIDIA GPU, whether Bloch images can use it. If they
can, or it tells you to install NVIDIA's CUDA libraries, install the ``gpu`` extra, which adds
them (about 1 GB):

.. code-block:: console

   pip install "pyemaps[gpu]"

pyEMAPS then makes large runs on the GPU and the rest on the CPU; see :ref:`bloch_gpu`. Intel and
AMD GPUs aren't used.

If it says the NVIDIA driver is too old, update the driver; the GPU itself is fine:

#. Get NVIDIA's current driver for your GPU, either from the NVIDIA App or from the driver search
   at https://www.nvidia.com/drivers. In the search, pick your GPU's series and model, and on a
   laptop the series marked "(Notebooks)", such as *GeForce GTX 16 Series (Notebooks)*.
   ``pyemaps --device`` names the GPU.
#. Run the installer with its default choices. It needs administrator rights; on a computer that
   your IT department manages, ask them to update the driver.
#. Restart the computer if the installer asks you to, then run ``pyemaps --device`` again. It
   should name driver 580 or newer.

The driver and the ``gpu`` extra are independent, so either can be installed first.

Check the installation
----------------------

.. code-block:: console

   pyemaps --version
   pyemaps --sample

``--version`` prints the pyEMAPS version, and ``--sample`` runs short kinematic and dynamic
simulations of Silicon and shows the results. Its plot windows close by themselves.

Your first diffraction pattern
------------------------------

Every simulation starts from a :py:class:`~pyemaps.crystals.Crystal`. Load Silicon from the
built-in library, generate its kinematic diffraction pattern with the default settings, and
show it:

.. code-block:: python

   from pyemaps import Crystal, DPList, showDif

   if __name__ == '__main__':
       silicon = Crystal.from_builtin('Silicon')
       emc, pattern = silicon.generateDP()

       patterns = DPList('Silicon')
       patterns.add(emc, pattern)
       showDif(patterns)

.. image:: _static/images/si_dif1.png
   :alt: Kinematic diffraction pattern of Silicon
   :width: 320px

*emc* holds the microscope and simulation controls that were used, and *pattern* is the
diffraction pattern: its Kikuchi lines, HOLZ lines and diffracted beams.

.. note::

   Keep the ``if __name__ == '__main__':`` line in scripts. The ``show`` functions draw in a
   separate process, and on Windows that process re-runs your script. Without the line,
   Python stops with a ``RuntimeError`` about the bootstrapping phase. Jupyter notebooks
   don't need it.

Next steps
----------

.. grid:: 1 2 2 2
   :gutter: 2

   .. grid-item-card:: Explore the features
      :link: user_guide/index
      :link-type: doc

      Kinematic and dynamic diffraction, stereodiagrams, crystals, and 4D-STEM indexing.

   .. grid-item-card:: Run the sample scripts
      :link: examples
      :link-type: doc

      ``pyemaps -cp samples`` copies them into a *pyemaps_samples* folder.

   .. grid-item-card:: Set up your data folder
      :link: user_guide/configuration
      :link-type: doc

      Where pyEMAPS reads crystals and saves results.

   .. grid-item-card:: Try the advanced features
      :link: free_and_licensed
      :link-type: doc

      4D-STEM analysis, diffraction pattern databases and multislice, free with
      ``pyemaps -l trial``.
