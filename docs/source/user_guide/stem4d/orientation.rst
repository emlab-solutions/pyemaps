Orientation mapping of a 4D-STEM scan
=====================================

An orientation map indexes every pattern of a 4D-STEM scan against a database, as *indexImage*
does for one pattern (see :doc:`indexing`), and shows the crystal orientation at each scan
position. This feature requires :ref:`License Activation`.

.. seealso::

   The notebook :doc:`al_orientmap.ipynb <../../notebooks/al_orientmap>` maps the orientations of a
   synthetic scan step by step, shown here with its plots and output.

.. toctree::
   :hidden:

   ../../notebooks/al_orientmap

.. admonition:: Experimental
   :class: warning

   Orientation mapping is experimental. It finds the right orientations on simulated scans and
   gives the same result as *indexImage* on *al.img*, but it hasn't yet been validated against an
   independent orientation map of real data, and its results depend on the peak search settings.
   Check a map against patterns you can index by hand before relying on it. Its parameters,
   defaults and results may change in later releases.

:py:meth:`StackImage.mapOrientation <pyemaps.stackimg.StackImage.mapOrientation>` indexes every
pattern of a scan against a database, and returns the crystal orientation at each scan point as
an :py:class:`~pyemaps.orientmap.OrientationMap`. It takes the same parameters as
*indexImage*, so try them on a few patterns with *indexImage* first (see :doc:`indexing`). It can
find three of them itself, *cc*, *img_center* and *sigma*: see :ref:`scan-calibration`.

.. code-block:: python

   from pyemaps import StackImage

   scan = StackImage.from_file('scan.dm4', scan_roi=(0, 0, 20, 20))
   omap = scan.mapOrientation(db_file, cc=29.0, sigma=3.0, img_center=(99.9, 99.9),
                              rmin=10, search_box=10.0, filter_threshold=0.0,
                              peak_threshold=0.6, min_snr=3.0)
   print(omap)              # how many patterns were indexed, and how many reliably
   omap.show()              # the orientation map, coloured by beam direction, with its key
   omap.show('rindex')      # the reliability index at each scan point
   omap.show('explained')   # how much of each pattern its orientation explains, 0 to 1
   omap.save('scan_map.npz')

Indexing uses all the computer's cores. On a 6-core laptop it takes about 0.03 seconds per
pattern of 200 x 200 to 256 x 256 pixels, so a 64 x 64 scan takes about 2 minutes; larger
patterns and databases take longer. Read part of a large scan with *scan_roi*. Pressing Ctrl+C stops the run and returns the patterns done so far.

The sample *al_orientmap.py* shows a whole run on a synthetic scan: four Aluminium grains of known
orientation, with counting noise. Its Aluminium is a refined crystal structure from the
`Crystallography Open Database <https://www.crystallography.net>`_ (COD entry 4004108, public
domain), in a CIF file that comes with the sample. It maps the scan and compares the map with the
truth. Most patterns come out within 1 degree of their true orientation. The ones the map can't index
reliably are black: here 10 of the [012] grain's 34, where several orientations score almost alike
(see *near_best* below). With emaps 2.16.0 or earlier, which gives no *lead*, most of that grain is
black.
The notebook :doc:`al_orientmap.ipynb <../../notebooks/al_orientmap>` walks through the same run
step by step, with the choice of settings and how to read the map. It's shown here with its
results; ``pyemaps -cp notebooks`` copies it to run yourself.

*peak_threshold* tests how closely a peak's shape matches the search kernel, not how bright it
is. The default (0.825) suits clean patterns such as selected area diffraction, but in a scan
the spots are often fainter and noisier, and it can miss them all. Try 0.6 to 0.7, with
*min_snr* 3 to keep the background out of the peak list. A higher *min_snr*, such as 5, starts
dropping weak real peaks. :ref:`scan-settings` has a table of what each setting does, with the voltage
and precession.

The direct beam's background is taken out of each pattern before the search, as in *indexImage*,
so that the spots on the beam's shoulder are found too (see :doc:`indexing`). Without them a
pattern can match a wrong orientation, and with a high reliability index: on simulated Aluminium
patterns whose innermost spots are 12 pixels from the center of a beam 14 pixels wide at half
height, every [011] pattern came out wrong without it, and every one right with it. Keep *rmin*
smaller than the distance of the innermost spots.

