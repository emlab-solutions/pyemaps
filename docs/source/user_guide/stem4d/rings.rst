Ring fits and distortion correction
===================================

The projector lenses of a microscope distort its diffraction patterns: a ring that should be a
circle comes out as an ellipse, a few percent longer one way than the other, sometimes with a
3-fold component as well. The distortion moves every spacing measured in the pattern by up to
that much, depending on its direction, and smears the rings of a radial profile. pyEMAPS fits
the rings of a pattern, such as a polycrystalline standard's or an amorphous film's, to measure
the distortion and the rings' center, and corrects the distortion in radial profiles. This
feature requires :ref:`License Activation`.

.. seealso::

   Steps 4 and 5 of the notebook :doc:`stem4d_analysis.ipynb <../../notebooks/stem4d_analysis>`
   fit the rings of a real scan and correct its profiles, shown here with its plots and output.

Fitting the rings
-----------------

:py:func:`~pyemaps.stackimg.fit_rings` fits the rings of one pattern, and
:py:meth:`~pyemaps.stackimg.StackImage.fitRings` those of a scan's mean pattern. Give a center
to start from and each ring's radius, with the width of the window to search either side of it:

.. code-block:: python

   import numpy as np
   import matplotlib.pyplot as plt
   from pyemaps import StackImage, fit_rings

   scan = StackImage.from_file('scan.tif', scan_shape=(30, 30))
   fit = scan.fitRings((256.0, 256.0), [(62, 6), (112, 6), (170, 8)])

   print(fit.center)                                   # (column, row)
   print(fit.radii, fit.ellipticity, fit.ellipse_angle)

   mean = scan.averagePattern()
   plt.imshow(mean, vmax=np.percentile(mean, 99.5))
   for k in range(len(fit.radii)):
       plt.plot(*fit.ring(k).T, lw=0.8)               # the fitted rings
       plt.plot(*fit.peaks[k].T, '.', ms=2)           # the peaks found
   plt.show()

Each ring is found along 360 rays from the center, a degree apart, as the centroid of the
intensity above the background in the ring's window. The background is by default a straight
line across each window, which suits rings on the falling background of a diffraction pattern;
*threshold* sets a fixed one instead. Then all the rings are fitted together, by least squares,
with one center and, for each ring, its radius *R* and the 2- and 3-fold terms of

.. math:: r(a) = R + a_2 \cos 2a + b_2 \sin 2a + a_3 \cos 3a + b_3 \sin 3a,

*a* the angle counterclockwise from the pattern's +column direction as it is displayed. The
center is the point about which the rings have no 1-fold term. The peaks are found again from
the fitted center, and fitted again.

The result, a :py:class:`~pyemaps.stackimg.RingFit`, gives each ring's ellipticity, the 2-fold
amplitude over the radius, and the direction of the ellipse's long axis; the same for the
3-fold term; the number of rays along which the ring was found; and the root mean square
distance of its peaks from the fitted ring. A lens's distortion is the same fraction of the
radius for every ring, so similar ellipticities on all the rings are a sign of a good fit.

Choose windows wide enough to hold each ring wherever it is, given how far the starting center
is off, and narrow enough to hold no other ring. A ring found along fewer than 12 rays isn't
fitted: the call fails, and says which ring.

On *adftest900.im3*, the 4D-STEM test scan, the two inner rings give an ellipticity of about 2%,
with the long axis near 20 degrees; the outer ring is spottier, and its fit less certain. The
sample *ring_fit.py* makes this figure: the fitted rings over the average pattern, each ring's
radius against the angle, the average pattern's profile with and without the correction, and
every pattern's corrected profile.

.. image:: ../../_static/images/ring_fit.png
   :width: 100%

Corrected radial profiles
-------------------------

:py:func:`~pyemaps.stackimg.radial_profile` averages a pattern's pixels by their radius from
the center, into whole-pixel bins. With a *fit*, each pixel's radius is corrected first: divided
by 1 plus the fitted 2- and 3-fold terms over the ring's radius, at the pixel's angle, so the
rings come out sharp. Between the fitted rings the correction is interpolated, and beyond them
it stays that of the innermost or outermost ring.
:py:meth:`~pyemaps.stackimg.StackImage.radialProfiles` does the same for every pattern of a
scan, ``(patterns, radii)``, or for one:

.. code-block:: python

   from pyemaps import radial_profile

   radii, plain = radial_profile(mean, center=fit.center)      # no correction
   radii, sharp = radial_profile(mean, fit=fit)                # corrected

   radii, profiles = scan.radialProfiles(fit=fit)              # every pattern

- The profile reaches the pattern's nearest edge by default; *rmax* sets the last radius.
- *mask* leaves out pixels, such as a beam stop's.
- A radius with no pixels gives NaN.

The fitted center is also the one to give :doc:`fem`, :doc:`cepstral` and the polar transforms
of :doc:`averages`. Their rings are circles about it, so a distortion of a few percent still
spreads each spacing over a few rings there.
