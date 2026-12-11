Pattern symmetry
================

A convergent-beam (CBED) pattern taken on a zone axis has the zone's symmetry, such as the
4-fold axis and four mirror lines of a cubic crystal's [001] patterns. Where the crystal tilts
off the zone, bends, is strained or holds a defect, the symmetry breaks. pyEMAPS scores how
symmetric a pattern is under each of a list of rotations and mirrors, maps the scores across a
4D-STEM scan, and finds the center about which a pattern is most symmetric. These features
require :ref:`License Activation`.

The method is described in K.-H. Kim and J.-M. Zuo, "Symmetry quantification and mapping using
convergent beam electron diffraction", Ultramicroscopy 124 (2013) 71-76.

.. seealso::

   Step 7 of the notebook :doc:`stem4d_analysis2.ipynb <../../notebooks/stem4d_analysis2>`
   simulates a scan of a bent Silicon crystal and maps its symmetry, step by step.

The symmetry score
------------------

An operation's score is the correlation coefficient between the pattern's pixels and the
pattern at their images under the operation,

.. math:: \gamma = \frac{\sum (I - \bar I)(I' - \bar I')}
          {\sqrt{\sum (I - \bar I)^2 \sum (I' - \bar I')^2}},

the sums over the pixels between radii *rmin* and *rmax* from the center that the mask keeps,
*I'* the pattern at each pixel's image, interpolated bilinearly. A pixel is left out when its
image falls outside the pattern, or on a pixel the mask leaves out. The score is 1 for a pattern
that has the symmetry exactly and falls as it departs from it; it doesn't depend on the
pattern's brightness or background level, so scores can be compared from pattern to pattern.
It is NaN when fewer than 16 pixels pair up, or the pixels are flat.

The operations are given as:

- an n-fold rotation, such as ``2``, ``3``, ``4`` or ``6``: a rotation by 360/n degrees. A
  2-fold rotation measures Friedel symmetry;
- a rotation by any angle, such as ``'r90'``;
- a mirror across the line through the center at an angle, such as ``'m0'`` (across the row
  through the center), ``'m90'`` (across the column) or ``'m45'``.

Angles are in degrees, counterclockwise from the pattern's +column direction as it is
displayed (rows running down), as for :doc:`rings` and polar transforms. An n-fold axis is
scored by its smallest rotation; its other rotations can be given too, each scored on its own.

One pattern
-----------

:py:func:`~pyemaps.stackimg.pattern_symmetry` scores one pattern, and
:py:func:`~pyemaps.stackimg.symmetry_center` finds the center, within *search* pixels of a
start, about which the operations' mean score is largest:

.. code-block:: python

   import numpy as np
   import matplotlib.pyplot as plt
   from pyemaps import pattern_symmetry, symmetry_center

   col, row, score = symmetry_center(pattern, (255.0, 256.0), [4])
   print(pattern_symmetry(pattern, (col, row), [2, 4, 'm0', 'm45', 'm90']))

   # which mirror lines the pattern has: a line at every degree
   angles = np.arange(180)
   scores = pattern_symmetry(pattern, (col, row), [f'm{a}' for a in angles])
   plt.plot(angles, scores)
   plt.show()

*rmin* leaves out the middle of the pattern, such as a saturated central beam, and the mask
leaves out any other pixels, such as a beam stop's. The center search is a simplex search,
stopped when it settles to a thousandth of a pixel: start it within a few pixels of the center.
With a 2-fold rotation, it finds a pattern's center of Friedel symmetry without needing the
central beam, which helps when the beam is saturated or blocked.

Maps across a scan
------------------

:py:meth:`~pyemaps.stackimg.StackImage.symmetryMaps` scores every pattern of a scan, about one
center or each pattern's own, and
:py:meth:`~pyemaps.stackimg.StackImage.symmetryCenters` finds each pattern's most symmetric
center:

.. code-block:: python

   from pyemaps import StackImage

   scan = StackImage.from_file('cbed_scan.im3', scan_shape=(64, 64))
   maps = scan.symmetryMaps((255.0, 256.0), [4, 'm0', 'm90'])     # (3, 64, 64)
   plt.imshow(maps[0])                                            # the 4-fold
   plt.show()

   # about each pattern's own center, for a scan whose beam drifts
   beams = scan.findBeamCenters((255.0, 256.0), 20, rmax=8)
   maps = scan.symmetryMaps(operations=[4], centers=beams)

Each map holds one operation's score at each scan point. On a zone axis the scores are high;
as the crystal tilts, they fall, and a mirror holds where the tilt keeps its line, so the
mirror maps show which way the crystal tilts. The scores are computed in emaps, the patterns
spread over the processor's cores.

The sample *symmetry_map.py* simulates its own scan, so nothing needs downloading: 9 x 9
Silicon [001] CBED patterns, made with pyEMAPS' Bloch-wave method and counting noise, of a
crystal bent so that its tilt grows away from one point, to about 0.4 degrees. The 4-fold map
peaks where the crystal is on the zone axis; the mirror across the row holds down the column of
scan points where the tilt has no *x* part, and the mirror across the column along the row
where it has no *y* part.

.. image:: ../../_static/images/symmetry_map.png
   :width: 100%
