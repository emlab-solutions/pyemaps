# pyEMAPS <img src="https://emlab-solutions.github.io/pyemaps/_static/pyemaps-logo.svg" alt="pyEMAPS icon: an electron diffraction pattern" width="48" align="middle">

**pyEMAPS** is a Python package for transmission electron diffraction simulations and
crystallographic computing, for all crystal systems. Its simulations are based on the theories of
kinematical and dynamical electron diffraction described by J. C. H. Spence and J. M. Zuo in
*Electron Microdiffraction* (Plenum Press, New York, 1992) and by J. M. Zuo and J. C. H. Spence
in *Advanced Transmission Electron Microscopy: Imaging and Diffraction in Nanoscience*
(Springer, New York, 2017).

[Documentation](https://emlab-solutions.github.io/pyemaps/) ·
[Get started](https://emlab-solutions.github.io/pyemaps/getting_started.html) ·
[Examples](https://emlab-solutions.github.io/pyemaps/examples.html) ·
[Release notes](https://emlab-solutions.github.io/pyemaps/rn.html) ·
[Issues](https://github.com/emlab-solutions/pyemaps/issues)

[![DOI 10.5281/zenodo.25376879](https://zenodo.org/badge/DOI/10.5281/zenodo.25376879.svg)](https://doi.org/10.5281/zenodo.25376879)

**New in 2.20.0: ask pyEMAPS in plain English (experimental).** `pyemaps -a` starts a chat with a
language model that runs on your own computer and answers by running pyEMAPS. Your questions, files
and results stay there. It needs an NVIDIA GPU with 8 GB of memory:
[see what the assistant can do](https://emlab-solutions.github.io/pyemaps/user_guide/assistant.html).

<p align="center">
  <a href="https://emlab-solutions.github.io/pyemaps/user_guide/kinematic.html"><img src="https://emlab-solutions.github.io/pyemaps/_static/images/cards/kinematic.png" alt="Kinematic diffraction pattern of silicon" width="180"></a>
  <a href="https://emlab-solutions.github.io/pyemaps/user_guide/dynamic.html"><img src="https://emlab-solutions.github.io/pyemaps/_static/images/cards/bloch.png" alt="Bloch-wave CBED pattern of silicon" width="180"></a>
  <a href="https://emlab-solutions.github.io/pyemaps/user_guide/probe/ctf.html"><img src="https://emlab-solutions.github.io/pyemaps/_static/images/cards/ctf.png" alt="Contrast transfer function of an objective lens" width="180"></a>
  <a href="https://emlab-solutions.github.io/pyemaps/user_guide/stem4d/phase.html"><img src="https://emlab-solutions.github.io/pyemaps/_static/images/cards/phasemap.png" alt="Phase map of aluminium and copper grains" width="180"></a>
</p>

## Features

**The core features are free, with no license, no sign-up and no time limit**, under the GNU
General Public License v3.0:

- **Crystallography**
  - Crystal construction, from your own data or the built-in crystal library
  - CIF import
  - Crystallographic transformations
  - Real and reciprocal space vector calculations
  - Stereodiagrams
  - Crystal structure factors
- **Kinematical electron diffraction**
  - Selected area diffraction
  - Kikuchi and higher order Laue zone (HOLZ) line geometry
  - Convergent beam electron diffraction (CBED)
  - Electron powder diffraction
- **Dynamical electron diffraction** (Bloch wave)
  - Convergent beam electron diffraction, including large-angle CBED
  - The electron scattering matrix
  - Electron dispersion (the eigenvalues of the Bloch wave solution)
  - **Large runs 5 to 11 times faster on an NVIDIA GPU**, free in every tier:
    `pip install "pyemaps[gpu]"`, see Installation below
- **Electron lenses with aberrations**, corrected or not
  - Ronchigrams
  - STEM probes and their size
  - Contrast transfer functions, with their coherence envelopes
  - HREM images of thin samples

**The advanced features need a license, and you can try them all free** with
`pyemaps -l trial`:

- **4D-STEM analysis**: indexing experimental diffraction patterns, orientation and phase maps,
  annular bright and dark field and masked images, and averaging, comparing, grouping and
  transforming patterns
- **Diffraction pattern databases**: building and searching them
- **Multislice** simulations of thick crystals: exit waves and Ronchigrams

[Free and licensed features](https://emlab-solutions.github.io/pyemaps/free_and_licensed.html)
has the details.

Reading experimental patterns is free: TIFF, Gatan DigitalMicrograph (`.dm3`, `.dm4`), MRC,
Quantum Detectors Merlin (`.mib`), PNG, BMP, JPEG and NumPy files, single images, stacks and
4D-STEM scans, with no other package, and EMD files from Thermo Fisher Velox or in the Berkeley EMD format,
including py4DSTEM's 4D-STEM datacubes, with `pip install "pyemaps[emd]"`.

## Requirements

- 64-bit Windows
- Python 3.12, 3.13, 3.14 or 3.15
- 8 GB of RAM or more is recommended
- Optional, for faster Bloch runs: an NVIDIA GPU, GeForce GTX 16 or RTX 20 series or newer,
  with driver 580 or newer

pip also installs NumPy (2.0 or later), matplotlib (3.8.4 or later) and **emaps**, the compiled
simulation backend for your Python version. On Python 3.7, pip installs pyEMAPS 1.1.x.

## Installation

Install pyEMAPS in its own virtual environment, so its dependencies don't clash with your other
packages:

```
python -m venv .venv
.venv\Scripts\activate
pip install pyemaps
```

Check the installation:

```
pyemaps --version
pyemaps --sample
```

`--version` prints the pyEMAPS version, and `--sample` runs a short kinematical simulation and
shows the pattern. If the installation fails, see the
[FAQ](https://emlab-solutions.github.io/pyemaps/faq.html).

**Have an NVIDIA GPU?** Large dynamical diffraction (Bloch) runs are 5 to 11 times faster on it.
Check that pyEMAPS can use it, then install NVIDIA's libraries (about 1 GB):

```
pyemaps --device
pip install "pyemaps[gpu]"
```

Your scripts stay the same: with `device='auto'`, the default, large runs go to the GPU and the
rest stay on the CPU. See
[Dynamic diffraction on an NVIDIA GPU](https://emlab-solutions.github.io/pyemaps/getting_started.html#install-gpu).

**The pyEMAPS assistant (experimental)** is a chat in the terminal with a language model that
runs on your computer and answers by running pyEMAPS: pyEMAPS does the calculations, and the
model chooses them and explains their results. Every calculation is listed as it runs and saved
as code in a notebook, so you can check any number. It needs [Ollama](https://ollama.com), an
NVIDIA GPU with 8 GB of memory, 16 GB of RAM and about 11 GB of free disk space for Ollama and
the model. `pyemaps -a setup` checks the GPU and the memory first, and stops if the computer has
less; the rest of pyEMAPS works without them:

```
pip install --upgrade "pyemaps[assistant]"
pyemaps -a setup
pyemaps -a
```

You can add it to a pyEMAPS you already have; `--upgrade` gets version 2.20.0 or later, which has
the assistant.

See [Assistant](https://emlab-solutions.github.io/pyemaps/user_guide/assistant.html) for what it
can and can't do.

## Quick start

Load Silicon from the built-in crystal library, generate its kinematical diffraction pattern with
the default settings, and show it:

```python
from pyemaps import Crystal, DPList, showDif

if __name__ == '__main__':
    si = Crystal.from_builtin('Silicon')
    emc, si_dp = si.generateDP()

    dpl = DPList('Silicon')
    dpl.add(emc, si_dp)
    showDif(dpl)
```

Keep the `if __name__ == '__main__':` line in scripts. The `show` functions draw in a separate
process, which on Windows runs your script again. Jupyter notebooks don't need it.

`pyemaps -cp` copies the sample scripts into a `pyemaps_samples` folder and the Jupyter
notebooks into `pyemaps_notebooks`; `pyemaps -cp samples` or `pyemaps -cp notebooks` copies just
one set.

The [documentation](https://emlab-solutions.github.io/pyemaps/) has a user guide, an examples
gallery and the full API reference.

## Licensing

pyEMAPS is free software under the
[GNU General Public License v3.0 or later](https://emlab-solutions.github.io/pyemaps/license.html),
for personal and commercial use, with a linking exception
([license-exception.txt](https://github.com/emlab-solutions/pyemaps/blob/main/license-exception.txt))
that allows its use with emaps, the proprietary simulation engine it runs on. The core features
need no license. The advanced features (4D-STEM analysis, diffraction pattern databases and
multislice) need one, and you can try them free:

- `pyemaps --license trial` activates a free trial license. It needs an internet connection.
- `pyemaps --license <token>` activates a trial or production license with a license activation
  token, online or offline. Write to support@emlabsoftware.com for a token.
- `pyemaps --license info` shows the current license.

A license is activated on one computer, and every user account on that computer shares it.
After activation, all license checks are offline. See
[License Activation](https://emlab-solutions.github.io/pyemaps/user_guide/configuration.html#license-activation)
for details.

## Citing pyEMAPS

If pyEMAPS helps your research or teaching, please cite it. Each release is archived on
[Zenodo](https://doi.org/10.5281/zenodo.25376879) with a DOI of its own; the DOI
[10.5281/zenodo.25376879](https://doi.org/10.5281/zenodo.25376879) stands for every version.
For example:

> EMLab Solutions Inc. (2027). *pyEMAPS* (Version 2.20.0) [Computer software]. Zenodo.
> https://doi.org/10.5281/zenodo.25865223

[Citing pyEMAPS](https://emlab-solutions.github.io/pyemaps/citing.html) gives the citation in
BibTeX too, and GitHub's *Cite this repository* gives it in APA and BibTeX.

## Support

Report bugs and request features on [GitHub](https://github.com/emlab-solutions/pyemaps/issues),
and send other questions to support@emlabsoftware.com.

If pyEMAPS helps your microscopy and crystallography research or teaching, please consider a
[donation](https://www.paypal.com/paypalme/pyemaps22). Donations keep us providing software
tools to the education and research communities.

## Contributing

We're looking for experts in electron microscopy and crystallography, and Python enthusiasts, to
join the project. Contact us at support@emlabsoftware.com if you're interested.

- [CONTRIBUTING.md](https://github.com/emlab-solutions/pyemaps/blob/main/CONTRIBUTING.md)
  explains how to report a bug, suggest an idea and contribute changes. For licenses and everything
  else, see [Contact](https://emlab-solutions.github.io/pyemaps/contact.html).
- [DEVELOPMENT.md](https://github.com/emlab-solutions/pyemaps/blob/main/DEVELOPMENT.md)
  explains how to build pyEMAPS, run its tests and build the documentation, and how we work.
- Please read and agree to our
  [Contributor License Agreement](https://github.com/emlab-solutions/pyemaps/blob/main/CLA.md)
  before contributing.
- We follow the
  [Contributor Covenant](https://www.contributor-covenant.org/version/2/0/code_of_conduct/) as our
  code of conduct. Report unacceptable behavior to support@emlabsoftware.com.

pyEMAPS is developed by EMLab Solutions, Inc.
