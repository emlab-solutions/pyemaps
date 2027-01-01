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

What's new
----------

.. container:: pe-news

   .. grid:: 1
      :gutter: 3

      .. grid-item-card::
         :class-card: pe-news-main

         .. grid:: 1 1 2 2
            :gutter: 3

            .. grid-item::

               .. rubric:: Ask pyEMAPS in plain English :bdg-info:`Experimental`
                  :heading-level: 3

               The pyEMAPS assistant is a chat with a language model that **runs on your own
               computer**: your questions, files and results stay there. It answers by running
               pyEMAPS, lists each calculation, and saves the chat as a notebook with the code.

               .. code-block:: console

                  pip install --upgrade pyemaps
                  pyemaps -a setup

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

               .. rst-class:: pe-note

               Needs an NVIDIA GPU with 8 GB of memory, 16 GB of RAM and about 11 GB of free disk
               space; setup checks the GPU and the memory first. Questions about crystals are free,
               and 4D-STEM analysis has a :doc:`free trial <free_and_licensed>`. A language model
               can make mistakes, so check its answers. Time shown: GeForce RTX 5070 Ti.

         .. card-footer::

            Version 2.20.0

   .. grid:: 1 1 3 3
      :gutter: 3

      .. grid-item-card:: Orientation maps, corrected
         :link: user_guide/stem4d/orientation
         :link-type: doc

         Tilted grains are no longer turned by 180°, and the half of all orientations that only
         match a mirror image of a database pattern are now found. Map earlier scans again.

         .. card-footer::

            Version 2.20.0 · Free trial

      .. grid-item-card:: Cepstral STEM images
         :link: user_guide/stem4d/cepstral
         :link-type: doc

         One call turns a 4D-STEM scan into an image of its lattice distortions. An NVIDIA GPU
         makes the images of large scans 3 to 6 times faster.

         .. card-footer::

            Version 2.19.0 · Free trial

      .. grid-item-card:: Large Bloch runs on an NVIDIA GPU
         :link: bloch_gpu
         :link-type: ref

         Dynamic diffraction with hundreds to thousands of strong beams runs 5 to 11 times faster,
         with no change to your scripts.

         .. card-footer::

            Version 2.12.0 · Free

   .. dropdown:: Earlier features

      * **4D-STEM scan analysis** (2.15.0): centering, :doc:`strain maps <user_guide/stem4d/strain>`,
        :doc:`pattern symmetry <user_guide/stem4d/symmetry>`,
        :doc:`principal components <user_guide/stem4d/pca>` and
        :doc:`fluctuation microscopy <user_guide/stem4d/fem>`, for scans of up to 1024 × 1024 patterns.
      * **Plot windows** (2.14.0) that fit the screen, step through a run's images, and list the
        controls beside them.
      * **Thick crystals** (2.9.0) by the :doc:`multislice method <user_guide/probe/multislice>`, and
        the first :doc:`phase maps <user_guide/stem4d/phase>` (experimental).
      * **Electron probes, Ronchigrams, CTF and HREM images** (2.8.0) of a
        :doc:`lens with aberrations <user_guide/probe/index>`.
      * **Microscope and detector files** (2.4.0): DigitalMicrograph, Velox, MRC, Merlin, TIFF and
        others, :doc:`read directly <user_guide/stem4d/data>`.
      * **Jupyter notebooks** (2.2.0) that go through the :doc:`samples <examples>` step by step.
      * **Python 3.12 to 3.15** (2.0.0), with NumPy 2.

      The :doc:`Release Notes <rn>` list every change in each version.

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
