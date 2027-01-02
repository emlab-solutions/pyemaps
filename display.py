# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

"""
.. Author:     EMLab Solutions, Inc.
.. Date:       May 07, 2022  
"""

import matplotlib, sys, os


def _in_notebook():
    """
    Return True when running in a Jupyter notebook (an IPython kernel). There, the plots are
    drawn in the notebook: matplotlib keeps Jupyter's inline backend, and the show functions
    draw in this process instead of opening a plot window in another one.
    """
    ipython = sys.modules.get('IPython')    # a kernel has always imported IPython
    if ipython is None:
        return False
    try:
        shell = ipython.get_ipython()
    except Exception:
        return False
    return shell is not None and 'IPKernelApp' in shell.config


hasDisplay = True
if _in_notebook():
    pass    # keep the notebook's backend
elif 'linux' in sys.platform and "DISPLAY" not in os.environ:
    hasDisplay = False
    matplotlib.use('Agg')
elif 'win32' in sys.platform:
    matplotlib.use('TkAgg') # make sure that the backend is Tkinker

import matplotlib.pyplot as plt
import matplotlib.patches as patches
import multiprocessing as mp

from pyemaps import BlochListError
from pyemaps import DP

from .fileutils import *
from .fileutils import _new_file

import time

from . import XMAX, YMAX  #(75,75)

DISPLAY_MULTIPLE_SIZE = 500 
DISPLAY_ONE_SIZE = 900
PLOT_MULTIPLIER = 6

clrs = ["#2973A5", "cyan", "limegreen", "yellow", "red"]
gclrs=plt.get_cmap('gray')

TY_DIF = 1
TY_BLOCH = 2
TY_STEREO = 3

feat_lookup={'dif': TY_DIF,
             'bloch': TY_BLOCH,
             'stereo':TY_STEREO}

def _get_feature(ty):
    if ty < TY_DIF or ty > TY_STEREO:
        raise ValueError("Feature lookup failed")

    return list(feat_lookup.keys())[list(feat_lookup.values()).index(ty)]

    root = tk.Tk()
    root.withdraw()    
    try:
        import ctypes
    except ImportError as e:
        print(f'failed to find display resolution') 
        print(f'Use default dpi of 96 for display')

        return dpi

    width_px = root.winfo_screenwidth()
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    w = user32.GetSystemMetrics(0)
    
    dpi = w*96/width_px
    return dpi

def _isLinux():
    import sys
    return ('linux' in sys.platform)

def _isWin():
    import sys
    return (sys.platform == 'win32')

# seconds a window with bClose=True stays up after its last image
CLOSE_DELAY = 3

# A plot window's height, as a share of the screen's (set_window_size); a window too wide for
# the screen at that height is narrowed to WINDOW_MAX_WIDTH of the screen's width instead
DEFAULT_WINDOW_HEIGHT = 0.8
WINDOW_MAX_WIDTH = 0.95
_window_height = DEFAULT_WINDOW_HEIGHT


def set_window_size(height=DEFAULT_WINDOW_HEIGHT):
    '''
    Set how big pyEMAPS' plot windows open: their height as a share of the screen's, 0.8
    (80%) by default. Each window keeps its own shape, centred on the screen, and one too wide
    for the screen at that height is narrowed to fit. It applies to the windows opened after
    it, and not to plots in a Jupyter notebook.

    .. code-block:: python

        from pyemaps import set_window_size

        set_window_size(0.6)    # windows 60% of the screen's height

    :param height: the share of the screen's height, from 0.2 to 1.
    :type height: float, optional
    :raise ValueError: if *height* is outside 0.2 to 1.
    '''
    global _window_height
    height = float(height)
    if not 0.2 <= height <= 1.0:
        raise ValueError(f'the window height must be from 0.2 to 1 of the screen\'s, not {height}')
    _window_height = height


# The pyEMAPS icon for the plot windows, in place of matplotlib's: .ico on Windows, where it is
# also the taskbar's, and .png elsewhere
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icons')


def _brand_window(manager, window, title=None):
    '''Give a Tk plot window the pyEMAPS icon and *title*, or "pyEMAPS" for "Figure 1".'''
    import re
    if title is None:
        current = manager.get_window_title() if hasattr(manager, 'get_window_title') else ''
        title = 'pyEMAPS' if re.fullmatch(r'Figure \d+', current or '') else None
    if title:
        manager.set_window_title(title)
    try:
        ico = os.path.join(ICON_DIR, 'pyemaps.ico')
        png = os.path.join(ICON_DIR, 'pyemaps.png')
        if sys.platform == 'win32' and os.path.isfile(ico):
            window.iconbitmap(ico)
        elif os.path.isfile(png):
            import tkinter as tk
            # kept with the window: Tk shows the image only while Python holds it
            window._pyemaps_icon = tk.PhotoImage(master=window, file=png)
            window.iconphoto(False, window._pyemaps_icon)
    except Exception:
        pass        # the window keeps matplotlib's icon


def fit_window(fig, aspect=None, height=None, title=None, keep_layout=True):
    '''
    Open a matplotlib figure's window as pyEMAPS opens its own: sized from the screen,
    :py:func:`set_window_size`'s share of its height (80% by default), centred on it, with the
    pyEMAPS icon and a title. Call it on a figure you made yourself, before ``plt.show()``:

    .. code-block:: python

        import matplotlib.pyplot as plt
        from pyemaps import fit_window

        fig, axes = plt.subplots(2, 3, figsize=(15, 10))
        ...                     # draw in axes
        fit_window(fig, title='pyEMAPS - My Plots')
        plt.show()

    The figure keeps its contents and its shape, unless *aspect* is given. A figure larger than
    the window is shown smaller, as it was laid out: its text, lines and spacing shrink together,
    as in its saved image scaled down, so titles and labels don't run into each other or off the
    edge. Only Tk windows (TkAgg, which pyEMAPS uses on Windows) are sized; in a Jupyter
    notebook, or with another backend, it does nothing.

    :param fig: the figure.
    :type fig: matplotlib.figure.Figure
    :param aspect: the plot area's width over its height. Defaults to the figure's own.
    :type aspect: float, optional
    :param height: the share of the screen's height. Defaults to :py:func:`set_window_size`'s.
    :type height: float, optional
    :param title: the window's title. By default a title set already is kept, and matplotlib's
        "Figure 1" becomes "pyEMAPS".
    :type title: str, optional
    :param keep_layout: show a figure larger than the window smaller, as it was laid out. With
        ``False``, the figure takes the window's size and keeps its type size, for a figure
        that lays itself out for its window, as pyEMAPS' diffraction windows do.
    :type keep_layout: bool, optional
    '''
    manager = fig.canvas.manager
    window = getattr(manager, 'window', None)
    if window is None or not hasattr(window, 'winfo_screenheight'):
        return
    _brand_window(manager, window, title)
    height = _window_height if height is None else height
    if aspect is None:
        aspect = fig.get_figwidth() / fig.get_figheight()
    # The screen's size is in its own pixels (matplotlib makes the process DPI-aware on
    # Windows), but a window not shown yet is sized at 96 dpi, and matplotlib scales it by the
    # display's scaling once it appears: 1.5 at 150%. Tk's scaling, in pixels a point, gives that
    # factor before then. A window already shown (interactive mode) is sized in screen pixels.
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    window.update_idletasks()
    scale = 1.0
    mapped = bool(window.winfo_ismapped())
    if not mapped:
        try:
            scale = max(float(window.tk.call('tk', 'scaling')) * 72 / 96, 1.0)
        except Exception:
            pass
    canvas = manager.canvas.get_tk_widget()
    bar = max(window.winfo_reqheight() - canvas.winfo_reqheight(), 0) * scale
    total = height * sh
    h = total - bar
    w = h * aspect
    if w > WINDOW_MAX_WIDTH * sw:
        w = WINDOW_MAX_WIDTH * sw
        h = w / aspect
        total = h + bar
    design_w, design_h = fig.get_size_inches()
    zoom = keep_layout and w / scale / fig.dpi < design_w
    manager.resize(int(w / scale), int(h / scale))
    # matplotlib's toolbar starts as wide as the figure did, and the window can't be narrower
    toolbar = getattr(manager, 'toolbar', None)
    if toolbar is not None and hasattr(toolbar, 'configure'):
        toolbar.configure(width=int(w / scale))
    if zoom:
        # Keep the figure's inches, and so its layout, and lower its dots per inch to fit the
        # window. matplotlib sets the dpi to the display's scaling times _original_dpi when the
        # window appears, so that's set too: the window then shows the figure w screen pixels
        # wide.
        ratio = scale if not mapped else float(getattr(fig.canvas, 'device_pixel_ratio', 1.0))
        screen_dpi = w / design_w
        try:
            fig._original_dpi = screen_dpi / ratio
            fig._set_dpi(screen_dpi if mapped else screen_dpi / ratio, forward=False)
            fig.set_size_inches(design_w, design_h, forward=False)
        except AttributeError:      # a matplotlib without these: take the window's size
            zoom = False
    if not zoom:
        # the figure takes that size when the window appears; take it now, for layouts made
        # before
        fig.set_size_inches(w / scale / fig.dpi, h / scale / fig.dpi, forward=False)
    x, y = max(int((sw - w) / 2), 0), max(int((sh - total) / 2), 0)
    window.wm_geometry(f'+{x}+{y}')
    window.update_idletasks()
    if not mapped:
        _reveal_when_sized(fig, window, canvas, w)


