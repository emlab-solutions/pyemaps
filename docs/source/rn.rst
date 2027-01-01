Release Notes
=============

Version 2.20.0 Stable
---------------------

01-01-2027
~~~~~~~~~~

This release corrects the orientations in orientation and phase maps, stops
assuming a camera constant, pattern center and peak width for 4D-STEM data, gives
phase maps new ways to tell phases apart, and adds an experimental assistant that
answers questions by running pyEMAPS. It requires emaps 2.17.0.

**Results change for 4D-STEM indexing, orientation maps and phase maps. Before
you compare with earlier results:**

- Map scans again to get the corrected orientations and the mirror-image matches.
- Generate the pattern databases of crystals that aren't cubic again.
- Check scripts that leave out *cc*, *img_center*, *center* or *sigma*: they now
  use values from the file or measured on the patterns, or stop with an error.

Assistant (experimental)
~~~~~~~~~~~~~~~~~~~~~~~~

- New: ``pyemaps -a`` starts a chat in the terminal with a local language model, one
  that runs on your own computer: your questions, files and results stay there.
  pyEMAPS does the calculations; the model chooses them and explains their results.
  Each calculation is listed as it runs, and the chat is saved as a notebook with the
  code.
- It gives the d-spacings, diffraction patterns, structure factors and Bloch beams
  of the built-in crystals. With a license, it also analyzes 4D-STEM scans, and it
  shows the steps and code for pyEMAPS' 4D-STEM features.
- A language model can make mistakes, so check its answers, for example by running
  the notebook.
- It needs an NVIDIA GPU with 8 GB of memory, 16 GB of RAM, and about 11 GB of free
  disk space for Ollama and the model. Run ``pyemaps -a setup`` first: it checks the
  computer, stops if it has less, and downloads the model. The rest of pyEMAPS works
  without any of this. ``pip install --upgrade "pyemaps[assistant]"`` formats the
  chat; without ``--upgrade``, pip installs nothing if you have an earlier pyEMAPS.
  See :doc:`user_guide/assistant`.

Orientations
~~~~~~~~~~~~

- Orientations were turned 180 degrees about the beam, which is wrong for every
  tilted grain. They're now right.
  :py:meth:`OrientationMap.load <pyemaps.orientmap.OrientationMap.load>` turns the
  orientations of a map saved by an earlier version.
- Each point now gets the exact orientation of the database pattern it matched, which
  was up to a degree off before. Typical errors aren't smaller, though, because the
  matches tend to be tilted slightly too far. On simulated aluminium patterns they
  are about 0.4 degrees within a degree of a zone axis, and 1 to 1.5 degrees at tilts
  of 2 to 3 degrees: up to 0.3 degrees larger than before.
- Patterns are also matched with the mirror images of the database's patterns.
  Half of a crystal's orientations need this: their patterns got a wrong
  orientation before, or none. The new
  :py:class:`~pyemaps.orientmap.OrientationMap` field *mirror* tells which patterns
  matched a mirror image. Indexing takes about 1.6 times as long.
  :doc:`user_guide/stem4d/orientation` explains why two orientations often fit a
  pattern equally well.
- The Miller indices that
  :py:meth:`~pyemaps.stackimg.StackImage.indexImage` prints have the opposite
  signs, to agree with electrons traveling into the image as displayed.
- Where several orientations score almost alike, the map takes the one that
  explains the most peaks. If another one scored slightly higher, the pattern was
  black in the map before, however clear its peaks were. The new field *lead* tells
  how many more peaks the orientation explains than any rival, and
  :py:meth:`OrientationMap.reliable <pyemaps.orientmap.OrientationMap.reliable>`
  accepts a lead of 2 or more. ``reliable(min_lead=None)`` leaves such matches out,
  as before.
- New: :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation` can group similar
  patterns first and index only the average of each group, with ``group=0.5``. One
  scan of large grains took about a fifteenth of the time. Every pattern of a group
  gets the same orientation, and too low a value joins grains, so check the groups
  with ``show('group')``.
- Orientation maps are no longer marked experimental. Their accuracy has been
  measured on simulated scans of cubic crystals, so check a map against patterns you
  can index by hand. Phase maps are still experimental.

Pattern databases of crystals that aren't cubic
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Databases of cubic crystals don't change.

- The patterns that :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` makes now
  cover the region between the *vertices* evenly. Before, each pattern was for
  another beam direction than intended, so part of the region was missing and the
  rest was covered unevenly.
- The colors and color key of orientation maps take the *vertices* as zone axes.
  Earlier databases and saved maps keep the right colors.

Camera constant, pattern center and peak width
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

These three differ from scan to scan: they depend on the microscope, the camera and
the size of the patterns. If you left them out, pyEMAPS used the same values for
every scan: a camera constant of 23.75 pixels per 1/Å, a center at pixel (256, 256)
and a peak width of 2 pixels. Few scans have those values, so the results could be
wrong, and nothing warned you.

Now pyEMAPS takes the values from the file or measures them on the patterns, and
prints the ones it uses. If it can't find one, it stops and tells you which to give.
Values you give are used as before. See :ref:`scan-calibration`.

- **Camera constant:** without *cc*,
  :py:meth:`~pyemaps.stackimg.StackImage.indexImage`,
  :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation` and
  :py:meth:`~pyemaps.stackimg.StackImage.mapPhases` take it from the file's
  calibration. The new
  :py:attr:`StackImage.camera_constant <pyemaps.stackimg.StackImage.camera_constant>`
  gives that value.
- **Pattern center:** without one, these three and the other 4D-STEM functions that
  take a center measure it on the direct beam.
- **Peak width:** without *sigma*, the same three measure the width of the
  diffraction spots.
- To repeat an old index or map, pass
  ``cc=23.75, img_center=(256, 256), sigma=2.0``. To repeat an old
  :py:meth:`~pyemaps.stackimg.StackImage.generateBDF` image, pass
  ``center=(0.0, 0.0)``.

Phase maps (experimental)
~~~~~~~~~~~~~~~~~~~~~~~~~

- New: ``mapPhases(..., orientations=False)`` maps only the phases, without indexing
  the patterns. By default the orientations don't affect the phases, so the phases
  are the same. It took 1.4 s instead of 18 s on the sample notebook's scan. See
  :ref:`phase-only`.
- New: ``mapPhases(..., spacing_score='corrected')`` takes out of each phase's
  spacing score what it would get by chance. This helps where one phase has so many
  reflection spacings that it scores high on every pattern. Maps now show each
  phase's score by chance, and a warning says when the default score can't tell the
  other phases from it. The default score is unchanged.
- New: :py:meth:`PhaseMap.decide <pyemaps.phasemap.PhaseMap.decide>` tries other
  settings on a finished phase map in seconds, without mapping the scan again.

Saved maps
~~~~~~~~~~

- Fixed: orientation and phase maps saved with NumPy numbers among their settings,
  such as a center computed with NumPy, couldn't be loaded. Files already saved this
  way now load too.

Several scans in one session
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- Fixed: when Python deleted a :py:class:`~pyemaps.stackimg.StackImage` that was no
  longer used while another one was being analyzed, the analysis lost its data. This
  happened rarely, mostly in notebooks and long scripts. An orientation or phase map
  could then be missing patterns without an error, and other methods stopped with
  one. If a map has an unexpected block of patterns that failed to index, map the
  scan again.

Version 2.19.0 Stable
---------------------

12-29-2026
~~~~~~~~~~

This release makes Cepstral STEM images straight from a scan, on the processor
or an NVIDIA GPU, speeds up work on large 4D-STEM scans, and gets more
orientations right. It requires emaps 2.16.0. Results change for 4D-STEM
indexing, orientation maps and phase maps, and for scripts that set the mode,
disk size or Bloch settings in the controls without passing them as arguments.
Inputs that must be whole numbers now raise an error when they have decimals.

If you use pyEMAPS on an NVIDIA GPU, update with
``pip install --upgrade "pyemaps[gpu]"``. This also installs NVIDIA's cuFFT, which
Cepstral STEM images need on the GPU; the ``gpu`` extra now takes about 1 GB in
all.

Cepstral STEM images
~~~~~~~~~~~~~~~~~~~~

- New: :py:meth:`~pyemaps.stackimg.StackImage.cepstralImage` sums each pattern's
  cepstrum over one or more rings, or any mask, and returns an image for each,
  without making the cepstra first. With ``fft_size=512`` and ``size=128``, a
  256 x 256 scan of 124 x 124 patterns took 13 s on a 2019 laptop's processor,
  against 30 s for its cepstra alone, and 2 s on its GPU (GeForce GTX 1650).
- Large scans go to the GPU when there is one that emaps can use. Set ``device``
  to choose the processor or the GPU yourself. Like the other 4D-STEM features,
  this one needs a license.

Large 4D-STEM scans
~~~~~~~~~~~~~~~~~~~

The results are the same as before.

- :py:meth:`~pyemaps.stackimg.StackImage.findShifts`, which lines the patterns of
  a scan up with a reference, is up to 70 times faster: a 256 x 256 scan of
  124 x 124 patterns takes 9 seconds instead of over 9 minutes on a 2019 laptop,
  comparing every pixel.
- :py:meth:`~pyemaps.stackimg.StackImage.cepstrum` and
  :py:meth:`~pyemaps.stackimg.StackImage.polarTransform` are 5 to 16 times faster
  when their results are more than 2,147,483,647 values, for example the cepstra
  of more than 32,767 patterns at the default ``size``. They used one processor
  thread for such scans, and now use all of them.

4D-STEM indexing and maps
~~~~~~~~~~~~~~~~~~~~~~~~~

Some patterns were given a wrong orientation with a high reliability index. The
first two changes below apply to
:py:meth:`~pyemaps.stackimg.StackImage.indexImage`,
:py:meth:`~pyemaps.stackimg.StackImage.mapOrientation` and
:py:meth:`~pyemaps.stackimg.StackImage.mapPhases`; ``remove_beam=False`` with
``near_best=0`` indexes as earlier versions did.

- Diffraction spots on the direct beam's shoulder are now found. The peak search
  missed them, and such patterns could match a wrong orientation. It now takes
  the beam's round background out of the pattern first.
- When several orientations score within 10% of the best, the one that explains
  the most peaks is taken, with a reliability index of 0 if another scores
  higher. This corrects patterns dominated by a row of bright spots, such as
  Aluminium [012]. ``near_best`` sets the range.
- :py:meth:`OrientationMap.reliable <pyemaps.orientmap.OrientationMap.reliable>`
  needs at least 4 peaks indexed instead of 3, so a few more patterns are black
  in the map. ``reliable(min_indexed=3)`` gives the earlier selection.
- New: ``explained`` in an orientation map tells how much of the peaks' intensity
  each orientation accounts for, and ``show('explained')`` plots it.
  ``min_explained`` leaves out the patterns below a share you choose.
- The circle that ``rmin`` leaves out of the peak search is centered on the
  pattern. It was half a search kernel off, 5 pixels for ``sigma=3``, toward the
  pattern's top left, so spots just inside it could be kept on one side and spots
  just outside it lost on the other. Results can change when ``rmin`` is close to
  the innermost spots; with the ``rmin=10`` of the samples they don't.

Microscope and simulation controls
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- The simulation methods use the settings in the controls that they also take as
  arguments: ``mode`` and ``dsize`` for
  :py:meth:`~pyemaps.crystals.Crystal.generateDP`, and ``aperture``, ``dsize``,
  ``pix_size``, ``det_size``, ``omega``, ``sampling`` and ``sth`` (the sample
  thickness) for :py:meth:`~pyemaps.crystals.Crystal.generateBloch` and the Bloch
  session methods. An argument comes first, then the value set in the controls,
  then the default. The values in the controls were ignored before. Values a
  simulation recorded in the controls don't carry over to the next run, as
  before.
- A horizontal axis (``xaxis`` in the microscope controls) that isn't
  perpendicular to the zone axis is replaced by one the simulation chooses.
  :py:meth:`~pyemaps.crystals.Crystal.generateDP`,
  :py:meth:`~pyemaps.crystals.Crystal.generateDif`,
  :py:meth:`~pyemaps.crystals.Crystal.beginBloch`,
  :py:meth:`~pyemaps.crystals.Crystal.generateBloch`,
  :py:meth:`~pyemaps.crystals.Crystal.generateStereo` and
  :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` now record that axis in the
  controls and say so in a warning. They kept the axis given, so the panel beside
  a pattern showed an axis it didn't use. The patterns themselves are unchanged.
