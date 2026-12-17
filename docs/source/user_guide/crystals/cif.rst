Reading CIF files
=================

:py:meth:`~pyemaps.crystals.Crystal.from_cif` reads a crystal from a Crystallographic
Information File (CIF), in CIF 1.1 or CIF 2.0 syntax. It reads the file's first data block,
and names the crystal after it, in lower case: ``data_Si`` gives the crystal ``si``.

pyEMAPS uses the values as the file gives them. A value it can't use as written stops the
import with an error that names the file, the data block, the site, the data name, the value
and its line, and says what to change. Where pyEMAPS has to assume something, it warns instead.

.. code-block:: python

   from pyemaps import Crystal

   si = Crystal.from_cif('Si_COD_2102763.cif')

Data names
----------

Every data item can be written under its DDL1 name (the CIF core dictionary 2.4) or its DDLm
name (the core dictionary 3), and some under an older name too. A file may mix them. It may
also give one item under two names, as long as the values agree: if they don't, the import
stops and names both. Data names are case-insensitive.

.. list-table::
   :header-rows: 1
   :widths: 22 40 38

   * - Item
     - DDL1 names
     - DDLm name
   * - Cell
     - ``_cell_length_a`` (also ``b``, ``c``), ``_cell_angle_alpha`` (also ``beta``, ``gamma``)
     - ``_cell.length_a``, ``_cell.angle_alpha``, ...
   * - Site label and element
     - ``_atom_site_label``, ``_atom_site_type_symbol``
     - ``_atom_site.label``, ``_atom_site.type_symbol``
   * - Coordinates
     - ``_atom_site_fract_x`` (also ``y``, ``z``)
     - ``_atom_site.fract_x``, ...
   * - Occupancy
     - ``_atom_site_occupancy``, ``_atom_site_occupancy_su``
     - ``_atom_site.occupancy``, ``_atom_site.occupancy_su``
   * - Dummy sites
     - ``_atom_site_calc_flag``
     - ``_atom_site.calc_flag``
   * - Displacement type
     - ``_atom_site_adp_type``, or the older ``_atom_site_thermal_displace_type``
     - ``_atom_site.ADP_type``
   * - Isotropic B and U
     - ``_atom_site_B_iso_or_equiv``, ``_atom_site_U_iso_or_equiv`` (or
       ``_atom_site_Uiso_or_equiv``)
     - ``_atom_site.B_iso_or_equiv``, ``_atom_site.U_iso_or_equiv``
   * - Displacement tensors
     - ``_atom_site_aniso_label``, ``_atom_site_aniso_U_11`` (also ``B``, ``beta``, and
       ``22``, ``33``, ``12``, ``13``, ``23``)
     - ``_atom_site_aniso.label``, ``_atom_site_aniso.U_11``, ...
   * - Space group number
     - ``_space_group_IT_number``, or the older ``_symmetry_Int_Tables_number``
     - ``_space_group.IT_number``
   * - Hermann-Mauguin symbol
     - ``_symmetry_space_group_name_H-M``, ``_space_group_name_H-M_alt``
     - ``_space_group.name_H-M_full``, ``_space_group.name_H-M_alt``,
       ``_space_group.name_H-M_ref``
   * - Symmetry operators
     - ``_space_group_symop_operation_xyz``, or the older ``_symmetry_equiv_pos_as_xyz``
     - ``_space_group_symop.operation_xyz``

pyEMAPS also reads two names of its own: ``_symmetry_space_group_setting``, the setting
of the space group in its database (see `Space group`_), and the symbol in
``_cod_original_sg_symbol_H-M``, which the Crystallography Open Database writes.

Numbers and unknown values
--------------------------

A number must be the whole value, as in ``0.5``, ``-1.5e-2`` or ``5.4307(2)``, where the
digits in parentheses give its standard uncertainty. ``1/2``, ``0.5junk``, ``NaN`` and
``par`` aren't numbers. A quoted value, such as ``'0.5'``, is text in CIF, so write numbers
without quotes.

``?`` (unknown) and ``.`` (inapplicable) are allowed wherever pyEMAPS doesn't need the value.
For a value it needs, such as a coordinate, the import stops: supply a measured or an
explicitly assumed value.

The unit cell
-------------

The six cell parameters must be single numbers: positive lengths, and angles more than 0 and
less than 180 degrees that make a cell. Each angle must be less than the sum of the other two,
and the three less than 360 degrees together.

Atom sites
----------

Every column of the site table must have one value for each site, even when a column is in a
separate table.

