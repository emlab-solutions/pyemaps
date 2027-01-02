Dynamic diffraction (Bloch wave)
================================

pyEMAPS simulates electron dynamical diffraction using the Bloch wave method
(also known as the Bloch simulation). Here is an example script for the Bloch simulation
of silicon.

.. code-block:: python

    from pyemaps import Crystal, showBloch

    if __name__ == '__main__':
        silicon = Crystal.from_builtin('Silicon')

        # A Bloch simulation with the default controls, except for the sampling.
        try:
            images = silicon.generateBloch(sampling=20)
        except Exception as e:
            print(f'The Bloch simulation failed: {e}')
        else:
            showBloch(images)                 # grey scale
            showBloch(images, bColor=True)    # with a color map

:py:meth:`~pyemaps.crystals.Crystal.generateBloch` performs a Bloch wave simulation.
In this example, the number of sampling points along the disk radius is set to 20,
compared with the default value of 8. For a complete description of the available options
and parameters, see :py:meth:`~pyemaps.crystals.Crystal.generateBloch`.

The sampling, disk size, aperture, detector and thickness can also be set in the controls, for
several simulations that share them. An argument comes first, then the value set in the controls,
then the default:

.. code-block:: python

    from pyemaps import EMC, Crystal

    if __name__ == '__main__':
        silicon = Crystal.from_builtin('Silicon')

        emc = EMC(zone=(1, 1, 1))
        emc(dsize=0.2, det_size=256)
        emc.simc(sampling=20, sth=1000)    # sth: the sample thickness, in Å

        images = silicon.generateBloch(em_controls=emc)
        finer = silicon.generateBloch(em_controls=emc, sampling=40)

The function returns the simulated images as a :py:class:`BImgList <pyemaps.ddiffs.BlochImgs>`, and
:py:func:`~pyemaps.display.showBloch`, from the :py:mod:`display module <pyemaps.display>`,
shows the images.

.. note::

   *generateBloch* can generate diffraction patterns over a range of sample thicknesses (*sample_thickness*), and
   save the resulting images in a raw image file by setting *bSave* to True. Third-party tools such as
   `ImageJ <https://imagej.net/ij/>`_ and
   `DigitalMicrograph <https://www.gatan.com/products/tem-analysis/gatan-microscopy-suite-software>`_
   can import the file for further visualization and analysis. For details, see :doc:`third_party`.

.. note::

   For the scattering matrix and other details of a simulation, start a session with
   :py:meth:`~pyemaps.crystals.Crystal.beginBloch`, then call
   :py:meth:`~pyemaps.crystals.Crystal.getSCMatrix`, and end the session with
   :py:meth:`~pyemaps.crystals.Crystal.endBloch`.

   Only one session runs at a time, and a diffraction pattern, a stereodiagram, a pattern
   database or another Bloch simulation, for any crystal, ends it. Get the session's results
   first: reading them afterwards raises a :py:class:`~pyemaps.errors.BlochError`.

See :doc:`crystals` for the built-in crystals you can simulate.

Large crystals: memory and time
-------------------------------

Crystals with large unit cells, such as :doc:`organic crystals <crystals/organic>`, have many
beams, and their Bloch simulations can need a lot of memory and time. pyEMAPS checks the memory
before it allocates it, and stops with a :py:class:`~pyemaps.errors.BlochError` that says how
much is needed if it isn't free. Before making the images of a run with 400 strong beams or
more, it also times one sampling point on your computer: alone on one thread and, when that
leaves the answer open, one copy on each thread at once, as the images solve theirs. It warns if
the images will take more than a minute:

::

   UserWarning: These Bloch images will take about 4 minutes on this computer: 1,038 strong
   beams at each of 197 sampling points. To shorten it, lower sampling (the time grows with
   its square), omega, or gmax in em_controls.

With emaps 2.8.0 and later, each sampling point of the images is solved whichever way is
cheaper: as an eigenproblem of its N strong beams, or by propagating the beams through the
sample thicknesses with a Chebyshev expansion, which needs no eigenvectors. Propagation gives
the same images to within 0.03% of their peak intensity, and is the faster way for crystals with
many strong beams and little absorption, such as organic crystals. Small crystals are solved as
eigenproblems, as before.

The memory is mostly:

* the beam matrix: 8 bytes for each pair of beams, 4.3 GB for 23,000 beams;
* the sampling points solved side by side, on each thread: about 24 × N\ :sup:`2` bytes for a
  propagated point and 32 × N\ :sup:`2` for an eigenproblem, plus 16 KB per strong beam and
  about 64 to 80 MB for the math library. N is at most 2,500, or 1,500 in the free version.

A run with more than 2,500 strong beams stops with a :py:class:`~pyemaps.errors.BlochError` that
says what to lower. For large cells this limit usually comes first: a primitive cubic cell of
20 Å has 3,041 strong beams at [001] with the default controls. The beams in all, strong and weak,
are limited to 50,000, as in kinematic diffraction (see :ref:`large_cells`). Past that, the run
stops with a BlochError that says so.

.. _bloch_gpu:

Bloch images on the GPU
-----------------------

With an NVIDIA GPU and the ``gpu`` extra installed (see :ref:`install_gpu`), pyEMAPS makes the
images of large runs on the GPU. On an RTX 5070 Ti, paracetamol form II (about 1,300 strong
beams at each of 197 sampling points) took 1.7 seconds instead of 13 on a 24-thread CPU. Even
a 2019 laptop GPU, a GeForce GTX 1650 with 4 GB, made it in 8.8 seconds instead of 93 on that
laptop's 12 CPU threads. Two samples run such simulations to show the speed-up:
*paracetamol_gpu.py* and *sialona_gpu.py* (see :doc:`../examples`); with ``--device cpu``, they
run on the CPU, for comparison.