- :py:meth:`~pyemaps.crystals.Crystal.generateStereo` takes the microscope
  controls as ``em_controls``, as ``generateDP`` does, and uses their zone axis,
  tilt and horizontal axis. :py:func:`~pyemaps.display.showStereo` then shows the
  horizontal axis that was used; the panel in the samples and the notebook showed
  (0 0 0). Stereodiagrams themselves are unchanged.
- :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` uses the horizontal axis set
  in the controls when ``xa`` isn't given. It ignored it before.

Checking inputs
~~~~~~~~~~~~~~~

- Inputs that must be whole numbers raise an error when they have decimals: the
  kinematic intensity scale in the simulation controls, ``cellbox`` in
  :py:meth:`~pyemaps.crystals.Crystal.generateMxtal`, ``zone`` and ``xa`` in
  :py:meth:`~pyemaps.crystals.Crystal.generateStereo`, and ``vertices`` in
  :py:meth:`~pyemaps.crystals.Crystal.generateDPDB`. The decimals were cut off
  without a message before, so a ``cellbox`` of 2.7 filled 2 cells. Whole numbers
  written as decimals, such as 3.0, still work.

Powder diffraction
~~~~~~~~~~~~~~~~~~

- Powder profiles of large unit cells in P1 and P-1 are computed on all the
  processor's cores. On a laptop with 12 threads, a 100 Å cubic cell in P1 takes
  about 2 s with one atom and about 4.5 s with 20 atoms, 4 to 5 times faster than
  with emaps 2.15.0. The profiles are unchanged.

Version 2.18.0 Stable
---------------------

12-22-2026
~~~~~~~~~~

This release corrects powder peak intensities and several calculations in the
engine, and turns inputs and sizes that ended the Python session into errors
that say what to change. It requires emaps 2.15.0. Results change for powder
profiles, for Bloch images with a sample deflection, for absorptive phases from
:py:meth:`~pyemaps.crystals.Crystal.generateCSF`, and for 4D-STEM indexing and
maps with the default ``filter_threshold``. Recalculate any saved results for
those.

Powder diffraction
~~~~~~~~~~~~~~~~~~

emaps 2.15.0 sums the squared structure factors of all the reflections at each
peak's d-spacing, so peaks include their multiplicity. Earlier versions counted
one reflection for every peak, and reflections of one d-spacing that symmetry
doesn't relate all took the first one's structure factor. Relative peak
intensities change for every crystal: with the default settings, Silicon's
{220} peak rises from 64% to 96% of the {111} peak's height, and {311} from 22%
to 62%.

- Each reflection now gets its own structure factor, so large unit cells with
  little symmetry take longer: a 100 Å cubic cell in P1 holding 20 atoms takes
  about 25 s on a laptop, up from 3 s.
- :py:meth:`~pyemaps.crystals.Crystal.generatePowder` raises the new
  :py:class:`~pyemaps.errors.PowderError` when the calculation fails, for
  example when more than 50,000 distinct d-spacings lie within ``smax``, as
  they can for large unit cells. It used to print a line for each further
  reflection and return an all-zero profile.

Large unit cells
~~~~~~~~~~~~~~~~

Kinematic and dynamical diffraction compute at most 50,000 beams.
:ref:`large_cells` describes the limit and what to lower.

- :py:meth:`~pyemaps.crystals.Crystal.generateDif` and
  :py:meth:`~pyemaps.crystals.Crystal.generateDP` could end the Python session
  for a large unit cell, from about 150 Å for a cubic cell with the default
  controls, and smaller cells searched for up to 40 s before failing. With
  emaps 2.15.0 they fail within a few seconds.
- A pattern or Bloch run with more than 50,000 beams fails with an error that
  says so: "This crystal and zone have more than 50,000 beams, the most emaps
  can handle. Lower gmax or the excitation error limits in em_controls, and
  retry". Earlier versions said "failed to generate diffraction patterns" or
  "Error bloch runtime1".
- :py:meth:`~pyemaps.crystals.Crystal.beginBloch` and
  :py:meth:`~pyemaps.crystals.Crystal.generateBloch` take ``sampling`` only as
  a whole number of at least 1, and raise :py:class:`~pyemaps.errors.BlochError`
  when it is too large for the beams in the aperture, from 5,056 for Silicon
  with the defaults. Such a sampling used to crash Python while making the
  images. The memory estimate for Bloch images now includes the sampling's
  grid.

Bloch images and structure factors
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

- A sample deflection, ``defl`` in :py:class:`~pyemaps.emcontrols.EMControl`,
  moved Bloch images 57 times too little, so a deflection below about 0.2
  degrees didn't move them at all. With emaps 2.15.0 they move as kinematic
  patterns do: 0.1 degrees moves Silicon's [001] image 14 pixels at a 200 mm
  camera length with 25 µm pixels.
- If emaps couldn't allocate the memory for Bloch images, it didn't notice and
  wrote to memory it didn't have. The run now stops with a
  :py:class:`~pyemaps.errors.BlochError`.
- :py:meth:`~pyemaps.crystals.Crystal.generateCSF` with ``sftype=4`` and
  ``aptype=1`` (amplitude and phase): a reflection with no absorptive
  amplitude kept the absorptive phase of the reflection before it. It now gets
  0 or 180 degrees, as the elastic phase does.

4D-STEM indexing
~~~~~~~~~~~~~~~~

``filter_threshold`` picks which database patterns
:py:meth:`~pyemaps.stackimg.StackImage.indexImage`,
:py:meth:`~pyemaps.stackimg.StackImage.mapOrientation` and
:py:meth:`~pyemaps.stackimg.StackImage.mapPhases` match.

- 0 now matches every pattern, as documented, and is the default; it was 0.2.
  Earlier versions took 0 as a radial-correlation cutoff of 0.1. Patterns of
  the database's own crystal index as before, since all its patterns pass both
  cutoffs; other patterns may now match a pattern the cutoff left out.
- A count larger than the database now matches every pattern. It used to fail
  every pattern with "Error: unknown error occurred".
- A cutoff below every pattern's correlation read before the start of an
  internal list in emaps. It no longer does.

Checking inputs
~~~~~~~~~~~~~~~

Some inputs ended the Python session at once, with no exception, so a Jupyter
kernel died and a script stopped. pyEMAPS now checks them first and raises an
error that says what to change:

- A cell length of 0, or an angle of 0 or 180 degrees:
  :py:class:`~pyemaps.errors.CellValueError`. A negative length, which used to
  run, raises it too. A flat cell, such as angles of 60, 60 and 120 degrees:
  :py:class:`~pyemaps.errors.CellDataError`.
- :py:meth:`~pyemaps.crystals.Crystal.generateMxtal` raises
  :py:class:`~pyemaps.errors.MxtalError` for a singular ``trMatrix``, or one
  whose determinant is below 1e-7; a new cell over 1e7 Å³; an x or z direction
  of (0, 0, 0); and parallel x and z directions, which returned every atom
  position as NaN. With emaps 2.15.0, a ``trMatrix`` with large, skewed
  elements, which crashed Python, raises it too: emaps refuses it as too many
  atoms.

Other fixes
~~~~~~~~~~~

- :py:meth:`~pyemaps.crystals.Crystal.generateDPDB`: a database file name of
  253 to 256 characters lost the end of its ``.bin`` extension.

Documentation and citation
~~~~~~~~~~~~~~~~~~~~~~~~~~

- :ref:`large_cells` in the kinematic diffraction guide gives the 50,000-beam
  limit, how many beams some cells need, and what to lower.
- The 4D-STEM test scan, *adftest900.im3*, is of a nanocrystalline gold film,
  and the guides, samples and notebooks now say so.
- Each release's Zenodo record now names EMLab Solutions Inc. as its author,
  links the documentation and the papers that describe pyEMAPS, and leaves out
  the test data.

Version 2.17.0 Stable
---------------------

12-18-2026
~~~~~~~~~~

This release checks CIF files as it reads them and identifies their space group
exactly. It requires emaps 2.14.0, which corrects errors in the engine's space
group, scattering factor and absorption tables. Results change for CIF files
with dummy sites or a misidentified space group setting, for crystals in seven
space group settings, for crystals with the elements and ions listed under
"Scattering factors", and, in calculations that include absorption, for
crystals with lead or with atoms whose Debye-Waller factor B is above 2 Å².
Recalculate any saved results for those. Some CIF files that loaded before now
stop with an error that says what to change.

Reading CIF files
~~~~~~~~~~~~~~~~~

The CIF reader now checks the data before a simulation uses them. A value it
can't use as written stops the import, with an error that names the file, data
block, site, data name, value and line, and says what to change. Earlier
versions turned many such values into plausible numbers. Where pyEMAPS assumes
something, it now warns, with a ``PyemapsWarning``. :doc:`user_guide/crystals/cif`
describes what is read and checked. Results change for CIF files with dummy
sites, which earlier versions simulated as atoms.

- Numbers are read whole. ``1/2``, ``0.5junk``, ``NaN``, ``par`` and ``1e999``
  are errors; earlier versions read them as 1, 0.5, 0, 0 and infinity. A
  quoted number, such as ``'0.5'``, is text in CIF and an error too. So is an
  unknown (``?``) or inapplicable (``.``) value that the simulation needs, such
  as a coordinate or an occupancy, which earlier versions read as 0.
- Every column of the site table needs one value for each site. A short
  coordinate column used to pass.
- Dummy sites (``_atom_site_calc_flag dum``) are left out, with a warning.
  Earlier versions put an atom at their meaningless coordinates.
- An element pyEMAPS doesn't know is an error. Earlier versions left the atom
  out, with only a printed message.
- Occupancies must be from 0 to 1. None is clamped or rescaled, even within its
  standard uncertainty, as in ``1.01(2)``. Sites at one position, including a
  site listed again as a symmetry copy, add up to at most 1. Without an
  occupancy column, every site is still fully occupied, now with a warning.
- A file without any displacement parameters still gets B = 0.05 Å² for
  every site, now with a warning. A site's ``_atom_site_adp_type`` must agree
  with its data. A tensor row whose label isn't in the site table is still
  ignored, now with a warning instead of a printed message.
- Every data name pyEMAPS reads can be written in its DDLm spelling, such as
  ``_atom_site.occupancy``. Earlier versions ignored DDLm names: a DDLm
  occupancy gave 1. Two names of one item must give the same value.
- The cell must exist, each site needs its own label, every symmetry operator
  must be one, and the space group number must be from 1 to 230.
- The space group setting is identified exactly. A file's symmetry operators
  must be exactly those of one of pyEMAPS' settings, centring translations
  included; earlier versions took the first setting whose operators were among
  them, so a file in I 2/m, such as COD 1010188, loaded as C 2/m. A file with
  operators but no space group number now loads. Without operators, a
  Hermann-Mauguin symbol must be one of pyEMAPS' own short symbols, such as
  ``P 21/c``: symbols such as ``P 3`` and ``I -4`` crashed, and the full
  symbol ``P 1 21/c 1`` gave P 1. Errors name the settings found, and the
  space group whose operators a file lists.
- The reader follows more of the CIF 1.1 and 2.0 syntax: unique data block
  names, the line and name length limits, CIF 2.0's UTF-8 encoding, text
  prefixes, line folding and byte-order mark, and the characters an unquoted
  value can't start with.

Space groups
~~~~~~~~~~~~

emaps 2.14.0 corrects seven entries in its space group table. Each error
affected every crystal in that setting:

- **F d -3 c** (No. 228), both origin choices: any calculation with such a
  crystal ended the Python session, without an error message.
- **F -4 3 c** (No. 219): the F centring was missing, so a crystal had a
  quarter of its atoms and the reflections of P -4 3 n.
- **P 31** (No. 144): the table held the symmetry operators of P 32, so a
  crystal was simulated as its mirror image, which dynamical diffraction can
  tell apart.
- **P 42/n** (No. 86) and **P n -3 n** (No. 222), origin choice 1: one
  symmetry operator was wrong, which put some atoms in the wrong places.
- **P c c a** (No. 54) and **P 4 b m** (No. 100) were spelled ``P c c A`` and
  ``P 4 b n``.

No built-in crystal uses these settings.

Scattering factors
~~~~~~~~~~~~~~~~~~

emaps 2.14.0 corrects its table of X-ray scattering factors, from the
International Tables for Crystallography, Vol. C, Table 6.1.1.4. The electron
structure factors and the crystal potentials are calculated from it too, so
they change with it.

- Americium, curium and berkelium used the next element's scattering factors,
  and a crystal with californium didn't load.
- V3+ was missing, and pyEMAPS loads an ion the table doesn't list as its
  neutral atom, so CIF files with V3+ were calculated with neutral vanadium,
  without a warning. They now use V3+.
- A typo made the electron scattering factor of Si4+ up to 16% too low near
  sin θ/λ = 0.4 Å⁻¹, and another made iridium's up to 4% too high at low
  angles.
- The printed table has two misprints, for Bi5+ and Ru4+. They are now
  corrected as other tabulations correct them: Bi5+'s scattering factor
  became negative at high angles.
- Six other entries had typos smaller than 0.001.
- ``CVAL`` (valence carbon) gave no electron structure factors. It does now.

Absorption
~~~~~~~~~~

emaps calculates the absorptive part of the crystal potential from Bird and
King's tables, which end at a Debye-Waller factor of B = 2 Å². For atoms with a
larger B (U above about 0.025 Å²), earlier versions calculated it wrongly: too
high at low angles, too low at higher angles, and zero beyond
sin θ/λ = √(6/B) Å⁻¹. Such an atom now gets the absorption of B = 2 Å², with its
own Debye-Waller factor applied, as every other atom does.

Lead's table also had a typo. Correcting it changes lead's absorption by at
most 0.5% at room-temperature B (1 to 2 Å²). Only for B below about 0.3 to
0.7 Å² does it change by about 2%, and up to 9% near sin θ/λ = 4 Å⁻¹.

Both corrections change only calculations that include absorption: Bloch and
LACBED images, scattering matrices,
:py:meth:`~pyemaps.crystals.Crystal.generateCSF` with ``sftype=4``, and
:py:meth:`~pyemaps.crystals.Crystal.generatePowder` with ``absp=1``. Kinematic
diffraction, X-ray and elastic structure factors, and crystal potentials don't
change. Among the built-in crystals, Bloch images change by up to 0.6% of the
peak for Pentacene, 0.4% for LeadZirconateTitanate and less for BiMnO3.

BariumTitanate_Tetra changes most, by up to 70%: its barium has B = 15.5 Å²
(U = 0.196 Å²), as in its source, an X-ray powder refinement by Xiao, Jin and
Wang (2008), `COD 9014668 <https://www.crystallography.net/cod/9014668.html>`_.
Its file now names that source and lists room-temperature refinements in COD,
where barium's U is about 0.006 to 0.007 Å². Load one of those instead if they
suit your sample better.