The best *scaling_option* and *peak_threshold* depend on the data, so try a few on some patterns
first, and check the map against patterns you can index by hand. ``(2, 2)`` compares intensities
on a logarithmic scale, and ``(5, 5)`` compares peak positions only. On simulated patterns of
Aluminium and Silicon, with their intensities randomly changed as dynamical diffraction changes
them, both found the right orientation for 75 to 80% of the patterns, against 25 to 30% for the
default ``(1, 2)``. The reliability index depends on the settings and the data, so compare it
only between maps made the same way.

The map holds, for each pattern:

- *status*: ``OM_INDEXED``, or ``OM_FEW_PEAKS`` or ``OM_FAILED`` when the pattern couldn't be
  indexed, such as a pattern from vacuum.
- *dp* and *rotation*: the best matching database pattern and its in-plane rotation, as
  *indexImage* reports them; *correlation*, *rindex* (the reliability index), *npeaks* and
  *nindexed*.
- *lead*: where the orientation was chosen by the peaks it explains rather than by its score (see
  *near_best* below), how many more peaks it explains than any rival orientation; -1 elsewhere. It
  needs an emaps later than 2.16.0.
- *explained*: the share, 0 to 1, of the intensity of the diffraction peaks found that the
  orientation accounts for. It needs emaps 2.16.0 or later.
- *mirror*: whether the pattern matched the mirror image of its database pattern (see
  `Mirror images and twins`_ below).
- *group*: the group of similar patterns it was indexed with, if they were grouped first (see
  `Grouping similar patterns first`_ below); -1 elsewhere.
- *orientation*: the orientation matrix U, which turns a vector's components in the crystal
  frame into its components in the image frame: x along the image columns, y down the rows and
  z into the image, the way the electrons travel. The crystal frame has x along a, and y in the
  plane of a and b. :py:meth:`~pyemaps.orientmap.OrientationMap.euler_angles` gives the same orientations as
  Bunge Euler angles, and :py:meth:`~pyemaps.orientmap.OrientationMap.beam_indices` the beam
  direction as a zone axis [u v w].

:py:meth:`~pyemaps.orientmap.OrientationMap.ipf_colors` colours each pattern by its beam
direction within the database's orientation region: for a cubic crystal, [001] is red, [011]
green and [111] blue. Patterns that aren't
:py:meth:`~pyemaps.orientmap.OrientationMap.reliable` are black: those with fewer than 4 peaks
indexed, and those whose orientation doesn't stand out, with a reliability index below 5 and no
*lead* of 2 peaks or more.

When several orientations score within 10% of the best, the map takes the one that explains the
most of the peaks found (*near_best*; needs emaps 2.16.0 or later). This matters where a row of
bright spots dominates the pattern, as in Aluminium [012]: every orientation about that row scores
alike, and only the faint spots beside it tell them apart. When the orientation taken isn't the
best-scoring one, its reliability index is 0 and its *lead* decides instead: it's reliable if it
explains at least 2 more peaks than any rival orientation. Where the lead is 0 or 1, check the
pattern by hand, or try ``(2, 2)`` scaling, which weighs the faint spots more.
``omap.reliable(min_lead=None)`` leaves out every orientation chosen this way, and ``near_best=0``
always takes the best score.

The reliability index tells how far the best orientation stands out from the second best, not how
well it fits, so a wrong orientation can pass. ``omap.show('explained')`` shows how much of each
pattern its orientation explains: a low value means bright spots it doesn't account for. For a
scan of large, separate grains, ``omap.show(min_explained=0.7)`` also blackens the patterns with
fewer than 7 peaks indexed whose orientation explains less than 70% of the intensity. Where grains
overlap, that drops right orientations too: part of the pattern's intensity belongs to another
grain, so no single orientation explains all of it.

The camera constant, the pattern center and the peak width
----------------------------------------------------------

*mapOrientation* needs the camera constant *cc*, the pattern center *img_center* and the peak width
*sigma*. Without them, it takes the camera constant from the file's calibration and measures the center
on the scan's average pattern and the width on its diffraction spots, and prints all three:

.. code-block:: python

   omap = scan.mapOrientation(db_file, rmin=10, peak_threshold=0.6, min_snr=3.0)

.. code-block:: none

   mapOrientation: camera constant 29.00 pixels per 1/Å, from the file's calibration; check it on a known crystal, or give cc
   mapOrientation: pattern center (99.92, 99.92), measured on the direct beam in the scan's average pattern
   mapOrientation: sigma 4.0 pixels, for the diffraction spots, 7.0 pixels wide at half their height, measured on 776 spots in 104 of the 144 patterns

