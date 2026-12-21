# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
.. Author:             EMLab Solutions, Inc.
.. Date Created:       May 07, 2022  
'''
def add_powder(target):
   
    try:
        from . import powder

    except ImportError as e:               
        print(f"Error: required module pyemaps.powder not found")
        
    def plotPowder(self, pw):

        """
        Plot a powder diffraction profile from :py:meth:`~pyemaps.crystals.Crystal.generatePowder`.

        :param pw: the profile: a 2 × N array of scattering angles and intensities.
        :type pw: numpy.ndarray, required
        :raise ValueError: if *pw* doesn't have two rows.
        """
        import numpy as np
        import matplotlib.pyplot as plt

        xdim, _ = np.shape(pw)
        if xdim !=2:
            raise ValueError("Failed to plot: data error")
        
        fig, ax = plt.subplots()
        # canvas.set_window_title was removed in matplotlib 3.6
        if fig.canvas.manager is not None:
            fig.canvas.manager.set_window_title('PYEMAPS')
        fig.suptitle("Electron Powder Diffraction", fontsize=14, fontweight='bold')

        ax.set_title(self.name)
        
        ax.set_ylabel('Intensity')
        ax.set_xlabel('Scattering Angle 2\u03F4 (Rad)')
        ax.plot(pw[0], pw[1], 'b')

        plt.show()

    def generatePowder(self,
            kv = 100, 
            t2max = 0.05, 
            smax = 1.0, 
            eta = 1.0, 
            gamma = 0.001, 
            absp = 0, 
            bg = False,
            bamp = 0.35, 
            bgamma = 0.001, 
            bmfact = 0.02):
        """
        Calculate the crystal's electron powder diffraction profile.

        :param kv: accelerating voltage, in kV.
        :type kv: int or float, optional
        :param t2max: largest scattering angle 2θ, in radians.
        :type t2max: float, optional
        :param smax: largest sin(θ)/λ, in 1/Å.
        :type smax: float, optional
        :param eta: mixing coefficient of the pseudo-Voigt peak shape, from 0 to 1:
            ``eta * Lorentzian + (1 - eta) * Gaussian``. 1 is purely Lorentzian, 0 purely
            Gaussian.
        :type eta: float, optional
        :param gamma: peak full width at half maximum, in radians.
        :type gamma: float, optional
        :param absp: 1 to include absorption structure factors, 0 (the default) not to.
        :type absp: int, optional
        :param bg: add a background.
        :type bg: bool, optional
        :param bamp: background amplitude.
        :type bamp: float, optional
        :param bgamma: background width.
        :type bgamma: float, optional
        :param bmfact: background exponential damping factor.
        :type bmfact: float, optional
        :return: a 2 × 1000 array: the first row holds the scattering angles 2θ (radians), the
            second the intensities.
        :rtype: numpy.ndarray
        :raise ValueError: if *kv*, *t2max*, *smax* or *gamma* isn't a positive number, *eta*
            isn't between 0 and 1, or, with *bg*, *bgamma* or *bmfact* isn't positive.
        :raise ~pyemaps.errors.PowderError: if the calculation fails, for example when more than
            50,000 distinct d-spacings lie within *smax*, as they can for large unit cells; lower
            *smax* then.

        To plot the result, pass it to :py:meth:`~pyemaps.crystals.Crystal.plotPowder`.
        """
        import math
        import numpy as np
        from numpy import asfortranarray as farray
        from .. import PowderError

        # Invalid values used to reach a STOP in emaps, which ended the Python process (#119).
        def number(name, v):
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise ValueError(f'{name} must be a number, not {v!r}') from None
            if not math.isfinite(v):
                raise ValueError(f'{name} must be finite, not {v}')
            return v

        for name, v in (('kv', kv), ('t2max', t2max), ('smax', smax), ('gamma', gamma)):
            if number(name, v) <= 0:
                raise ValueError(f'{name} must be positive, not {v}')
        if float(gamma) <= 1e-17:       # emaps' own limit for the peak width
            raise ValueError(f'gamma must be greater than 1e-17, not {gamma}')
        if not 0 <= number('eta', eta) <= 1:
            raise ValueError(f'eta must be between 0 and 1, not {eta}')
        if bg:
            for name, v in (('bamp', bamp), ('bgamma', bgamma), ('bmfact', bmfact)):
                number(name, v)
            if float(bgamma) <= 0 or float(bmfact) <= 0:
                raise ValueError(f'bgamma and bmfact must be positive, not {bgamma} and {bmfact}')

        self.load()
          
        rawP = farray(np.zeros((2,1000), dtype=np.float32))
       
        ret = powder.generate_powder(rawP, kv=kv, t2max=t2max, 
                smax = smax, eta=eta, gamma=gamma, isab = absp, 
                isbgdon = bg, bamp = bamp, bgamma = bgamma, 
                bmfact = bmfact)

        if ret == 2:
            # emaps 2.13.0 and later: an input the checks above didn't catch
            raise ValueError(f'invalid powder input for {self.name}')
        if ret == 3:
            # emaps after 2.14.0; earlier ones printed a line for each reflection over the limit
            # and returned 1
            raise PowderError(f'more than 50,000 distinct d-spacings within smax {smax:g} for '
                              f'{self.name}; lower smax and retry')
        if ret != 0:
            raise PowderError(f'emaps failed for {self.name} (code {ret}); with a large unit '
                              f'cell, lower smax and retry')

        return rawP
    
    target.generatePowder = generatePowder
    target.plotPowder = plotPowder

    return target