Citing pyEMAPS
~~~~~~~~~~~~~~

The repository now has a ``CITATION.cff`` file, which GitHub shows as "Cite
this repository", with the citation in APA and BibTeX formats.

Version 2.16.0 Stable
---------------------

12-16-2026
~~~~~~~~~~

This release corrects the crystal data that reach the simulations, and several
calculations. It requires emaps 2.13.0. Results change for crystals with partial
or zero site occupancies, for anisotropic displacements given as ``bij``, for the
structure factor lists of hexagonal and trigonal crystals, and for powder
profiles. Recalculate any saved results for those.

Site occupancy
~~~~~~~~~~~~~~

The simulations now use each site's occupancy. Earlier versions computed every
site as fully occupied, whatever the crystal gave, so the results for crystals
with partial or zero occupancies change: for example the Li2MnO3, limno2,
LeadZirconateTitanate and SiAlONa built-ins, and CIF files with partial
occupancies.

The XTL reader now checks each atom against the header. A missing ``occ``
setting and ``occ = 1`` both mean full occupancy. In either case, omit the
occupancy column or supply 1.0.

If an older file contains any fractional or zero occupancies, add
``occ = par`` after ``dw``, as in ``crystal SiAlONa: dw = iso occ = par``.
Supply a finite value from 0.0 through 1.0 at the end of every atom row.
The reader reports the file and line for invalid declarations or site values.
The Li2MnO3, limno2 and LeadZirconateTitanate built-ins and both copies of
SiAlONa (the dynamic sample and the stress test fixture) now declare their
existing site occupancies explicitly.

Thermal displacement parameters
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Diffraction and probe simulations now use the same
`CIF displacement conventions <https://it.iucr.org/Gb/ch4o2v0001/Iatom_site_aniso.u_11.html>`_.
In Python, ``DW.bij`` and ``DW.uij`` store B and U in Å², with Bᵢⱼ = 8π² Uᵢⱼ.
Earlier diffraction calculations treated both tensors as U, while the probe
calculation interpreted ``DW.bij`` as dimensionless β. Recheck results obtained
with ``bij``, particularly high-angle reflections.

When reading CIFs, sites without a tensor retain their isotropic displacement
even if the two tables use different units. In an oblique cell, the
`reciprocal angles <https://it.iucr.org/Gb/ch4o2v0001/Icell.convert_uiso_to_uij.html>`_
determine the cross terms of an isotropic displacement in the CIF basis.
The reader matches tensors by unique site label. If a site has both a
tensor and an equivalent isotropic value, the tensor takes precedence.
If the entire file omits displacement data, the default remains
B = 0.05 Å². Otherwise every site needs a displacement value. A file that
gives a site's displacement as unknown (``?``) or inapplicable (``.``), for
example on a dummy site, now raises an import error. Earlier versions loaded
it with 0 or 0.05 for that site.

Supply all six tensor components in a CIF. The reader still accepts three
diagonal columns alone and warns that it assumes zero cross terms. Missing
components in a partially filled tensor, non-finite values, duplicate labels
and inconsistent B and U representations now raise an import error. When
multiple units are present in a loop, leave the entire unused set of columns
empty for that site using CIF ``.`` markers.

Check the source units before using an older XTL file.

- In the original XTL format, ``dw = bij`` means dimensionless β. The reader
  accepts ``dw = beta`` as a synonym. On import it stores the corresponding
  CIF Bᵢⱼ = 4βᵢⱼ / (aᵢ* aⱼ*) in Python, with reciprocal lengths in Å⁻¹.
- Use ``dw = uij`` for U in Å². If an XTL file contains CIF B in Å²,
  divide the six components by 8π² and use ``dw = uij``. Keep the occupancy
  column unchanged. XTL displacement values must be finite.
- For direct calls to ``emaps.dif.loadcrystal`` in emaps 2.13.0, ``ndw=2``
  copies dimensionless β unchanged. Use ``ndw=3`` for U in Å², which is what
  pyEMAPS sends. Site occupancies are now used by default; ``nocc=1`` still
  forces full occupancy.

Two built-in structures used mixed displacement conventions. Reload these
crystals from the updated library and recalculate any saved simulations.
Changing the header alone cannot repair older copies.

- **Pentacene** now uses the 293 K structure of
  `Mattheus et al. (2001) <https://doi.org/10.1107/S010827010100703X>`_
  (`COD 2012157 <https://www.crystallography.net/cod/2012157.html>`_).
  Inversion symmetry (``spg 2 1``) generates 44 carbon and 28 hydrogen atoms
  per cell from 36 independent sites. Carbon uses the reported U tensors.
  Hydrogen retains the reported isotropic U in the triclinic basis.
- **LeadZirconateTitanate** uses the room-temperature monoclinic displacement
  parameters from the Frantti *Cm* column and footnote d of
  `Cox et al. (2005), Table V <https://doi.org/10.1103/PhysRevB.71.134110>`_.
  These values use the precision published in that table. The original
  cell, coordinates and site occupancies are unchanged.

Structure factors of hexagonal and trigonal crystals
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

:py:meth:`~pyemaps.crystals.Crystal.generateCSF` lists one reflection from each
family of symmetry-equivalent reflections. For hexagonal and trigonal crystals on
hexagonal axes, earlier versions built some families wrongly: they listed some
families twice and, as ``smax`` grew, left out others entirely. For zinc, the
{1 0 0} and {1 0 1} families disappeared at ``smax = 0.6``. Each family now
appears exactly once. The structure factor of each listed reflection is
unchanged. Other crystal systems, and rhombohedral crystals on rhombohedral
axes, were not affected.

Angles between vectors
~~~~~~~~~~~~~~~~~~~~~~

:py:meth:`~pyemaps.crystals.Crystal.angle` returned wrong angles or NaN, for
example 90° for two parallel vectors and NaN for [100] and [110] in silicon.
It now returns the correct angle in real and reciprocal space for any cell.

Editing a crystal after a calculation
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Editing a crystal after using it, such as ``si.cell.a = 6.0`` or
``si.atoms[0].loc[-1] = 0.5``, had no effect on later calculations until
:py:meth:`~pyemaps.crystals.Crystal.unload` was called. A crystal now loads
again whenever its cell, atoms, thermal factor type or space group has changed,
whether it was replaced or changed in place. An unchanged crystal still isn't
reloaded. A Bloch session uses the crystal as it was at
:py:meth:`~pyemaps.crystals.Crystal.beginBloch`.

Powder diffraction
~~~~~~~~~~~~~~~~~~

- Invalid inputs to :py:meth:`~pyemaps.crystals.Crystal.generatePowder` now
  raise ``ValueError``. A zero peak width (``gamma``) used to end the Python
  process with exit status 0. ``kv``, ``t2max``, ``smax`` and ``gamma`` must be
  positive, ``eta`` between 0 and 1, and with ``bg``, ``bgamma`` and
  ``bmfact`` positive.
- The profile's 1,000 scattering angles now run from 0 to ``t2max`` inclusive.
  They used to start one step above 0 and end one step past ``t2max``. The
  profile is the same curve, sampled one step lower.

Saved LACBED images
~~~~~~~~~~~~~~~~~~~

A LACBED image stack saved with ``bSave=True`` gave the number of thicknesses
as its image count, although it holds one image per beam and thickness, so a
program that trusted the header read only the first images. The header now
gives the number of images saved. A stack with more than 65,535 images raises
``BlochError`` instead of being saved.

Version 2.15.0 Stable
---------------------

12-11-2026
~~~~~~~~~~

New
~~~