# seconds after which a window kept transparent while it's sized is shown anyway
REVEAL_TIMEOUT = 2.0


def _reveal_when_sized(fig, window, canvas, width):
    '''
    Keep a window not shown yet transparent until it's first drawn at its *width* in screen
    pixels. Windows shows a window at 96 dpi and matplotlib scales it to the display's
    scaling only after that, so it would appear small for a moment, then jump to its size.
    '''
    try:
        window.attributes('-alpha', 0.0)
    except Exception:
        return      # a window manager without transparency: it shows as it is

    def reveal():
        if fig.canvas.manager is None or getattr(window, '_pyemaps_shown', False):
            return
        window._pyemaps_shown = True
        fig.canvas.mpl_disconnect(cid)
        try:
            window.attributes('-alpha', 1.0)
        except Exception:
            pass

    def on_draw(event):
        try:
            if canvas.winfo_width() >= 0.97 * width:
                window.after_idle(reveal)
        except Exception:
            reveal()

    cid = fig.canvas.mpl_connect('draw_event', on_draw)
    window.after(int(REVEAL_TIMEOUT * 1000), reveal)


# dots per inch for a plot window's saved figure: its design size in pixels (DISPLAY_ONE_SIZE,
# or DISPLAY_MULTIPLE_SIZE a column) at this dpi
SAVE_DPI = 100

# dots per inch for sizing figures in a notebook: an individual plot is 6 inches wide, and a
# table 10 inches (3.3 per column)
NOTEBOOK_DPI = 150

# the controls written under each plot, in points: the font size, the gap between the plot's
# frame and the caption, and the caption's lines (plot_format gives at most two: the
# controls, then the simulation controls)
CAPTION_FONTSIZE = 8
CAPTION_OFFSET = 3
CAPTION_LINES = 1
# the most of a plot's width a caption takes before it is put on two lines (spaceRows): a
# little more than the plot, into the gap between the columns
CAPTION_COLUMN = 1.1

# The controls panel beside the plots (cShow): its width in design pixels, as DISPLAY_ONE_SIZE;
# its type size in points, at most and at least, fitted to the panel; and its line height, in
# type sizes
PANEL_WIDTH = 500
PANEL_FONTSIZE = (7.0, 10.0)
PANEL_LINE = 1.45
# in type sizes: the labels' indent under their group's heading, and the gap between the
# labels and the values
PANEL_INDENT = 0.8
PANEL_GAP = 1.2
PANEL_MARGIN = 1.0      # after the values, to the window's edge
# the most of the window's width the panel takes when a small window needs it wider
PANEL_SHARE_MAX = 0.45

# The title over the plots, in points: its size, and the size below which a long title is
# put on two lines (_fitTitle)
TITLE_FONTSIZE = 14
TITLE_WRAP_SIZE = 10

# Miller indices in a table's plots, in points; a single plot's are 8. Those that would
# overlap a lower index are left out (_hide_crowded_labels).
TABLE_LABEL_FONTSIZE = 6
LABEL_GAP = 1.5

# Under a table whose plots leave indices out: a note saying so, and, in a plot window, that
# pointing at a spot within HOVER_REACH points shows its index
INDEX_NOTE = 'Some indices are left out where they would overlap or be cut off.'
INDEX_HOVER = ' Point at a spot to see its index.'
HOVER_REACH = 6

# points between the image slider's ends and its label and number, clear of its knob
SLIDER_GAP = 12

# At a plot window's bottom right: what a click does, while the window would close by itself
# (bClose), and once it's kept open (hold)
HOLD_HINT = 'Click to keep this window open'
HELD_HINT = 'Kept open: close the window when done'



def _run_labels(emcs, beams=None):
    '''
    What tells each image of a run apart, for its title or its caption in a table: its beam
    (LACBED), then each control whose value differs between the images, as "label value".
    Returns the labels, one per image, and the labels of the controls that differ.
    '''
    rows = [e._rows() for e in emcs]
    varying = []
    if len(rows) > 1:
        for j, row in enumerate(rows[0]):
            if len({r[j][2] for r in rows}) > 1:
                varying.append(row[1])
    labels = []
    for i, r in enumerate(rows):
        parts = []
        if beams and beams[i] is not None:
            parts.append('beam ({} {} {})'.format(*beams[i]))
        parts += [f'{label} {value}' for _, label, value, _ in r if label in varying]
        labels.append(', '.join(parts))
    return labels, varying


def _caption_hspace(fig, nrows, lines=CAPTION_LINES):
    '''
    The subplot spacing (hspace, a fraction of a plot's height) that leaves room between the
    rows of a table of *nrows* for the captions under each plot, of *lines* lines.
    '''
    default = matplotlib.rcParams['figure.subplot.hspace']
    if nrows < 2:
        return default
    pars = fig.subplotpars
    available = fig.get_figheight() * 72 * (pars.top - pars.bottom)   # points
    gap = CAPTION_OFFSET + lines * CAPTION_FONTSIZE * 1.2 + 3  # caption, plus a margin
    rows_height = available - (nrows - 1) * gap
    if rows_height <= 0:
        return default
    # matplotlib makes each gap hspace times the average plot height, rows_height / nrows
    return max(default, gap * nrows / rows_height)

