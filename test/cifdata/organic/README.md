# Organic crystals

Real organic (molecular) crystal structures, for the checks and docs that need them. They're in
this subfolder so that `run_features.py`, which simulates every `.cif` directly in `test/cifdata`
and compares the results with baselines, leaves them out: their Bloch runs take up to minutes.

| File | Structure | Space group | Used by |
|---|---|---|---|
| `2310002.cif` | α-glycine, C2 H5 N O2 (Acta Cryst. A, 2012) | P 1 21/n 1 (14, setting 2) | `run_cifreader.py`, the docs |
| `2104364.cif` | paracetamol form I, C8 H9 N O2 (Acta Cryst. B, 2009) | P 1 21/n 1 (14, setting 2) | `run_cifreader.py`, the docs |
| `7105574.cif` | paracetamol form II, C8 H9 N O2 (Chem. Commun., 2010) | P b c a (61, setting 1) | `run_cifreader.py` |

- [`run_cifreader.py`](../../regression/run_cifreader.py) checks that glycine and paracetamol form II load with the right space
  group setting. They write their symmetry operators in upper case with an explicit `+`
  (`+X,+Y,+Z`, `1/2-X,1/2+Y,1/2-Z`), which pyEMAPS 2.9 couldn't match to its space group
  database. It also checks paracetamol form I's displacement parameters by atom label: its
  anisotropic table lists only its 11 non-hydrogen atoms of 20.
- `docs/scripts/crystal_figures.py` draws glycine and paracetamol form I for the Organic
  crystals page of the docs.

## Source and license

From the Crystallography Open Database (COD), <https://www.crystallography.net/cod/>, entries
2310002, 2104364 and 7105574, unchanged. COD: "All data in the COD and the database itself are
dedicated to the public domain and licensed under the CC0 License."
