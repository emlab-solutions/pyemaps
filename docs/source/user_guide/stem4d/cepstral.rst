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

:py:meth:`~pyemaps.stackimg.StackImage.cepstralImage` goes straight from the scan to an image:
at each scan point, the sum of the pattern's cepstrum over a virtual detector. A ring about the
origin integrates the cepstra over a range of interatomic distances: a Cepstral annular dark field
image. A mask on single peaks images the strength of particular harmonics.

.. code-block:: python

   adf = scan.cepstralImage('differential', rads=(10, 40))          # 30 x 30

   # several rings at once: 3 x 30 x 30
   shells = scan.cepstralImage('power', rads=[(10, 20), (20, 30), (30, 40)])

   # any detector, as weights on the 256 x 256 cepstra
   peaks = scan.cepstralImage('power', mask=mask)

*kind*, *reference*, *size*, *fft_size*, *blur* and *floor* are those of
:py:meth:`~pyemaps.stackimg.StackImage.cepstrum`, and the radii are in cepstral pixels. To choose
them, look at one pattern's cepstrum, or at the mean of a few.

The cepstra themselves aren't kept: emaps computes only the part of each under the detectors. So
large scans need no more memory than for the scan, and take less time. The power cepstrum of a
256 x 256 scan of 124 x 124 pixel patterns, over a ring of 8 to 40 pixels, took these times on a
2019 laptop, with 12 CPU threads and a GeForce GTX 1650:

.. list-table::
   :header-rows: 1
   :widths: 40 20 20 20

   * - *fft_size*, *size*
     - All the cepstra
     - The image, CPU
     - The image, GPU
   * - 512, 128
     - 30 s
     - 13 s
     - 2 s
   * - 1024, 256 (the ring twice as large)
     - 83 s
     - 29 s
     - 4 s

With *device* ``'auto'``, the default, the images are made on the NVIDIA GPU if there is one that
can and they would take more than about 2 seconds on the CPU. This needs the ``gpu`` extra; see
:ref:`install_gpu`. ``'gpu'`` asks for the GPU, and says why if it can't be used; ``'cpu'`` asks
for the CPU. The GPU computes in single precision; its images differ from the CPU's by a few
millionths of their contrast.

The sample *stem4d/cepstral_stem.py* makes such an image of *adftest900.im3*, a 30 x 30 scan of a
nanocrystalline gold film: its mean power cepstrum has rings at the interatomic distances, and
the grain boundaries show in its Cepstral annular dark field image.

With the cepstra themselves, :py:meth:`~pyemaps.stackimg.StackImage.from_array` makes a scan of
them, for the virtual detectors of :doc:`imaging` and the other methods for scans:

.. code-block:: python

   cepstra = StackImage.from_array(diff, scan_shape=(30, 30))
   mean = cepstra.averagePattern()

These are computed in emaps, and the results are stored as floats.