class DifPlotter:
    # '''
    # diffraction data plotter that receives data from the pipe and
    # plot them with pyplot
    # '''
    def __init__(self):
        self.name = 'Silicon'
        self.save = 0
        self.difData = None
        self.emc = None
        self.cShow = True
        self.bSave = False
        self.layout = 'individual'
    
    def savePlot(self, suffix=''):
        '''
        Save the plot: in the individual layout of several images, each image, numbered;
        otherwise the figure as it is, with *suffix* after its name.
        '''
        if not self.save:
            return
        if self.layout == 'table' or len(self.items) < 2:
            self.saveFigure(suffix)
            return
        shown = self.current
        if self.slider is not None:
            self.slider.ax.set_visible(False)
        for k in range(len(self.items)):
            self.showItem(k)
            self.saveFigure(f'{suffix}-{k + 1}')
        if self.slider is not None:
            self.slider.ax.set_visible(True)
        self.showItem(shown)

    def saveFigure(self, suffix=''):
        '''
        Save the figure as it is, with *suffix* after its name, without the panel's button, the
        note's hint to point at the spots, or the hint to click.
        '''
        if self.panel_button is not None:
            self.panel_button.ax.set_visible(False)
        if self.index_note is not None:
            self.index_note.set_text(INDEX_NOTE)
        if self.hold_hint is not None:
            self.hold_hint.set_visible(False)
        try:
            self._saveFigure(suffix)
        finally:
            self._showNote()
            if self.hold_hint is not None:
                self.hold_hint.set_visible(True)
            if self.panel_button is not None:
                self.panel_button.ax.set_visible(True)
                self._fitTitle()        # clear of the button again

    def _saveFigure(self, suffix=''):
        if self.save:
            save_type = _get_feature(self.type)
            save_to = _new_file(self.name, save_type, suffix + '.png')
            if self.save_size is None:
                self.fig.savefig(save_to)
            else:
                # a plot window: the file at the size the plot was designed for (setup), at
                # SAVE_DPI, whatever the window's size, then the window's size back
                shown = self.fig.get_size_inches()
                self.fig.set_size_inches(self.save_size[0] / SAVE_DPI,
                                         self.save_size[1] / SAVE_DPI, forward=False)
                self.spaceRows()
                self._relayout()        # the panel's type and the title fitted to it
                self.fig.savefig(save_to, dpi=SAVE_DPI)
                self.fig.set_size_inches(*shown, forward=False)
                self.spaceRows()
                self._relayout()
            print(f'image saved to: {save_to}')
   
    def spaceRows(self):
        '''
        Leave room between a table's rows for the captions, at the figure's size now: on two
        lines, split after their first comma, once any is wider than its column. They stay on
        two once split, as they're drawn only once.
        '''
        if self.layout == 'table' and self.cShow:
            if self.caption_lines < 2 and self.labels:
                widths = [self._measure(label) for label in self.labels if label]
                column = (self.axes[0, 0].get_position().width * CAPTION_COLUMN *
                          self.fig.get_figwidth() * 72)
                if (None not in widths and widths and
                        max(widths) * CAPTION_FONTSIZE > column and
                        all(', ' in label for label in self.labels if label)):
                    self.caption_lines = 2
            self.fig.subplots_adjust(hspace=_caption_hspace(self.fig, self.n1,
                                                            self.caption_lines))

    def caption(self, label):
        '''A table plot's caption, on caption_lines lines (spaceRows).'''
        return label.replace(', ', ',\n', 1) if self.caption_lines > 1 else label

    def showItem(self, k):
        '''
        Draw image *k* (from 0) of those received, in the individual layout, with its number in
        the title when there are several.
        '''
        import copy
        self.current = k
        # the drawing scales the data it's given, so it draws a copy (see _show_inline)
        self.draw(copy.deepcopy(self.items[k]))
        self.setTitle(self.title(k))
        if self.slider is not None and int(self.slider.val) != k + 1:
            self.slider.eventson = False    # moved here, not by the person: no redraw
            self.slider.set_val(k + 1)
            self.slider.eventson = True
        self.fig.canvas.draw_idle()

    def title(self, k):
        '''Image *k*'s title: the name, what sets it apart in its run, and its number.'''
        title = self.name
        label = self.labels[k] if k < len(self.labels) else ''
        if label:
            title += f'  \u00b7  {label}'
        if self.count > 1:
            title += f'  ({k + 1} of {self.count})'
        return title

    def addStepping(self):
        '''
        The individual layout of several images: a slider under the plot, and the left and
        right arrow keys, to step through them.
        '''
        from matplotlib.widgets import Slider
        # matplotlib's own use of the arrow keys: back and forward through zooms
        for keymap, key in (('keymap.back', 'left'), ('keymap.forward', 'right')):
            if key in matplotlib.rcParams[keymap]:
                matplotlib.rcParams[keymap].remove(key)
        self.fig.subplots_adjust(bottom=0.14)
        f = self.plots_width
        self.slider = Slider(self.fig.add_axes([0.25 * f, 0.025, 0.5 * f, 0.025]), 'image', 1,
                             self.count, valinit=1, valstep=1, valfmt='%d')
        self.slider.on_changed(lambda v: (self.hold(), self.step(int(v) - 1)))
        # its label and number SLIDER_GAP points from its ends, where the knob stops, whatever
        # the window's size
        from matplotlib.transforms import offset_copy
        ax = self.slider.ax
        for text, x, gap in ((self.slider.label, 0.0, -SLIDER_GAP),
                             (self.slider.valtext, 1.0, SLIDER_GAP)):
            text.set_transform(offset_copy(ax.transAxes, fig=self.fig, x=gap, units='points'))
            text.set_position((x, 0.5))

    def step(self, k):
        '''Show image *k* (from 0), if it has been received.'''
        if 0 <= k < len(self.items) and k != self.current:
            self.showItem(k)

    def onKey(self, event):
        self.hold()
        if event.key == 'i':
            self.togglePanel()
        elif event.key == 'right':
            self.step(self.current + 1)
        elif event.key == 'left':
            self.step(self.current - 1)

    def hold(self, event=None):
        '''
        A click in the window, a key or the slider: the person is looking, so the window stays
        on the image they chose, and open (hold_hint), rather than moving on to each new image
        and closing by itself.
        '''
        if self.held:
            return
        self.held = True
        if self.hold_hint is not None:
            self.hold_hint.set_text(HELD_HINT)
            self.fig.canvas.draw_idle()

    def terminate(self):
        if self.bClose:
            # keep the last image up for CLOSE_DELAY seconds, then close the window, unless
            # the person has clicked in it (hold), before or during the wait
            plt.pause(CLOSE_DELAY)
            if not self.held:
                plt.close(self.fig) #just close the current figure
        # Otherwise:
        # users must close this window after done
            
    def plotKDif(self):
        idx, emc, dp, mode, kshow, ishow = self.difData

        if self.layout == 'table':
            n1, n2 = _getGridPos(idx, 3)
        else:
            n1, n2 = 0, 0

        iax = self.axes[n1, n2]
        iax.clear()
        iax.set_xlim(-XMAX*PLOT_MULTIPLIER, XMAX*PLOT_MULTIPLIER)
        iax.set_ylim(-YMAX*PLOT_MULTIPLIER, YMAX*PLOT_MULTIPLIER)
        iax.set_aspect('equal')

        # In a table, a light frame shows where each pattern ends, and Miller indices are cut
        # off at it, so they don't run into the next pattern.
        in_table = self.layout == 'table'
        if in_table:
            iax.set_axis_on()
            iax.set_xticks([])
            iax.set_yticks([])
            for spine in iax.spines.values():
                spine.set_color('lightgrey')
        else:
            iax.set_axis_off()

        labels = []
        if dp.nklines > 0:
            intlist = [k.intensity for k in dp.klines]
            lint, hint = min(intlist), max(intlist)

            for kl in dp.klines:
                
                if not kshow:
                    opacity = 0.0 
                else: 
                    opacity = kl.calOpacity(lint,hint)

                kl *=PLOT_MULTIPLIER
                xx = [kl.pt1.x, kl.pt2.x]
                yy = [kl.pt1.y, kl.pt2.y]
            
                iax.plot(xx, yy, 'k', alpha=opacity, linewidth=1.75)
        
        if dp.nhlines > 0:
            intlist = [h.intensity for h in dp.hlines]
            lint, hint = min(intlist), max(intlist)

            for hl in dp.hlines:
                opacity = hl.calOpacity(lint, hint)
                hl *=PLOT_MULTIPLIER
                xx = [hl.pt1.x, hl.pt2.x]
                yy = [hl.pt1.y, hl.pt2.y]
                iax.plot(xx, yy, 'k', alpha=opacity, linewidth=1.75)

        for d in dp.disks:
            d *= PLOT_MULTIPLIER
            centre = (d.c.x, d.c.y)
            
            bFill = True if mode == 1 else False
            dis = patches.Circle(centre, 
                                d.r, 
                                fill=bFill, 
                                linewidth = 0.5, 
                                alpha=1.0, 
                                fc='blue')
            iax.add_patch(dis)
        
            if ishow:
                labels.append(iax.text(centre[0], centre[1],
                                       str(d.idx),
                                       {'color': 'red',
                                        'fontsize': TABLE_LABEL_FONTSIZE if in_table else 8},
                                       horizontalalignment='center',
                                       verticalalignment='bottom' if mode == 1 else 'center',
                                       clip_on=in_table))

        # the panel first: it sets how wide the plots are
        if self.cShow:
            self.plotControls(emc,iax)

        if in_table:
            _hide_cut_labels(iax, labels)
            # the reflections nearest the centre first
            labels.sort(key=lambda t: np.hypot(*t.get_position()))
            _hide_crowded_labels(iax, labels)
            self.noteHidden(iax, labels)


    def plotDDif(self):
        
        from matplotlib.colors import LinearSegmentedColormap

        idx, emc, img, color = self.difData
        
        if self.layout == 'table':
            n1, n2 = _getGridPos(idx, 3)
        else:
            n1, n2 = 0, 0

        iax = self.axes[n1, n2]
        clrMap = gclrs #default to grey
        if color:
            clrMap = LinearSegmentedColormap.from_list("mycmap", clrs)

        iax.clear()
        iax.set_axis_off()