- More 4D-STEM scan analysis, licensed and computed in emaps 2.12.0 on all the processor's cores, with results that don't depend on the number of cores. Each has a page in the User Guide and a sample, and the notebooks :doc:`stem4d_analysis.ipynb <notebooks/stem4d_analysis>` and :doc:`stem4d_analysis2.ipynb <notebooks/stem4d_analysis2>` run them step by step, most of them on the 4D-STEM test scan:

  - Centering, to undo the descan: :py:meth:`~pyemaps.stackimg.StackImage.findBeamCenters` finds the central beam in each pattern, :py:meth:`~pyemaps.stackimg.StackImage.findShifts` the shift that lines each pattern up with a reference, for a saturated beam, :py:meth:`~pyemaps.stackimg.StackImage.shiftPatterns` moves each pattern by its own shift, and :py:meth:`~pyemaps.stackimg.StackImage.centerPatterns` does both. See :doc:`user_guide/stem4d/centering`.
  - Neighbor averages: :py:meth:`~pyemaps.stackimg.StackImage.averageNeighbors` replaces each pattern by the mean of a square of the scan around it, for less noise.
  - Ring fits and distortion correction: :py:func:`~pyemaps.stackimg.fit_rings` and :py:meth:`~pyemaps.stackimg.StackImage.fitRings` fit a pattern's rings, or the scan's mean pattern's, for the center and the lenses' elliptical and 3-fold distortion, returned as a :py:class:`~pyemaps.stackimg.RingFit`. :py:func:`~pyemaps.stackimg.radial_profile` and :py:meth:`~pyemaps.stackimg.StackImage.radialProfiles` give radial profiles, corrected for that distortion. See :doc:`user_guide/stem4d/rings` and the sample *ring_fit.py*.
  - Fluctuation electron microscopy: :py:meth:`~pyemaps.stackimg.StackImage.fluctuationSpectra`, :py:meth:`~pyemaps.stackimg.StackImage.fluctuationSpectrum` and :py:meth:`~pyemaps.stackimg.StackImage.fluctuationImage` give the normalized variance of the rings, pattern by pattern, over the scan, or mapped across it. See :doc:`user_guide/stem4d/fem` and the sample *fem.py*.
  - Where an image's contrast comes from: :py:meth:`~pyemaps.stackimg.StackImage.pixelCorrelation` correlates an image of the scan, such as a dark-field or fluctuation image, with each detector pixel, which lights up the reflections that make it.
  - Strain maps: :py:meth:`~pyemaps.stackimg.StackImage.findDiskPositions` finds diffracted disks in every pattern, and :py:meth:`~pyemaps.stackimg.StackImage.gVectorMaps` maps the vector g between two of them, its length and its angle, for strain and lattice rotation. See :doc:`user_guide/stem4d/strain` and the sample *strain_map.py*, which makes its own scan.
  - Cepstral STEM: :py:meth:`~pyemaps.stackimg.StackImage.cepstrum` gives each pattern's power or differential cepstrum, or its Patterson function, and :py:meth:`~pyemaps.stackimg.StackImage.from_array` makes a scan of them, or of any NumPy stack, so the virtual detectors make Cepstral STEM images. See :doc:`user_guide/stem4d/cepstral` and the sample *cepstral_stem.py*.
  - Pattern symmetry: :py:func:`~pyemaps.stackimg.pattern_symmetry` scores how symmetric a pattern is under rotations and mirrors, :py:func:`~pyemaps.stackimg.symmetry_center` finds the center about which it's most symmetric, and :py:meth:`~pyemaps.stackimg.StackImage.symmetryMaps` and :py:meth:`~pyemaps.stackimg.StackImage.symmetryCenters` do the same across a scan. See :doc:`user_guide/stem4d/symmetry` and the sample *symmetry_map.py*, which simulates a scan of a bent silicon crystal by the Bloch-wave method.
  - Principal component analysis: :py:meth:`~pyemaps.stackimg.StackImage.pca` finds a scan's principal components and their score maps, exactly for up to 2048 patterns or by a randomized method for any number, optionally scaled for counting noise. The :py:class:`~pyemaps.stackimg.PCAResult` rebuilds patterns from the first few components, with much of their noise left out. Computed with Intel MKL. See :doc:`user_guide/stem4d/pca` and the sample *pca_map.py*.

Changes
~~~~~~~

- With emaps 2.12.0, 4D-STEM scans are held in memory. Before, every scan pyEMAPS read or made was written to a temporary file and read back for each analysis. A scan now goes to a temporary file only when it would take more than a quarter of the memory free; ``in_memory`` in :py:meth:`~pyemaps.stackimg.StackImage.from_file` and :py:meth:`~pyemaps.stackimg.StackImage.from_array` forces either choice. A run of analyses on the same scan loads it into emaps once. On the 4D-STEM test scan, 900 patterns of 512 x 512, reading it takes 1.4 s instead of 2.1, :py:meth:`~pyemaps.stackimg.StackImage.shiftPatterns` 1.1 s instead of 4.6, :py:meth:`~pyemaps.stackimg.StackImage.averageNeighbors` 0.4 s instead of 7, and the quick analyses about half as long; the 4D-STEM samples run about twice as fast.
- With emaps 2.12.0, a 4D-STEM scan can hold up to 1,048,576 patterns, a 1024 x 1024 scan; the limit was 5000. A scan too large for memory goes to a memory-mapped temporary file, removed with its image. :doc:`user_guide/stem4d/data` gives the limit and the memory a scan takes.

Fixes
~~~~~

- ``.im3`` files of 32,768 to 65,535 patterns can be read and written. Before, they were refused: the 16-bit pattern count in their header was read as a signed number.
- With emaps 2.12.0, 4D-STEM image files over 2 GB are read correctly. Before, reading a pattern stored past the first 2 GB of the file failed with "Error reading selected layer of image", and reading a whole stack that large could fail: emaps worked out its size and offsets in 32 bits.
- With emaps 2.12.0, Bloch images saved to a file (*bSave*) are written correctly when the stack has more than 2\ :sup:`31` pixels. Before, each thickness's image was placed by a 32-bit offset that wrapped around.

- Requires ``emaps >= 2.12.0``.

Version 2.14.0 Stable
---------------------

12-09-2026
~~~~~~~~~~

New
~~~

- Plot windows fit the screen. Every pyEMAPS window opens at 80% of the screen's height, keeping its shape, centred, with the pyEMAPS icon and a title that says what it shows, such as "pyEMAPS - Dynamic Diffraction". :py:func:`~pyemaps.display.set_window_size` changes the share. :py:func:`~pyemaps.display.fit_window` does the same for your own matplotlib figures; a figure larger than its window is shown smaller, as it's laid out, so its text doesn't overlap or get cut off.
- One image at a time: :py:func:`~pyemaps.display.showDif`, :py:func:`~pyemaps.display.showBloch` and :py:func:`~pyemaps.display.showStereo` keep every image of a run in one window. The left and right arrow keys, or a slider under the plot, step through them. Before, the images played through once and only the last stayed on screen. With *bSave*, each image is saved as its own numbered file.
- A controls panel beside the plots lists every microscope and simulation control, with its unit, and shows the ones changed from their defaults in bold. The **i** key, or the "Hide controls" button at the window's top right, hides or shows it. In a table, the panel shows the controls the plots share, and each plot's caption says what sets it apart; a table's title names what its plots vary, such as "Silicon · tilt (x, y) series".
- Plot titles say what each image is, for example "Silicon · beam (2 0 0) (4 of 21)" for a LACBED image. LACBED images carry their beam's Miller indices in :py:attr:`~pyemaps.ddiffs.BlochImgs.beams`.
- A window that closes by itself (*bClose*) says "Click to keep this window open". A click, an arrow key or the slider keeps it open, on the image chosen, until you close it. That includes :py:func:`~pyemaps.display.plot2Powder`.
- In tables, Miller indices that would overlap or be cut off are left out, and a note says so. Point at a spot to see its index.
- :py:func:`~pyemaps.fileutils.sample_data` finds the 4D-STEM sample's image, *adftest900.im3* (472 MB, on Zenodo), and asks before downloading it, once, into :py:func:`~pyemaps.fileutils.sample_data_folder`. The *adf.py* sample and the *adf.ipynb* notebook share that copy. Before, *adf.py* failed without saying how to get the image, and the notebook downloaded its own copy without asking.

Changes
~~~~~~~

- **The samples are in a folder for each feature**: *kinematic*, *dynamic*, *stereo*, *crystal*, *imaging* and *stem4d*, each with the data files its samples read, and a *README.md* lists them. Their module paths change with them, so scripts and notebooks that import a sample need the new path, for example ``from pyemaps.samples.dynamic.si_bloch import generate_bloch_images`` instead of ``from pyemaps.samples.si_bloch import ...``. ``pyemaps -s`` is unchanged. See :doc:`examples`.
- ``pyemaps -cp`` copies the samples into the same folders. It asks before replacing a file you have changed (yes by default), and says how to run a sample.
- *si_dif.py* and *si_bloch.py* say what each window shows before it opens.
- pyEMAPS' warnings have their own category, ``pyemaps.PyemapsWarning``, a kind of ``UserWarning``. They print as ``User Warning: <message>``, without the file name and source line inside pyEMAPS that Python added. Filters on ``UserWarning`` still catch them.
- Without an NVIDIA driver, the GPU's status reads "no NVIDIA GPU and no GPU acceleration". The GPU samples say where each run ran, and why when it wasn't the GPU.

Fixes
~~~~~

- With emaps 2.11.0, the time a Bloch run will take is estimated from a sampling point solved the way the images solve theirs: alone on one thread, and, when the decision depends on it, one copy on each thread at once. Before, one point solved on all threads was scaled by a fixed factor, which on a 24-thread desktop made the estimate 2 to 5 times too long. That decides when ``device='auto'`` uses the GPU and when the long-run warning appears; a warning the estimate already settles gives a range, such as "1 to 5 minutes". With an earlier emaps, the estimate keeps the fastest of up to three timings of the old kind.

- Requires ``emaps >= 2.11.0``.

Version 2.13.1 Stable
---------------------

12-06-2026
~~~~~~~~~~

Fixes
~~~~~

- pyEMAPS' page on PyPI shows the description as it's written. Before, every line of it was a paragraph of its own, and the links and pictures were one per line.

Changes
~~~~~~~

- PyPI lists EMLab Solutions, Inc. as pyEMAPS' maintainer, Education among its intended audiences and 4D-STEM among its keywords. The description has the pyEMAPS icon beside its title.

- Requires ``emaps >= 2.10.0``, as 2.13.0 did.

Version 2.13.0 Stable
---------------------

12-06-2026
~~~~~~~~~~

New
~~~

- Two samples show what the GPU does for Bloch images: *sialona_gpu.py* (SiAlONa, an inorganic crystal, with its *SiAlONa.xtl* file) and *paracetamol_gpu.py* (paracetamol form II). Each runs on the GPU when it can, says where and how long, and shows the images; ``--device cpu`` runs it on the CPU for comparison. On a 2019 laptop with a GeForce GTX 1650, SiAlONa took 3.6 seconds instead of 25 on the CPU, and paracetamol 11 seconds instead of 96. See :doc:`examples`.
- With emaps 2.10.0, a license is shared by every user account on the computer. It's kept in ``C:\ProgramData\EMLabSolutionsInc\pyEMAPS\license``, which every user can read and update: activate it once, from any account. A license activated with an earlier version is copied there the first time pyEMAPS runs, with nothing to do. ``pyemaps -l info`` names the license file. See :ref:`License Activation`.

Changes
~~~~~~~

- ``pyemaps --device`` says what to do when only NVIDIA's libraries are missing: "To use it for Bloch images, update pyEMAPS with NVIDIA's CUDA libraries: pip install --upgrade "pyemaps[gpu]"".
- :py:class:`~pyemaps.probe.Probe` warns when the sampling has a prime factor above 70, which makes the probe, the Ronchigram, the CTF and the images several times slower, and suggests nearby fast samplings, such as 1000 or 1024 for 1018.
- The trial's length is set by the license server and may change, so the messages and the documentation say "free trial" without a length. With emaps 2.10.0, ``pyemaps -l trial`` says how many days the trial lasts when it starts, and ``pyemaps -l info`` how many are left.
- License messages, with emaps 2.10.0:

  - ``pyemaps -l trial`` no longer reports a trial that has started as failed.
  - From a second user account, or after the license file was removed, ``pyemaps -l trial`` says the computer has already used its free trial, instead of failing with an error.
  - ``pyemaps -l info`` says when a trial has ended and the computer can start a new one.
  - After an offline activation, the success message says the license was activated offline, and the request and response files are deleted from the desktop.

Fixes
~~~~~

