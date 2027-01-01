:html_theme.sidebar_secondary.remove: true

.. title:: Home

.. container:: pe-hero

   .. rubric:: pyEMAPS
      :heading-level: 1

   .. rst-class:: pe-lead

   Electron diffraction simulation and crystallography in Python: kinematic and
   dynamical (Bloch wave) diffraction simulation, powder patterns, electron structure
   factors, stereodiagrams, supercells, 4D-STEM, diffraction pattern indexing,
   orientation and phase mapping.

   .. container:: pe-install

      .. code-block:: console

         pip install pyemaps

   .. rst-class:: pe-meta

   Version |release| · Python 3.12–3.15 · Windows 64-bit · Core features free, no license ·
   :ref:`NVIDIA GPU acceleration <install_gpu>` ·
   :doc:`Advanced features: free trial <free_and_licensed>`

   .. container:: pe-buttons

      .. button-ref:: getting_started
         :ref-type: doc
         :color: primary
         :shadow:

         Get started

      .. button-ref:: examples
         :ref-type: doc
         :color: primary
         :outline:

         Browse examples

      .. button-ref:: api/index
         :ref-type: doc
         :color: primary
         :outline:

         API reference

.. container:: pe-gpu pe-assistant

   .. rubric:: New: ask pyEMAPS in plain English :bdg-info:`Experimental`
      :heading-level: 2

   .. grid:: 1 1 2 2
      :gutter: 3

      .. grid-item::

         The pyEMAPS assistant is a chat with a language model that **runs on your own computer**:
         your questions, files and results stay there. It answers by running pyEMAPS, lists each
         calculation, and saves the chat as a notebook with the code.

         .. code-block:: console

            pip install --upgrade pyemaps
            pyemaps -a setup

         .. rst-class:: pe-gpu-note

         Needs an NVIDIA GPU with 8 GB of memory, 16 GB of RAM, and about 11 GB of free disk space
         for the model and Ollama, the free program that runs it; setup checks the GPU and the
         memory first. Questions about crystals are free, and 4D-STEM analysis has a
         :doc:`free trial <free_and_licensed>`. A language model can make mistakes, so check its
         answers.

         .. container:: pe-buttons

            .. button-ref:: user_guide/assistant
               :ref-type: doc
               :color: primary
               :shadow:

               Meet the assistant

      .. grid-item::

         .. code-block:: text
            :class: pe-chat

            pyEMAPS> What is the d-spacing of the silicon (111) planes, in Å?
              > pyEMAPS d_spacing(crystal='Silicon', hkl=[1, 1, 1])

            Assistant · 2.4 s
            The d-spacing of the silicon (111) planes is 3.13542 Å.

         .. rst-class:: pe-gpu-note

         The line starting with ``> pyEMAPS`` is the calculation pyEMAPS ran. Time on a desktop
         with a GeForce RTX 5070 Ti.

.. container:: pe-gpu

   .. rubric:: Large Bloch runs 5 to 11 times faster on an NVIDIA GPU
      :heading-level: 2

   .. grid:: 1 1 2 2
      :gutter: 3

      .. grid-item::

         Dynamical (Bloch wave) simulations with hundreds to thousands of strong beams run on
         an NVIDIA GPU, free in every tier, with no change to your scripts:

         #. Check that pyEMAPS can use your GPU:

            .. code-block:: console

               pyemaps --device

         #. Install NVIDIA's libraries, about 1 GB:

            .. code-block:: console

               pip install "pyemaps[gpu]"

         #. Run your scripts as before. With ``device='auto'``, the default, large runs go to
            the GPU and the rest stay on the CPU.

         .. rst-class:: pe-gpu-note

         NVIDIA GeForce GTX 16 or RTX 20 series or newer, with driver 580 or newer. The GPU's
         images match the CPU's to within 1e-5 of the brightest pixel.

         .. container:: pe-buttons

            .. button-ref:: install_gpu
               :ref-type: ref
               :color: primary
               :shadow:

               Set up the GPU

            .. button-ref:: bloch_gpu
               :ref-type: ref
               :color: primary
               :outline:

               How it works

      .. grid-item::

         .. raw:: html
            :file: _static/gpu_speedup.html

   .. rubric:: Cepstral STEM images 3 to 6 times faster too
      :heading-level: 3

   .. grid:: 1 1 2 2
      :gutter: 3

      .. grid-item::

         Cepstral STEM maps lattice distortions from a 4D-STEM scan. With the same setup, one call
         takes a large scan straight to its image on the GPU:

         .. code-block:: python

            adf = scan.cepstralImage(
                'differential', rads=(10, 40))

         The cepstra themselves aren't kept: those of a 256 × 256 scan would fill 16 GB. The GPU's
         images match the CPU's to a few millionths of their contrast.

         .. rst-class:: pe-gpu-note

         Needs pyEMAPS 2.19.0 or newer: update with ``pip install --upgrade "pyemaps[gpu]"``.
         Cepstral STEM is an advanced feature, with a
         :doc:`free trial <free_and_licensed>`.

         .. container:: pe-buttons

            .. button-ref:: user_guide/stem4d/cepstral
               :ref-type: doc
               :color: primary
               :outline:

               Cepstral STEM

      .. grid-item::

         .. raw:: html
            :file: _static/cepstral_speedup.html