# image intensity check:
# if intensity is below threshold,
# don't display the image
        imax = img.max()
        if imax < 1.0e-10:
            img = np.zeros(np.shape(img))

        iax.imshow(img,
                #    norm=colors.LogNorm(vmin=imin, vmax=imax),  --- logrithmatic image normalization, not used now
                   cmap=clrMap)

        if imax < 1.0e-10:
            # the caption shows the controls; without one, the message lists them, one per line
            wmsg = "No intensity detected"
            if not self.cShow:
                wmsg += " at:\n\n" + emc.plot_format().replace(';', '\n')
            msg = iax.text(0.5, 0.5, wmsg,
                           {'color': 'white', 'fontsize': 10},
                           horizontalalignment='center',
                           verticalalignment='center',
                           multialignment='center',
                           transform=iax.transAxes,
                           clip_on=True)
            _fit_text(iax, msg)
        if self.cShow:
            self.plotControls(emc,iax)


    def plotControls(self, emc, ax):
        '''
        The controls: in a table, what sets this plot apart, under it (centred, a fixed
        distance below its frame, so the table can leave room: _caption_hspace); and the
        panel beside the plots, with the controls of the plot shown or, for a table, those the
        plots share.
        '''
        idx = self.difData[0]
        # the panel first: it sets how wide the plots are, and so the captions' lines
        if self.panel is not None and (self.layout != 'table' or self.panel_emc is None):
            self.panel_emc = emc
            self.drawPanel()
        if self.layout == 'table':
            label = self.labels[idx] if idx < len(self.labels) else ''
            if label:
                ax.annotate(self.caption(label),
                            xy=(0.5, 0.0), xycoords='axes fraction',
                            xytext=(0, -CAPTION_OFFSET), textcoords='offset points',
                            color='dimgrey', fontsize=CAPTION_FONTSIZE,
                            ha='center', va='top', multialignment='center')

    def drawPanel(self):
        '''
        The controls panel: every control, labelled with its unit as ``print`` shows it, under
        Microscope and Simulation, the values changed from their defaults in bold. In a table,
        a control that differs between the plots says so; each plot's caption gives its value.
        The type is fitted to the panel's size.
        '''
        if self.panel is None or self.panel_emc is None:
            return
        for t in self.panel_texts:
            t.remove()
        self.panel_texts = []
        rows = self.panel_emc._rows()
        if self.type != TY_BLOCH:
            # only dynamic diffraction uses these (SIMControl)
            from .emcontrols import SIMC_PRINT
            dynamic = {SIMC_PRINT[k][0] for k in ('omega', 'sampling', 'sth')}
            rows = [r for r in rows if r[1] not in dynamic]
        if self.layout == 'table':
            rows = [(g, label, 'differs: see each plot', False) if label in self.varying
                    else (g, label, value, changed) for g, label, value, changed in rows]
        lines = len(rows) + 2 * len({g for g, _, _, _ in rows})

        # The widest label and value, in type sizes; the values start PANEL_GAP sizes after
        # the labels
        labels = [self._measure(label) for _, label, _, _ in rows]
        values = [self._measure(value, 'bold' if changed else 'normal')
                  for _, _, value, changed in rows]
        if None in labels or None in values:
            label_w, value_w = 13.2 - PANEL_INDENT - PANEL_GAP, 13.0  # can't measure: as before
        else:
            label_w, value_w = max(labels), max(values)
        across = PANEL_INDENT + label_w + PANEL_GAP + value_w + PANEL_MARGIN
        # The panel takes its design share of the width, or, in a window too small for its
        # type at PANEL_FONTSIZE's smallest, as much more as that needs, up to PANEL_SHARE_MAX;
        # then its type is fitted to it, so nothing runs past the window's edge
        fig_w = self.fig.get_figwidth() * 72
        share = max(self.panel_share, PANEL_FONTSIZE[0] * across / fig_w + 0.02)
        self.plots_width = 1.0 - min(share, PANEL_SHARE_MAX)
        self._place()
        box = self.panel.get_position()
        w_pt = box.width * fig_w
        h_pt = box.height * self.fig.get_figheight() * 72
        size = min(PANEL_FONTSIZE[1], w_pt / across, h_pt / (lines * PANEL_LINE))
        step = size * PANEL_LINE
        value_x = PANEL_INDENT + label_w + PANEL_GAP

        def text(words, x, y, **kw):
            self.panel_texts.append(
                self.panel.annotate(words, xy=(0, 1), xycoords='axes fraction',
                                    xytext=(x * size, -y), textcoords='offset points',
                                    va='top', fontsize=size, **kw))

        y, group = 0.0, None
        for g, label, value, changed in rows:
            if g != group:
                if group is not None:
                    y += step * 0.6
                text(g, 0, y, fontweight='bold')
                y += step
                group = g
            text(label, PANEL_INDENT, y, color='dimgrey')
            text(value, value_x, y, fontweight='bold' if changed else 'normal')
            y += step

    def _measure(self, words, weight='normal'):
        '''*words*' width in points at a 1-point type size, or None if this backend can't say.'''
        from matplotlib.font_manager import FontProperties
        try:
            renderer = self.fig.canvas.get_renderer()
            w, _, _ = renderer.get_text_width_height_descent(
                words, FontProperties(size=10, weight=weight), ismath=False)
            return w / renderer.points_to_pixels(10.0)
        except Exception:
            return None

    def _place(self):
        '''
        Lay out the plots, the controls panel and the slider for the panel's width
        (plots_width), or without the panel when it's hidden, then fit the title.
        '''
        f = self.plots_width
        self.panel.set_position([f + 0.01, 0.06, 0.98 - f, 0.84])
        if not self.panel.get_visible():
            f = 1.0
        self.fig.subplots_adjust(left=0.04 * f, right=0.97 * f)
        if self.slider is not None:
            self.slider.ax.set_position([0.25 * f, 0.025, 0.5 * f, 0.025])
        self.spaceRows()
        self._fitTitle()
        self._showNote()

    def _relayout(self):
        '''The window's size changed, or the figure is saved at its design size.'''
        if self.panel is not None and self.panel_emc is not None:
            self.drawPanel()
        else:
            self._fitTitle()

    def noteHidden(self, ax, labels):
        '''Record which of plot *ax*'s index *labels* are hidden, for the note and the tips.'''
        self.hidden[ax] = [label for label in labels if not label.get_visible()]
        self._showNote()

    def _showNote(self):
        '''
        Under the plots, centred on them: a note that some indices are hidden, if any are, and,
        in a plot window, that pointing at a spot shows its index (onHover).
        '''
        if not any(self.hidden.values()):
            if self.index_note is not None:
                self.index_note.remove()
                self.index_note = None
            return
        words = INDEX_NOTE + (INDEX_HOVER if self.interactive else '')
        shown = self.panel is not None and self.panel.get_visible()
        x = (self.plots_width if shown else 1.0) / 2
        y = 0.065 if self.slider is not None else 0.012
        if self.index_note is None:
            self.index_note = self.fig.text(x, y, words, ha='center', va='bottom',
                                            fontsize=CAPTION_FONTSIZE, color='dimgrey')
        else:
            self.index_note.set_text(words)
            self.index_note.set_position((x, y))

    def onHover(self, event):
        '''
        The pointer moved: over a spot whose index is hidden, within HOVER_REACH points, show
        the index above it, until the pointer leaves.
        '''
        found, ax = None, event.inaxes
        if ax is not None and self.hidden.get(ax):
            best = HOVER_REACH * self.fig.dpi / 72
            for label in self.hidden[ax]:
                x, y = ax.transData.transform(label.get_position())
                d = np.hypot(x - event.x, y - event.y)
                if d <= best:
                    best, found = d, label
        if found is self.tip_for:
            return
        if self.tip is not None:
            try:
                self.tip.remove()
            except (ValueError, NotImplementedError):
                pass        # its plot was cleared, and the tip with it
            self.tip = None
        self.tip_for = found
        if found is not None:
            self.tip = ax.annotate(found.get_text(), xy=found.get_position(),
                                   xytext=(0, 4), textcoords='offset points',
                                   ha='center', va='bottom', fontsize=9, color='red',
                                   bbox=dict(boxstyle='round,pad=0.25', fc='white',
                                             ec='0.6', alpha=0.95),
                                   zorder=10, annotation_clip=False)
        self.fig.canvas.draw_idle()

    def setTitle(self, title):
        '''The figure's title, fitted to the room above the plots (_fitTitle).'''
        self.title_text = title
        self._fitTitle()

    def _fitTitle(self):
        '''
        Centre the title over the plots, at TITLE_FONTSIZE, or smaller where that would run
        into the panel's button or past the window's edge. Too long even at TITLE_WRAP_SIZE,
        it goes on two lines: the name, then what sets the image apart.
        '''
        title = getattr(self, 'title_text', None)
        if title is None:
            return
        shown = self.panel is not None and self.panel.get_visible()
        x = (self.plots_width if shown else 1.0) / 2
        right = 0.99
        button = self.panel_button
        if button is not None and button.ax.get_visible():
            right = button.ax.get_position().x0
        room = 2 * min(x - 0.01, right - 0.01 - x) * self.fig.get_figwidth() * 72
        size, words = TITLE_FONTSIZE, title
        width = self._measure(title)
        if width:
            size = min(TITLE_FONTSIZE, room / width)
            sep = '  ·  '
            if size < TITLE_WRAP_SIZE and sep in title:
                words = title.replace(sep, '\n', 1)
                width = max(self._measure(line) or width for line in words.split('\n'))
                size = min(TITLE_FONTSIZE, room / width)
        self.fig.suptitle(words, x=x, va='top', fontsize=size)

    def addPanelButton(self):
        '''
        A button at the window's top right that hides or shows the controls panel, as the i
        key does: about 110 by 22 points, whatever the window's size.
        '''
        if self.panel is None:
            return
        from matplotlib.widgets import Button
        w = min(0.25, 110 / (self.fig.get_figwidth() * 72))
        h = min(0.08, 22 / (self.fig.get_figheight() * 72))
        self.panel_button = Button(self.fig.add_axes([0.99 - w, 0.99 - h, w, h]),
                                   'Hide controls', color='0.94', hovercolor='0.85')
        self.panel_button.label.set_fontsize(9)
        self.panel_button.on_clicked(lambda event: self.togglePanel())
        self._fitTitle()

    def togglePanel(self):
        '''The button or the i key: show or hide the controls panel, the plots taking its room.'''
        if self.panel is None:
            return
        shown = not self.panel.get_visible()
        self.panel.set_visible(shown)
        if self.panel_button is not None:
            self.panel_button.label.set_text('Hide controls' if shown else 'Show controls')
        self._place()
        self.fig.canvas.draw_idle()
                

    def plotStereo(self):
        idx, emc, sdata, ishow, zl= self.difData 
        
        
        if self.layout == 'table':
            n1, n2 = _getGridPos(idx, 3)
        else:
            n1, n2 = 0, 0

        iax = self.axes[n1, n2]
        iax.clear()
        
        iax.set_axis_off()

        # adding a unit disk
        unitdis = patches.Circle((0.0, 0.0), 
                            1.0, 
                            fill=False, 
                            linewidth = 0.5, 
                            alpha=1.0, 
                            color='blue')
        iax.add_patch(unitdis)

        in_table = self.layout == 'table'
        labels = []
        for s in sdata:
            c, r, idx = s['c'], s['r'], s['idx']
            radius =float(r)
            index = (int(idx[0]), int(idx[1]), int(idx[2]))
            centre = (float(c[0]), float(c[1]))
            dis = patches.Circle(centre, 
                                radius, 
                                fill=True, 
                                linewidth = 0.5, 
                                alpha=1.0, 
                                fc='blue')
            iax.add_patch(dis)
        
            if ishow:
                if abs(index[0]) <= zl and \
                   abs(index[1]) <= zl and \
                   abs(index[2]) <= zl:

                    label = iax.text(centre[0],centre[1],
                            str(index),
                            {'color': 'red',
                             'fontsize': TABLE_LABEL_FONTSIZE if in_table else 8},
                            horizontalalignment='center',
                            verticalalignment='bottom')
                    labels.append((sum(abs(i) for i in index), label))

            # set the limits
        iax.set_xlim([-1.0, 1.0])
        iax.set_ylim([-1.0, 1.0])

        # the panel first: it sets how wide the plots are
        if self.cShow:
            self.plotControls(emc,iax)

        if in_table:
            # the lowest indices first, as {100}, {110} and {111}
            labels.sort(key=lambda pair: pair[0])
            labels = [label for _, label in labels]
            _hide_crowded_labels(iax, labels)
            self.noteHidden(iax, labels)

    def call_back(self):
        
        while self.pipe.poll():
            command = self.pipe.recv()
        
            if command is None:
                self.terminate()
                return False
            elif command == ():
                self.savePlot()
            elif self.layout == 'table':
                self.draw(command)
                self.fig.canvas.draw_idle()
            else:
                # one at a time: each image is kept, to step back to
                self.items.append(command)
                if self.count > 1 and self.slider is None and hasDisplay:
                    self.addStepping()
                if not self.held or len(self.items) == 1:
                    self.showItem(len(self.items) - 1)

                plt.pause(1.0)

        return True

    def draw(self, data):
        '''
        Draw one plot's data: a pattern, image or stereodiagram, as the show functions send it.
        '''
        self.difData = data

        if self.type == 1: #diffraction plot type
            self.plotKDif()

        elif self.type == 2: #bloch type plot
            self.plotDDif()

        elif self.type == 3: #stereo type plot
            self.plotStereo()

        else:
            raise ValueError("No data to plot")

    def showImage(self):
        if _isLinux() and not hasDisplay:
            return
        
        plt.show()
        


    def setup(self, type, name, bSave, n1, n2, cShow, bClose, layout, dpi, fit_rows=False):
        '''
        Create the figure: one plot, or an n1 x n2 table of plots, sized for *dpi*. A table's
        figure is square, unless *fit_rows* sizes its height to its rows.
        '''
        if type not in (TY_DIF, TY_BLOCH, TY_STEREO):
            raise ValueError("Unsupported data type")

        self.type = type
        self.name = name
        self.save = bSave
        self.layout = layout
        self.cShow = cShow
        self.bClose = bClose
        self.n1 = n1

        if layout == 'table':
            display_size = DISPLAY_MULTIPLE_SIZE * n2
        else:
            display_size = DISPLAY_ONE_SIZE

        height = display_size
        if layout == 'table' and fit_rows:
            # each row as tall as a column is wide, plus room for the title
            height = DISPLAY_MULTIPLE_SIZE * n1 + 100
        width = display_size + (PANEL_WIDTH if cShow else 0)

        self.fig, self.axes = plt.subplots(nrows=n1,
                                           ncols=n2,
                                           figsize=(width/dpi,
                                                    height/dpi),
                                           squeeze=False) #setting image size in pixels
        for x in self.axes.ravel():
            x.axis("off")
            x.set_aspect('equal')

        # the share of the figure's width the plots take; the controls panel has the rest, or
        # more in a small window (drawPanel)
        self.plots_width = display_size / width
        self.panel_share = 1.0 - self.plots_width
        self.panel, self.panel_emc, self.panel_texts = None, None, []
        self.panel_button = None
        self.slider = None
        self.caption_lines = CAPTION_LINES
        # each plot's hidden indices, the note under the table, and the tip shown on hover;
        # interactive in a plot window, where pointing shows them
        self.hidden, self.index_note, self.tip, self.tip_for = {}, None, None, None
        self.interactive = False
        # kept by the person (hold), and the hint saying what a click does
        self.held, self.hold_hint = False, None
        if not hasattr(self, 'labels'):
            self.labels, self.varying = [], []
        if cShow:
            self.panel = self.fig.add_axes([0, 0, 1, 1])
            self.panel.axis('off')
            self._place()
        # the panel's type and the title are fitted to the window, so they're laid out again
        # when it changes
        self.fig.canvas.mpl_connect('resize_event', lambda event: self._relayout())

        # the individual layout's images, as received, the one shown, how many will come, and
        # the slider to step through them (addStepping)
        self.items, self.current, self.count, self.slider = [], 0, 1, None
        # pixels: the size to save a plot window's figure at (savePlot); None saves the figure
        # as it is
        self.save_size = None
        self.spaceRows()

        # the same size as the powder plot's title, in proportion to the labels (6 to 10); a
        # table's names the controls its plots vary, telling one series' window from the next
        title = self.name
        if layout == 'table' and self.varying:
            names = [v[:1].lower() + v[1:] for v in self.varying]
            series = names[0] if len(names) == 1 else (', '.join(names[:-1]) + ' and ' +
                                                       names[-1])
            title += f'  \u00b7  {series} series'
        self.setTitle(title)

    def __call__(self, pipe, type, name, bSave, n1, n2, cShow, bClose, layout, height, count,
                 labels, varying):
        self.pipe = pipe
        self.labels, self.varying = labels, varying

        # The figure, as tall as a table's rows when that's wider than square, else square;
        # then its window sized and centred on the screen. The child process starts with
        # set_window_size's default, so *height* comes with it.
        self.setup(type, name, bSave, n1, n2, cShow, bClose, layout, SAVE_DPI,
                   fit_rows=n1 < n2)
        self.save_size = tuple(self.fig.get_size_inches() * SAVE_DPI)
        self.count = count
        if hasDisplay:
            # the plots lay themselves out for the window (spaceRows, the controls panel)
            fit_window(self.fig, height=height, keep_layout=False)
            self.spaceRows()
            self.fig.canvas.mpl_connect('key_press_event', self.onKey)
            self.interactive = True
            self.fig.canvas.mpl_connect('motion_notify_event', self.onHover)
            self.fig.canvas.mpl_connect('button_press_event', self.hold)
            if bClose:
                self.hold_hint = self.fig.text(0.99, 0.012, HOLD_HINT, ha='right', va='bottom',
                                               fontsize=CAPTION_FONTSIZE, color='dimgrey')
            self.addPanelButton()

        if type == 1:
            pyemaps_title = 'pyEMAPS - Kinematic Diffraction' 

        elif type == 2:
            pyemaps_title = 'pyEMAPS - Dynamic Diffraction'

        else:
            pyemaps_title = 'pyEMAPS - Stereodiagram'

        if hasDisplay:
            # canvas.set_window_title was removed in matplotlib 3.6
            if self.fig.canvas.manager is not None:
                self.fig.canvas.manager.set_window_title(pyemaps_title)

        timer = self.fig.canvas.new_timer(interval=1500)
        timer.add_callback(self.call_back)
        timer.start()
        
        self.showImage()

