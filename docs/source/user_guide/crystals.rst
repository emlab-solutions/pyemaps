Crystals
========

Every pyEMAPS simulation and calculation starts from a :py:class:`~pyemaps.crystals.Crystal`
object loaded with crystal data. This example loads Silicon from the built-in crystal library
with :py:meth:`~pyemaps.crystals.Crystal.from_builtin`:

.. code-block:: python

   from pyemaps import Crystal

   si = Crystal.from_builtin('Silicon')

The crystal is then ready for simulations and calculations.

Crystals can also be loaded from your own data:

* :py:meth:`~pyemaps.crystals.Crystal.from_xtl`: an EMAPS ``.xtl`` file
* :py:meth:`~pyemaps.crystals.Crystal.from_cif`: a CIF file
* :py:meth:`~pyemaps.crystals.Crystal.from_json`: a JSON file
* :py:meth:`~pyemaps.crystals.Crystal.from_dict`: a Python dictionary

A file name without a folder is looked for in the current working directory, then in the data
folder. See :doc:`configuration`. :doc:`crystals/cif` gives what pyEMAPS reads from a CIF
file, under which data names, and what it checks.

The crystals are in two groups:

.. grid:: 1 2 2 2
   :gutter: 2

   .. grid-item-card:: Inorganic crystals
      :link: crystals/inorganic
      :link-type: doc

      The built-in crystal library, and constructing crystal structures (supercells).

   .. grid-item-card:: Organic crystals
      :link: crystals/organic
      :link-type: doc

      Molecular crystals from CIF files, hydrogen atoms included: their structures and Bloch
      images.

.. toctree::
   :hidden:

   crystals/inorganic
   crystals/organic
   crystals/cif