How many times faster three large runs were on the GPU than on the same computer's CPU:

.. raw:: html
   :file: ../_static/gpu_speedup.html

The *device* argument of :py:meth:`~pyemaps.crystals.Crystal.generateBloch` and
:py:meth:`~pyemaps.crystals.Crystal.getBlochImages` says where the images are made:

* ``'auto'``, the default: the GPU, if it can make the images and the timing point above
  estimates 2 seconds or more on the CPU; the CPU otherwise. Runs with fewer than 400 strong
  beams stay on the CPU without starting the GPU. If the GPU lacks the memory for the run, the
  CPU makes the images.
* ``'gpu'``: the GPU, or a :py:class:`~pyemaps.errors.BlochError` that says why it can't.
* ``'cpu'``: the CPU, as before.

.. code-block:: python

    images = crystal.generateBloch(em_controls=emc, device='gpu')
    print(images.device, images.gpu_name)    # gpu NVIDIA GeForce RTX 5070 Ti

The images record where they were made: :py:attr:`~pyemaps.ddiffs.BlochImgs.device` is
``'cpu'`` or ``'gpu'``, and :py:attr:`~pyemaps.ddiffs.BlochImgs.device_note` says why
``'auto'`` chose the CPU. If the GPU stops partway, the CPU makes the rest and a warning says
so. The long-run warning gives the time on the GPU when the GPU makes the images.

The GPU always propagates the beams through the thicknesses. Its images agree with the CPU's
propagation to within 1e-5 of each image's brightest pixel, and a repeat run gives the same
images, bit for bit. Small crystals and thick samples, which the CPU solves as eigenproblems,
can differ by up to about 2e-4 of the brightest pixel, as the CPU's own two methods do.

:py:func:`~pyemaps.gpu.gpu_info`, or ``pyemaps --device`` on the command line, says whether the
GPU can make Bloch images, and if not, why. Intel and AMD GPUs aren't used.

The GPU also makes the Cepstral STEM images of large 4D-STEM scans, with the same setup; see
:doc:`stem4d/cepstral`. The time for one image on a laptop, on its CPU and on its GPU:

.. raw:: html
   :file: ../_static/cepstral_speedup.html

Simulating a series of CBED patterns
------------------------------------

This example simulates CBED patterns of Silicon at six sample thicknesses
and shows them in an animated image below:

* zone axis (1, 1, 1)
* accelerating voltage 100 kV
* sample thickness from 500 to 1750 Å, every 250 Å
* 40 sampling points along the disk radius

The animation goes through the same thickness range in finer steps, every 50 Å:

.. The animations on this page are made by docs/scripts/guide_animations.py.

.. raw:: html

   <video class="pe-anim" width="500" autoplay loop muted playsinline aria-label="Bloch images of Silicon at the [111] zone axis from 500 to 1750 Å thick">
     <source src="../_static/images/bloch_thickness.webm" type="video/webm">
     <source src="../_static/images/bloch_thickness.mp4" type="video/mp4">
   </video>

.. code-block:: python

    from pyemaps import EMC, SIMC, Crystal, showBloch


    def generate_bloch_images(name='Silicon'):
        """Generate Bloch images at six sample thicknesses, or return None on failure."""
        crystal = Crystal.from_builtin(name)

        emc = EMC(zone=(1, 1, 1), vt=100, cl=1000,
                  simc=SIMC(excitation=(0.3, 1.0), bmin=0.1))
        try:
            images = crystal.generateBloch(sampling=40,
                                           em_controls=emc,
                                           sample_thickness=(500, 1750, 250))    # Å
        except Exception as e:
            print(f'The Bloch simulation failed: {e}')
            return None

        images.sort()
        return images


    if __name__ == '__main__':
        images = generate_bloch_images()
        if images is not None:
            showBloch(images, cShow=True, layout='table', bSave=True)

Zone axis and tilt
------------------

The zone axis (*zone*) and the sample tilt (*tilt*, about the x and y axes, in degrees) are
microscope controls, set in :py:class:`EMC <pyemaps.emcontrols.EMControl>`:

.. code-block:: python

    from pyemaps import EMC, Crystal, showBloch

    if __name__ == '__main__':
        silicon = Crystal.from_builtin('Silicon')

        emc = EMC(zone=(0, 1, 1), tilt=(0.5, 0.0), cl=1000)
        images = silicon.generateBloch(sampling=20, em_controls=emc,
                                       sample_thickness=(1750, 1750, 100))
        showBloch(images, bColor=True)

The sample *si_bloch.py* makes a series of each in parallel processes. The animations show
Silicon 1750 Å thick at the zone axes (0, i, 1) for i from -3 to 2, and at the [001] zone axis
tilting about x, from 0 to 1.5 degrees, to -1.5 and back, then the same about y:

.. raw:: html

   <video class="pe-anim" width="500" autoplay loop muted playsinline aria-label="Bloch images of Silicon at six zone axes, one after another">
     <source src="../_static/images/bloch_zones.webm" type="video/webm">
     <source src="../_static/images/bloch_zones.mp4" type="video/mp4">
   </video>

.. raw:: html

   <video class="pe-anim" width="500" autoplay loop muted playsinline aria-label="The Bloch image of Silicon at the [001] zone axis as the sample tilts about x, then y">
     <source src="../_static/images/bloch_tilt.webm" type="video/webm">
     <source src="../_static/images/bloch_tilt.mp4" type="video/mp4">
   </video>