class NBPlot:
    # '''
    # Creating a non-bloch plot object with a pipe object sending diffraction data
    # to difPlotter
    # '''
    def __init__(self, type = TY_DIF, n = 1, name='', bSave=False, cShow = True, bClose = False, layout='individual',
                 labels=(), varying=()):

        if layout == 'table':
            n1, n2 = _getGridDims(n, 3)
        else:
            n1, n2 = 1, 1

        self.plot_pipe, plotter_pipe = mp.Pipe()
        self.plotter = DifPlotter()
        self.plot_process = mp.Process(
            target=self.plotter, 
            args=(plotter_pipe, 
                  type,
                  name,
                  bSave,
                  n1,
                  n2,
                  cShow, 
                  bClose,
                  layout,
                  _window_height,
                  n,
                  list(labels),
                  list(varying)),
            daemon=False)

        self.plot_process.start()

    def plot(self, data = (), finished=False):
        send = self.plot_pipe.send
        if finished:
            send(None)
        else:
            send(data)


def _show_inline(type, name, items, bSave, cShow, layout, labels=(), varying=()):
    '''
    Draw plots in this process, for a Jupyter notebook, where each figure appears in the
    notebook. The 'table' layout makes one figure; 'individual' makes one figure per item.
    With *bSave*, each figure is saved, numbered when there are several.

    The drawing scales the patterns it's given, so it draws copies: the caller's data must not
    change (the plot window process gets copies through its pipe).
    '''
    import copy

    groups = [items] if layout == 'table' else [[item] for item in items]
    for k, group in enumerate(groups):
        n1, n2 = _getGridDims(len(group), 3) if layout == 'table' else (1, 1)
        plotter = DifPlotter()
        plotter.labels, plotter.varying = list(labels), list(varying)
        plotter.setup(type, name, bSave, n1, n2, cShow, False, layout, NOTEBOOK_DPI,
                      fit_rows=True)
        for data in group:
            plotter.draw(copy.deepcopy(data))
        if layout != 'table':
            plotter.setTitle(plotter.title(group[0][0]))
        plotter.savePlot(suffix=f'-{k + 1}' if len(groups) > 1 else '')
        plt.show()

