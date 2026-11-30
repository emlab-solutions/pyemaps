Inorganic crystals
==================

Metals, semiconductors, oxides and other inorganic crystals make up nearly all of the built-in
crystal library. This page lists the library, and shows how to construct a crystal structure
from a unit cell.

Built-in crystals
-----------------

:py:meth:`~pyemaps.crystals.Crystal.list_all_builtin_crystals` returns the names of the built-in
crystals:

.. code-block:: python

   from pyemaps import Crystal

   print(Crystal.list_all_builtin_crystals())

The library has 44 crystals. All but Pentacene, an organic crystal (see :doc:`organic`), are
inorganic:

::

   'Aluminium', 'AluminiumOxide', 'Aluminium_FCC', 'BariumTitanate_180k',
   'BariumTitanate_270k', 'BariumTitanate_Tetra', 'BiMnO3', 'Boron_Tetra',
   'CadmiumSelenide_Hex', 'CadmiumSulfide_Cubic', 'CadmiumSulfide_Hex',
   'Chromium_BCC', 'CopperOxide', 'Copper_FCC', 'CoSb3_Skutterudite',
   'Cu2O_Cuprite', 'Diamond', 'ErbiumPyrogermanate', 'FePd_Tetra',
   'FeS2_Pyrite', 'GalliumAntimonide', 'GalliumArsenide', 'GalliumNitride',
   'Germanium', 'Gold_FCC', 'IndiumArsenide', 'LaMnO3',
   'LeadZirconateTitanate', 'Li2MnO3', 'limno2', 'NaFeO2', 'Nb3Sn',
   'Pentacene', 'Silicon', 'StrontiumTitanate', 'TelluriumDioxide',
   'TinDioxide_RT', 'TitaniumDioxide_Anatase', 'TitaniumDioxide_Rutile',
   'TungstenDiselenide', 'VanadiumDioxide_RT', 'ZincOxide', 'Zinc_HCP',
   'ZirconiumNitride'

Constructing crystal structures
-------------------------------

:py:meth:`~pyemaps.crystals.Crystal.generateMxtal` builds a block of the crystal's atomic
structure (a supercell) from its unit cell, and
:py:meth:`~pyemaps.crystals.Crystal.writeXYZ` saves it as an ``.xyz`` file:

.. code-block:: python

   from pyemaps import Crystal

   si = Crystal.from_builtin('Silicon')
   mx = si.generateMxtal()
   si.writeXYZ(mx)

The file is saved in the *mxtal* subfolder of the data folder. Tools such as
`Jmol <https://jmol.sourceforge.net/>`_ can import it to show the structure in 3D.

.. figure:: ../../_static/images/mxtal01.png
   :alt: Silicon's 3 x 3 x 3 block from generateMxtal, drawn as balls and sticks down [110]

   The block this example builds, 3 × 3 × 3 cells of Silicon, drawn as balls and sticks in
   Jmol's colors and viewed down [110], where the diamond structure's hexagonal channels show.
   The drawing isn't made by pyEMAPS.
