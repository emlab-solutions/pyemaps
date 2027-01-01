User Guide
==========

Each page explains one feature, with a short example and its result. For every parameter,
follow the links into the :doc:`../api/index`.

.. grid:: 1 2 3 3
   :gutter: 2

   .. grid-item-card:: Crystals
      :link: crystals
      :link-type: doc

      Load built-in crystals or CIF files, inorganic and organic, and construct supercells.

   .. grid-item-card:: Kinematic diffraction
      :link: kinematic
      :link-type: doc

      Spot patterns, Kikuchi and HOLZ lines.

   .. grid-item-card:: Dynamic diffraction :bdg-success:`NVIDIA GPU`
      :link: dynamic
      :link-type: doc

      Bloch-wave CBED, LACBED and the scattering matrix.

   .. grid-item-card:: Stereodiagrams
      :link: stereo
      :link-type: doc

      Stereographic projections.

   .. grid-item-card:: 4D-STEM
      :link: stem4d/index
      :link-type: doc

      Index patterns, map orientations and phases, image with virtual detectors and analyse
      scans. Licensed.

   .. grid-item-card:: Probes, Ronchigrams, CTF and HREM
      :link: probe/index
      :link-type: doc

      What a lens with aberrations does: Ronchigrams, STEM probes, the contrast transfer
      function and HREM images.

   .. grid-item-card:: Assistant :bdg-warning:`experimental`
      :link: assistant
      :link-type: doc

      Ask in plain words, and a language model on your computer answers by running pyEMAPS:
      ``pyemaps -a``. pyEMAPS does the calculations; the model explains them.

   .. grid-item-card:: Using results in other tools
      :link: third_party
      :link-type: doc

      Raw data for ImageJ, DigitalMicrograph and your own plots.

   .. grid-item-card:: Data folder and license
      :link: configuration
      :link-type: doc

      ``PYEMAPS_DATA`` and license activation.

.. toctree::
   :hidden:

   crystals
   kinematic
   dynamic
   stereo
   stem4d/index
   probe/index
   assistant
   third_party
   configuration