def showDif(dpl=None, 
            cShow=True,
            kShow=True, 
            iShow=True, 
            layout='individual',
            bSave = False,
            bClose = False):
   
    """
    Plot kinematic diffraction patterns, one plot per pattern.

    :param dpl: the patterns, with their controls.
    :type dpl: :py:class:`DPList <pyemaps.kdiffs.Diffraction>`
    :param cShow: show the controls: a panel beside the plots lists them all, with their
        units, the ones changed from their defaults in bold (its button, or the i key, hides it),
        and in a table, each plot's caption says what sets it apart in the run, such as its
        thickness, zone axis or LACBED beam. One plot at a time says it in its title, always.
    :type cShow: bool, optional
    :param kShow: draw the Kikuchi lines.
    :type kShow: bool, optional
    :param iShow: label the diffracted beams with their Miller indices.
    :type iShow: bool, optional
    :param layout: ``'individual'`` (the default) to show the patterns one at a time in one
        window, stepping through them with the left and right arrow keys or the slider under
        the plot, or ``'table'`` to show them in a table three columns wide.
    :type layout: str, optional
    :param bSave: save the plots as PNG files in the ``dif`` folder of the pyEMAPS data
        folder, named after *dpl.name* and the time: one file for the table, or one for each of
        the patterns, numbered when there are several. On Linux without a display, the plots are
        always saved.
    :type bSave: bool, optional
    :param bClose: close the plot window 3 seconds after the last plot. By default, you close it
        yourself.
    :type bClose: bool, optional
    :raise ~pyemaps.errors.DPListError: if *dpl* isn't a :py:class:`DPList <pyemaps.kdiffs.Diffraction>`.

    If *dpl* has no patterns, it prints a message and plots nothing.

    In a Jupyter notebook, the plots are drawn in the notebook instead of a plot window: one
    figure per pattern with the ``'individual'`` layout, or one figure for the ``'table'`` layout.
    *bClose* doesn't apply there, and *bSave* saves every figure, numbered when there are several.
    """
    from pyemaps import DPList, DPListError

    if not isinstance(dpl, DPList):
        raise DPListError('Nothing to plot: must pass a valid Diffraction object')

    if len(dpl.diffList) == 0:
        print('Nothing to plot: the Diffraction object has no patterns')
        return
        
    mode = dpl.mode
    name = dpl.name
    if _isLinux() and not hasDisplay: bSave = True 
    #always save to file on linux as it may just the commandline
    n = len(dpl.diffList)

    labels, varying = _run_labels([c for c, _ in dpl.diffList])

    if _in_notebook():
        items = [(i, c, dp, mode, kShow, iShow) for i, (c, dp) in enumerate(dpl.diffList)]
        _show_inline(TY_DIF, name, items, bSave, cShow, layout, labels, varying)
        return

    pl = NBPlot(TY_DIF, n, name, bSave, cShow, bClose, layout, labels, varying)
    for i, cdp in enumerate(dpl.diffList):
        c, dp = cdp  
        d = (i, c, dp, mode, kShow, iShow)
        pl.plot(data = d)
        time.sleep(1.0)
    pl.plot()
    time.sleep(1.0)

    pl.plot(finished=True)

