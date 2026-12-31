Phase mapping of a 4D-STEM scan
===============================

A phase map finds which of several crystal phases each pattern of a 4D-STEM scan belongs to,
and its orientation in that phase. It builds on :doc:`orientation`. This feature requires
:ref:`License Activation`.

.. seealso::

   The notebook :doc:`al_cu_phasemap.ipynb <../../notebooks/al_cu_phasemap>` maps the phases of a
   synthetic two-phase scan step by step, shown here with its plots and output.

.. toctree::
   :hidden:

   ../../notebooks/al_cu_phasemap

.. admonition:: Experimental
   :class: warning

   Phase mapping is experimental. It has been tested on synthetic two-phase scans of kinematic
   spot patterns, not yet on measured data, and its parameters, defaults and results may change
   in later releases.

:py:meth:`StackImage.mapPhases <pyemaps.stackimg.StackImage.mapPhases>` maps which of several
crystal phases each pattern of a scan belongs to. Make a database for each phase with
*generateDPDB*, as in :doc:`indexing`, then pass them by name:

.. code-block:: python

   pmap = scan.mapPhases({'Aluminium': al_db, 'Copper': cu_db}, cc=29.0, sigma=3.0,
                         img_center=(99.9, 99.9))
   print(pmap)                  # each phase's share, and how many patterns are ambiguous
   pmap.show()                  # the phases; grey where ambiguous
   pmap.show('confidence')
   pmap.show('ipf')             # each pattern's orientation, from its phase's map
   pmap.save('scan_phases.npz')

It indexes every pattern against each phase's database, as *mapOrientation* does against one,
so it takes as long as one orientation map per phase, and it takes the same parameters. The
result, a :py:class:`~pyemaps.phasemap.PhaseMap`, holds each phase's orientation map too. If you
only need the phases, :ref:`leave the orientations out <phase-only>`: it's much faster.

Indexing alone can't tell phases apart: it matches the angles and length ratios of the peaks, so
a database also indexes the patterns of a phase with a similar structure. Aluminium and copper,
both FCC with lattice constants 4.05 and 3.61 Å, give the same angles 12% apart in scale, and
each one's database indexes most of the other's patterns. pyEMAPS decides with the peaks'
distances from the pattern centre instead: with the camera constant *cc*, they match one
phase's reflection spacings and not the other's. This **spacing score** needs no orientation.
Each phase is also scored on its indexing, the share of the peaks it explains and of its
predicted reflections found, but by default (*orientation_weight* 0) only the spacing score
decides: on synthetic scans it was the more reliable of the two. Raise *orientation_weight* for
phases whose reflection spacings coincide.

A pattern's **confidence** is how far its phase leads the second best. Below *min_confidence*
(0.2) the pattern is ambiguous, grey on the map; patterns without peaks have no phase and are
black. On six synthetic scans of aluminium with copper and of aluminium with silicon, 78 to 98%
of the patterns were decided, and every decided pattern had the right phase.

The spacing score is only as good as the camera constant and the pattern centre: a peak counts
within *spacing_tol* (1 pixel) of a reflection spacing. On the scan of the sample below, whose
phases are known, small errors in them left patterns ambiguous and larger ones gave wrong phases:

.. list-table::
   :header-rows: 1

   * - *cc* and *img_center*
     - Patterns decided, of 196
     - Of those, wrong
   * - right
     - 196
     - 0
   * - *cc* 2% too low
     - 128
     - 0
   * - *cc* 5% too low
     - 154
     - 108
   * - centre 1 pixel off
     - 171
     - 0
   * - centre 2 pixels off
     - 34
     - 33

If you leave them out, *mapPhases* takes the camera constant from the file's calibration and measures
the centre on the scan, as it does the peak width *sigma*, or stops if it can't. That calibration can be several percent off, so check it
on a known crystal first: :ref:`scan-calibration` tells how. For the voltage, precession, and the peak
width and search settings, see :ref:`scan-settings`.

The sample *al_cu_phasemap.py* maps a synthetic scan of five aluminium and copper grains and
compares the map with the truth: all 196 patterns are decided, and correctly. Its crystal structures are refined ones from the
`Crystallography Open Database <https://www.crystallography.net>`_ (COD entries 4004108 and 7101269,
public domain), with their thermal factors, in CIF files that come with the sample. The notebook
:doc:`al_cu_phasemap.ipynb <../../notebooks/al_cu_phasemap>` walks through the same run step by
step, including why the indexing alone can't tell the two phases apart; ``pyemaps -cp notebooks``
copies it to run yourself.

.. image:: ../../_static/images/al_cu_phasemap.png
   :width: 100%

.. _phase-only:

Mapping only the phases
-----------------------

Nearly all of a phase map's time goes into the indexing, and while only the spacing score decides,
the phases don't depend on it. ``orientations=False`` leaves the indexing out: each pattern's peaks
are searched once and scored for every phase.

.. code-block:: python

   pmap = scan.mapPhases({'Aluminium': al_db, 'Copper': cu_db}, cc=29.0, sigma=3.0,
                         img_center=(99.9, 99.9),
                         orientations=False)