* **Labels.** Each site needs its own label: the tensor table finds sites by their labels.
  A ``?`` label names no site.
* **Elements.** The element comes from ``_atom_site_type_symbol``, which an ion's charge may
  follow, as in ``Fe3+``, or from the label if the file has no type symbols. An element
  pyEMAPS doesn't know stops the import.
* **Dummy sites.** A site flagged ``dum`` by ``_atom_site_calc_flag`` has coordinates without
  meaning, so it's left out, with a warning that names it. Sites flagged ``d``, ``calc`` or
  ``c``, or not flagged, are atoms.
* **Occupancies.** Each occupancy is used as written and must be from 0 to 1. None is
  clamped or rescaled: ``1.01(2)`` stops the import, though it's within 3 standard
  uncertainties of 1. Without an occupancy column, every site is fully occupied (1.0, the
  core dictionary's default), with a warning.
* **Shared positions.** Sites at one position share at most one full site: their occupancies
  add up to at most 1, allowing for the rounding of the values as written. Sites are at one
  position if their coordinates agree after a lattice translation or one of the file's
  symmetry operators, so a site listed again as a symmetry copy of another stops the import.

Displacement parameters
-----------------------

A site's displacement parameters are an isotropic B or U, or a tensor of U, B or beta in the
tensor table, found by the site's label. A tensor takes precedence over an isotropic value
for the same site. B and U given for one site must agree.

* A site's ``_atom_site_adp_type`` must agree with its data: ``Uani``, ``Bani`` and
  ``betaani`` need a tensor, and ``Uiso`` and ``Biso`` can't have one.
* A file without any displacement parameters gets pyEMAPS' default isotropic
  B = 0.05 Å² for every site, with a warning: it isn't a value of the crystal. In a file that
  has some, every site needs its own.
* A tensor given by its three diagonal components alone is taken as having zero cross terms,
  with a warning; write the zeros to silence it.
* A tensor row whose label isn't in the site table is ignored, with a warning.

Space group
-----------

pyEMAPS simulates a crystal in one of the space group settings of its own database, so the
import finds the setting that the file's data describe.

* **Symmetry operators.** When the file lists them, they decide. They must be exactly the
  operators of one of pyEMAPS' settings, with its axes, origin and centring translations:
  each operator in the file must be one of the setting's, and each of the setting's must be
  in the file. A CIF lists every operator, including the identity with each centring
  translation, such as ``x+1/2,y+1/2,z+1/2`` in a body-centred cell. Each operator must be
  written with ``x``, ``y`` and ``z`` and fractions or decimals, such as ``-x+1/2,y,-z``, in
  any order, case and spacing, and its translation may differ by a lattice translation, as
  ``x-1/2`` does from ``x+1/2``. The setting is looked for among those of the space group
  number, if the file gives one, or else among all. If the operators belong to another space
  group, the error says which.
* **Number.** The number must be from 1 to 230. Without operators, a number that has one
  setting in pyEMAPS needs nothing more.
* **Symbol.** Without operators, the Hermann-Mauguin symbol chooses among the number's
  settings, or names the space group when there's no number. It must be one of pyEMAPS' own
  short symbols, such as ``P 21/c`` or ``F d -3 m``. Spaces, case, underscores and a suffix
  such as ``:2`` don't matter. A full symbol, such as ``P 1 21/c 1``, isn't read: give the
  number or the operators instead. The first symbol pyEMAPS knows is used, from
  ``_symmetry_space_group_name_H-M``, ``_space_group_name_H-M_alt``,
  ``_space_group.name_H-M_ref`` and ``_cod_original_sg_symbol_H-M``, in that order.
* **Setting.** ``_symmetry_space_group_setting`` chooses among the settings that the other
  data name, and must agree with the operators.

If the data still name more than one setting, as the symbol ``P 21/n`` does (settings 2 and 5
of space group 14), the import stops with a :py:class:`~pyemaps.errors.SPGError` that lists
them: give the operators, or choose a setting.

Warnings
--------

pyEMAPS' warnings are :py:class:`~pyemaps.errors.PyemapsWarning`, so Python's warning
filters control them. To stop on any assumption instead, turn them into errors:

.. code-block:: python

   import warnings
   from pyemaps import Crystal, PyemapsWarning

   with warnings.catch_warnings():
       warnings.simplefilter('error', PyemapsWarning)
       cr = Crystal.from_cif('my_crystal.cif')   # raises PyemapsWarning on any assumption