If it can't find one of them, it stops and says why. :ref:`scan-calibration` tells how to measure the
camera constant, and what to do when the beam moves across the scan. *omap.params* has the values that
were used.

Grouping similar patterns first
-------------------------------

In a scan of large grains, most patterns are alike. With *group*, the map finds the groups of similar
patterns first, by their correlation, and indexes only the average of each. Every pattern of a group
gets that result:

.. code-block:: python

   omap = scan.mapOrientation(db_file, cc=29.0, sigma=3.0, img_center=(99.9, 99.9),
                              rmin=10, search_box=10.0, peak_threshold=0.6, min_snr=3.0,
                              group=0.5)
   omap.show('group')       # the groups, each in its own colour
   omap.show()

*group* is the correlation a pattern needs to join a group, between 0 and 1. The patterns that no
group takes are indexed one by one. The map then takes seconds instead of minutes, and the averages
are less noisy than single patterns. In the synthetic scan of *al_orientmap.py*, any value from 0.2 to
0.7 kept the four grains apart, and all 144 orientations were within 2 degrees of the truth.

**Check the groups before you trust the map.** If the value is too low, a group joins grains, and the
average of their patterns can still index with a high reliability index: at 0.1, two grains of the
same scan were joined, and one of them, 34 patterns, got the other's orientation, though all of it
counted as reliable.
Noisy patterns correlate less with each other, so they need a lower value than clean ones.

What grouping costs is detail. The patterns of a group all get the same orientation, so bending and
other small changes inside a grain are lost, and a small grain can disappear into a larger one's
group. Leave *group* out to see them. Scans of small, overlapping or weakly scattering grains gain
little from it, since few of their patterns are alike.

The patterns are compared by their spots alone. The mean of each ring around *img_center* is taken
out first, because the direct beam's shoulder and the diffuse background look the same in every
grain. To group the patterns another way, such as by hand, give *group* one integer label per pattern.
Those with a negative label aren't indexed, which leaves out vacuum, for example. The labels that
:py:meth:`~pyemaps.stackimg.StackImage.findSimilar` returns work too (see :doc:`similar`); it compares
the patterns as they are, with their background.

Mirror images and twins
-----------------------

The database covers one region of beam directions, such as the triangle [001], [011], [111] of a
cubic crystal. The crystal's symmetry makes every other direction equivalent to one in that region,
but half of them only through a mirror: their patterns are mirror images of the database's. So each
pattern is matched with the database's patterns and with their mirror images, and *mirror* tells
which kind fitted better. This needs an emaps later than 2.16.0. With an earlier one, the patterns
of that half match a wrong orientation, or the twin described next.

Often two orientations fit a pattern equally well. Turning the crystal 180 degrees about a zone axis
near the beam puts every reflection of that zone where its opposite was, and the two are equally
bright, so the pattern stays the same. For Aluminium near [001] or [011] that turn is one of the
crystal's own symmetries, and the orientation doesn't change. Near [111], [112] or [012] it gives a
different one, the *twin*, and only reflections from other zones can tell the two apart. The map
takes the one that scores higher, and the reliability index doesn't count the twin as a rival. So:

- neighbouring points of one grain can come out as twins of each other, with a large
  misorientation between them that isn't real. When you compare orientations, allow a turn of 180
  degrees about the zone axis nearest the beam;
- the colours hardly change: the beam directions of twins differ by twice the angle between the
  beam and that zone axis.

On simulated gold patterns with counting noise, 2160 of them 0.5 to 3 degrees off a low-index zone
axis and 2160 at random orientations, this is how many of the reliable orientations were within 3
degrees of the true one:

.. list-table::
   :header-rows: 1

   * - Patterns
     - Reliable
     - Right
     - Right, or the twin
   * - near a zone axis
     - 72%
     - 67%
     - more than 99%
   * - random orientations
     - 30%
     - 74%
     - 89%

So away from the zone axes about one reliable orientation in nine is wrong: check a map against
patterns you can index by hand.

.. note::

   pyEMAPS 2.19.0 and earlier gave every orientation turned 180 degrees about the beam, and indices
   of the opposite sign. :py:meth:`OrientationMap.load <pyemaps.orientmap.OrientationMap.load>`
   corrects the orientations of a map saved by one of them, but not the patterns that need a mirror
   image: map the scan again.