- With emaps 2.10.0, ``pyemaps -l trial`` starts the trial the license server grants even when the computer's earlier trial was deleted on the server. Before, it failed with "License with the provided license_key not found".

Improvements
~~~~~~~~~~~~

- From emaps 2.10.0: the probe module's Fourier transforms are about 3 times faster for samplings of 2048 and more, with the same results. A 2048 probe with Cc takes 1.6 seconds instead of 2.9, and the Ronchigram, HREM, STEM and MTF are 1.65 to 2.3 times faster at 2048 and 4096.
- emaps 2.10.0 is published with PyPI's provenance attestations, as pyEMAPS is: each wheel's record on PyPI shows that it was built and uploaded by EMLab's release workflow.

- Requires ``emaps >= 2.10.0``.

Version 2.12.0 Stable
---------------------

12-03-2026
~~~~~~~~~~

New
~~~

- Bloch images on NVIDIA GPUs, with emaps 2.9.0. :py:meth:`~pyemaps.crystals.Crystal.generateBloch` and :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` have a new *device* argument. With ``'auto'``, the default, a run with 400 or more strong beams that would take 2 seconds or more on the CPU is made on the GPU, and the rest on the CPU; ``'gpu'`` and ``'cpu'`` choose the device. On an RTX 5070 Ti, paracetamol form II (about 1,300 strong beams at each of 197 sampling points) took 1.7 seconds instead of 13 on a 24-thread CPU, and on a 2019 laptop with a GeForce GTX 1650, 8.8 seconds instead of 93 on its 12 CPU threads. The GPU's images agree with the CPU's to within 1e-5 of the brightest pixel, and a repeat run gives the same images. See :ref:`bloch_gpu`.
- The GPU needs the new ``gpu`` extra, NVIDIA's libraries (about 650 MB): ``pip install "pyemaps[gpu]"``. It works with NVIDIA GPUs from 2018 on (GTX 16 or RTX 20 series and newer) and NVIDIA driver 580 or newer. See :ref:`install_gpu`.
- ``pyemaps --device`` (``-d``) and :py:func:`~pyemaps.gpu.gpu_info` say whether Bloch images can use the computer's GPU, and if not, why. They work before the extra is installed, so you can check first.
- The images record where they were made: :py:attr:`~pyemaps.ddiffs.BlochImgs.device`, :py:attr:`~pyemaps.ddiffs.BlochImgs.gpu_name` and :py:attr:`~pyemaps.ddiffs.BlochImgs.device_note`. If the GPU stops partway, the CPU makes the rest and a warning says so.

Changes
~~~~~~~

- Bloch runs with fewer than 400 strong beams, or that the CPU makes in under 2 seconds, stay on the CPU and give the same images as before. That includes every run at the default settings. ``device='cpu'`` keeps every run on the CPU.
- The warning before long Bloch runs gives the GPU's time when the GPU makes the images. On the CPU, it says what would let the GPU make them, such as a newer driver or the ``gpu`` extra.

- Requires ``emaps >= 2.9.0``.

Version 2.11.0 Stable
---------------------

12-01-2026
~~~~~~~~~~

New
~~~

- Bloch simulations of crystals with large unit cells are several times faster with emaps 2.8.0. Paracetamol form II at [001], 747 strong beams at each of 197 sampling points, takes under a minute instead of about 5 with emaps 2.7.0. Sampling points with many strong beams are propagated through the sample thicknesses with a Chebyshev expansion instead of being diagonalized; their images change by less than 0.03% of the peak intensity. Small crystals give the same images as before, or, when a thin sample makes propagation the cheaper choice, images within a few thousandths of a percent of them. See "Large crystals: memory and time" in :doc:`user_guide/dynamic`.
- The documentation says clearly what's free and what's licensed: a new :doc:`free_and_licensed` page, in the top navigation, lists the core features, which need no license, and the advanced features (4D-STEM analysis, diffraction pattern databases and multislice), which you can try free for 7 days with ``pyemaps -l trial``. The landing page, Getting Started, the examples and every advanced feature's page link to it.

Changes
~~~~~~~

- :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` estimates follow how emaps 2.8.0 solves the images. Its timing point is solved the way the images will be. Its memory estimate is measured: about 24 × N\ :sup:`2` bytes per thread for a propagated sampling point and 32 × N\ :sup:`2` for one solved as an eigenproblem, plus 16 KB per strong beam and 64 to 80 MB for the math library. The old estimate, 48 × N\ :sup:`2`, was 3 to 6 times too low. The warnings now count "strong beams".
- :py:meth:`~pyemaps.crystals.Crystal.generateMxtal` keeps a structure's shape when its x and z directions aren't perpendicular, as with the default axes (a and c) of monoclinic and triclinic cells. Before emaps 2.8.0 it sheared such structures, which distorted bond lengths: glycine's C–O bonds came out at 1.18 and 1.55 Å instead of 1.26 Å.
- Clearer messages when an advanced feature can't run for want of a license, the same for multislice, :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` and the 4D-STEM features. Without a license, they say how to start the free 7-day trial. With emaps 2.8.0, when a trial has ended, they say so in every session, and how to get a license, instead of suggesting another trial. ``pyemaps -l trial``, ``pyemaps -l <token>`` and ``pyemaps -l info`` explain in plain words a trial already used on the computer, a missing internet connection, a token that isn't found and a trial that has ended. The core features keep working without a license.

Improvements
~~~~~~~~~~~~

- From emaps 2.8.0:

  - The strong beams of each Bloch sampling point are selected in one pass. For paracetamol form II, a session now starts in under a second instead of about a minute, with the same beams.
  - A Bloch session prepares its sampling points in parallel.
  - Bloch simulations use less memory: each sampling point's eigenproblem arrays fit its own number of strong beams. The arrays :py:meth:`~pyemaps.crystals.Crystal.getSCMatrix` reads are created only when it is called, and :py:meth:`~pyemaps.crystals.Crystal.endBloch` frees them.

- Requires ``emaps >= 2.8.0``.

Version 2.10.0 Stable
---------------------

11-30-2026
~~~~~~~~~~

New
~~~

- Organic crystals in the Crystals guide, which now has two pages, :doc:`user_guide/crystals/inorganic` and :doc:`user_guide/crystals/organic`. The organic page loads glycine from its CIF file, builds its structure and simulates Bloch images down [001], with figures for glycine and paracetamol.
- Dynamic diffraction checks the memory before a run. :py:meth:`~pyemaps.crystals.Crystal.beginBloch` checks the beam matrix, 8 bytes for each pair of beams, and :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` the eigenproblems and the images, against the free memory, before they're allocated. If they don't fit, a :py:class:`~pyemaps.errors.BlochError` says how much memory is needed and what to lower; above half of the free memory, a warning. See "Large crystals: memory and time" in :doc:`user_guide/dynamic`.
- A warning before long Bloch runs: when 400 or more beams are diagonalized, :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` times one sampling point on your computer, and warns if the images will take more than a minute, with what shortens them.
- Probe simulations check the memory before allocating. Every :py:class:`~pyemaps.probe.Probe` method that computes a map raises ``MemoryError`` at once, with the memory needed, if its maps can't fit in the free memory, instead of failing partway through. See :doc:`user_guide/probe/lens`.
- With emaps 2.7.0, up to 2,500 beams can be diagonalized at a sampling point, up from 1,500, for crystals with large unit cells. The free version keeps 1,500.

Changes
~~~~~~~

- CIF files that write their symmetry operators in upper case (``+X,1/2-Y,1/2+Z``), with another lattice translation (``x-1/2`` for ``x+1/2``), or combined with a centering translation now load. Before, they failed with "symmetry data provided does match any in pyemaps database"; glycine and paracetamol form II from the Crystallography Open Database are two. CIF files of space group Fd-3c (228) that list their operators load too.
- The "too many beams to diagonalize" error of a Bloch simulation gives the number of beams and how to lower it.

Improvements
~~~~~~~~~~~~

- From emaps 2.7.0:

  - Bloch simulations with more than 32,767 beams no longer crash Python or fail with a false "too many beams" error.
  - :py:meth:`~pyemaps.crystals.Crystal.getCalculatedBeams` returns the right beams for large unit cells. Before, it could return wrong beams and corrupt memory.
  - The licensed features (the multislice, 4D-STEM and diffraction database generation) work when Python runs with ``C:\`` as its current directory. Before, they reported that no license was active.

- Requires ``emaps >= 2.7.0``.

Version 2.9.0 Stable
--------------------

11-26-2026
~~~~~~~~~~

New
~~~

- Thick crystals by the multislice method, a licensed feature computed in emaps 2.6.0:

  - :py:meth:`~pyemaps.probe.Probe.crystal_exit_wave`: a crystal's exit wave under plane-wave illumination, to pass to :py:meth:`~pyemaps.probe.Probe.hrem` for HREM images of thick crystals;
  - :py:meth:`~pyemaps.probe.Probe.crystal_ronchigram`: the probe through the crystal, giving its Ronchigram, or a CBED pattern with a small focused probe.

  A list of thicknesses gives every result from one pass. *slice_thickness* sets the slicing, and *bandlimit*, on by default, applies the 2/3 band limit. Without an active license, both raise :py:class:`~pyemaps.errors.LicenseError`. The sample *crystal_thickness.py* shows HREM and CBED thickness series of silicon [110], and the notebook :doc:`si_multislice.ipynb <notebooks/si_multislice>` checks the thickness fringes against Bloch waves. See :doc:`user_guide/probe/multislice`.
- Maps without a seam: *fit=True* on :py:meth:`~pyemaps.probe.Probe.crystal_potential` and the multislice methods strains the crystal slightly in the plane of the map, so it repeats exactly at the map's edges. A strain above 1% gives a warning. :py:meth:`~pyemaps.probe.Probe.crystal_repeats` gives a crystal's repeats along and across a zone axis, and the map sizes that fit with little strain.
- Phase maps, experimental and licensed: :py:meth:`~pyemaps.stackimg.StackImage.mapPhases` finds which of several crystal phases each pattern of a 4D-STEM scan belongs to, with one diffraction pattern database per phase. It decides by the spacings of each pattern's peaks, which tells apart phases with the same structure that indexing alone can't, such as aluminium and copper. It returns a :py:class:`~pyemaps.phasemap.PhaseMap`: each pattern's phase, confidence and scores, each phase's orientation map, and the phase fractions, with plots, saving and loading. emaps 2.6.0 scores the phases and decides, in compiled code. The sample *al_cu_phasemap.py* and the notebook :doc:`al_cu_phasemap.ipynb <notebooks/al_cu_phasemap>` map a synthetic scan of aluminium and copper grains. See :doc:`user_guide/stem4d/phase`.
- 4D-STEM scan analysis, licensed and computed in emaps 2.6.0, on all the processor's cores:

  - :py:meth:`~pyemaps.stackimg.StackImage.averagePattern`: the mean of a scan's patterns;
  - :py:meth:`~pyemaps.stackimg.StackImage.averageByLabel`: one mean pattern per label, such as per grain;
  - :py:meth:`~pyemaps.stackimg.StackImage.correlationMap`: how closely each pattern matches a template, over a mask's pixels;
  - :py:meth:`~pyemaps.stackimg.StackImage.findSimilar`: groups similar patterns, such as a scan's grains, without a database;
  - :py:meth:`~pyemaps.stackimg.StackImage.classifyPatterns`: labels every pattern by the template it matches best;
  - :py:meth:`~pyemaps.stackimg.StackImage.polarTransform` and :py:func:`~pyemaps.stackimg.polar_transform`: patterns in polar coordinates about a centre.

  Steps 7 to 12 of the notebook :doc:`adf.ipynb <notebooks/adf>` run them on the 4D-STEM test scan: they find its grains, average and label them, and measure each grain's rotation. See :doc:`user_guide/stem4d/similar` and :doc:`user_guide/stem4d/averages`.
