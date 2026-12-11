Fluctuation electron microscopy
===============================

Fluctuation electron microscopy (FEM) measures medium-range order in amorphous and
nanocrystalline materials, order over 1 to 3 nm that the average diffraction pattern can't
show. Where small ordered regions sit in the beam, their diffraction makes the intensity in a
ring of the pattern speckled; the more ordered regions of a spacing there are, the larger the
speckle's variance in the ring of that spacing. This feature requires :ref:`License Activation`.

.. seealso::

   Steps 6 and 7 of the notebook :doc:`stem4d_analysis.ipynb <../../notebooks/stem4d_analysis>`
   measure the fluctuation spectrum and map of a real scan, shown here with its plots and output.

pyEMAPS measures the normalized variance of each pattern's intensity in rings about the center,

.. math:: V(k) = \frac{\langle I^2 \rangle}{\langle I \rangle^2} - 1,

the means taken over the pixels of the ring from radius *k* to *k* + *width*. The method is
described in M. M. J. Treacy and J. M. Gibson, "Variable coherence microscopy: a rich source of
structural information from disordered materials", Acta Crystallographica A 52 (1996) 212-220,
`doi:10.1107/S0108767395012876 <https://doi.org/10.1107/S0108767395012876>`_, and in
P. M. Voyles and D. A. Muller, "Fluctuation microscopy in the STEM", Ultramicroscopy 93 (2002)
147-159, `doi:10.1016/S0304-3991(02)00155-9 <https://doi.org/10.1016/S0304-3991(02)00155-9>`_.

The fluctuation spectrum
------------------------

:py:meth:`~pyemaps.stackimg.StackImage.fluctuationSpectrum` averages the variance over the
scan's patterns, ring by ring:

.. code-block:: python

   import matplotlib.pyplot as plt
   from pyemaps import StackImage

   scan = StackImage.from_file('scan.tif', scan_shape=(30, 30))
   radii, variance, mean = scan.fluctuationSpectrum((263.0, 263.0), width=2, rmin=10)

   plt.plot(radii, variance)
   plt.xlabel('radius (pixels)')
   plt.ylabel('V(k)')
   plt.show()

- The rings start at *rmin* and, by default, run out to the pattern's nearest edge; *rmax*
  sets the last ring's inner radius. Wider rings average more pixels, for less noise.
- *mean* is each ring's mean intensity, the average pattern's radial profile.
- *scan_mask* averages only the patterns it picks, such as one region of the scan.
- *angle* leaves out the pixels within that many degrees of the axes through the center, and
  *band* those within that many pixels of the center's row or column: for streaks along the
  axes, for example from the detector. *mask* leaves out any other pixels, such as a beam
  stop's.

The patterns need to be centered first, so that each ring holds one spacing: see
:doc:`centering`. A ring with no pixels, or a mean of 0, gives NaN, and the scan's average
leaves that pattern out.

Spectra at each scan point, and maps
------------------------------------

:py:meth:`~pyemaps.stackimg.StackImage.fluctuationSpectra` gives each pattern's own spectrum,
``(patterns, rings)``, for comparing regions or finding where the order changes.
:py:meth:`~pyemaps.stackimg.StackImage.fluctuationImage` maps the variance in one ring across
the scan: regions with more order of that ring's spacing are brighter.

.. code-block:: python

   radii, spectra, means = scan.fluctuationSpectra((263.0, 263.0), width=2, rmin=10)
   peak = radii[spectra.mean(axis=0).argmax()]              # the ring that varies most

   vmap = scan.fluctuationImage((263.0, 263.0), peak, peak + 4)   # (30, 30)
   plt.imshow(vmap)
   plt.show()

Every variance is computed in emaps, which reads each pattern once for all its rings.

The sample *fem.py* makes this figure from *adftest900.im3*, the 4D-STEM test scan: the
fluctuation spectrum, the map of its strongest ring, and, with
:py:meth:`~pyemaps.stackimg.StackImage.pixelCorrelation`, the reflections that make the map's
bright region (see :doc:`imaging`).

.. image:: ../../_static/images/fem.png
   :width: 100%
