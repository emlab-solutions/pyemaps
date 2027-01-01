# Real CIF test cases

The [CIF regression tests](../regression/run_cifreader.py) check that each atom's
displacement parameters match the values for its label in the file. These structures
are kept apart from `test/cifdata`, whose files `run_features.py` also simulates and
compares with baselines.

Each has an anisotropic displacement table (`_atom_site_aniso_*`) that doesn't list the atoms
the way the atom site table does, as in most published structures with hydrogen atoms:

| File | Structure | Anisotropic table |
|---|---|---|
| `2200018.cif` | C6 H11 N O2 (Acta Cryst. E, 2001) | 9 of 20 atoms, in a different order |
| `2200017.cif` | C8 H14 N2 (Acta Cryst. E, 2001) | the non-hydrogen atoms; 14 hydrogens left out |
| `4000009.cif` | C4 H18 Mn N4 O12 V4 (Chem. Mater., 2000) | 13 of 22 atoms, a different subset |

pyEMAPS 2.3.0 gave atoms other atoms' values for all three. The same check also runs on
paracetamol form I, in `test/cifdata/organic` with the other organic crystals.

## Source and license

From the Crystallography Open Database (COD), <https://www.crystallography.net/cod/>, entries
2200018, 2200017 and 4000009, unchanged. COD: "All data in the COD and the database itself are
dedicated to the public domain and licensed under the CC0 License."