def showBloch(bimgs, 
              cShow=True, 
              bColor = False, 
              layout='individual', 
              bSave = False,
              bClose = False):
    """
    Plot dynamic diffraction (Bloch) images, one plot per image.

    :param bimgs: the images, with their controls.
    :type bimgs: :py:class:`BImgList <pyemaps.ddiffs.BlochImgs>`
    :param cShow: show the controls: a panel beside the plots lists them all, with their
        units, the ones changed from their defaults in bold (its button, or the i key, hides it),
        and in a table, each plot's caption says what sets it apart in the run, such as its
        thickness, zone axis or LACBED beam. One plot at a time says it in its title, always.
    :type cShow: bool, optional
    :param bColor: use a color map instead of grayscale.
    :type bColor: bool, optional
    :param layout: ``'individual'`` (the default) to show the images one at a time in one
        window, stepping through them with the left and right arrow keys or the slider under
        the plot, or ``'table'`` to show them in a table three columns wide.
    :type layout: str, optional
    :param bSave: save the plots as PNG files in the ``bloch`` folder of the pyEMAPS data
        folder, named after *bimgs.name* and the time: one file for the table, or one for each of
        the images, numbered when there are several. On Linux without a display, the plots are
        always saved.
    :type bSave: bool, optional
    :param bClose: close the plot window 3 seconds after the last plot. By default, you close it
        yourself.
    :type bClose: bool, optional
    :raise ~pyemaps.errors.BlochListError: if *bimgs* is empty or isn't a
        :py:class:`BImgList <pyemaps.ddiffs.BlochImgs>`.

    In a Jupyter notebook, the plots are drawn in the notebook instead of a plot window: one
    figure per image with the ``'individual'`` layout, or one figure for the ``'table'`` layout.
    *bClose* doesn't apply there, and *bSave* saves every figure, numbered when there are several.
    """
    from pyemaps import BImgList

    if not bimgs or not isinstance(bimgs, BImgList):
        raise BlochListError('showBloch must have BImgList object as its first input')

    name = bimgs.name
   
    if _isLinux() and not hasDisplay: bSave = True 
    #always save to file on linux as it may just the commandline

    n = len(bimgs.blochList)

    labels, varying = _run_labels([c for c, _ in bimgs.blochList], bimgs.beams)

    if _in_notebook():
        items = [(i, c, img, bColor) for i, (c, img) in enumerate(bimgs.blochList)]
        _show_inline(TY_BLOCH, name, items, bSave, cShow, layout, labels, varying)
        return

    pl = NBPlot(TY_BLOCH, n, name, bSave, cShow, bClose, layout, labels, varying)

    for i, cimg in enumerate(bimgs.blochList):
        c, img = cimg  
        
        d = (i, c, img, bColor)
        pl.plot(data = d)
        time.sleep(1.0)

    pl.plot()
    time.sleep(1.0)

    pl.plot(finished=True)

def showStereo(slist, name, 
               cShow= True,         #em_controls annotated or not
               iShow = False,       #display miller indexes or not
               zLimit = 2,          # miller indexes limit (absolute value)
               layout='individual', # individual or table display format
               bSave=False,         # save the rendering to a file or not
               bClose = False):     # close the plotting window when done  
    
    """
    Plot stereodiagrams, one plot per stereodiagram.

    :param slist: the stereodiagrams, as a list of ``(emc, stereo)`` pairs: the controls, and
        the output of :py:meth:`~pyemaps.crystals.Crystal.generateStereo` for them, as
        ``generateStereo(em_controls=emc)``. That call records the horizontal axis it used in
        *emc*, so the controls shown match the stereodiagram.
    :type slist: list of tuple
    :param name: the crystal name, used in the window title and in saved file names.
    :type name: str
    :param cShow: show the controls: a panel beside the plots lists them all, with their
        units, the ones changed from their defaults in bold (its button, or the i key, hides it),
        and in a table, each plot's caption says what sets it apart in the run, such as its
        thickness, zone axis or LACBED beam. One plot at a time says it in its title, always.
    :type cShow: bool, optional
    :param iShow: label the poles with their Miller indices.
    :type iShow: bool, optional
    :param zLimit: label only the poles whose Miller indices are all within this value. With the
        default of 2, (3, 1, 0) isn't labeled. All poles are drawn either way.
    :type zLimit: int, optional
    :param layout: ``'individual'`` (the default) to show the stereodiagrams one at a time in one
        window, stepping through them with the left and right arrow keys or the slider under
        the plot, or ``'table'`` to show them in a table three columns wide.
    :type layout: str, optional
    :param bSave: save the plots as PNG files in the ``stereo`` folder of the pyEMAPS data
        folder, named after *name* and the time: one file for the table, or one for each of
        the stereodiagrams, numbered when there are several. On Linux without a display, the plots are
        always saved.
    :type bSave: bool, optional
    :param bClose: close the plot window 3 seconds after the last plot. By default, you close it
        yourself.
    :type bClose: bool, optional

    In a Jupyter notebook, the plots are drawn in the notebook instead of a plot window: one
    figure per stereodiagram with the ``'individual'`` layout, or one figure for the ``'table'``
    layout. *bClose* doesn't apply there, and *bSave* saves every figure, numbered when there are
    several.
    """
    if _isLinux() and not hasDisplay: bSave = True 
    #always save to file on linux as it may just the commandline
    
    n = len(slist)

    labels, varying = _run_labels([c for c, _ in slist])

    if _in_notebook():
        items = [(i, c, s, iShow, zLimit) for i, (c, s) in enumerate(slist)]
        _show_inline(TY_STEREO, name, items, bSave, cShow, layout, labels, varying)
        return
    
    pl = NBPlot(TY_STEREO, n, name, bSave, cShow, bClose, layout, labels, varying)
    for i, ss in enumerate(slist):  
        c, s = ss
        d = (i, c, s, iShow, zLimit)
        pl.plot(data = d)
        time.sleep(1.0)
    pl.plot()
    time.sleep(1.0)
    pl.plot(finished=True)

def _getGridDims(n, nCol = 3):
   
    nr = n % nCol

    nrows = n // nCol
    
    if nr != 0:
        nrows += 1

    ncols = nr
    if n >= 3:
        ncols = 3
        
    return nrows, ncols


def _hide_cut_labels(ax, labels):
    '''
    Hide the labels that don't fit inside *ax*'s frame. Cut off at the frame, a label such as
    "4 4 0" would read as another one, "4 0".
    '''
    try:
        renderer = ax.figure.canvas.get_renderer()
    except AttributeError:
        return  # this backend can't measure text; the labels stay clipped instead
    ax.apply_aspect()  # the frame's final size, as drawn
    frame = ax.get_window_extent(renderer)
    for label in labels:
        box = label.get_window_extent(renderer)
        if (box.x0 < frame.x0 or box.x1 > frame.x1 or
                box.y0 < frame.y0 or box.y1 > frame.y1):
            label.set_visible(False)


