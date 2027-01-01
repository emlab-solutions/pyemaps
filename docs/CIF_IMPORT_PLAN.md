# CIF import refactoring specification and implementation plan

**Proposed for review · 15 December 2026 · findings verified 16 December 2026 · pyEMAPS**

The goal is to make each atom used in a simulation traceable to its CIF record.
A CIF can describe a published structure faithfully while leaving some of the
positions, occupancies or atomic displacement parameters (ADPs) unresolved.
Preserve that information on input. Explain any assumption or exclusion before
building the model that emaps will calculate.

This plan covers `Crystal.from_cif` and the core CIF fields it consumes. It
builds on the occupancy (C1) and thermal displacement (C2) work. XTL header
rules, the native emaps interface, scattering models and a general-purpose
CIF dictionary validator are outside the scope of this change.

## Why the current results can change

The 15 December audit found these behaviors. On 16 December each one was
reproduced with the released pyEMAPS 2.15.0 and with the C2 changes
(pyemaps #313), importing all 110 CIF files and small synthetic files.
They are regression inputs for the work below. The links name functions in
[fileutils.py](../fileutils.py), since line numbers move with each change.

| Current path | Observed behavior | Scientific consequence |
|---|---|---|
| Numeric conversion (`_getCIFFloats`, `_getCIFFloat`) | The reader extracts a numeric substring or substitutes a fill value. It reads `1/2` as 1 and `0.5junk` as 0.5, and `?`, `.`, `NaN` and `par` as 0. `1e999` becomes infinity and is accepted. | Invalid or unresolved data can become plausible measurements. |
| Site construction (`loadCrystalCIFData`) | An omitted occupancy column gives 1. An explicit `?` or `.` gives 0, quoted or not. A `?` coordinate gives 0. Only the underscore spelling is checked: `_atom_site.occupancy` is ignored and 1 is used. | A site can disappear from the structure factor or acquire full weight. Unknown coordinates can also become zero. |
| Site columns (`loadCrystalCIFData`) | The coordinate count checks read `if not xs and len(xs) != at_len`, so a coordinate column with the wrong number of rows passes them. | Positions can be paired with the wrong species, or the import fails later with an unrelated message. |
| Atom list (`loadCrystalCIFData`) | The loader ignores the dummy flag. All eight dummy sites in the collection reach the model, for example H1 in 1010139 with occupancy 1.25 at the origin, where V1 sits. An unrecognized species is removed with a printed message and the import continues. | A placeholder can contribute scattering at a fictitious position, and a real atom can vanish unnoticed. |
| Displacement import (`_cif_displacements`) | In 2.15.0, missing ADPs become isotropic B = 0.05 Å² or zeros, depending on other columns, and missing tensor components become zero. **C2 (#313) already rejects** a missing scalar, a partial tensor, an unknown component and a site without a tensor. It keeps the diagonal-only convention with a warning. Structures with no ADPs anywhere still get B = 0.05 Å² silently. | The file layout can change the thermal attenuation. |
| Tag spelling (`cifreader.py`) | The reader keeps tags as written, and the loader reads only DDL1 (underscore) names. A file that uses DDLm names throughout fails at the cell parameters. A mixed file silently loses its DDLm fields. The reader also returns quoted `'?'` and bare `?` as the same string. | Equivalent files give different models, and null markers can't be told from text. |

### A regression case that distinguishes composition from position

In [1010139.cif](../test/cifdata/1010139.cif#L156-L160), F1 and O1 share a position
with occupancies 0.83 and 0.17. Keep both contributions. The H1 record reads

```text
H1 H1+ 32 f -1. -1. -1. 1.25 0 dum
```

The listed multiplicity times occupancy gives 32 × 1.25 = 40 H atoms, consistent
with [10 H per formula unit and four units per cell](../test/cifdata/1010139.cif#L30-L40).
The other sites also match the formula F5 H10 N2 O V: 8 N, 4 V, 24 × 0.83 ≈ 20 F
and 24 × 0.17 ≈ 4 O per cell. Today H1 reaches the model at the origin, the V1
position.
This supports a composition bookkeeping interpretation. It does not establish
hydrogen positions. The [IUCr calculation flag](https://it.iucr.org/Gb/ch4o2v0001/Iatom_site.calc_flag.html)
identifies `dum` coordinates as meaningless. Use that flag to identify the
placeholder. Neither a negative coordinate nor a large occupancy identifies one.

**Acceptance check.** Preserve H1 in the source record, warn that hydrogen
positions are unresolved, and compare the calculated complex structure factors
against an independently constructed N1/V1/F1/O1 model. Moving the dummy row
or changing its placeholder coordinates must leave the result unchanged.

## Import contract

The [CIF 1.1 syntax](https://www.iucr.org/what-we-do/digital-standards/cif/cif1/file-syntax)
and [CIF 2.0 specification](https://journals.iucr.org/j/issues/2016/01/00/aj5269/index.html)
govern the file representation. The [IUCr core dictionaries](https://www.iucr.org/what-we-do/digital-standards/cif/dictionaries)
define crystallographic quantities. Support the fields used by pyEMAPS in both
DDL1 2.4.5 and DDLm 3.3.0. A file's syntax version alone does not select its dictionary.
Today only the DDL1 names are read, for every field: cell, sites, symmetry and ADPs.

| Stage | Responsibility | Result |
|---|---|---|
| 1. Read syntax | Keep [cifreader.py](../cifreader.py) responsible for blocks, loops, quoting and syntax errors. Preserve existing string and list access. | Retain the token, quoting, tag, block and row or line for diagnostics. |
| 2. Interpret the structure | Resolve known aliases, parse quantities with uncertainties, identify sites and link ADPs by label. Keep dummy records and unresolved values at this stage. | One internal record per input site, with the original label and source information. |
| 3. Prepare the simulation | Apply the pyEMAPS policies below in [fileutils.py](../fileutils.py). Check the cell, symmetry, physical sites and displacement model before creating atoms. | Preserve the existing `(name, data)` return shape and [Crystal.from_cif](../crystals.py) interface. Only resolved physical sites reach emaps. |

Keep the current first-block selection and lowercase crystal name. Never combine
fields from different blocks. Identify the selected block in diagnostics. Preserve
`CifSyntaxError` at the reader, `CIFError` or `SPGError` at import, and
`CrystalClassError` at the public boundary. A failure should identify the file,
block, tag, label or row, offending value and remedy. For example,

> sample.cif, data_sample, Si1, _atom_site_occupancy = ? — unknown occupancy.
> Supply a measured or explicitly assumed value before simulation.

## Numbers, null values and occupancies

The [IUCr common semantics, §§15–23](https://www.iucr.org/what-we-do/digital-standards/cif/cif1/common-semantic-features)
define numeric values, standard uncertainties and the two unquoted null markers.
The final column below is proposed pyEMAPS behavior for a physical site.

| Input | Crystallographic meaning | Action before simulation |
|---|---|---|
| Occupancy item omitted | [DDL1 defines a default of 1.0](https://www.iucr.org/__data/iucr/cifdic_html/1/cif_core.dic/Iatom_site_occupancy.html). The [DDLm 3.3.0 entry](https://github.com/COMCIFS/cif_core/blob/v3.3.0/cif_core.dic#L21729-L21769) has no explicit default. | Retain 1.0 for compatibility and record the assumption. Check all supported aliases first. |
| `0`, `0.65`, `1` | Explicit zero, partial or full weight | Preserve exactly. A zero-weight site is distinct from a dummy. |
| `0.65(3)` | Value 0.65, standard uncertainty 0.03 | Use 0.65. Retain the uncertainty for validation. |
| `?` | Unknown | Report unresolved occupancy or coordinates. Stop before simulation. |
| `.` | Inapplicable | Evaluate in context. If a physical site still needs the quantity, stop with an explanation. |
| `par`, `1/2`, `0.5junk`, `NaN`, overflow | Invalid or non-finite input for this numeric field | Reject the entire token. Keep symmetry expressions such as `1/2+x` in the symmetry parser. |

Parse signed decimal and scientific notation, including `3.45E1(12)` = 34.5
with uncertainty 1.2. Distinguish quoted text from bare null markers. Reconcile
inline uncertainties with a supplied `_atom_site.occupancy_su` and diagnose conflicts.

The [IUCr occupancy definition](https://it.iucr.org/Gb/ch4o2v0001/Iatom_site.occupancy.html)
allows a measured occupancy x within −3u ≤ x ≤ 1 + 3u for standard uncertainty u.
For example, `1.01(2)` passes that test. Without a reported uncertainty, apply
the nominal range [0, 1]. For simulation, propose requiring a physical weight in
[0, 1] even when the refinement passes the uncertainty test. Report the distinction
and require an explicit resolution. Never silently clamp or renormalize weights.

## Site identity and structural checks

1. Resolve case-insensitive tags through a documented alias table, including
   `_atom_site_occupancy` and `_atom_site.occupancy`. Check for conflicts before
   applying defaults. Preserve the supported `_atom_site_Uiso_or_equiv` spelling.
2. Require a finite, positive-volume cell and an unambiguous space-group setting.
   Verify that site columns describe the same rows, even when each individual
   loop is syntactically complete. Support a single site written without a loop.
3. Use the [unique site label](https://it.iucr.org/Gb/ch4o2v0001/Iatom_site.label.html)
   for joins and the type symbol for chemistry when supplied. Diagnose duplicate
   labels and unrecognized species. Never silently drop a physical atom.
4. Classify sites before checking physical coordinates or weights. Keep `d`, `c`
   and `calc` sites. Exclude `dum` from diffraction, probe and supercell inputs.
   Warn once per structure with the excluded labels. Fail if no physical sites
   remain. Do not infer coordinates from [attached hydrogen counts](https://www.iucr.org/__data/iucr/cifdic_html/1/cif_core.dic/Iatom_site_attached_hydrogens.html).
5. Require three finite fractional coordinates for each physical site. Coordinates
   outside the reference cell are allowed. Compare positions modulo lattice
   translations. Account for symmetry, special positions and [disorder groups](https://it.iucr.org/Gb/ch4o2v0001/Iatom_site.disorder_group.html)
   before declaring sites equivalent. Never count symmetry copies as additional
   species or merge nearby split positions solely by distance.
6. A shared site's total occupancy may be below one. The dictionary flags
   significant excess above one, with an exception for dummy sites. For a
   confirmed shared site, accept 0.83 + 0.17 and 0.6 + 0.2. Block 0.8 + 0.5
   without uncertainty. Report ambiguous groupings or excesses involving
   uncertain refinements for review. Do not assume independent uncertainties
   for correlated occupations.

## Atomic displacement parameters

Read the [per-site ADP type](https://www.iucr.org/__data/iucr/cifdic_html/1/cif_core.dic/Iatom_site_adp_type.html)
when present. Match a separate [anisotropic table by label](https://it.iucr.org/Gb/ch4o2v0001/Iatom_site_aniso.label.html),
regardless of row order. A scalar [U equivalent](https://it.iucr.org/Gb/ch4o2v0001/Iatom_site.u_iso_or_equiv.html)
can accompany a complete tensor. Use the tensor for that site and keep isotropic
values for sites described only by scalars.

The [IUCr tensor convention](https://it.iucr.org/Gb/ch4o2v0001/Iatom_site_aniso.u_11.html)
gives Bᵢⱼ = 8π² Uᵢⱼ and βᵢⱼ = 2π² aᵢ∗ aⱼ∗ Uᵢⱼ. B and U have units of Å²,
β is dimensionless, and the reciprocal lengths exclude 2π. For an isotropic U
in an oblique cell, use Uᵢⱼ = U G∗ᵢⱼ / (aᵢ∗ aⱼ∗), where G∗ is the reciprocal
metric. Preserve the C2 path for CIF B in Python and the conversion at the
engine boundary. Do not reinterpret CIF B as legacy XTL `bij`.

| Condition | Proposed action |
|---|---|
| Mixed B and U representations | Convert to common units per site. Compare equivalent representations at their reported precision. Diagnose contradictions. |
| Duplicate or unmatched tensor labels | Reject ambiguous matches. Retain a named warning for an unused extra row. Never join by row order. |
| Partial tensor or explicit unknown component | Reject unresolved components unless a crystallographic constraint determines them. Distinguish a missing component from an explicit zero. |
| All three diagonals supplied, all cross-term columns omitted | Preserve the existing diagonal interpretation as a documented compatibility assumption with a warning. Test this separately from explicit unknowns. |
| No ADP information anywhere in the structure | Propose retaining B = 0.05 Å² with one warning and recorded provenance. This is a pyEMAPS approximation. The [IUCr B definition](https://www.iucr.org/__data/iucr/cifdic_html/1/cif_core.dic/Iatom_site_B_iso_or_equiv.html) specifies no such default. |
| A site lacks a usable ADP in a partially specified structure | Report the site and require resolution. Never let an unrelated column decide between zero and 0.05. |

## Implementation sequence

Each row is a separate reviewable change. Start with failing examples for that
change. P0 covers errors that can add, remove or misweight scatterers. P1
completes ADP handling and structural validation.

| Phase | Work | Acceptance evidence |
|---|---|---|
| 1 · P0 | Preserve source information in the reader, including whether a value was quoted. Replace substring numeric conversion for scalar and loop values. Check that every site column has the same number of rows (the current `not xs and` test lets a short column through). Resolve aliases for the fields being changed. | [Reader tests](../test/regression/run_cifreader.py) cover both syntax versions, nulls, quoted markers, uncertainty, exponents, invalid suffixes, overflow, mismatched column lengths and the public error message. |
| 2 · P0 | Classify sites before materializing atoms. Preserve label associations through filtering. Report an unrecognized species as an error or a warning, not a printed message. | Exercise all eight dummy files and a dummy-only structure. Compare 1010139 against the four-site reference above. Verify `calc` and `c` still scatter. |
| 3 · P0 | Implement occupancy defaults, uncertainty checks and shared-site validation. | Extend [occupancy tests](../test/regression/run_occupancy.py) with CIF cases. In a one-site P1 cell, verify F(½) = ½ F(1) and F(0) = 0 for occupancy changes. Compare a mixed site to the weighted sum of separate complex amplitudes. |
| 4 · P1 | Most of the ADP table above is done by C2 (#313). What remains: read `_atom_site_adp_type`, warn once when a structure has no ADPs and B = 0.05 Å² is assumed, and record that assumption. | Extend [displacement tests](../test/regression/run_displacements.py) for reordered rows, missing components, inconsistent units, mixed sites and oblique cells. Compare B, U and β against exp(−hᵀβh) for multiple reflections h. |
| 5 · P1 | Complete aliases and cross-field checks for cell, site, ADP and symmetry data. Since no DDLm name is read today, this covers every field the loader uses, not only occupancy. Update the user guide, docstrings and release notes. | Equivalent tag spellings and CIF 1.1/2.0 inputs yield the same model. Conflicting aliases, mismatched columns, invalid cells and unresolved settings produce specific errors. |

### Status, 17 December 2026

Every phase is implemented, each in its own pull request, stacked in this order:

| Pull request | Work |
|---|---|
| #324 | Phase 1: source-preserving reader, strict numbers, column checks, the first aliases. Quoted numbers are text, so they are refused (CIF 1.1 syntax, paragraphs 10 and 13). |
| #325 | The CIF 1.1 and 2.0 syntax rules the reader still lacked, such as unique block names, the length limits and the byte-order mark. |
| #326 | Phase 2: dummy sites left out with a warning; an unknown element is an error. Eight files' feature baselines change. |
| #327 | Phase 3: occupancy ranges and uncertainties, shared sites including symmetry copies, the warning for an omitted occupancy column. |
| #328 | Phase 4: `_atom_site_adp_type` checks, and warnings for the default B and for unmatched tensor rows. |
| #329 | Phase 5: DDLm and older names for every field, cross-field checks, and the user guide page *Reading CIF files*. |
| #330 | Phase 5: exact space-group identification from the operators, or from pyEMAPS' own symbols. 1010188 becomes I 2/m (it loaded as C 2/m), and its diffraction and supercell baselines change. |

The release notes go in the release-prep pull request; #329 and #330 hold the draft.

The decisions above were taken as follows:

- **Out-of-range weights.** There is no override: the file must be corrected, even for a
  value within its uncertainty, such as `1.01(2)`.
- **A stricter mode.** No option is added. Each assumption is a `PyemapsWarning`, so
  Python's warning filter turns them into errors; the user guide shows how.
- **An import report.** Not done: the return types stay as they are, and the warnings and
  errors name the file, block, site, data name, value and line.

The four symmetry failures still fail, each with an error that says why: 1010115 is in a
setting of P m n 21 that pyEMAPS doesn't have, 1010197 and 1010198 are in I m a m (a
setting of No. 74 it doesn't have), and 1010195 lists 8 of Fm-3m's 192 operators.

## Regression and release checks

The starting inventory is **110 tracked CIF files, 506 site rows**. It includes
100 files directly in [test/cifdata](../test/cifdata), three in its organic
subdirectory, three in [test/cifcases](../test/cifcases) and four in [samples](../samples).
All 110 have an explicit occupancy tag. Synthetic tests must cover its absence.
100 files lack B, U and anisotropic tags, so a default change has broad impact.

- **Import every file directly.** The starting loader returned 106 structures.
  The four existing symmetry failures are 1010115, 1010195, 1010197 and 1010198.
  [Feature selection](../test/sanity_base.py) (`get_test_cases`) skips those files and
  restricts Bloch coverage. Preserve a per-file record of errors, warnings,
  excluded labels, weights and ADP assumptions.
- **Check every dummy case.** The H placeholders occur in 1010136, 1010138,
  1010139, 1010140, 1010141 and 1010155. The O placeholders occur in 1010171
  and 1010172. Compare the retained sites with explicit reference structures.
- **Verify downstream calculations.** Use X-ray and electron structure factors
  (`sftype=1` and `3`) at fixed settings. Compare real and imaginary parts by
  Miller index. Use an absolute tolerance near extinctions and record the
  numerical tolerances and build versions. Check kinematic, Bloch, probe and
  supercell results separately. Explain each changed baseline before replacing it.
- **Measure import cost.** On the same machine and build, time parsing and
  model preparation separately for the collection and a large synthetic site
  loop. Record median, spread and peak memory. Index labels once and check
  scaling as the site count grows.

Run the focused scripts and the [standard sanity suite](../DEVELOPMENT.md)
from the pyEMAPS repository with the candidate build installed.

```powershell
python test\regression\run_cifreader.py
python test\regression\run_occupancy.py
python test\regression\run_displacements.py
python test\run_features.py -bc all
python test\ci_sanity.py
```

### Decisions to review before changing behavior

- Whether to allow an explicit override for physically out-of-range weights
  that pass the dictionary uncertainty test, and how to record that choice.
- Whether to offer a stricter mode for omitted ADPs, diagonal-only tensors
  and incomplete structures with dummy sites. The compatibility proposals above
  keep existing examples usable while reporting these assumptions.
- How to expose source records, uncertainties and warnings to users who need
  a reproducible import report. The initial plan keeps existing return types.

### Verification of the references, 16 December 2026

The www.iucr.org and it.iucr.org pages refuse automated access. The statements
below were therefore checked against the DDLm dictionary file,
[COMCIFS cif_core v3.3.0](https://github.com/COMCIFS/cif_core/blob/v3.3.0/cif_core.dic):

- `_atom_site.occupancy` has no default and the range 0.0:1.0. Its description
  reads "The value must lie in the 99.97% Gaussian confidence interval
  -3u =< x =< 1 + 3u", and the sum on a site "may not significantly exceed 1.0
  unless it is a dummy site".
- `_atom_site.calc_flag`: `dum` is a "Dummy site with meaningless coordinates",
  `d` is determined from diffraction, `calc` is calculated from molecular
  geometry, and `c` abbreviates `calc`.
- Bᵢⱼ = 8π² Uᵢⱼ, and β = C U C with C = 2π² for U.
- `_atom_site.B_iso_or_equiv` has no default.
- `_atom_site.ADP_type` lists Uani, Uiso, Uovl, Umpe, Bani, Biso, Bovl and betaani.

Two statements still need a manual check: the DDL1 default of 1.0 for
`_atom_site_occupancy`, and the uncertainty of `3.45E1(12)` (1.2 is assumed above).
