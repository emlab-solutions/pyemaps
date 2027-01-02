Data folder and license
=======================

.. _Environment Variables:

Environment Variables
---------------------

The *PYEMAPS_DATA* environment variable names pyEMAPS' data folder: one place for your own
crystal files and for the results pyEMAPS saves. pyEMAPS creates the folder if it doesn't exist.
If *PYEMAPS_DATA* isn't set, the current working directory is the data folder. It also is if the
folder can't be created, and a warning says so.

When you give a crystal file name without a folder, pyEMAPS looks for it:

1. in the current working directory, then
2. in the *crystals* subfolder of the data folder.

pyEMAPS saves each kind of result in its own subfolder of the data folder, and creates the
subfolder when it's first needed:

.. code-block:: text

    %PYEMAPS_DATA%            the data folder, which needs read and write permission
    %PYEMAPS_DATA%\crystals   your crystal files (.xtl, .cif, .json)
    %PYEMAPS_DATA%\dif        kinematic diffraction plots
    %PYEMAPS_DATA%\bloch      dynamic diffraction images and plots
    %PYEMAPS_DATA%\stereo     stereodiagram plots
    %PYEMAPS_DATA%\mxtal      crystal structures (.xyz)
    %PYEMAPS_DATA%\dpdb       diffraction pattern databases

Unless you name the file yourself, a result is named after the crystal and the time it's saved, to
the second, as in *Silicon-20270102093015.im3*. If there is already a file with that name, *_2*,
*_3* and so on go after the time, so results saved in the same second don't overwrite each other.

.. note::

   The older *PYEMAPS_CRYSTALS* variable is still supported. If it's set, pyEMAPS uses its
   folder as the data folder instead, and keeps everything in that folder itself, without
   subfolders.


.. _License Activation:

License Activation
------------------

**pyEMAPS**' core features need no license. Its advanced features (4D-STEM analysis,
diffraction pattern databases and multislice) need an activated license, and you can try them
free: :doc:`../free_and_licensed` lists which features are which. Activation also
works offline, and once a license is activated, all license checks are offline. ``-l`` is the
short form of ``--license`` in the commands below.

* **Trial license**: a trial license lets you try the advanced features before you buy.
  When it ends, the advanced features stop and the core features carry on. It can be converted
  or upgraded to a production license later. Activating it needs an internet connection:

  .. code-block:: console

     pyemaps --license trial

  Each computer gets one trial. The license server decides: if the computer has had its trial,
  the command says so.

* **License activation token**: activates a trial or production license, online or offline.
  Write to support@emlabsoftware.com for a token. It has 19 characters, in the form
  ``XXXX-XXXX-XXXX-XXXX``, where each X is a letter or digit:

  .. code-block:: console

     pyemaps --license XXXX-XXXX-XXXX-XXXX

  Without an internet connection, the command activates the license offline, in three steps
  that it explains as it goes:

  1. It writes an activation request file, ``ls_activation.req``, to your desktop.
  2. On any computer with internet, you upload that file to LicenseSpring's offline activation
     page, https://offline.licensespring.com, and get a response file, ``ls_activation.lic``.
     You put the response file on the desktop of the computer you're activating.
  3. You confirm, and the license is activated. pyEMAPS then deletes both files from the
     desktop: the license is saved where pyEMAPS keeps it (see below).

* **License information**: shows whether a license is activated and valid, and if it is, its
  details. Its last line names the license file:

  .. code-block:: console

     pyemaps --license info

  When a trial has ended, it says so, and, if the license server would grant this computer a
  new trial, it says that ``pyemaps --license trial`` starts one.

One license for the whole computer
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A trial or production license is activated on one computer, and every user account on that
computer shares it: activate it once, from any account, and pyEMAPS finds it from all of them.
The license file is

.. code-block:: text

   C:\ProgramData\EMLabSolutionsInc\pyEMAPS\license\ls_activation.lic

pyEMAPS creates the ``license`` folder so that every user of the computer can read and update
the license in it.

* **Licenses from earlier versions** were kept in each account's own folder,
  ``%LOCALAPPDATA%\EMLabSolutionsInc\pyEMAPS``, or, before December 2024, in
  ``C:\ProgramData\EMLabSolutionsInc\pyEMAPS``. There's nothing to do: the first time pyEMAPS
  runs, it copies the license it finds there to the shared folder. A current license is
  preferred to an expired one. The old copies stay where they are, so an earlier version still
  finds them.
* **If the shared folder can't be written**, as on some managed computers, pyEMAPS keeps the
  license in the account's own folder, as earlier versions did, and other accounts don't see
  it. Ask your IT department to let users write to
  ``C:\ProgramData\EMLabSolutionsInc\pyEMAPS\license``, or write to
  support@emlabsoftware.com.
* **Don't edit or move the license file.** It's tied to this computer: to use pyEMAPS on
  another computer, activate a license there.
