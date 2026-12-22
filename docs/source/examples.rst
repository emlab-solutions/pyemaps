Examples
========

pyEMAPS ships with sample scripts for each feature, in a folder for each: *kinematic*,
*dynamic*, *stereo*, *crystal*, *imaging* (probes and images) and *stem4d*. ``pyemaps -cp
samples`` copies them, with these folders, into a *pyemaps_samples* folder in the current
directory, after asking you to confirm; its *README.md* lists them. Then run any of them with
``python``:

.. code-block:: console

   pyemaps -cp samples
   python pyemaps_samples/kinematic/si_dif.py

pyEMAPS also ships with Jupyter notebooks that walk through the samples step by step.
``pyemaps -cp notebooks`` copies them into a *pyemaps_notebooks* folder, and ``pyemaps -cp``
copies both. If files already in those folders differ from the installed version's, such as an
earlier version's or ones you changed, it asks before replacing them, yes by default. To read
them with their results, without running anything, see the
`notebooks folder <https://github.com/emlab-solutions/pyemaps/tree/main/notebooks>`_ on GitHub.
Eight of them are also shown in these docs with their results:
:doc:`probe.ipynb <notebooks/probe>` and :doc:`si_multislice.ipynb <notebooks/si_multislice>`
for probes and thick crystals, and :doc:`al_ediom.ipynb <notebooks/al_ediom>`,
:doc:`al_orientmap.ipynb <notebooks/al_orientmap>`,
:doc:`al_cu_phasemap.ipynb <notebooks/al_cu_phasemap>`, :doc:`adf.ipynb <notebooks/adf>`,
:doc:`stem4d_analysis.ipynb <notebooks/stem4d_analysis>` and
:doc:`stem4d_analysis2.ipynb <notebooks/stem4d_analysis2>` for 4D-STEM.

