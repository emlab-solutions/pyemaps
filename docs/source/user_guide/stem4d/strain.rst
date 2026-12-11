Strain maps from diffracted disks
=================================

In nanobeam diffraction, a converged probe makes each reflection a disk. As the lattice
stretches or turns from one scan point to the next, the disks move: the vector *g* from the
central beam to a disk grows when the lattice spacing along it shrinks, and turns with the
lattice. Measuring *g* at every scan point maps strain and rotation. These features require
:ref:`License Activation`.

.. seealso::

   Step 6 of the notebook :doc:`stem4d_analysis2.ipynb <../../notebooks/stem4d_analysis2>` maps
   strain and rotation on the scan the *strain_map.py* sample makes, step by step.

Finding the disks
-----------------

:py:meth:`~pyemaps.stackimg.StackImage.findDiskPositions` finds each of a few disks in every
pattern. Give each disk where it is on average, for example in
:py:meth:`~pyemaps.stackimg.StackImage.averagePattern`, and a radius:

.. code-block:: python

   from pyemaps import StackImage

   scan = StackImage.from_file('scan.tif', scan_shape=(30, 30))
   disks = [((263.0, 263.0), 20),     # the central beam
            ((318.0, 241.0), 18),     # a diffracted disk
            ((240.0, 318.0), 18)]     # another, along a second direction
   pos = scan.findDiskPositions(disks)          # (900, 3, 2): column, row of each

- A disk's position is the centroid of the square box about it, of side twice its radius,
  each pixel weighted by how far it rises above the mean of the box's border. A flat
  background drops out.
- The box must hold the disk wherever it moves, and no other disk.
- NaN marks a pattern where no pixel in the box rises above its border.

Maps of g
---------

:py:meth:`~pyemaps.stackimg.StackImage.gVectorMaps` gives *g* between two disks at each scan
point, and its length and angle:

.. code-block:: python

   import numpy as np
   import matplotlib.pyplot as plt

   g, length, angle = scan.gVectorMaps(disks[1], disks[0])

   ref = np.nanmean(length[:5, :5])             # a region taken as unstrained
   strain = ref / length - 1                    # the strain along g
   rotation = angle - np.nanmean(angle[:5, :5]) # the lattice rotation, degrees

   plt.imshow(strain, cmap='RdBu_r', vmin=-0.02, vmax=0.02)
   plt.colorbar()
   plt.show()

- *g* is the first disk's position less the second's, ``(column, row)`` in pixels, at each
  scan point: ``(scan rows, scan columns, 2)``.
- The angle is in degrees, from -180 to 180, counterclockwise from the +column direction as the
  pattern is displayed (rows running down).
- A lattice spacing along *g* is proportional to ``1 / |g|``, so the strain along *g* against a
  reference region is ``|g_ref| / |g| - 1``. Two disks along different directions give the
  whole 2D strain.

Measuring *g* from the central beam also takes out the descan, since the beam and the disks
drift together; for other analyses, see :doc:`centering`. The positions are computed in emaps.

The sample *strain_map.py* makes its own scan, 24 x 24 patterns with a known strain and
rotation, so nothing needs downloading, and measures them. The strain comes back within 0.002
of the truth and the rotation within 0.25 degrees, though the beam drifts by a few pixels:

.. image:: ../../_static/images/strain_map.png
   :width: 100%
