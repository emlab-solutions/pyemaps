Principal component analysis
============================

Principal component analysis (PCA) finds the patterns along which a scan's diffraction patterns
vary most, the *components*, and how much of each every pattern holds, its *scores*. A
component's scores across the scan map where it is: in a polycrystalline film, the grains
whose reflections it holds; in a scan across an interface, the phases on either side. The
first few components hold most of the structure and the rest mostly noise, so patterns rebuilt
from the first few keep the structure and leave much of the noise out. This feature requires
:ref:`License Activation`.

.. seealso::

   The notebook :doc:`stem4d_analysis2.ipynb <../../notebooks/stem4d_analysis2>` takes a real
   scan through neighbor averages and PCA, and compares the two ways of cutting noise, then maps
   strain and symmetry, step by step, shown here with its plots and output. Its Steps 4 and 5
   are PCA.

.. toctree::
   :hidden:

   ../../notebooks/stem4d_analysis2

The analysis
------------

Each pattern is a row of the data and each detector pixel used a variable. The mean pattern
is taken off, and the components are the leading right singular vectors of what remains: unit
patterns, each orthogonal to the others, in order of the variance they explain. A pattern's
score on a component is its projection on it, and each component's variance is its scores'
variance over the scan. Each component's sign is chosen so that its largest value is positive.

.. code-block:: python

   import matplotlib.pyplot as plt
   from pyemaps import StackImage

   scan = StackImage.from_file('scan.im3', scan_shape=(30, 30))
   result = scan.pca(8, poisson=True)
   print(result.explained)                 # each component's share of the variance

   fig, ax = plt.subplots(2, 3)
   for c in range(3):
       ax[0, c].imshow(result.components[c], cmap='RdBu_r')
       ax[1, c].imshow(result.scores[c], cmap='RdBu_r')
   plt.show()

   # patterns rebuilt from the first 8 components
   clean = result.reconstruct(8, patterns=[0, 465])

:py:meth:`~pyemaps.stackimg.StackImage.pca` returns a :py:class:`~pyemaps.stackimg.PCAResult`
with each component's variance and share of the total, the score maps, the components and the
mean pattern. :py:meth:`~pyemaps.stackimg.PCAResult.reconstruct` rebuilds any patterns from the
mean and the first *n* components.

Counting noise
--------------

In a diffraction pattern, the counts and their noise vary by orders of magnitude from the
central beam to the background, and the covariance follows the brightest pixels. With
``poisson=True``, each value is first divided by the square root of its pattern's mean and its
pixel's mean, which evens out counting noise, so that the components follow the structure rather
than the brightness (M. R. Keenan and P. G. Kotula, "Accounting for Poisson noise in the
multivariate analysis of ToF-SIMS spectrum images", Surface and Interface Analysis 36 (2004)
203-212). Pixels whose mean is 0 or less, which can't be scaled, are then left out; a detector's
dark subtraction can leave many. The components and the mean are in the scaled values;
``reconstruct`` undoes the scaling.

A mask chooses the pixels used, for example leaving out a saturated central beam, the detector's
dead pixels or a beam stop. The components and the mean are NaN at the pixels left out.

Large scans
-----------

The analysis runs in emaps with Intel MKL, in double precision, over the processor's cores; its
results don't depend on the number of cores. With ``method='exact'``, it finds the eigenvectors
of the matrix of the patterns' products with one another, for up to 2048 patterns. With
``method='randomized'``, for any number of patterns, it uses a randomized SVD (N. Halko,
P.-G. Martinsson and J. A. Tropp, "Finding structure with randomness", SIAM Review 53 (2011)
217-288), which finds the leading components to the precision of the exact method and the small
noise components only approximately. The default, ``'auto'``, is exact up to 2048 patterns and
randomized beyond. The randomized method's random vectors come from *seed*, so a run can be
repeated exactly.

The data is read in blocks of the detector's pixels, so no copy of the scan is made, but the
components take memory: 8 bytes for each pixel and component, about 0.5 GB for 256 components
of 512 x 512 patterns.

The sample
----------

The sample *pca_map.py* analyzes adftest900.im3, a 30 x 30 scan of a nanocrystalline gold film,
with the counting-noise scaling and the central beam left out. Each of the first three
components holds the reflections of a grain, the red ones where the grain is and the blue ones
of the grains it replaces, and its score map outlines the grain; the three maps together, in
color, show three grains. Rebuilt from 8 components, a pattern keeps its reflections with much
of its noise left out.

.. image:: ../../_static/images/pca_map.png
   :width: 100%