.. container:: pe-gallery

   .. grid:: 1 2 3 3
      :gutter: 3

      .. grid-item-card:: kinematic/si_dif.py
         :img-top: _static/images/cards/kinematic.png
         :img-alt: Kinematic diffraction pattern of silicon at [001], with Kikuchi lines

         Kinematic diffraction patterns for Silicon, varying one microscope control at a
         time: tilt, zone axis, deflection, high voltage or camera length.
         Rendered with matplotlib.

         Guide: :doc:`user_guide/kinematic`

      .. grid-item-card:: dynamic/si_bloch.py :bdg-success:`NVIDIA GPU`
         :img-top: _static/images/cards/bloch.png
         :img-alt: Bloch-wave CBED pattern of silicon at [001]

         Dynamic (Bloch wave) CBED patterns for Silicon, in parallel processes.

         Guide: :doc:`user_guide/dynamic`

      .. grid-item-card:: dynamic/sialona_gpu.py :bdg-success:`NVIDIA GPU`
         :img-top: _static/images/cards/sialona_gpu.png
         :img-alt: Bloch-wave CBED pattern of SiAlONa at [110], 200 Å thick

         Made to show the GPU speed-up: a large Bloch run of SiAlONa, an inorganic crystal,
         with about 700 strong beams. On a laptop, 3.6 s on its GeForce GTX 1650 and 25 s on its
         12 CPU threads.

         Guide: :ref:`bloch_gpu`

      .. grid-item-card:: dynamic/paracetamol_gpu.py :bdg-success:`NVIDIA GPU`
         :img-top: _static/images/cards/paracetamol_gpu.png
         :img-alt: Bloch-wave CBED pattern of paracetamol form II at [001], 1000 Å thick

         Made to show the GPU speed-up: a large Bloch run of paracetamol form II, a molecular
         crystal, with about 1,300 strong beams. On a laptop, 11 s on its GeForce GTX 1650 and
         1.6 minutes on its 12 CPU threads.

         Guide: :ref:`bloch_gpu`

      .. grid-item-card:: stereo/si_stereo.py
         :img-top: _static/images/cards/stereo.png
         :img-alt: Stereodiagram of silicon at [001]

         Indexed stereodiagrams for Silicon over a series of tilts and a series of zone
         axes.

         Guide: :doc:`user_guide/stereo`

      .. grid-item-card:: kinematic/powder.py
         :img-top: _static/images/cards/powder.png
         :img-alt: Electron powder diffraction profile of silicon

         Electron powder diffraction profiles for Silicon and Diamond.

      .. grid-item-card:: crystal/si_constructor.py
         :img-top: _static/images/cards/crystal.png
         :img-alt: Silicon supercell, atoms and bonds

         Builds a Silicon supercell and saves it as an *.xyz* file.

         Guide: :doc:`user_guide/crystals/inorganic`

      .. grid-item-card:: imaging/ronchigram.py
         :img-top: _static/images/cards/ronchigram.png
         :img-alt: Ronchigram of an uncorrected lens

         Ronchigrams of a corrected probe, with astigmatism, and of an uncorrected one.

         Guide: :doc:`user_guide/probe/ronchigram`.
         Notebook: :doc:`probe.ipynb <notebooks/probe>`

      .. grid-item-card:: imaging/stem_probe.py
         :img-top: _static/images/cards/stem_probe.png
         :img-alt: Intensity of a corrected STEM probe, on a log scale

         STEM probes and their sizes: uncorrected, corrected, and with a corrector's
         residual aberrations.

         Guide: :doc:`user_guide/probe/stem_probe`

      .. grid-item-card:: imaging/ctf.py
         :img-top: _static/images/cards/ctf.png
         :img-alt: Contrast transfer function of an objective lens, in two dimensions

         The contrast transfer function at and around the Scherzer defocus, with its
         envelopes, and for a corrected lens.

         Guide: :doc:`user_guide/probe/ctf`

      .. grid-item-card:: imaging/hrem.py
         :img-top: _static/images/cards/hrem.png
         :img-alt: Thon rings: the diffractogram of an HREM image of amorphous carbon

         HREM images of amorphous carbon and their Thon rings.

         Guide: :doc:`user_guide/probe/hrem`

      .. grid-item-card:: imaging/crystal_thickness.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/multislice.png
         :img-alt: CBED pattern of silicon [110], 300 Å thick, by multislice

         Silicon [110] through the thickness by the multislice method: HREM images and CBED
         patterns at several thicknesses.

         Guide: :doc:`user_guide/probe/multislice`.
         Notebook: :doc:`si_multislice.ipynb <notebooks/si_multislice>`

      .. grid-item-card:: stem4d/al_ediom.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/al_ediom.png
         :img-alt: Experimental diffraction pattern of aluminium, the sample image al.img

         Generates an Aluminium pattern database and indexes the sample image *al.img*.

         Guide: :doc:`user_guide/stem4d/indexing`.
         Notebook: :doc:`al_ediom.ipynb <notebooks/al_ediom>`

      .. grid-item-card:: stem4d/al_orientmap.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/orientmap.png
         :img-alt: Orientation map of a synthetic aluminium scan, in inverse pole figure colours

         An orientation map of a synthetic Aluminium 4D-STEM scan, compared with the true
         orientations. Experimental.

         Guide: :doc:`user_guide/stem4d/orientation`.
         Notebook: :doc:`al_orientmap.ipynb <notebooks/al_orientmap>`

      .. grid-item-card:: stem4d/al_cu_phasemap.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/phasemap.png
         :img-alt: Phase map of a synthetic scan of aluminium and copper grains

         A phase map of a synthetic 4D-STEM scan of aluminium and copper grains, compared with
         the true phases. Experimental.

         Guide: :doc:`user_guide/stem4d/phase`.
         Notebook: :doc:`al_cu_phasemap.ipynb <notebooks/al_cu_phasemap>`

      .. grid-item-card:: stem4d/fem.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/fem.png
         :img-alt: Fluctuation map of a real 4D-STEM scan, and the detector pixels that make it

         Fluctuation electron microscopy on a real scan: the fluctuation spectrum, the map of its
         strongest ring, and the reflections that make the map's contrast.

         Guide: :doc:`user_guide/stem4d/fem`.
         Notebook: :doc:`stem4d_analysis.ipynb <notebooks/stem4d_analysis>`

      .. grid-item-card:: stem4d/strain_map.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/strain_map.png
         :img-alt: Measured strain and rotation maps of a synthetic nanobeam scan

         Strain and rotation maps from the diffracted disks of a synthetic nanobeam scan,
         compared with the true ones. Nothing to download.

         Guide: :doc:`user_guide/stem4d/strain`.
         Notebook: :doc:`stem4d_analysis2.ipynb <notebooks/stem4d_analysis2>`

      .. grid-item-card:: stem4d/symmetry_map.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/symmetry_map.png
         :img-alt: Symmetry maps of a simulated scan of a bent silicon crystal

         Maps of the 4-fold and mirror symmetry of convergent-beam patterns across a bent
         crystal, simulated by pyEMAPS. Nothing to download.

         Guide: :doc:`user_guide/stem4d/symmetry`.
         Notebook: :doc:`stem4d_analysis2.ipynb <notebooks/stem4d_analysis2>`

      .. grid-item-card:: stem4d/pca_map.py :bdg-info:`Free trial`
         :img-top: _static/images/cards/pca_map.png
         :img-alt: Principal component score maps of a nanocrystalline gold film, with one component's reflections

         Principal component analysis of a scan of a nanocrystalline gold film: the grains' maps and
         reflections, and a pattern rebuilt with its noise left out.

         Guide: :doc:`user_guide/stem4d/pca`.
         Notebook: :doc:`stem4d_analysis2.ipynb <notebooks/stem4d_analysis2>`