The phases, their confidence and their spacing scores are exactly those of the full run. The
notebook's scan of 196 patterns took 1.4 s instead of 18 s, and phases with larger databases gain
more. Use it for a large scan, or to calibrate and choose the settings before a full run.

The map has no orientations: *pmap.maps* is empty, *pmap.show('ipf')* isn't available, and there are
no scores from the indexing, so *orientation_weight* must stay 0. Everything else on this page
works on it. For the orientations of one phase, run *mapOrientation* with that phase's database.

Phases with many reflection spacings
------------------------------------

A phase with a large cell or a low symmetry has so many reflection spacings that every peak is
close to one of them. It then scores high on any pattern, and the patterns of the other phases
come out ambiguous, or wrong. The map says when that happens: *print(pmap)* and the legend of
*pmap.show()* give each phase's spacing score **by chance**, what it would score if the peaks were
anywhere within *spacing_window* (4 pixels) of where they are. On the notebook's scan, for example,
corundum scores 0.93 by chance, against 0.52 for aluminium and 0.41 for copper. Where a phase's
score by chance is above 1 - *min_confidence*, no other phase can lead it clearly, and
*mapPhases* gives a warning.

``spacing_score='corrected'`` compares the phases by the spacing score with chance taken out,
(spacing - chance) / (1 - chance), which is 0 for a phase that fits no better than by chance and 1
for a perfect match:

.. code-block:: python

   pmap = scan.mapPhases({'Aluminium': al_db, 'Corundum': oxide_db}, cc=29.0, sigma=3.0,
                         img_center=(99.9, 99.9), spacing_score='corrected')
   pmap.show('chance')          # each phase's score by chance, pattern by pattern
   pmap.show('corrected')       # its corrected score

The plain score remains the default. The corrected one isn't better for every sample: a phase with
a high score by chance has little room left to show a real match, so noise in its peaks counts for
more, and a few of its own patterns can be lost. The map keeps both scores, whichever decided it.

Trying other settings on a finished map
---------------------------------------

Searching and indexing the patterns takes nearly all of a phase map's time, and the settings that
decide the phases don't change it. The map keeps what they need, so :py:meth:`PhaseMap.decide
<pyemaps.phasemap.PhaseMap.decide>` tries other values on the finished map, in seconds even for a
scan of 65,536 patterns. It returns the map *mapPhases* would have made with them and leaves the
first one as it was:

.. code-block:: python

   pmap = scan.mapPhases({'Aluminium': al_db, 'Corundum': oxide_db}, cc=29.0, sigma=3.0,
                         img_center=(99.9, 99.9))
   pmap.save('scan_phases.npz')

   corrected = pmap.decide(spacing_score='corrected')
   closer = corrected.decide(min_confidence=0.1)
   for m in (pmap, corrected, closer):
       print(m)

A setting that isn't given keeps the value of the map it's called on, so *closer* uses the corrected
score too. A map loaded with *PhaseMap.load* can be decided again as well.

.. list-table::
   :header-rows: 1
   :widths: 25 15 60

   * - Setting
     - Default
     - What it does
   * - *spacing_score*
     - ``'plain'``
     - ``'corrected'`` takes out what each phase would score by chance. Try it when a phase's
       score by chance is high.
   * - *min_confidence*
     - 0.2
     - The lead a phase needs over the second best. A smaller one decides more patterns, but
       can bring more mistakes.
   * - *spacing_tol*
     - 1 pixel
     - How far a peak may be from a reflection spacing. Raise it if the camera constant or the
       centre is less certain; phases with close spacings are then harder to tell apart.
   * - *spacing_window*
     - 4 pixels
     - The distance the peaks are moved over for the score by chance: a few times *spacing_tol*.
   * - *orientation_weight*
     - 0
     - How much the indexing's score counts, for phases whose reflection spacings coincide. It
       needs a map with orientations.
   * - *min_rindex*
     - 5
     - The reliability index from which that score counts.

To choose them:

#. Map the scan once, with the camera constant and the centre calibrated, and save the map.
   ``orientations=False`` is enough, unless you want to try *orientation_weight*.
#. Look at the map, *pmap.show('confidence')*, and each phase's score by chance.
#. If a phase's score by chance is high, decide again with ``spacing_score='corrected'``.
#. Adjust *min_confidence*, then *spacing_tol*, one at a time, and see which patterns change. Each
   phase's share counts only the decided patterns, so it's off while many are ambiguous.
#. Check the result on an area whose phase you know, from its composition, its image or a pattern
   you indexed by hand. Then keep the same settings for the whole scan.

.. warning::

   Some setting can nearly always be found that makes a map look right. A map that looks as
   expected isn't evidence for its settings; an area whose phase is known is. Report the settings
   with the map: *pmap.params* has them.

Another camera constant, centre, peak search setting or database needs a new run of *mapPhases*.
Maps made with emaps 2.16.0 or earlier can't be decided again, and deciding needs an active license,
as mapping does.
