# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

'''
Phase maps of 4D-STEM scans: which of several crystal phases each pattern belongs to, made by
:py:meth:`StackImage.mapPhases <pyemaps.stackimg.StackImage.mapPhases>`. Phase mapping is
experimental, as orientation mapping is.
'''

import numpy as np

from .orientmap import (OrientationMap, _FIELDS, _LATER_FIELDS, _corrected, _params_text,
                        _read_params)

#: The phase of a pattern that has none: it has no peaks, or, with the corrected spacing score, no
#: phase fits it better than by chance.
PM_NONE = -1

# a colour per phase, then grey for ambiguous patterns and black for none
_PHASE_COLOURS = np.array([[0.12, 0.47, 0.71], [1.0, 0.5, 0.05], [0.17, 0.63, 0.17],
                           [0.84, 0.15, 0.16], [0.58, 0.4, 0.74], [0.55, 0.34, 0.29],
                           [0.89, 0.47, 0.76], [0.74, 0.74, 0.13], [0.09, 0.75, 0.81],
                           [0.5, 0.5, 0.0]])
_AMBIGUOUS_COLOUR = np.array([0.6, 0.6, 0.6])

_SCORES = ('spacing', 'explained', 'predicted', 'chance', 'corrected')

# the arrays of PhaseMap._evidence, besides each phase's spacings
_EVIDENCE = ('peaks', 'counts', 'rindex', 'indexed')