More samples
------------

* *dynamic/si_lacbed.py*: large-angle CBED, one image per diffracted beam.
* *crystal/si_csf.py*: crystal structure factors.
* *dynamic/si_scm.py*: the scattering matrix, eigenvalues and diffracted beams of a Bloch
  session.
* *stem4d/al_dpgen.py*: generates a diffraction pattern database for Aluminium, used by 4D-STEM
  indexing. :bdg-info:`Free trial`
* *stem4d/convert_image.py*: converts a raw image into pyEMAPS' small-header image format.
  :bdg-info:`Free trial`
* *stem4d/adf.py*: annular bright and dark field images and a masked image from an experimental
  image. It needs *adftest900.im3*, 472 MB, from
  `Zenodo <https://zenodo.org/records/14028793/files/adftest900.im3?download=1>`_: the first time
  it runs, it asks to download it, into a folder that the *adf.ipynb* notebook uses too
  (:py:func:`~pyemaps.fileutils.sample_data_folder`). See :doc:`user_guide/stem4d/imaging`.
  :bdg-info:`Free trial`
* *stem4d/cepstral_stem.py*: Cepstral STEM: the mean power cepstrum of the experimental image
  *adftest900.im3*, a scan of a nanocrystalline gold film, and a Cepstral annular dark field image of
  its differential cepstra, in which the grain boundaries show. It uses the same 472 MB file as
  *adf.py*. See :doc:`user_guide/stem4d/cepstral`. :bdg-info:`Free trial`
* *stem4d/centering.py*: finds the central beam in every pattern of *adftest900.im3*, undoes the
  descan with a plane fitted to it, and averages each pattern with its 3 x 3 neighbors. See
  :doc:`user_guide/stem4d/centering`. :bdg-info:`Free trial`
* *stem4d/ring_fit.py*: fits the rings of *adftest900.im3*'s average pattern for their center
  and elliptical distortion, and makes radial profiles corrected for it. See
  :doc:`user_guide/stem4d/rings`. :bdg-info:`Free trial`
* *stem4d/dm_diff.py*: draws kinematic diffraction patterns in DigitalMicrograph; run it inside DM.
  See :doc:`user_guide/third_party`.
