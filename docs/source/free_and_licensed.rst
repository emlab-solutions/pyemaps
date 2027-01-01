Free and Licensed Features
==========================

**Most of pyEMAPS is free, with no license, no sign-up and no time limit.** Install it with
``pip install pyemaps`` and start simulating. A few advanced features need a license, and you
can try all of them free.

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: :fas:`unlock` Core features: free, no license

      Everything you need for electron diffraction simulations and crystallography:

      * crystals: the built-in library, CIF files, your own data, structures (``generateMxtal``),
        stereodiagrams and structure factors;
      * kinematic diffraction: spot patterns, Kikuchi and HOLZ lines, CBED and powder patterns;
      * dynamical diffraction (Bloch wave): CBED and large-angle CBED patterns and scattering
        matrices;
      * electron lenses and probes: probes, Ronchigrams, contrast transfer functions, HREM images
        and crystal potentials;
      * reading experimental images and 4D-STEM data files.

   .. grid-item-card:: :fas:`key` Advanced features: free trial

      For experimental 4D-STEM data and thick crystals:

      * **4D-STEM analysis**: indexing diffraction patterns, orientation and phase maps, virtual
        bright and dark field and masked images, and averaging, comparing, grouping and
        transforming patterns;
      * **diffraction pattern databases** (:py:meth:`~pyemaps.crystals.Crystal.generateDPDB`),
        which the indexing searches;
      * **multislice** simulations of thick crystals: exit waves and Ronchigrams.

      Try them free:

      .. code-block:: console

         pyemaps -l trial

Try the advanced features
-------------------------

1. **Start the free trial.** Run ``pyemaps -l trial`` once, on the computer you'll use. It needs
   an internet connection for that one step. Every advanced feature then works until the trial ends;
   ``pyemaps -l info`` shows the days left.
2. **Keep using them with a license.** :ref:`Request a license <contact:Licenses>` by email;
   you receive a license activation token, and ``pyemaps -l <token>`` activates it. A license
   doesn't expire.
3. **Check at any time** with ``pyemaps -l info``: it shows whether a license is active and, for
   a trial, how many days are left.

Questions people ask
--------------------

**Do I need a license to use pyEMAPS?** No. The core features never need one, and never stop
working.

**What happens when the trial ends?** The advanced features stop, with a message that says so;
the core features carry on as before. Nothing else changes, and nothing is uninstalled.

**What if I use an advanced feature without a license?** It stops at once with a
:py:class:`~pyemaps.errors.LicenseError` (for the 4D-STEM features, an
:py:class:`~pyemaps.errors.XDPImageError`) that says the feature is licensed and how to start the
free trial. You don't lose any other work.

**Do I need to stay online?** No. Only activation needs the internet: after that, every license
check is offline.

**Is the license tied to one computer?** Yes: a trial or a license is activated on one computer,
and every user account on that computer shares it. :ref:`License Activation` has the details,
including where the license is kept and activating offline with a token.

**Is the assistant free?** Yes: ``pyemaps -a`` and its crystal tools need no license. Its
4D-STEM tools run the 4D-STEM features, so they need a license or the trial, as the features do.
See :doc:`user_guide/assistant`.

**Is it free for academic use?** The core features are free for everyone. For the advanced
features, :ref:`write to us <contact:Licenses>` about your use: academic or commercial, and
how many users or computers.

See :doc:`license` for the license terms.
