# pyEMAPS samples

Sample scripts for each pyEMAPS feature, in a folder for each. `pyemaps -cp samples` copies them,
with these folders, into a `pyemaps_samples` folder in the current directory. Run a sample with
`python`; the files it reads are next to it, in its folder:

    python pyemaps_samples/kinematic/si_dif.py

`si_pyemaps.py`, here at the top, is the sample that `pyemaps -s` runs.

Samples marked *licensed* need a pyEMAPS license; a free trial is available. See the License page
of the pyEMAPS documentation.

## kinematic: kinematic diffraction

- `si_dif.py`: kinematic diffraction patterns for Silicon, varying one microscope control at a time.
- `powder.py`: electron powder diffraction for Silicon and Diamond.

## dynamic: dynamic (Bloch wave) diffraction

- `si_bloch.py`: dynamic CBED patterns for Silicon over a tilt series and a zone axis series.
- `si_lacbed.py`: large-angle CBED (LACBED) images for Silicon, one for each diffracted beam.
- `si_scm.py`: scattering matrices of a Bloch session for Silicon.
- `sialona_gpu.py`: a large Bloch run of SiAlONa, an inorganic crystal, to show the GPU speed-up.
- `paracetamol_gpu.py`: a large Bloch run of paracetamol form II, a molecular crystal, on the GPU.

## stereo: stereodiagrams

- `si_stereo.py`: stereodiagrams for Silicon over a tilt series and a zone axis series.

## crystal: crystal structures

- `si_constructor.py`: a Silicon supercell, saved as an `.xyz` file.
- `si_csf.py`: crystal structure factors for Silicon.

## imaging: probes and images (the probe module)

- `stem_probe.py`: the STEM probe of a corrected and an uncorrected lens.
- `ronchigram.py`: Ronchigrams of a corrected and an uncorrected probe.
- `ctf.py`: the contrast transfer function of an objective lens.
- `hrem.py`: high-resolution TEM images of a thin amorphous sample.
- `crystal_imaging.py`: HREM and STEM images, and the Ronchigram, of silicon along [110].
- `crystal_thickness.py`: HREM images and CBED patterns of silicon [110] at several
  thicknesses, by the multislice method (*licensed*).

## stem4d: 4D-STEM

- `al_dpgen.py`: a diffraction pattern database for Aluminium (*licensed*).
- `al_ediom.py`: indexing an experimental Aluminium diffraction pattern, `al.img` (*licensed*).
- `al_orientmap.py`: an orientation map of a synthetic Aluminium scan (*licensed*).
- `al_cu_phasemap.py`: a phase map of a synthetic scan of aluminium and copper grains
  (*licensed*).
- `adf.py`: bright field, dark field and masked images from an experimental 4D-STEM image,
  `adftest900.im3` (472 MB, from Zenodo) (*licensed*).
- `cepstral_stem.py`: Cepstral STEM images (the power and differential cepstra of every
  pattern, and a Cepstral annular dark field image) from `adftest900.im3` (*licensed*).
- `centering.py`: the central beam found in every pattern of `adftest900.im3`, the descan undone
  by a plane fitted to it, and each pattern averaged with its 3 x 3 neighbors (*licensed*).
- `ring_fit.py`: the rings of `adftest900.im3`'s average pattern fitted for their center and
  elliptical distortion, and radial profiles corrected for it (*licensed*).
- `fem.py`: fluctuation electron microscopy of `adftest900.im3`: the fluctuation spectrum, the
  map of its strongest ring, and the detector pixels that make the map's contrast (*licensed*).
- `strain_map.py`: strain and rotation maps from the diffracted disks of a synthetic nanobeam
  scan, compared with the true ones (*licensed*).
- `symmetry_map.py`: maps of the 4-fold and mirror symmetry of Silicon [001] CBED patterns,
  simulated by the Bloch-wave method, across a bent crystal (*licensed*).
- `pca_map.py`: principal component analysis of `adftest900.im3`: the components, their score
  maps and a pattern rebuilt from the first eight (*licensed*).
- `convert_image.py`: converting a raw image into pyEMAPS' small-header image format
  (*licensed*).
- `dm_diff.py`: pyEMAPS diffraction in DigitalMicrograph; run it inside DigitalMicrograph.