What you can simulate
---------------------

.. container:: pe-features

   .. grid:: 1 2 3 3
      :gutter: 3

      .. grid-item-card:: Kinematic diffraction
         :img-top: _static/images/cards/kinematic.png
         :img-alt: Kinematic diffraction pattern of silicon at [001], with Kikuchi lines
         :link: user_guide/kinematic
         :link-type: doc

         Selected area electron diffraction, CBED, Kikuchi and HOLZ lines for any crystal orientation; simulated crystal tilt.

      .. grid-item-card:: Dynamic diffraction :bdg-success:`NVIDIA GPU`
         :img-top: _static/images/cards/bloch.png
         :img-alt: Bloch-wave CBED pattern of silicon at [001]
         :link: user_guide/dynamic
         :link-type: doc

         Bloch wave calculation, CBED simulation, large-angle CBED, and the scattering matrix for
         large-angle rocking-beam electron diffraction (LARBED). Large runs are 5 to 11 times
         faster on an NVIDIA GPU.

      .. grid-item-card:: Stereodiagrams
         :img-top: _static/images/cards/stereo.png
         :img-alt: Stereodiagram of silicon at [001]
         :link: user_guide/stereo
         :link-type: doc

         Indexed stereographic projections for any orientation.

      .. grid-item-card:: Powder diffraction
         :img-top: _static/images/cards/powder.png
         :img-alt: Electron powder diffraction profile of silicon
         :link: examples
         :link-type: doc

         Simulated electron powder diffraction patterns.

      .. grid-item-card:: Crystal structures
         :img-top: _static/images/cards/crystal.png
         :img-alt: Silicon supercell, atoms and bonds
         :link: user_guide/crystals
         :link-type: doc

         Built-in crystals, CIF import, JSON input, electron structure factors, and construction of supercells.

      .. grid-item-card:: Electron probes, Ronchigrams, CTF and HREM
         :img-top: _static/images/cards/ronchigram.png
         :img-alt: Ronchigram of an uncorrected lens
         :link: user_guide/probe/index
         :link-type: doc

         Simulation of electron lens optical properties and impact of aberration correction
         on electron probes, Ronchigrams, CTF and HREM images.

      .. grid-item-card:: 4D-STEM :bdg-info:`Free trial`
         :img-top: _static/images/cards/orientmap.png
         :img-alt: Orientation map of a synthetic aluminium scan, in inverse pole figure colours
         :link: user_guide/stem4d/index
         :link-type: doc

         Index patterns against simulated databases, map orientations and phases across a scan,
         and make virtual detector images and grain maps.

Your first diffraction pattern
------------------------------

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item::

      Load Silicon from the built-in library and simulate its kinematic diffraction pattern:

      .. code-block:: python

         from pyemaps import Crystal, DPList, showDif

         if __name__ == '__main__':
             si = Crystal.from_builtin('Silicon')
             emc, dp = si.generateDP()

             dpl = DPList('Silicon')
             dpl.add(emc, dp)
             showDif(dpl)

      Continue with :doc:`getting_started`.

   .. grid-item::

      .. image:: _static/images/si_dif2.png
         :alt: Kinematic diffraction pattern of Silicon
         :width: 360px
         :align: center

Learn more
----------

.. grid:: 1 2 4 4
   :gutter: 2

   .. grid-item-card:: :fas:`rocket` Get Started
      :link: getting_started
      :link-type: doc

      Install, check the setup and run a first simulation.

   .. grid-item-card:: :fas:`book` User Guide
      :link: user_guide/index
      :link-type: doc

      Each feature explained, with examples.

   .. grid-item-card:: :fas:`images` Examples
      :link: examples
      :link-type: doc

      Sample scripts with their output.

   .. grid-item-card:: :fas:`code` API Reference
      :link: api/index
      :link-type: doc

      Every class and function.

pyEMAPS is developed by EMLab Solutions, Inc. The simulations
follow the kinematic and dynamical theory in Spence and Zuo, *Electron Microdiffraction*
(Plenum, 1992), and Zuo and Spence, *Advanced Transmission Electron Microscopy* (Springer,
2017). To cite pyEMAPS, see :doc:`citing`. Questions: support@emlabsoftware.com.

.. toctree::
   :hidden:

   Get Started <getting_started>
   Free & Licensed <free_and_licensed>
   User Guide <user_guide/index>
   Examples <examples>
   API Reference <api/index>
   Help <help>
   Contact <contact>