def _hide_crowded_labels(ax, labels):
    '''
    Hide each of *labels* that would overlap one before it, which is kept: give the labels
    most worth reading first. A table's plots are too small for every index to be read.
    '''
    try:
        renderer = ax.figure.canvas.get_renderer()
    except AttributeError:
        return  # this backend can't measure text; every label stays
    ax.apply_aspect()  # the frame's final size, as drawn
    kept = []
    for label in labels:
        if not label.get_visible():
            continue
        # with a gap of LABEL_GAP points around it
        box = label.get_window_extent(renderer).padded(renderer.points_to_pixels(LABEL_GAP))
        if any(box.overlaps(other) for other in kept):
            label.set_visible(False)
        else:
            kept.append(box)


def _fit_text(ax, text, fill=0.9, min_size=4.0):
    '''
    Shrink *text*'s font until the text fits in *fill* of *ax*'s frame, but not below
    *min_size* points. A table's panels are much narrower than a single plot.
    '''
    try:
        renderer = ax.figure.canvas.get_renderer()
    except AttributeError:
        return  # this backend can't measure text; the text stays clipped to the frame instead
    ax.apply_aspect()  # the frame's final size, as drawn
    frame = ax.get_window_extent(renderer)
    box = text.get_window_extent(renderer)
    if box.width <= 0 or box.height <= 0:
        return
    scale = min(fill * frame.width / box.width, fill * frame.height / box.height)
    if scale < 1.0:
        text.set_fontsize(max(min_size, text.get_fontsize() * scale))


def _getGridPos(i, nCols = 3):
    
    ncols = i % nCols

    nrows = i // nCols

    return nrows, ncols

# image display for stem4d module


def normalizeImage(img):
    if img is None:
        print("Probe error: image file empty")
        return False
    y0 = np.mean(img, dtype=np.float32)
    medImg = np.std(img, dtype=np.float32)

    Ymin1 = y0 - 3.0 * medImg
    Ymin = np.amin(img)
    if Ymin < Ymin1: Ymin = Ymin1

    Ymax1 = y0 + 3.0 * medImg
    Ymax = np.amax(img)
    if Ymax > Ymax1: Ymax = Ymax1

    if Ymin >= Ymax:
        print("not finding right min-max: ")
        return False
    ran = Ymax-Ymin

    if not np.issubdtype(img.dtype, np.floating):
        print("Image must be a floating-point array to normalize")
        return False

    img[img < Ymin] = Ymin
    img[img > Ymax] = Ymax
    img -= Ymin
    img /= ran
    return True

def displayXImage(img, 
                fsize=(0,0), 
                bColor= False, 
                isMask = False, 
                bIndexed=False, 
                iShow = False, 
                ds = None,
                suptitle = ''):   
        """
        Display a 4D-STEM image, optionally with diffraction peaks circled. Used internally by
        :py:class:`~pyemaps.stackimg.StackImage`.

        :param img: the image, a 2-D array.
        :param fsize: the image size ``(rows, columns)``.
        :param bColor: use a color map instead of grayscale.
        :param isMask: display the image smaller, as a mask.
        :param bIndexed: circle only the indexed peaks.
        :param iShow: label the peaks with their Miller indices.
        :param ds: the peaks to circle: ``(x, y, radius, index, type)`` for each.
        :param suptitle: the figure title.
        """
        
        import matplotlib.pyplot as plt
        import matplotlib.patches as patches
        from matplotlib.colors import LinearSegmentedColormap
        clrs = ["#2973A5", "cyan", "limegreen", "yellow", "red"]
        qedDPI = 600
        gclrs=plt.get_cmap('gray')
        STEM4D_TITLE = 'pyEMAPS - 4D-STEM'

        nr,nc = fsize

        if isMask:
            bsize = (0.5, 0.5*nr/nc)
        else:
            bsize = (1.0, 1.0*nr/nc)

        fig, ax = plt.subplots(figsize=bsize, dpi=qedDPI)
        # a mask at half the size of an image
        fit_window(fig, height=_window_height / 2 if isMask else None)

        # canvas.set_window_title was removed in matplotlib 3.6
        if fig.canvas.manager is not None:
            fig.canvas.manager.set_window_title(STEM4D_TITLE)
        # ax.set_xlabel(suptitle, fontsize=1.5)
        fig.suptitle(suptitle, va='top', fontsize=1.5)
        
        clrMap = gclrs #default to grey
        if bColor:
            clrMap = LinearSegmentedColormap.from_list("mycmap", clrs)
        plt.imshow(img, cmap = clrMap)

        ax.set_axis_off()
        
        count = 0
        if ds is not None:
            for d in ds:
                cx, cy, rad, indx, itype = d
                
                if bIndexed and itype != 2 and count != 0:
                    continue

                centre = (cx, cy)
                
                circle = plt.Circle(centre, rad, 
                                    fill=False, 
                                    linewidth = 0.1, 
                                    # alpha=0.6, 
                                    color='white')
                ax.add_patch(circle)
                count += 1

                if iShow:
                    ax.text(centre[0],centre[1], 
                        str(indx),
                        {'color': 'red', 'fontsize': 1.4},
                        horizontalalignment='center',
                        verticalalignment='bottom')
                    
        plt.show()

def plot2Powder(pw1, pw2, bClose=True, titles=('', ''), ylabels=('Intensity', 'Intensity')):
    """
    Plot two powder diffraction profiles from
    :py:meth:`~pyemaps.crystals.Crystal.generatePowder`, one above the other.

    :param pw1: the upper profile: a 2 × N array of scattering angles and intensities.
    :type pw1: numpy.ndarray
    :param pw2: the lower profile, in the same form.
    :type pw2: numpy.ndarray
    :param bClose: close the plot after about 3 seconds, unless it's clicked: a click or a key
        in the window keeps it open until it's closed. Otherwise the plot doesn't block, and
        stays open until the program ends. In a Jupyter notebook, the plot is drawn in the
        notebook, and *bClose* doesn't apply.
    :type bClose: bool, optional
    :param titles: the titles of the upper and lower plots. Defaults to no titles.
    :type titles: tuple of str, optional
    :param ylabels: the y-axis labels of the upper and lower plots. Defaults to "Intensity" for
        both.
    :type ylabels: tuple of str, optional

    The powder sample, for example, compares Silicon with Diamond calculated with absorption:

    .. code-block:: python

        plot2Powder(psi, pdi, titles=('Silicon', 'Diamond'),
                    ylabels=('Intensity', 'Intensity /w Absorption'))
    """

    fig, (ax1, ax2) = plt.subplots(nrows = 2)
    fit_window(fig)
    
    title = 'pyEMAPS - Powder Diffraction'
    # canvas.set_window_title was removed in matplotlib 3.6
    if fig.canvas.manager is not None:
        fig.canvas.manager.set_window_title(title)
    
    ax1.plot(pw1[0], pw1[1], 'r')
    ax1.set_title(titles[0])
    ax2.plot(pw2[0], pw2[1], 'b')
    ax2.set_title(titles[1])

    ax1.set_ylabel(ylabels[0])
    ax2.set_ylabel(ylabels[1])
    ax2.set_xlabel('Scattering Angle 2\u03F4 (Rad)')

    fig.suptitle("Electron Powder Diffraction", fontsize=14, fontweight='bold')
    plt.subplots_adjust(hspace = 0.4)

    if _in_notebook():
        plt.show()
        return

    plt.show(block=False)
    if bClose:
        # As the diffraction windows: a click or a key in the window keeps it open, until the
        # person closes it; otherwise it closes after CLOSE_DELAY seconds. The hint is added
        # after the figure is first shown, so a copy saved then leaves it out.
        hint = fig.text(0.99, 0.012, HOLD_HINT, ha='right', va='bottom',
                        fontsize=CAPTION_FONTSIZE, color='dimgrey')
        held = []

        def hold(event):
            if not held:
                held.append(True)
                hint.set_text(HELD_HINT)
                fig.canvas.draw_idle()

        for name in ('button_press_event', 'key_press_event'):
            fig.canvas.mpl_connect(name, hold)
        fig.canvas.draw_idle()
        plt.pause(CLOSE_DELAY)
        if held:
            plt.show()      # until the person closes it
        else:
            plt.close(fig)
