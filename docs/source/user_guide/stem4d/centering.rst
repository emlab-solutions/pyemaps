Centering patterns and averaging neighbors
==========================================

In a 4D-STEM scan the central beam drifts from pattern to pattern as the probe moves: the
descan. It blurs anything computed from several patterns together, such as virtual detector
images, averages and correlations. pyEMAPS finds the beam in every pattern and moves each
pattern so the beams line up. It can also
average each pattern with its neighbors in the scan, for less noise. These features require
:ref:`License Activation`.

.. seealso::

   The notebook :doc:`stem4d_analysis.ipynb <../../notebooks/stem4d_analysis>` takes a real scan from centering
   through ring fits, fluctuation electron microscopy and Cepstral STEM, step by step, shown here
   with its plots and output. Its Step 3 centers the scan as below. Step 3 of
   :doc:`stem4d_analysis2.ipynb <../../notebooks/stem4d_analysis2>` averages neighbors, and
   measures how much noise that removes.

.. toctree::
   :hidden:

   ../../notebooks/stem4d_analysis

Each of these methods returns a new :py:class:`~pyemaps.stackimg.StackImage`, with the scan's
shape, ready for every analysis method. It holds the patterns as 32-bit floats, 943 MB for
900 patterns of 512 x 512, in memory, as :py:meth:`~pyemaps.stackimg.StackImage.from_array`
does: or, if they would take more than a quarter of the memory available, in a temporary
``.im3`` file in the system's temporary folder, removed when the image is deleted.

Centering on the central beam
-----------------------------

:py:meth:`~pyemaps.stackimg.StackImage.centerPatterns` finds the beam inside a circle, and moves
it to the circle's center in every pattern:

.. code-block:: python

   from pyemaps import StackImage

   scan = StackImage.from_file('scan.tif', scan_shape=(30, 30))
   centered, centers = scan.centerPatterns((263, 263), 25, rmax=10)

- The circle, here of radius 25 about pixel (263, 263), must hold the beam wherever it drifts
  to, and should leave out the diffracted disks. The average pattern,
  :py:meth:`~pyemaps.stackimg.StackImage.averagePattern`, shows where the beam is.
- The beam is the circle's pixels brighter than half the brightest one, by default, and its
  position is their centroid. Give *fraction* for another share, or *threshold* for a fixed
  intensity.
- With *rmax*, the centroid is taken again over the beam's pixels within *rmax* of the last
  one, until it settles. That leaves out bright pixels in the circle away from the beam. Make
  *rmax* at least the beam's radius.
- The shifts are fractions of a pixel, by bilinear interpolation, which smooths the patterns
  slightly. ``subpixel=False`` rounds them to whole pixels and keeps the pixel values.
- Pixels moved off one edge of a pattern come back on the opposite one.
- A pattern whose beam isn't found, with no pixel above the threshold, stays where it is, with
  a warning.

Looking at the drift first
--------------------------

:py:meth:`~pyemaps.stackimg.StackImage.findBeamCenters` gives the beam's position in each
pattern, and :py:meth:`~pyemaps.stackimg.StackImage.shiftPatterns` moves each pattern by its
own shift. Between them, the drift can be looked at, or smoothed. Descan changes smoothly
across the scan, while features of single patterns, such as strong diffraction at a grain
boundary, can pull the centroid by a pixel or two. Fitting a plane to the centers, and shifting
by the plane, corrects the descan without them:

.. code-block:: python

   import numpy as np

   centers = scan.findBeamCenters((263, 263), 25, rmax=10)    # (900, 2): column, row

   rows, cols = np.mgrid[0:30, 0:30]
   a = np.column_stack([np.ones(900), cols.ravel(), rows.ravel()])
   found = ~np.isnan(centers[:, 0])
   plane = a @ np.linalg.lstsq(a[found], centers[found], rcond=None)[0]

   centered = scan.shiftPatterns(np.array([263.0, 263.0]) - plane)

On *adftest900.im3*, the 30 x 30 scan of a nanocrystalline gold film that the samples use, the
beam stays within about a pixel of its average in most patterns, and the larger offsets follow
the grain boundaries. Finding the 900 beams takes under half a second; the centered scan, a few
seconds, mostly to write it. The sample *centering.py* makes this figure: the beam's column and
row across the scan, its distance from the fitted plane, the shift the plane gives each pattern
(under a pixel: this scan has little descan), and a pattern alone and averaged with its
neighbors.

.. image:: ../../_static/images/centering.png
   :width: 100%

Lining up by the diffracted disks
---------------------------------

When the central beam is saturated, or hard to pick out,
:py:meth:`~pyemaps.stackimg.StackImage.findShifts` lines each pattern up with a reference over
the pixels of a mask, such as circles over a few diffracted disks. Each shift is the
whole-pixel one, up to *max_shift* each way, at which the shifted pattern correlates best with
the reference, refined to a fraction of a pixel. The reference is the scan's first pattern by
default:

.. code-block:: python

   yy, xx = np.mgrid[0:512, 0:512]
   mask = np.zeros((512, 512))
   for col, row in [(300, 263), (226, 263), (263, 300)]:        # three disks
       mask[np.hypot(xx - col, yy - row) < 12] = 1

   shifts = scan.findShifts(mask=mask, max_shift=8)
   centered = scan.shiftPatterns(shifts)

Averaging neighbors
-------------------

:py:meth:`~pyemaps.stackimg.StackImage.averageNeighbors` replaces each pattern with the mean of
the patterns in a square of the scan around it, 3 x 3 by default: less noise in each pattern,
for a little less resolution across the scan. On the scan's edges the square holds fewer
patterns. Center first, so the averaged patterns line up:

.. code-block:: python

   smoothed = centered.averageNeighbors(3)
   ret, adf = smoothed.generateBDF(center=(263.0, 263.0), rads=(50.0, 200.0))

These are computed in emaps, for every type of scan.
:py:meth:`~pyemaps.stackimg.StackImage.findShifts` searches every whole-pixel shift up to
*max_shift*, so it can't stop at a local best, and the patterns on the scan's edges are averaged
over the neighbors they have.