- :py:class:`~pyemaps.errors.LicenseError`, raised by the licensed features of the probe module and of database generation when no license is active.
- The samples' crystals for the multislice, the orientation map and the phase map are refined structures from the Crystallography Open Database, which is public domain, in CIF files that come with the samples: silicon (COD 2102763), aluminium (COD 4004108) and copper (COD 7101269).

Changes
~~~~~~~

- :py:meth:`~pyemaps.probe.Probe.crystal_potential` is computed in emaps, 3 to 4 times faster than in 2.8.0, with the same results.
- From emaps 2.6.0: :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` checks the license before generating a database, and raises :py:class:`~pyemaps.errors.LicenseError` without an active one. Before, it ran without a license.
- The *al_orientmap.py* sample reads aluminium from its CIF file, and its ``map_scan`` function takes the crystal: ``map_scan(crystal=ALUMINIUM, seed=1)``. Its results are the same within the synthetic scan's noise.
- The probe notebook, :doc:`probe.ipynb <notebooks/probe>`, no longer covers thick crystals, which moved to :doc:`si_multislice.ipynb <notebooks/si_multislice>`. It needs no license.

Improvements
~~~~~~~~~~~~

- Requires ``emaps >= 2.6.0``.

Version 2.8.0 Stable
--------------------

11-25-2026
~~~~~~~~~~

New
~~~

- :py:class:`~pyemaps.probe.Probe`: electron probes, Ronchigrams, contrast transfer functions and HREM images of a lens with aberrations, computed in emaps 2.5.0. Free, with no license needed. A probe holds the microscope settings: the high voltage, the aperture, the defocus, Cs, C5 and Cc, and the residual aberrations a corrector measures (a1 to a5, b2, b4, d4, s3). Its methods return NumPy arrays:

  - :py:meth:`~pyemaps.probe.Probe.ronchigram`: the shadow image of the probe through a thin sample, which corrector alignment is done on;
  - :py:meth:`~pyemaps.probe.Probe.probe` and :py:meth:`~pyemaps.probe.Probe.diameter`: the probe's intensity and the diameter holding a given share of it;
  - :py:meth:`~pyemaps.probe.Probe.ctf`: the contrast transfer function, with its temporal and spatial coherence envelopes;
  - :py:meth:`~pyemaps.probe.Probe.hrem` and :py:meth:`~pyemaps.probe.Probe.exit_wave`: the HREM image of a thin sample's exit wave, coherent or added up over the energy spread;
  - :py:meth:`~pyemaps.probe.Probe.phase_map`: the aberration function χ(k);
  - :py:meth:`~pyemaps.probe.Probe.stem_image` and :py:meth:`~pyemaps.probe.Probe.mtf`: the incoherent STEM image of a sample, and the probe's transfer function;
  - :py:meth:`~pyemaps.probe.Probe.apply_psf`: a camera's point spread function;
  - :py:meth:`~pyemaps.probe.Probe.focal_series`: any of these over a range of defocus;
  - :py:meth:`~pyemaps.probe.Probe.scherzer` and :py:meth:`~pyemaps.probe.Probe.haider`: the optimum defocus and aperture of an uncorrected and a corrected lens, and :py:meth:`~pyemaps.probe.Probe.optimize`: the defocus and residual aberrations that make the probe smallest;
  - :py:meth:`~pyemaps.probe.Probe.random_potential`: an amorphous sample, and :py:meth:`~pyemaps.probe.Probe.crystal_potential`: a pyEMAPS crystal along a zone axis, from its atoms;
  - :py:meth:`~pyemaps.probe.Probe.from_file`: the probe program's parameter files;
  - :py:meth:`~pyemaps.probe.Probe.show`: any result with its axes.

  Every setting has a default, the probe program's. The samples *ronchigram.py*, *stem_probe.py*, *ctf.py*, *hrem.py* and *crystal_imaging.py* show each mode, and the User Guide pages :doc:`user_guide/probe/index` and the notebook :doc:`probe.ipynb <notebooks/probe>` explain them. Needs emaps 2.5.0 or later.
- :doc:`4D-STEM imaging <user_guide/stem4d/imaging>`, a User Guide page on 4D-STEM imaging with virtual detectors: bright field, annular dark field and dark field images with :py:meth:`~pyemaps.stackimg.StackImage.generateBDF`, and detector masks with :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage`. The documentation now shows the *adf* notebook, :doc:`adf.ipynb <notebooks/adf>`, with its results.
- :py:meth:`~pyemaps.stackimg.StackImage.generateBDF` and :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage` take an optional *title* for the image they display.

Changes
~~~~~~~

- :py:meth:`~pyemaps.stackimg.StackImage.generateBDF` and :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage` title their images by the detector, such as "Ring Detector, Radii 50-200 px, Center (263, 263)" or "Masked Image, Mask mask.im3". Before, every image was titled "Dark or Bright Field Image", "Annular Dark or Bright Field Image" or "Experimental Diffraction Image - Masked".
- The *adf.py* sample centres its annular detector on the direct beam, at (263, 263), instead of the middle of the pattern, 7 pixels away, and titles its images "Annular Dark Field", "Dark Field" and "Masked Image".

Improvements
~~~~~~~~~~~~

- Requires ``emaps >= 2.5.0``.

Version 2.7.0 Stable
--------------------

11-25-2026
~~~~~~~~~~

New
~~~

- *rmax* in :py:meth:`~pyemaps.stackimg.StackImage.indexImage` and :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation`: the outer radius, in pixels, of the peaks matched against the database. The default, None, keeps the automatic radius, two thirds of the distance from the pattern centre to the nearest edge, so results don't change unless you set it. Raise it when useful peaks lie further out. Needs emaps 2.4.0 or later.
- :py:meth:`~pyemaps.stackimg.StackImage.indexImage` and :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation` warn when the diffraction pattern database doesn't reach as far out as the peaks they match: when its longest reflection is shorter than the outer radius divided by the camera constant. The warning gives the *gmax* to generate the database with. A database that is too short leaves out the outer reflections, and patterns index on fewer peaks with lower reliability. See :doc:`user_guide/stem4d/indexing`.
- The image readers tell diffraction patterns from other images, such as STEM images and maps computed from spectra:

  - :py:attr:`ExperimentalImage.kind <pyemaps.expimage.ExperimentalImage.kind>` gives what the file says an image is: ``'diffraction'``, ``'real-space'``, ``'spectrum map'`` or ``'unknown'``. Only DigitalMicrograph and EMD files record enough to tell.
  - DigitalMicrograph and EMD files are read from their diffraction patterns by default, then from images of unknown kind, real-space images and spectrum maps. Images that are all zero are passed over.
  - :py:func:`pyemaps.image_datasets <pyemaps.expimage.image_datasets>` lists a file's images without reading them, with each one's title, kind, scan shape, pattern count and size, and whether :py:func:`~pyemaps.expimage.read_image` reads it by default.
  - :py:meth:`StackImage.from_file <pyemaps.stackimg.StackImage.from_file>` warns when the image it reads is a real-space image or a spectrum map, and says which dataset holds the file's diffraction patterns, or that it has none.
  - Thermo Fisher Velox images get the titles Velox shows them under, such as ``DF-S`` or ``Ta``, and ``dataset=`` accepts a title. Velox EELS and EDS maps are marked as spectrum maps.

  See "Does a file hold diffraction patterns?" in :doc:`user_guide/stem4d/data`.

Changes
~~~~~~~

From emaps 2.4.0:

- 16-bit image stacks index correctly. Before, the peak search read their data as floating-point numbers, so indexing and orientation maps of 16-bit stacks, which most 4D-STEM detectors record, found no peaks or meaningless ones. Single patterns given as numpy arrays weren't affected.
- 4D-STEM indexing draws the database patterns faster, so its correlations and reliability indexes can differ from earlier versions in the last digits. On the patterns tested, no indexing result changed.
- Loading a diffraction pattern database frees the one loaded before. Before, each :py:meth:`~pyemaps.stackimg.StackImage.indexImage` and :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation` call after the first kept the previous database in memory until Python exited. A database file that fails to load is now closed; before, it stayed open, and locked on Windows.
- The indexing details :py:meth:`~pyemaps.stackimg.StackImage.indexImage` prints:

  - show the peaks at their real positions. Before, each position was up to a pixel short, by the fraction of the pattern centre. Indexing itself always used the real centre.
  - are printed when the best match is the database's first pattern, number 0. Before, they said "Indexing details are not available".
  - The best-match line says the number is the pattern's number in the database, counting from 0.

Improvements
~~~~~~~~~~~~

From emaps 2.4.0:

- 4D-STEM indexing is about 3.5 to 4 times faster than with emaps 2.3.0. On a 6-core laptop, the orientation map of the *al_orientmap.py* sample takes about 23 milliseconds per pattern instead of 92, and a 64 x 64 scan of 256 x 256 pixel patterns about 2 minutes. The peak search is 2 to 3 times faster.

Other improvements:

- The documentation explains how far the database must reach (*gmax*) for the patterns being indexed, with a worked example, in :py:meth:`~pyemaps.stackimg.StackImage.indexImage`, :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation`, :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` and :doc:`user_guide/stem4d/indexing`.
- Requires ``emaps >= 2.4.0``.

Version 2.6.0 Stable
--------------------

11-20-2026
~~~~~~~~~~

Changes
~~~~~~~

From emaps 2.3.0:

- emaps is built with the Intel Fortran Compiler ``ifx`` 2026.2 and Intel oneMKL 2026.2, instead of the classic Intel Fortran Compiler and oneMKL 2022.1. Some simulation results can differ from earlier versions in the last few digits.
- When 4D-STEM indexing finds no peak in a pattern, the pattern's correlation is reported as 0. Before, it was a leftover value from an earlier step.

Improvements
~~~~~~~~~~~~

From emaps 2.3.0:

- Bloch simulations with many beams are 6 to 10 times faster. A large Bloch run of SiAlON, for example, takes about 8 seconds instead of 52 on a 6-core laptop.
- 4D-STEM indexing, :py:meth:`~pyemaps.stackimg.StackImage.indexImage` and :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation`, is 4 to 10 times faster, and uses all the computer's cores. On a 6-core laptop, an orientation map takes about a sixth of a second per pattern instead of 0.7 to 1.6 seconds. The results are the same, with the rotation changing by at most 0.002 degrees.
- The first licensed 4D-STEM call in each Python session takes about 0.1 seconds instead of 1 to 2: the license check no longer contacts the license server.
- emaps sets the OpenMP environment variable ``KMP_BLOCKTIME`` to 0, unless you have set it, so its worker threads stop as soon as each parallel step ends. This speeds up 4D-STEM indexing and Bloch runs.
- emaps' *COPYING* file lists Intel oneMKL 2026.2, the OpenMP runtime from the Intel Fortran Compiler 2026.2 and the C++ runtime from Visual Studio 2026, with their license terms.

Other improvements:

- The 4D-STEM notebooks, *al_ediom.ipynb* and *al_orientmap.ipynb*, are shown with their results in the documentation: see :doc:`user_guide/stem4d/index`.
- Requires ``emaps >= 2.3.0``.

Version 2.5.0 Stable
--------------------

11-19-2026
~~~~~~~~~~

New
~~~

- Orientation maps of 4D-STEM scans (experimental): :py:meth:`StackImage.mapOrientation <pyemaps.stackimg.StackImage.mapOrientation>` indexes every pattern of a scan against a diffraction pattern database, as :py:meth:`~pyemaps.stackimg.StackImage.indexImage` indexes one, and returns an :py:class:`~pyemaps.orientmap.OrientationMap`. The map holds each pattern's status, reliability index and orientation, gives the beam direction as a zone axis and the orientation as Bunge Euler angles, colours the map by beam direction (inverse pole figure colours, with their key), and saves and loads it. This is a licensed feature. It finds the right orientations on simulated scans, but it hasn't yet been validated against an independent orientation map of real data, and its parameters, defaults and results may change in later releases. See :doc:`user_guide/stem4d/orientation`, the *al_orientmap.py* sample and the *al_orientmap.ipynb* notebook.
- *min_snr* in :py:meth:`~pyemaps.stackimg.StackImage.indexImage` and :py:meth:`~pyemaps.stackimg.StackImage.mapOrientation`: the peak search keeps only peaks at least *min_snr* times the noise above the background around them. The default, 0, keeps every peak, as before. 3 suits noisy patterns such as 4D-STEM scans.

