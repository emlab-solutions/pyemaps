Kinematic diffraction
=====================

.. code-block:: python

   from pyemaps import Crystal, DPList, showDif

   if __name__ == '__main__':    # needed in scripts; see the note below
       silicon = Crystal.from_builtin('Silicon')

       # emc: the microscope and simulation controls used; pattern: the diffraction pattern
       emc, pattern = silicon.generateDP()
       print(pattern)

       patterns = DPList('Silicon')    # a list of patterns to display
       patterns.add(emc, pattern)
       showDif(patterns)

.. note::

   Keep the ``if __name__ == '__main__':`` line in scripts. *showDif*, *showBloch* and
   *showStereo* draw in a separate process, and on Windows that process re-runs your script.
   Without the line, Python stops with a ``RuntimeError`` about the bootstrapping phase.
   Jupyter notebooks don't need it.


:py:meth:`~pyemaps.crystals.Crystal.generateDP` returns the microscope and simulation controls
it used (*emc*) and the kinematic diffraction pattern (*pattern*), a
:py:class:`~pyemaps.kdiffs.diffPattern`. Called without arguments, it uses the default controls.
For all its parameters, see :py:meth:`~pyemaps.crystals.Crystal.generateDP`.

:py:func:`~pyemaps.display.showDif`, from the :py:mod:`display module <pyemaps.display>`, shows
the patterns in a :py:class:`DPList <pyemaps.kdiffs.Diffraction>`. Its options show or hide the
Kikuchi lines (*kShow*), the Miller indices of the diffracted beams (*iShow*) and the non-default
controls (*cShow*).

Simulating and displaying a series of diffraction patterns
----------------------------------------------------------

This example demonstrates how to simulate a series of CBED patterns for silicon at six different
zone-axis orientations using a camera length of 2500 mm. The simulations are performed in parallel
across multiple CPU cores to improve computational efficiency. The resulting diffraction patterns
are then displayed together in a tabular layout for easy comparison. The animation below shows
the six, one after another:

.. The animations on this page are made by docs/scripts/guide_animations.py.

.. raw:: html

   <video class="pe-anim" width="500" autoplay loop muted playsinline aria-label="Kinematic CBED patterns of Silicon at six zone axes, one after another">
     <source src="../_static/images/dif_zones.webm" type="video/webm">
     <source src="../_static/images/dif_zones.mp4" type="video/mp4">
   </video>

.. code-block:: python

    import concurrent.futures
    import sys

    from pyemaps import EMC, Crystal, DPList, showDif

    ZONES = [(0, 0, 1), (1, 1, 2), (1, 1, 1), (1, 3, 3), (0, 1, 2), (0, 1, 3)]
    MAX_WORKERS = 4    # number of parallel processes


    def generate_kinematic_patterns(name='Silicon', mode=2):
        """Generate kinematic diffraction patterns at each zone axis in ZONES, in parallel."""
        crystal = Crystal.from_builtin(name)

        patterns = DPList(name, mode=mode)
        with concurrent.futures.ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = [executor.submit(crystal.generateDP, mode=mode,
                                       em_controls=EMC(zone=zone, cl=2500))
                       for zone in ZONES]

            for future in concurrent.futures.as_completed(futures):
                try:
                    emc, pattern = future.result()
                except Exception as e:
                    sys.exit(f'Failed to generate a diffraction pattern: {e}')
                patterns.add(emc, pattern)

        patterns.sort()
        return patterns


    if __name__ == '__main__':
        patterns = generate_kinematic_patterns(mode=2)    # 2: CBED mode
        showDif(patterns, cShow=True, iShow=True, layout='table', bSave=True)

Tilting the sample
------------------

*tilt*, in the microscope controls, tilts the sample about the x and y axes, in degrees. As the
crystal turns, the Kikuchi lines move across the pattern and the set of diffracted beams
changes:

.. code-block:: python

    from pyemaps import EMC, Crystal, DPList, showDif

    if __name__ == '__main__':
        silicon = Crystal.from_builtin('Silicon')

        patterns = DPList('Silicon')
        for tilt in [(-2.0, 0.0), (-1.0, 0.0), (0.0, 0.0), (1.0, 0.0), (2.0, 0.0)]:
            emc, pattern = silicon.generateDP(em_controls=EMC(tilt=tilt))
            patterns.add(emc, pattern)
        showDif(patterns, iShow=False)

The animation tilts Silicon at the [001] zone axis about x, from 0 to 2 degrees, to -2 and back,
then the same about y:

.. raw:: html

   <video class="pe-anim" width="500" autoplay loop muted playsinline aria-label="The kinematic pattern of Silicon at the [001] zone axis as the sample tilts about x, then y">
     <source src="../_static/images/dif_tilt.webm" type="video/webm">
     <source src="../_static/images/dif_tilt.mp4" type="video/mp4">
   </video>
