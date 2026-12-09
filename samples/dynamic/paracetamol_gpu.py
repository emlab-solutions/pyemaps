# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.
#
# Author: EMLab Solutions, Inc. Questions and comments: support@emlabsoftware.com

"""A large dynamic (Bloch wave) CBED simulation of paracetamol form II, a molecular crystal, on
the GPU.

THIS SAMPLE DEMONSTRATES GPU ACCELERATION. It is meant to be run on a computer with an NVIDIA
GPU: on the CPU alone it takes a while. On a 2019 laptop (Intel Core i7-9750H, 6 cores and 12
threads, with a GeForce GTX 1650), the simulation took, on average over three runs:

* about 1.6 minutes (96.4 s) on the 12 CPU threads;
* 11.1 s, 8.7 times faster, on the GTX 1650.

Paracetamol form II is orthorhombic, with 8 molecules (160 atoms) in its 11.8 x 7.2 x 17.2 A
cell. Along its [001] zone axis, each of the disk's sampling points has about 1,300 strong
beams, so each one is a large dynamic diffraction problem, and the GPU solves many of them at
once. The crystal structure is from the Crystallography Open Database (COD entry 7105574;
Nelyubina et al., Chem. Commun. 46, 2010), in the CIF file next to this sample.

pyEMAPS chooses the device by itself (device='auto', the default): the GPU for a run this large,
if it can make the images, the CPU otherwise, with the reason. "pyemaps --device" on the command
line says whether the GPU can be used and, if not, what to do. The GPU needs NVIDIA's libraries;
add them with: pip install --upgrade "pyemaps[gpu]"

Run it with:

    python paracetamol_gpu.py               # the GPU, if it can be used
    python paracetamol_gpu.py --device cpu  # the CPU, to compare: this takes much longer

It prints where the images were made and how long they took, then shows the CBED patterns at
200, 600 and 1000 A.
"""
import argparse
import os
import sys
import time

from pyemaps import EMC, Crystal, showBloch

CIF_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'Paracetamol_II_COD_7105574.cif')


def generate_bloch_images(device='auto'):
    """Generate paracetamol form II's [001] CBED patterns at 200, 600 and 1000 A, on *device*
    ('auto', 'gpu' or 'cpu').

    :return: the images (BlochImgs) and the seconds they took, or (None, 0) if the simulation
        failed.
    """
    crystal = Crystal.from_cif(CIF_FILE)

    # a camera length of 400 mm for the large cell's close spots
    emc = EMC(zone=(0, 0, 1), cl=400)

    start = time.perf_counter()
    try:
        images = crystal.generateBloch(omega=20,
                                       sampling=8,
                                       disk_size=0.05,
                                       sample_thickness=(200, 1000, 400),  # A
                                       em_controls=emc,
                                       device=device)
    except Exception as e:
        print(f'The Bloch simulation failed: {e}')
        return None, 0
    return images, time.perf_counter() - start


def main():
    parser = argparse.ArgumentParser(description='A large Bloch simulation of paracetamol form '
                                                 'II, to show the GPU speed-up.')
    parser.add_argument('--device', choices=('auto', 'gpu', 'cpu'), default='auto',
                        help="where to make the images: 'auto' (the default) uses the GPU if it "
                             "can, 'gpu' insists on it, 'cpu' is for comparison")
    args = parser.parse_args()

    images, seconds = generate_bloch_images(args.device)
    if images is None:
        sys.exit(1)

    where = f'the GPU ({images.gpu_name})' if images.device == 'gpu' else 'the CPU'
    print(f'Paracetamol form II [001]: run on {where} in {seconds:.1f} s.')
    note = images.device_note       # why the CPU ran them, if it did
    if note:
        print(note[0].upper() + note[1:] + '.')

    showBloch(images, bClose=True)


if __name__ == '__main__':
    main()
