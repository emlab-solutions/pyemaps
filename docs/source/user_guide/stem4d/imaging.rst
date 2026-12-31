Virtual detector imaging
========================

In 4D-STEM, a camera records the whole diffraction pattern at every position of a scanning
electron probe. A conventional STEM detector adds up the electrons that land on a fixed region of
the pattern; with the whole pattern recorded, you choose that region after the experiment. This
is a **virtual detector**: each scan position gives one pixel of the image. pyEMAPS makes bright
field, dark field and annular dark field images this way, and images with a detector of any
shape, from a mask. This feature requires :ref:`License Activation`.

.. seealso::

   Steps 1 to 6 of the notebook :doc:`adf.ipynb <../../notebooks/adf>` run these steps end to end on
   a real scan, shown here with its plots and output.

.. toctree::
   :hidden:

   ../../notebooks/adf

The examples use *adftest900.im3*, a 4D-STEM test scan of a nanocrystalline gold film, with
512 x 512 pixel patterns at 30 x 30 positions, published by EMLab Solutions on
`Zenodo <https://zenodo.org/records/14028793/files/adftest900.im3?download=1>`_ (472 MB).
:py:func:`~pyemaps.fileutils.sample_data` finds it, or asks to download it once into
:py:func:`~pyemaps.fileutils.sample_data_folder`, where the *adf.py* sample and the *adf.ipynb*
notebook find it too, and returns its path.

Find the direct beam
--------------------

Detectors are placed relative to the direct beam, so find it first. Read the scan with
:py:func:`pyemaps.read_image <pyemaps.expimage.read_image>`, and take the brightest pixel of the
average pattern:

.. code-block:: python

   import numpy as np
   import pyemaps

   scan = pyemaps.read_image('adftest900.im3', scan_shape=(30, 30))
   mean = scan.data.mean(axis=0)                     # the average of the 900 patterns
   row, col = np.unravel_index(mean.argmax(), mean.shape)
   center = (float(col), float(row))                 # (column, row), as pyEMAPS expects

In *adftest900.im3* the direct beam is at column 263, row 263, not at the middle of the
pattern, and its intensity falls by a factor of ten within about 10 pixels of it. An *.im3*
file doesn't record the scan's shape, so *scan_shape* gives it.

Bright field, dark field and annular dark field
-----------------------------------------------

:py:meth:`StackImage.generateBDF <pyemaps.stackimg.StackImage.generateBDF>` adds up each
pattern's pixels inside a disk or ring: *center* is the detector's center, ``(column, row)``,
and *rads* its inner and outer radius, both in pixels. Without *center*, the detector is centered
on the direct beam, whose position is measured and printed (see :ref:`scan-calibration`). *scol* is
the number of scan positions per row, the width of the image.

.. code-block:: python

   from pyemaps import EM_INT, StackImage

   detectors = {
       'BF':  (center, (0.0, 8.0)),          # a disk on the direct beam
       'ADF': (center, (50.0, 200.0)),       # a ring around it
       'DF':  ((1.0, 256.0), (0.0, 200.0)),  # a disk off the direct beam
   }
   for name, (c, rads) in detectors.items():
       ret, data = StackImage('adftest900.im3', ndtype=EM_INT).generateBDF(
           center=c, rads=rads, scol=30)
       image = np.array(data, dtype=float).reshape(-1, 30)   # 30 x 30 pixels

*ret* is 0 on success. Pass ``bShow=True`` to display the image as well, and *title* to name
it, such as ``title='Annular Dark Field'``. Without *title*, the image is titled by its detector,
such as "Ring Detector, Radii 50-200 px, Center (263, 263)": whether a detector gives bright or
dark field depends on where the direct beam is, which pyEMAPS doesn't know.

- **Bright field (BF):** a disk on the direct beam, a little smaller than it. It records the
  electrons that pass the sample unscattered.
- **Annular dark field (ADF):** a ring around the direct beam. It records the electrons
  scattered to larger angles, so it shows the contrast of BF reversed: on *adftest900.im3* the
  two images have a correlation of -0.72.
- **Dark field (DF):** a disk that leaves out the direct beam, here one centred at the
  pattern's left edge. Its image depends on which part of the pattern it covers.

An inner radius of 0 gives a disk detector, and a positive one a ring. A virtual detector is
just a sum over pixels, so NumPy gives the same image; the notebook checks it.

A scan read with :py:meth:`StackImage.from_file <pyemaps.stackimg.StackImage.from_file>`
knows its scan shape, and *scol* defaults to its width:

.. code-block:: python

   scan = StackImage.from_file('scan.tif', scan_shape=(64, 64))
   ret, bf = scan.generateBDF(rads=(0.0, 20.0))         # a disk on the direct beam

Detector masks
--------------

A detector doesn't have to be a disk or a ring.
:py:meth:`StackImage.generateMaskedImage <pyemaps.stackimg.StackImage.generateMaskedImage>`
takes a **mask**: an image file the size of a pattern, in pyEMAPS' *.im3* format, whose pixels
above 0.5 belong to the detector.

.. code-block:: python

   ret, data = StackImage('adftest900.im3', ndtype=EM_INT).generateMaskedImage('mask.im3', 30)

*mask.im3*, which comes with the samples, covers six spots on the ring around 60 pixels from the
direct beam, a hexagon from one grain's pattern. Only that grain lights up in the image: a mask
on chosen diffraction spots gives a dark field image of the crystal regions that produce them.

To use a mask of your own, draw it as a NumPy array and convert it with
:py:meth:`StackImage.convertImage <pyemaps.stackimg.StackImage.convertImage>`, which saves it in
the ``sh_converted`` folder of the :ref:`data folder <Environment Variables>` and returns its
path:

.. code-block:: python

   from pyemaps import E_NPY

   yy, xx = np.indices((512, 512))
   radius = np.hypot(xx - center[0], yy - center[1])
   ring = ((radius >= 55) & (radius <= 70)).astype(np.float32)   # a narrow ring
   mask_file = StackImage.convertImage(ring, nformat=E_NPY)

   ret, data = StackImage('adftest900.im3', ndtype=EM_INT).generateMaskedImage(mask_file, 30)

Where an image's contrast comes from
------------------------------------

:py:meth:`StackImage.pixelCorrelation <pyemaps.stackimg.StackImage.pixelCorrelation>` works the
other way round: given an image of the scan, it finds the detector pixels that make it. For
each pixel of the patterns it gives the correlation coefficient, from -1 to 1, between the
image and that pixel's intensity across the scan. The result is a map in the patterns' shape.
Given a dark field image, or a fluctuation image from :doc:`fem`, the map lights up the
reflections or rings that make it bright, and shows dark the ones that dim as it brightens:

.. code-block:: python

   import matplotlib.pyplot as plt

   ret, df = scan.generateBDF(center=(128.0, 128.0), rads=(40.0, 60.0))
   cmap = scan.pixelCorrelation(np.array(df))           # (pattern rows, pattern columns)

   plt.imshow(cmap, cmap='RdBu_r', vmin=-1, vmax=1)
   plt.show()

The image can be any map of the scan, such as a grain map or a mask drawn by hand. Scan points
where it is NaN are left out, so the correlation can be limited to one region. A detector pixel
whose intensity doesn't change over the scan scores 0. The sample *fem.py*, and Step 7 of the
notebook :doc:`stem4d_analysis.ipynb <../../notebooks/stem4d_analysis>`, find the reflections
behind a fluctuation image this way.

The sample *adf.py* makes the annular dark field, dark field and masked images of this page, and
*convert_image.py* converts a raw image file; see :doc:`../../examples`.
