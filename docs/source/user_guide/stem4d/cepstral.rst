Cepstral STEM
=============

Cepstral STEM is a 4D-STEM method for imaging lattice distortions and the fluctuating
part of the scattering potential, from the electron diffuse scattering in nanodiffraction
patterns. It takes the cepstrum of every pattern of a scan: the Fourier transform of the
pattern's logarithm, whose peaks sit at interatomic distances. Virtual detectors on the cepstra
then make images. This feature requires :ref:`License Activation`.

.. seealso::

   Step 8 of the notebook :doc:`stem4d_analysis.ipynb <../../notebooks/stem4d_analysis>` makes a
   Cepstral STEM image of a real scan, beside its FEM map, shown here with its plots and output.

The method is described in Y.-T. Shao, R. Yuan, H.-W. Hsiao, Q. Yang, Y. Hu and J.-M. Zuo,
"Cepstral scanning transmission electron microscopy imaging of severe lattice distortions",
Ultramicroscopy (2021) 113252 (`arXiv:2101.06503 <https://arxiv.org/abs/2101.06503>`_).

The cepstra
-----------

:py:meth:`~pyemaps.stackimg.StackImage.cepstrum` computes one of three transforms of each
pattern *I*:

.. list-table::
   :header-rows: 1
   :widths: 20 30 50

   * - *kind*
     - Transform
     - What it shows
   * - ``'power'``
     - ``|FT{w log I}|``
     - The power cepstrum: peaks at the interatomic distances of the structure under the probe.
   * - ``'differential'``
     - ``|FT{w log(I / I0)}|``
     - The differential cepstrum against a reference pattern *I0*, by default the scan's
       average: about the Patterson function of what differs from the average structure, such
       as distortions.
   * - ``'patterson'``
     - ``|FT{w I}|``
     - The Patterson function of the pattern, without the logarithm.

*w* is a window, a Gaussian times a Hann window, that takes the pattern smoothly to 0 at its
edges. Intensities below *floor* are raised to it first, so the logarithm stays finite; the
default, 1, suits patterns in detector counts, including background-subtracted ones with
negative values. The windowed pattern is padded with zeros to *fft_size* x *fft_size*,
transformed, and the central *size* x *size* is kept, with the origin at its center.

Each cepstral pixel is ``1 / fft_size`` of the reciprocal pixel: with the camera constant *cc*,
in pixels per 1/Å, a cepstral pixel is ``cc / fft_size`` Å. A larger *fft_size* samples the
cepstrum more finely.

.. code-block:: python

   from pyemaps import StackImage

   scan = StackImage.from_file('scan.tif', scan_shape=(30, 30))

   power = scan.cepstrum('power')                    # patterns x 256 x 256
   diff = scan.cepstrum('differential')              # against the scan's average
   one = scan.cepstrum('power', pattern=0)           # one pattern: 256 x 256

Every pattern's cepstrum together can be large, patterns x *size* x *size* floats: 236 MB for
900 patterns at the default *size* of 256. Pass *pattern* for one.

Cepstral STEM images
--------------------

:py:meth:`~pyemaps.stackimg.StackImage.from_array` makes a scan of the cepstra, so the virtual
detectors of :doc:`imaging` work on them. A ring about the origin integrates the cepstra over a
range of interatomic distances: a Cepstral annular dark field image. Detectors on single peaks
image the strength of particular harmonics.

.. code-block:: python

   import numpy as np

   cepstra = StackImage.from_array(diff, scan_shape=(30, 30))
   ret, adf = cepstra.generateBDF(center=(128.0, 128.0), rads=(10.0, 40.0))
   adf = np.array(adf).reshape(30, 30)

The sample *stem4d/cepstral_stem.py* does this for *adftest900.im3*, a 30 x 30 scan of a
nanocrystalline gold film: its mean power cepstrum has rings at the interatomic distances, and
the grain boundaries show in its Cepstral annular dark field image. The 900 patterns of 512 x 512
take a few seconds for each kind of cepstrum.

These are computed in emaps, and every kind is stored as floats.