class PhaseMap:
    '''
    The crystal phase at each pattern of a 4D-STEM scan, from
    :py:meth:`StackImage.mapPhases <pyemaps.stackimg.StackImage.mapPhases>`, with each phase's
    orientation map unless it was made with ``orientations=False``. Arrays have the scan's shape,
    ``(rows, columns)``; the scores have one more axis, for the phase. Phase mapping is experimental;
    see *mapPhases*.

    Each pattern is indexed against every phase's database, and emaps scores each phase from
    0 to 1:

    - ``spacing``: how well the distances of the pattern's peaks from its centre match the
      phase's reflection spacings, with the camera constant. It needs no orientation, and it
      tells apart phases that differ only in their lattice constants.
    - ``explained``: the share of the peaks the indexing matched to the phase's database.
    - ``predicted``: the share of the matched database pattern's predicted intensity that has a
      peak where it's predicted.

    The last two come from the indexing, and are NaN in a map made without it
    (``orientations=False``).

    A phase with many reflection spacings has a high ``spacing`` on any pattern, because every
    peak is close to one of them. Two more scores show and correct that (NaN with emaps 2.16.0
    or earlier, and in the maps saved with it):

    - ``chance``: the spacing score the phase would have if the pattern's peaks were anywhere
      near where they are: the mean over distances up to *spacing_window* either way.
    - ``corrected``: the spacing score with chance taken out, (spacing - chance) / (1 - chance):
      0 is no better than chance, 1 a perfect match, and below 0 worse than chance.

    The phase is the one with the best score: the spacing (or, with *spacing_score*
    ``'corrected'``, the corrected one), plus, with a nonzero *orientation_weight*, the harmonic
    mean of explained and predicted where that phase's indexing is reliable. ``confidence`` is how
    far it leads the second best; patterns below the threshold are ``ambiguous``. With the
    corrected score, a pattern no phase fits better than by chance has no phase.

    No settings are best for every sample. :py:meth:`decide` makes a new map from this one with
    other settings, without indexing the patterns again.

    :ivar names: the phases' names, in order; ``phase`` indexes them.
    :ivar phase: the phase of each pattern, or :py:data:`PM_NONE`.
    :ivar ambiguous: True where the best phase doesn't lead clearly.
    :ivar confidence: the best phase's lead over the second.
    :ivar maps: each phase's :py:class:`~pyemaps.orientmap.OrientationMap`; empty in a map made with
        ``orientations=False``.
    :ivar params: the settings the map was made with, by name.
    '''

    def __init__(self, names, maps, phase, ambiguous, confidence, best, spacing, explained,
                 predicted, params=None, chance=None, corrected=None, evidence=None,
                 scan_shape=None):
        self.names = tuple(str(n) for n in names)
        self.maps = list(maps)
        # maps is empty in a map without orientations, and scan_shape then has to be given
        self.scan_shape = self.maps[0].scan_shape if self.maps else tuple(scan_shape)
        shape = self.scan_shape
        n = len(self.names)
        self.phase = np.asarray(phase, dtype=np.int8).reshape(shape)
        self.ambiguous = np.asarray(ambiguous, dtype=bool).reshape(shape)
        self.confidence = np.asarray(confidence, dtype=np.float32).reshape(shape)
        self.best = np.asarray(best, dtype=np.float32).reshape(shape)
        self.spacing = np.asarray(spacing, dtype=np.float32).reshape(shape + (n,))
        self.explained = np.asarray(explained, dtype=np.float32).reshape(shape + (n,))
        self.predicted = np.asarray(predicted, dtype=np.float32).reshape(shape + (n,))
        for name, v in (('chance', chance), ('corrected', corrected)):
            v = np.full(shape + (n,), np.nan) if v is None else v
            setattr(self, name, np.asarray(v, dtype=np.float32).reshape(shape + (n,)))
        self.params = dict(params or {})
        # what decide() needs besides the scores: the distances of the patterns' peaks from the
        # centre in pixels, one pattern after the other ('peaks'), how many each has ('counts'),
        # each phase's reflection spacings in 1/A ('spacings', a list), and for each pattern and
        # phase the reliability index ('rindex') and whether it was indexed ('indexed'). None if
        # emaps doesn't give them (2.16.0 or earlier).
        self._evidence = evidence

    def __repr__(self):
        f = self.fractions()
        parts = ', '.join(f'{k} {100 * v:.0f}%' for k, v in f.items())
        known = [f'{k} {v:.2f}' for k, v in self.chance_level().items() if np.isfinite(v)]
        chance = f'; spacing score by chance: {", ".join(known)}' if known else ''
        return (f'PhaseMap({self.scan_shape[0]} x {self.scan_shape[1]} patterns: {parts}; '
                f'{np.count_nonzero(self.ambiguous)} ambiguous{chance})')

    def _need_orientations(self):
        if not self.maps:
            raise ValueError('This map has no orientations: it was made with orientations=False. '
                             "Map the phases again without that, or one phase's orientations with "
                             'mapOrientation')

    def chance_level(self):
        '''
        Each phase's spacing score by chance, as ``{name: score}``: the median of ``chance`` over
        the patterns with peaks, NaN where it isn't known. The higher it is, the less the plain
        spacing score says about that phase. Above 1 - *min_confidence*, another phase can hardly
        lead it clearly even with a perfect score of 1: use ``spacing_score='corrected'``.
        '''
        out = {}
        for p, name in enumerate(self.names):
            v = self.chance[..., p]
            v = v[np.isfinite(v)]
            out[name] = float(np.median(v)) if v.size else np.nan
        return out

    def decide(self, spacing_score=None, min_confidence=None, spacing_tol=None,
               spacing_window=None, min_rindex=None, orientation_weight=None):
        '''
        Decide the phases again with other settings, without indexing the patterns again. This
        map doesn't change: the result is a new one, with the same orientation maps, that keeps
        its settings in ``params``. It's the map :py:meth:`StackImage.mapPhases
        <pyemaps.stackimg.StackImage.mapPhases>` would make with those settings, but it takes
        seconds. This is a licensed feature, as *mapPhases* is.

        Each parameter is *mapPhases*'s, and None keeps this map's value. Other camera constants,
        centres, peak search settings and databases need a new run of *mapPhases*.

        Settings can always be found that make a map look right. Choose them on an area whose
        phase is known, or compare how the phases' shares change with them.

        :param spacing_score: ``'plain'`` or ``'corrected'``, the spacing score to compare the
            phases by.
        :param min_confidence: the lead over the second-best phase below which a pattern is
            ambiguous.
        :param spacing_tol: how far a peak may be from a reflection spacing, in pixels.
        :param spacing_window: how far the peaks are moved either way for the score by chance, in
            pixels.
        :param min_rindex: the reliability index from which a phase's indexing adds its score.
        :param orientation_weight: the weight of the indexing's score; 0 for a map without
            orientations.
        :return: the new map.
        :rtype: PhaseMap
        :raise ~pyemaps.errors.XDPImageError: if the map was made with emaps 2.16.0 or earlier,
            which doesn't give what this needs, a setting is invalid, or there's no valid license.
        '''
        from .errors import XDPImageError
        from .stackimg import (stem4d, _check_phase_map, _check_spacing, _decide_phases,
                               _no_indexing, _warn_chance)

        ev = self._evidence
        if ev is None:
            raise XDPImageError("This map can't be decided again: it was made with emaps 2.16.0 or "
                                'earlier. Map the phases again with mapPhases')
        if not hasattr(stem4d, 'phaseMapRescore'):
            raise XDPImageError('Deciding a map again needs a newer emaps: '
                                'pip install --upgrade emaps')
        given = dict(spacing_score=spacing_score, min_confidence=min_confidence,
                     spacing_tol=spacing_tol, spacing_window=spacing_window,
                     min_rindex=min_rindex, orientation_weight=orientation_weight)
        params = dict(self.params, **{k: v for k, v in given.items() if v is not None})
        now = {k: params[k] for k in given}
        _check_spacing(now['spacing_score'], now['spacing_tol'], now['spacing_window'])
        if now['orientation_weight'] and not self.maps:
            raise XDPImageError('orientation_weight needs the orientations: this map was made with '
                                'orientations=False')

        n = len(self.names)
        npat = self.phase.size
        index = np.stack([np.nan_to_num(v.reshape(npat, n))
                          for v in (self.explained, self.predicted, ev['rindex'], ev['indexed'])],
                         axis=-1)
        _check_phase_map(stem4d.phaseMapBegin(npat, n), 'start the phase map')
        try:
            _check_phase_map(stem4d.phaseMapSpacing(int(now['spacing_score'] == 'corrected'),
                                                    float(now['spacing_window'])),
                             'set the spacing score')
            for p, name in enumerate(self.names):
                _check_phase_map(stem4d.phaseMapSetRadii(p, ev['spacings'][p]),
                                 f'set the reflection spacings of {name}')
            _check_phase_map(stem4d.phaseMapRescore(float(params['cc']), float(now['spacing_tol']),
                                                    ev['peaks'], ev['counts'],
                                                    index.astype(np.float32).ravel()),
                             'score the patterns')
            arrays, _, _ = _decide_phases(npat, n, now['min_confidence'], now['min_rindex'],
                                          now['orientation_weight'])
        finally:
            stem4d.phaseMapEnd()
        if not self.maps:
            _no_indexing(arrays)
        pm = PhaseMap(self.names, self.maps, params=params, evidence=ev,
                      scan_shape=self.scan_shape, **arrays)
        if now['spacing_score'] == 'plain' and not now['orientation_weight']:
            _warn_chance(pm, now['min_confidence'])
        return pm

    def decided(self):
        '''True where the pattern has a phase that leads clearly.'''
        return (self.phase >= 0) & ~self.ambiguous

    def fractions(self, include_ambiguous=False):
        '''
        Each phase's share of the decided patterns (or, with *include_ambiguous*, of all the
        patterns with a phase), as ``{name: fraction}``.
        '''
        mask = (self.phase >= 0) if include_ambiguous else self.decided()
        total = max(int(np.count_nonzero(mask)), 1)
        return {name: np.count_nonzero(mask & (self.phase == p)) / total
                for p, name in enumerate(self.names)}

    def orientation(self):
        '''
        Each pattern's orientation from its phase's orientation map, shape
        ``(rows, columns, 3, 3)``; NaN where the pattern has no phase or that phase's indexing
        failed. A map without orientations raises ValueError.
        '''
        self._need_orientations()
        out = np.full(self.scan_shape + (3, 3), np.nan)
        for p, m in enumerate(self.maps):
            sel = self.phase == p
            out[sel] = m.orientation[sel]
        return out

    def ipf_colors(self, min_rindex=5.0, background=(0.0, 0.0, 0.0)):
        '''
        Inverse pole figure colours of each pattern's orientation, from its phase's orientation
        map (see :py:meth:`OrientationMap.ipf_colors
        <pyemaps.orientmap.OrientationMap.ipf_colors>`), shape ``(rows, columns, 3)``.
        Ambiguous patterns, and those without a reliable orientation, get *background*. A map
        without orientations raises ValueError.
        '''
        self._need_orientations()
        rgb = np.empty(self.scan_shape + (3,))
        rgb[:] = background
        for p, m in enumerate(self.maps):
            sel = self.decided() & (self.phase == p)
            rgb[sel] = m.ipf_colors(min_rindex, background)[sel]
        return rgb

    def phase_colors(self):
        '''A colour per phase at each pattern, shape ``(rows, columns, 3)``: grey where
        ambiguous, black where no phase.'''
        rgb = np.zeros(self.scan_shape + (3,))
        for p in range(len(self.names)):
            rgb[self.phase == p] = _PHASE_COLOURS[p % len(_PHASE_COLOURS)]
        rgb[(self.phase >= 0) & self.ambiguous] = _AMBIGUOUS_COLOUR
        return rgb

    def show(self, kind='phase', min_rindex=5.0, title=None, show=True):
        '''
        Plot the map.

        :param kind: ``'phase'`` for the phases, with a legend that gives each phase's share and
            its spacing score by chance (see :py:meth:`chance_level`); ``'confidence'``; ``'ipf'``
            for each pattern's orientation colours from its phase; or ``'spacing'``,
            ``'explained'``, ``'predicted'``, ``'chance'`` or ``'corrected'`` for that score of
            each phase. ``'ipf'``, ``'explained'`` and ``'predicted'`` need a map with orientations.
        :param min_rindex: for ``'ipf'``, the reliability index below which a pattern is
            black, unless it's reliable by its ``lead``; see :py:meth:`OrientationMap.reliable
            <pyemaps.orientmap.OrientationMap.reliable>`.
        :param title: the figure title.
        :param show: call ``matplotlib.pyplot.show``; with False, the figure is returned.
        :return: the matplotlib figure.
        '''
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch

        if kind in ('ipf', 'explained', 'predicted'):
            self._need_orientations()
        if kind in _SCORES:
            values = getattr(self, kind)
            if np.isnan(values).all():
                raise ValueError(f'This map has no {kind!r} score: it was made with emaps 2.16.0 '
                                 'or earlier, or none of its patterns has peaks')
            n = len(self.names)
            fig, axes = plt.subplots(1, n, figsize=(4.5 * n, 4.2), squeeze=False)
            for p, ax in enumerate(axes[0]):
                im = ax.imshow(values[..., p], interpolation='nearest', cmap='viridis',
                               vmin=0, vmax=1)
                ax.set_title(f'{kind}: {self.names[p]}')
                ax.set_xlabel('scan column')
                ax.set_ylabel('scan row')
            fig.colorbar(im, ax=axes[0].tolist())
            if title:
                fig.suptitle(title)
        else:
            fig, ax = plt.subplots(figsize=(7.5 if kind == 'phase' else 6.5, 5))
            if kind == 'phase':
                ax.imshow(self.phase_colors(), interpolation='nearest')
                f, chance = self.fractions(), self.chance_level()
                handles = [Patch(color=_PHASE_COLOURS[p % len(_PHASE_COLOURS)],
                                 label=f'{name} ({100 * f[name]:.0f}%)'
                                 + (f'\nscore by chance {chance[name]:.2f}'
                                    if np.isfinite(chance[name]) else ''))
                           for p, name in enumerate(self.names)]
                handles.append(Patch(color=_AMBIGUOUS_COLOUR, label='ambiguous'))
                ax.legend(handles=handles, loc='upper left', bbox_to_anchor=(1.02, 1.0),
                          fontsize=9)
                ax.set_title(title or 'Phase map')
            elif kind == 'confidence':
                im = ax.imshow(self.confidence, interpolation='nearest', cmap='viridis')
                fig.colorbar(im, ax=ax)
                ax.set_title(title or 'Phase confidence')
            elif kind == 'ipf':
                ax.imshow(self.ipf_colors(min_rindex), interpolation='nearest')
                ax.set_title(title or 'Orientation map, each phase its own colour key')
            else:
                raise ValueError("kind must be 'phase', 'confidence', 'ipf', 'spacing', "
                                 "'explained', 'predicted', 'chance' or 'corrected', "
                                 f'not {kind!r}')
            ax.set_xlabel('scan column')
            ax.set_ylabel('scan row')
            fig.tight_layout()
        if show:
            from .display import fit_window
            fit_window(fig, title='pyEMAPS - Phase Map')
            if kind not in _SCORES:
                fig.tight_layout()    # again, at the window's size
            plt.show()
        return fig

    def save(self, path):
        '''Save the map, with each phase's orientation map and what :py:meth:`decide` needs, to a
        NumPy ``.npz`` file, to load with :py:meth:`load`.'''
        data = {'names': np.array(self.names), 'phase': self.phase,
                'ambiguous': self.ambiguous, 'confidence': self.confidence, 'best': self.best,
                'spacing': self.spacing, 'explained': self.explained,
                'predicted': self.predicted, 'chance': self.chance,
                'corrected': self.corrected, 'params': _params_text(self.params)}
        if self._evidence is not None:
            for f in _EVIDENCE:
                data[f'evidence_{f}'] = self._evidence[f]
            for p, g in enumerate(self._evidence['spacings']):
                data[f'evidence_spacings{p}'] = g
        for p, m in enumerate(self.maps):
            data[f'map{p}_scan_shape'] = np.array(m.scan_shape)
            data[f'map{p}_basis'] = m.basis
            data[f'map{p}_corners'] = m.corners
            data[f'map{p}_database'] = np.array(m.database)
            data[f'map{p}_params'] = _params_text(m.params)
            for f in _FIELDS + _LATER_FIELDS:
                data[f'map{p}_{f}'] = getattr(m, f)
        np.savez_compressed(path, **data)

    @classmethod
    def load(cls, path):
        '''Load a map saved by :py:meth:`save`. The orientations of one saved by pyEMAPS 2.19.0 or
        earlier are corrected, as :py:meth:`OrientationMap.load
        <pyemaps.orientmap.OrientationMap.load>` does.'''
        with np.load(path, allow_pickle=False) as z:
            names = [str(n) for n in z['names']]
            maps = []
            # a map made with orientations=False has none
            for p in range(len(names) if 'map0_scan_shape' in z.files else 0):
                kw = {f: z[f'map{p}_{f}'] for f in _FIELDS + ('basis', 'corners')}
                kw.update({f: z[f'map{p}_{f}'] for f in _LATER_FIELDS if f'map{p}_{f}' in z.files})
                maps.append(OrientationMap(
                    tuple(z[f'map{p}_scan_shape']), database=str(z[f'map{p}_database']),
                    params=_read_params(z[f'map{p}_params']), **_corrected(kw)))
            evidence = None
            if 'evidence_peaks' in z.files:
                evidence = {f: z[f'evidence_{f}'] for f in _EVIDENCE}
                evidence['spacings'] = [z[f'evidence_spacings{p}'] for p in range(len(names))]
            return cls(names, maps, z['phase'], z['ambiguous'], z['confidence'], z['best'],
                       z['spacing'], z['explained'], z['predicted'],
                       params=_read_params(z['params']), evidence=evidence,
                       scan_shape=z['phase'].shape,
                       **{f: z[f] for f in ('chance', 'corrected') if f in z.files})
