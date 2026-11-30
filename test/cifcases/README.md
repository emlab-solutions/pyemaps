# Real CIF test cases

Real crystal structures, checked by `test/run_cifreader.py`: each atom's displacement
parameters must be the file's values for that atom's own label. They're kept apart from
`test/cifdata`, whose files are also simulated and compared with baselines by
`run_features.py`.

Each has an anisotropic displacement table (`_atom_site_aniso_*`) that doesn't list the atoms
the way the atom site table does, as in most published structures with hydrogen atoms:

| File | Structure | Anisotropic table |
|---|---|---|
| `2200018.cif` | C6 H11 N O2 (Acta Cryst. E, 2001) | 9 of 20 atoms, in a different order |
| `2200017.cif` | C8 H14 N2 (Acta Cryst. E, 2001) | the non-hydrogen atoms; 14 hydrogens left out |
| `4000009.cif` | C4 H18 Mn N4 O12 V4 (Chem. Mater., 2000) | 13 of 22 atoms, a different subset |
| `2104364.cif` | paracetamol form I, C8 H9 N O2 (Acta Cryst. B, 2009) | the 11 non-hydrogen atoms of 20 |

pyEMAPS 2.3.0 gave atoms other atoms' values for the first three. `2104364.cif` is also drawn
in the docs (Organic crystals), by `docs/scripts/crystal_figures.py`, which reads it from here.

Two more write their symmetry operators in a style pyEMAPS 2.9 couldn't match to its space
group database, upper case with an explicit `+` (`+X,+Y,+Z`, `1/2-X,1/2+Y,1/2-Z`). The same
script checks that each now loads with the right space group setting:

| File | Structure | Space group |
|---|---|---|
| `2310002.cif` | α-glycine, C2 H5 N O2 (Acta Cryst. A, 2012) | P 1 21/n 1 (14, setting 2) |
| `7105574.cif` | paracetamol form II, C8 H9 N O2 (Chem. Commun., 2010) | P b c a (61, setting 1) |

## Source and license

From the Crystallography Open Database (COD), <https://www.crystallography.net/cod/>, entries
2200018, 2200017, 4000009, 2104364, 2310002 and 7105574, unchanged. COD: "All data in the COD
and the database itself are dedicated to the public domain and licensed under the CC0 License."
