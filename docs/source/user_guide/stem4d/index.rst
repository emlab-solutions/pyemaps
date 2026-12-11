4D-STEM
=======

In 4D-STEM, a camera records the whole diffraction pattern at every position of a scanning
electron probe. pyEMAPS indexes those patterns against simulated databases to find the crystal
orientation and phase, makes images with virtual detectors, and groups, averages and transforms
the patterns themselves. The 4D-STEM features are advanced features, computed in emaps: try
them free with ``pyemaps -l trial`` (see :doc:`../../free_and_licensed`). Reading
data files needs no license.

.. grid:: 1 2 3 3
   :gutter: 2

   .. grid-item-card:: Indexing a diffraction pattern
      :link: indexing
      :link-type: doc

      Generate a pattern database for a crystal and find a pattern's orientation from it.

   .. grid-item-card:: Orientation mapping of a 4D-STEM scan
      :link: orientation
      :link-type: doc

      Index every pattern of a scan and map the crystal orientation. Experimental.

   .. grid-item-card:: Phase mapping of a 4D-STEM scan
      :link: phase
      :link-type: doc

      Find which of several crystal phases each pattern belongs to. Experimental.

   .. grid-item-card:: Virtual detector imaging
      :link: imaging
      :link-type: doc

      Bright field, dark field and annular dark field images, detectors of any shape, and
      where in the patterns an image's contrast comes from.

   .. grid-item-card:: Grain maps from similar patterns
      :link: similar
      :link-type: doc

      Correlation maps, groups of similar patterns, their averages and labels, without a
      database.

   .. grid-item-card:: Cepstral STEM
      :link: cepstral
      :link-type: doc

      Cepstra of every pattern, whose peaks sit at interatomic distances, and images of lattice
      distortions made from them.

   .. grid-item-card:: Centering patterns and averaging neighbors
      :link: centering
      :link-type: doc

      Undoing the descan, the drift of the central beam across a scan, and averaging each
      pattern with its neighbors for less noise.

   .. grid-item-card:: Fluctuation electron microscopy
      :link: fem
      :link-type: doc

      The variance of the intensity in rings of the patterns, for medium-range order: the
      scan's spectrum, each pattern's, and maps of one ring.

   .. grid-item-card:: Strain maps from diffracted disks
      :link: strain
      :link-type: doc

      Find diffracted disks in every pattern, and map the vector g between two of them, for
      strain and lattice rotation.

   .. grid-item-card:: Ring fits and distortion correction
      :link: rings
      :link-type: doc

      Fit a pattern's rings to find their center and the lenses' elliptical distortion, and
      radial profiles corrected for it.

   .. grid-item-card:: Pattern symmetry
      :link: symmetry
      :link-type: doc

      Score each pattern's rotation and mirror symmetry, map it across a scan of
      convergent-beam patterns, and find the center about which a pattern is most symmetric.

   .. grid-item-card:: Principal component analysis
      :link: pca
      :link-type: doc

      The patterns along which a scan varies most, maps of where each is, and patterns rebuilt
      with their noise left out.

   .. grid-item-card:: Average patterns and polar transforms
      :link: averages
      :link-type: doc

      A scan's average pattern, and patterns in polar coordinates about their center.

   .. grid-item-card:: Reading 4D-STEM data files
      :link: data
      :link-type: doc

      TIFF, DigitalMicrograph, MRC, Merlin, EMD and other files, and whether a file holds
      diffraction patterns.

.. toctree::
   :hidden:

   indexing
   orientation
   phase
   imaging
   similar
   cepstral
   centering
   fem
   strain
   rings
   symmetry
   pca
   averages
   data