Changes
~~~~~~~

From emaps 2.2.0:

- Diffraction patterns that aren't square index correctly. Before, indexing one could crash Python or give a wrong result.
- Masked images (:py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage`) with a 16-bit integer mask give the right image. Before, the mask was read as floating-point numbers, and the image was wrong.
- The detector centre and radii of bright and dark field images (:py:meth:`~pyemaps.stackimg.StackImage.generateBDF`) are used to a fraction of a pixel. Before, they were cut to whole pixels. Images with whole-pixel values are unchanged.
- When the peak search's first pass, which finds the spot the search kernel is refined from, finds none, it is retried with a looser threshold instead of failing. Some noisy patterns that failed with "No diffraction peaks found" now index; patterns that indexed before give the same result. A peak near the image edge no longer takes the previous peak's position.

Improvements
~~~~~~~~~~~~

- The documentation of the indexing parameters is corrected. *peak_threshold* tests how closely a peak's shape matches the search kernel, not its brightness; for scans, 0.6 to 0.7 with *min_snr* 3 is recommended. *sigma* works best at about half the peaks' measured full width at half maximum: 3.0 for *al.img*.
- Requires ``emaps >= 2.2.0``.

Version 2.4.0 Stable
--------------------

11-18-2026
~~~~~~~~~~

New
~~~

- pyEMAPS reads experimental diffraction patterns from microscope and detector files itself, for 4D-STEM indexing and imaging. :py:meth:`StackImage.from_file <pyemaps.stackimg.StackImage.from_file>` creates an image from a file, and :py:func:`pyemaps.read_image <pyemaps.expimage.read_image>` returns the patterns as numpy arrays, with the scan shape, calibration and the file's metadata. Reading needs no license. The formats:

  - TIFF (``.tif``, ``.tiff``), including BigTIFF and ImageJ stacks over 4 GB.
  - Gatan DigitalMicrograph (``.dm3``, ``.dm4``), with the scan shape, calibration, high voltage and camera length DigitalMicrograph recorded.
  - EMD (``.emd``): Thermo Fisher Velox, and Berkeley EMD including py4DSTEM datacubes. These need the h5py package: ``pip install "pyemaps[emd]"``. On Python 3.15, h5py has no Windows release yet.
  - MRC (``.mrc``, ``.mrcs``, ``.st``), Quantum Detectors Merlin (``.mib``), PNG, BMP and JPEG pictures, and NumPy ``.npy`` arrays.

  *binning* and *scan_roi* read large patterns and scans within the 4D-STEM limits, and :py:meth:`convertImage <pyemaps.stackimg.StackImage.convertImage>` with ``nformat=E_FILE`` saves a converted copy in pyEMAPS' ``.im3`` format. See :doc:`user_guide/stem4d/data`. We'd like to hear how these work with your files: contact us at support@emlabsoftware.com.
- CIF files in the CIF 2.0 format can be loaded with :py:meth:`~pyemaps.crystals.Crystal.from_cif`, as well as CIF 1.1.

Changes
~~~~~~~

- Anisotropic displacement parameters in a CIF file go to the atoms they're listed for, by the atom labels in ``_atom_site_aniso_label``. Before, they were assigned row by row, so when the anisotropic table listed only some atoms, or listed them in a different order (as most published structures with hydrogen atoms do), atoms got other atoms' values. Atoms the table doesn't list keep their isotropic value. Results change for such CIF files.
- CIF files that give ``_atom_site_Uiso_or_equiv`` instead of ``_atom_site_U_iso_or_equiv``, or a single atom written without a ``loop_``, now load. Before, they failed with an error.

Improvements
~~~~~~~~~~~~

- pyEMAPS reads CIF files with its own reader, following the IUCr CIF 1.1 and 2.0 standards, instead of the bundled PyCifRW package. Other CIF files give the same results as before, and the pyEMAPS package is smaller.
- Requires ``emaps >= 2.1.0``.

Version 2.3.0 Stable
--------------------

11-16-2026
~~~~~~~~~~

Changes
~~~~~~~

- Bloch and LACBED images are centred: the pattern's centre is at the image's centre. Before, every image from :py:meth:`~pyemaps.crystals.Crystal.generateBloch`, in both modes, and from :py:meth:`~pyemaps.crystals.Crystal.getBlochImages` was 2 rows too high, so images saved with earlier versions are offset by 2 rows from new ones. This comes from emaps 2.1.0.
- emaps 2.1.0 states its own license terms, in the *license.txt* file installed with it. emaps is free to use with pyEMAPS, including versions of pyEMAPS you have modified, and may be redistributed unmodified together with pyEMAPS. Its *COPYING* file lists the third-party software it includes, with their notices and license terms.

Improvements
~~~~~~~~~~~~

- From emaps 2.1.0:

  - The license checks of the 4D-STEM features use LicenseSpring C++ SDK 7.51.3, which comes with OpenSSL 3.5.7 and curl 8.21.0.
  - Third-party numerical routines in the 4D-STEM indexing are replaced by EMLab's own implementations. Results are unchanged.

- Requires ``emaps >= 2.1.0``.

Version 2.2.1 Stable
--------------------

11-16-2026
~~~~~~~~~~

Changes
~~~~~~~

- pyEMAPS stays under the GNU General Public License v3.0 or later, now with a linking exception that permits combining it with emaps, the separately licensed simulation engine it runs on. The exception is in the *license-exception.txt* file, installed with pyEMAPS, and on the :doc:`license` page. Each source file's license notice is now a short SPDX header that points to it.
- The commercial license covers the 4D-STEM features of emaps. pyEMAPS' own code is all under the GPL with the exception. How to buy and activate a license is unchanged.

Improvements
~~~~~~~~~~~~

- :py:func:`~pyemaps.display.showDif` and :py:func:`~pyemaps.display.showBloch` with ``layout='table'`` leave room for each pattern's caption, which no longer runs into the panel below it.
- :py:func:`~pyemaps.display.showBloch`'s "No intensity detected" message for a dark image fits its panel. Before, only fragments of it showed in a LACBED table.

Version 2.2.0 Stable
--------------------

11-14-2026
~~~~~~~~~~

New
~~~

- Jupyter notebooks, one for each sample, that walk through pyEMAPS step by step, with the physics behind each step: kinematic and dynamic diffraction, large-angle CBED, the scattering matrix, structure factors, stereographic projections, supercells, powder diffraction, and 4D-STEM indexing and virtual detectors. ``pyemaps -cp notebooks`` copies them into a *pyemaps_notebooks* folder. On GitHub, the `notebooks folder <https://github.com/emlab-solutions/pyemaps/tree/main/notebooks>`_ shows them with their results.
- In a Jupyter notebook, pyEMAPS draws its plots in the notebook, instead of in a separate window.
- ``pyemaps -cp`` takes ``samples`` or ``notebooks`` to copy only the sample scripts or only the notebooks; with neither, it copies both. It no longer overwrites files already there.
- Printing an :py:class:`~pyemaps.emcontrols.EMControl` or :py:class:`~pyemaps.emcontrols.SIMControl`, or showing one at the Python prompt, gives an aligned list of the controls, with the default value next to each control that was changed.

Changes
~~~~~~~

- Powder profiles from :py:meth:`~pyemaps.crystals.Crystal.generatePowder` put each peak at its scattering angle 2θ. Before, every peak was at θ, half its angle. This comes from emaps 2.0.1, so powder results change.
- A crystal simulated after another crystal now gives its own results. Before, a :py:class:`~pyemaps.crystals.Crystal` used after another one could reuse the other crystal's data, and deleting it could crash the current one.
- The built-in ``Germanium`` crystal declared the wrong origin for its space group, giving 16 atoms per cell instead of 8. Results for Germanium change.
- The sample scripts are rewritten for readability, and their functions have new names. Code that imports them from ``pyemaps.samples`` needs the new names.
- :py:meth:`~pyemaps.crystals.Crystal.printCSF` prints the right units: volts for electron structure factors, and 1/Angstrom^2 for the other electron types; the high voltage is in kV.

Improvements
~~~~~~~~~~~~

- From emaps 2.0.1:

  - :py:meth:`~pyemaps.stackimg.StackImage.loadImage` reads 16-bit 4D-STEM images correctly. Before, it returned wrong values for them, and loading a single pattern could crash Python.
  - A one-character mask file name in :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage` no longer crashes Python.

- :py:func:`~pyemaps.display.showDif` with ``layout='table'`` frames each pattern, and hides indices cut off at its edge.
- Fixed samples: *si_constructor.py* always builds the supercell, *dm_diff.py* saves the images it reports, and *si_scm.py* always closes its session.
- :py:meth:`~pyemaps.crystals.Crystal.generatePowder` documents *gamma* as the peaks' full width at half maximum.
- The README, Get Started, User Guide and Help pages are corrected throughout, checked against the code.
- pyEMAPS files on PyPI now come with provenance attestations, which link each file to the GitHub workflow and commit that built it.
- Requires ``emaps >= 2.0.1``.

Version 2.1.0 Stable
--------------------

11-12-2026
~~~~~~~~~~

Changes
~~~~~~~

- :py:meth:`~pyemaps.crystals.Crystal.generateBloch` and :py:meth:`~pyemaps.crystals.Crystal.beginBloch` called without *em_controls* now start from the default controls every time. Before, every such call shared one controls object, so the crystal x-axis chosen for the first call was reused for every later call in the session, for any crystal. Results for those later calls change: each crystal now gets the x-axis chosen for it. :py:meth:`~pyemaps.crystals.Crystal.generateDPDB` called without *emc* is fixed the same way.
- Non-default ``gctl`` and ``zctl`` simulation controls now reach the simulation. Before, they were silently ignored. A value too small for the pattern, such as ``gctl=1``, now makes :py:meth:`~pyemaps.crystals.Crystal.generateDP` fail.
- :py:meth:`~pyemaps.stackimg.StackImage.convertImage` now converts numpy images: pass the 2-D array as *imgfn* with ``nformat=E_NPY``. It returns the converted file's path, and raises :py:class:`~pyemaps.errors.XDPImageError` when the conversion fails instead of only printing a message.
- :py:func:`~pyemaps.display.plot2Powder` has new *titles* and *ylabels* parameters. By default the plots have no titles; before, they were always titled "Silicon" and "Diamond".
- :py:func:`~pyemaps.display.showDif` raises :py:class:`~pyemaps.errors.DPListError` when it isn't given a :py:class:`DPList <pyemaps.kdiffs.Diffraction>`, and plots nothing for an empty one.
- Comparing a pyEMAPS point, index, disk, diffraction pattern or controls object with ``==`` to an object of another type returns ``False`` instead of raising an error.
- An invalid camera length in :py:class:`~pyemaps.emcontrols.EMControl` raises :py:class:`~pyemaps.errors.EMCError`, like the other controls, instead of ``ValueError``.

Improvements
~~~~~~~~~~~~

- Fixed :py:class:`~pyemaps.crystals.Crystal`, :py:class:`~pyemaps.crystals.Atom` and :py:class:`~pyemaps.crystals.Cell`:

  - A crystal created without data can be checked with :py:meth:`~pyemaps.crystals.Crystal.loaded`, and no longer prints an error when it's freed.
  - :py:attr:`Atom.atype <pyemaps.crystals.Atom.atype>` returns the thermal factor type instead of the element symbol, so identical atoms and crystals now compare equal.
  - An atom created without a position has 5 values (10 for anisotropic atoms), not 6.
  - Creating a crystal from a dictionary no longer deletes ``symb`` from the dictionary's atoms, so the same data can be used again.
  - Cell errors name the right cell constant.
  - :py:attr:`Cell.session_controls <pyemaps.crystals.Cell.session_controls>` is ``None`` until set, instead of raising an error.
  - :py:meth:`~pyemaps.crystals.Crystal.from_xtl` and :py:meth:`~pyemaps.crystals.Crystal.from_cif` report a file that can't be read as :py:class:`~pyemaps.errors.CrystalClassError`.

- Fixed the microscope and simulation controls:

  - Each :py:class:`~pyemaps.emcontrols.EMControl` created without simulation controls gets its own :py:class:`~pyemaps.emcontrols.SIMControl`. Before, they all shared one, so changing one changed them all.
  - :py:meth:`EMControl.from_dict <pyemaps.emcontrols.EMControl.from_dict>` uses the defaults for missing keys, and the simulation controls given in the dictionary.
  - Plot captions show a non-default diffracted beam size and ``bmin``.
  - Unknown keys passed to a :py:class:`~pyemaps.emcontrols.SIMControl` are ignored, as its message says.
  - Error messages name the right control.

- Fixed kinematic and dynamic diffraction results:

  - Printing a diffraction pattern shows the number of diffracted beams, not the number of Kikuchi lines.
  - Kikuchi and HOLZ lines sort by their end points and intensity.
  - Points, lines and disks that compare equal also hash equally, so sets and dictionaries treat them as the same.
  - ``(emc, image) in bloch_images`` works on :py:class:`BImgList <pyemaps.ddiffs.BlochImgs>`.

- Fixed 4D-STEM (stem4d) images:

  - :py:meth:`~pyemaps.stackimg.StackImage.viewExpImage` displays images that aren't square correctly, and its stack check no longer accepts one stack past the last.
  - :py:meth:`~pyemaps.stackimg.StackImage.generateMaskedImage` rejects a missing or blank mask file name, and prints the error when the image can't be loaded.
  - :py:meth:`~pyemaps.stackimg.StackImage.showMatchedDBDP` returns -1 on failure instead of ending the Python session.
  - Invalid image dimensions report the valid ranges.
  - The database pattern shown by :py:meth:`~pyemaps.stackimg.StackImage.showMatchedDBDP` is now normalized as intended.
  - A script no longer prints an ``Exception ignored in: StackImage.__del__`` error when it ends while a :py:class:`~pyemaps.stackimg.StackImage` is still alive.

- Fixed file and structure utilities:

  - :py:func:`~pyemaps.fileutils.compose_ofn` accepts an empty file name.
  - :py:meth:`~pyemaps.crystals.Crystal.from_cif` reports a missing CIF file, and a space group setting or number out of range, with the right error.
  - Each :py:class:`~pyemaps.xtal.ACoord` created without coordinates gets its own coordinate list.

- Requires ``emaps >= 2.0.0``.

Version 2.0.0 Stable
--------------------

11-10-2026
~~~~~~~~~~

New
~~~

- pyEMAPS now runs on Python 3.12, 3.13, 3.14 and 3.15 on Windows, with NumPy 2. The emaps backend ships one wheel for each of these Python versions.
- pyEMAPS is now a pure-Python package: a single wheel installs on every supported Python version, with no compiler needed.

Changes
~~~~~~~

- Python 3.7 is no longer supported. On Python 3.7, ``pip install pyemaps`` keeps installing pyEMAPS 1.1.x with emaps 1.1.x.
- Requires ``numpy >= 2.0`` and ``matplotlib >= 3.8.4``.
- The emaps backend no longer exposes the undocumented ``emaps.diffract.emaps_sims.metric`` attribute (the crystal metric tensors). Nothing in pyEMAPS used it, and simulation results are unchanged.
- emaps no longer depends on the ``msvc-runtime`` package. The C++ runtime that the 4D-STEM (stem4d) module needs now ships inside emaps.

Improvements
~~~~~~~~~~~~

- Fixed plot windows on matplotlib 3.6 and newer, which removed the window-title call pyEMAPS used.
- Simulation results are identical to pyEMAPS 1.1.8 on every supported Python version.
- Plot windows shown with ``bClose=True`` now stay up 3 seconds after the last image before closing, instead of about 1 second.
- New 4D-STEM (stem4d) checks in the test suite cover image loading, diffraction pattern database generation and indexing.
- Requires ``emaps >= 2.0.0``.

Version 1.1.8 Stable
--------------------

11-09-2026
~~~~~~~~~~

Improvements
~~~~~~~~~~~~

- Fixed a threading bug in dynamic diffraction (Bloch) and LACBED simulations with more than 512 beams, where parallel threads shared internal work arrays. Results in this regime could be wrong and could differ from one run to the next, without any error.
- Fixed loading 4D-STEM (stem4d) images from numpy arrays. ``StackImage`` with ``nformat=E_NPY`` failed with ``TypeError`` whenever its ``data`` was set, and now works. Any 2-D boolean, integer or floating-point array, including ``float64`` and ``int32``, is accepted and converted to ``float32``. Invalid input raises ``XDPImageError`` with a clear message. In the emaps backend, images with more rows than columns, or transposed arrays, could crash Python, and ``uint8``/``uint16`` arrays and wide or non-C-ordered arrays loaded wrong pixel values without any error.
- Fixed a memory leak when loading multiple images into the 4D-STEM (stem4d) feature in one session, and possible memory corruption or wrong fit maps when switching diffraction pattern databases without reloading the image.
- The Bloch stress test now compares its result exactly against a stored baseline (``-bc``), instead of relying only on a visual check.
- Requires ``emaps >= 1.1.2``.

Version 1.1.7 Stable
--------------------

09-21-2026
~~~~~~~~~~

Improvements
~~~~~~~~~~~~

- Tuned the dynamic diffraction (Bloch) stress test with a wider thickness range and longer camera length, and updated it to save its rendered image and leave the plot window open for visual inspection.
- Regenerated the stored Bloch feature test baselines against emaps 1.1.0.
- Reduced memory usage when generating large diffraction pattern databases (``dpgen``) by streaming database records to disk as they are computed instead of accumulating them all in memory first.
- Fixed memory leaks and improved out-of-memory robustness in the peak-search code used by the 4D-STEM (stem4d) feature.
- Requires ``emaps >= 1.1.1``.

Version 1.1.6 Stable
--------------------

09-18-2026
~~~~~~~~~~

Improvements
~~~~~~~~~~~~

- Fixed a bug in dynamic diffraction (Bloch) simulations where, for larger unit cells or zone axes with a large number of beams, an uninitialized internal value could silently corrupt the computed scattering matrix and produce a visibly incorrect image without any error or crash. Simulations in this regime are also noticeably faster now that the underlying computation is correct.
- Fixed structure factor calculations for atoms specified with an ionic charge or site-index suffix in their element label (e.g. ``K1+``, ``Zr4+``, ``F1-``), which were previously being silently matched to the wrong element's scattering data.
- Improved the performance of powder diffraction pattern generation for large reflection counts.
- Requires ``emaps >= 1.1.0``.

Version 1.1.5 Stable
--------------------

09-12-2026
~~~~~~~~~~

New
~~~

- :py:meth:`~pyemaps.crystals.Crystal.generateCSF` now raises a catchable :py:class:`~pyemaps.errors.CSFError` when structure factor generation fails, an invalid *sftype* is given, or the number of reflections within *smax* exceeds the backend beam limit -- instead of silently returning a partial result.

Improvements
~~~~~~~~~~~~

- Fixed an out-of-bounds memory write in dynamic diffraction (Bloch) image generation that could occasionally cause instability on repeated runs.
- Significant performance improvement to dynamic diffraction (Bloch) simulations from a corrected OpenMP parallelization fix in the eigensolver -- benchmarks show consistent speedups across all built-in crystals, with the largest gains on bigger structures.
- Raised the structure factor calculation's reflection limit and improved the reflection-selection algorithm to scale linearly with reflection count, allowing larger *smax* values that previously failed.
- Packaging fix ensuring the scattering and space-group backend modules link correctly during installation.

Version 1.1.4 Stable
-------------------- 

03-19-2025 
~~~~~~~~~~

Improvements
~~~~~~~~~~~~

- Bug fixes and performance imporvements in dynamic diffraction or Bloch simulations. 
- Added python package short description in python package repository pypi.org. 


Version 1.1.3 Stable
-------------------- 

03-01-2025 
~~~~~~~~~~

New
~~~

- Added new crystal structure data module :py:mod:`~pyemaps.xtal` with :py:class:`~pyemaps.xtal.Xtal` class for better handling of crystal structure data. The return from :py:meth:`~pyemaps.crystals.Crystal.generateMxtal` now also return an :py:class:`~pyemaps.xtal.Xtal` class object. 

Improvements
~~~~~~~~~~~~

- Bug fixes.
- Dynamic diffraction image list class :py:class:`~pyemaps.ddiffs.BlochImgs` in :py:mod:`~pyemaps.ddiffs` now has better data comparison function with overloading == operator.
- Microscopy and simulation controls module :py:mod:`~pyemaps.emcontrols` also has improved data comparison functions for all of its classes.
- Added automated testing for quality control. Before this version, the tests are run by developers' on his/her local systems prior to every release. Now it is done with github's workflow automatically triggered by code changes on release branch. More tests are to be added.
- Adjusting sample code based on the new feature and improvements in this latest version. 

Version 1.1.2 Stable
-------------------- 

12-03-2024 
~~~~~~~~~~

Improvements
~~~~~~~~~~~~

- Bug fixes.
- User based license storage. All authenticated users on the system should be able to use pyEMAPS 4D STEM features. 
  See the section on license activation :ref:`License Activation` for how to activate icense for each user.

Version 1.1.1 Stable
-------------------- 

11-02-2024 
~~~~~~~~~~

What's New?
~~~~~~~~~~~~

**License activation** of 4DSTEM features added. While many features remained free without license.
See the section on license activation :ref:`License Activation` for more details. 

New **4DSTEM** module and its sub-modules. Importing the new 4DSTEM module as follows:
   
.. code-block:: console

  from pyemaps import stem4d

where stem4d functions are organized into two submodules called *ediom* and *send*:

* *ediom*: electron diffraction indexing and oriention mapping. currently,
  this module contains the diffraction indexing. 
  
  * :py:meth:`Experimental diffraction pattern indexing <pyemaps.stackimg.StackImage.indexImage>`

  Orientan mapping will be added to ediom later.
  
* *send*: scanning electronic nano-diffraction. This module now has the following functions:

  * :py:meth:`Annular bright or darkfield <pyemaps.stackimg.StackImage.generateBDF>`.
  * :py:meth:`Masked images <pyemaps.stackimg.StackImage.generateMaskedImage>`.

To import these two modules, use the follwoing code:

.. code-block:: console

  from pyemaps import ediom
  from pyemaps import send

Both modules will share some common values in its parent module *stem4d*.

Improvements
~~~~~~~~~~~~

* Simplified pyEMAPS command line from:

.. code-block:: console

  pyemaps -m pyemaps [options]

to:

.. code-block:: console

  pyemaps [options]

Version 1.0.9 Stable
-------------------- 

05-29-2024 
~~~~~~~~~~

Improvements
~~~~~~~~~~~~

* Bug fixes for image display. Now all displays are utilizing Matplotlib's Tkinter backend.
* Expanded pyemaps build guide.

Version 1.0.8 Stable
-------------------- 

11-07-2023 
~~~~~~~~~~

New
~~~

- Separated pyemaps simulations backend into standalone python package.
- pyemaps package installation automatically installs backend python package. 
  as one of its depedencies. 
- Made pyemaps source code ready for open source and community contribution. 
  We invite you to become pyemaps contributor, contact support@emlabsoftware.com
  for further information.

Improvements
~~~~~~~~~~~~

- Bug fixes related to DigitalMicrograph (DM) integration and added DM python 
  script sample code, as shown in :ref:`Rendering by Third Party Tools <thirdparty>`




    