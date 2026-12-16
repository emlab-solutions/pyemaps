# This file is part of pyEMAPS.
# Copyright (C) 2021-2026 EMLab Solutions, Inc.
#
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Additional permission under GPLv3 Section 7:
# See license-exception.txt for the exception permitting
# combination with the separately licensed backend, emaps.

# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = 'pyemaps'
# The end year is the year the docs are built.
import datetime
copyright = f'2022-{datetime.date.today().year}, EMLab Solutions, Inc.'
author = 'EMLab Solutions, Inc.'
release = '2.15.0 Stable'



# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    'sphinx.ext.autodoc',
    "sphinx.ext.autosectionlabel",
    'sphinx.ext.autosummary',
    'sphinx_design',
    'sphinx_copybutton',
    'sphinx_reredirects',
    'myst_nb',
]

# -- Notebooks ----------------------------------------------------------------
# The 4D-STEM notebooks are shown with the results saved in them; they aren't run, since the
# docs build has no pyEMAPS license. They're copied from the repository's notebooks folder at
# each build (into the gitignored notebooks/ here), so that folder keeps the only copy.
# A link to a notebook the docs don't show goes to that notebook on GitHub instead.
# In the docs each notebook's title starts with "Step-by-step guide: ", so that it differs from
# the title of the User Guide page it sits under (the sidebar and the Previous/Next links show
# both). The notebooks themselves keep their own titles.
import json
import os
import re

_nb_src = os.path.join(os.path.dirname(__file__), '..', '..', 'notebooks')
_nb_dst = os.path.join(os.path.dirname(__file__), 'notebooks')
_nb_shown = ('adf.ipynb', 'al_cu_phasemap.ipynb', 'al_ediom.ipynb', 'al_orientmap.ipynb',
             'probe.ipynb', 'si_multislice.ipynb', 'stem4d_analysis.ipynb',
             'stem4d_analysis2.ipynb')
_nb_github = 'https://github.com/emlab-solutions/pyemaps/blob/main/notebooks/'


def _nb_link(m):
    name = m.group(1)
    return m.group(0) if name in _nb_shown else f']({_nb_github}{name})'


os.makedirs(_nb_dst, exist_ok=True)
for _nb in _nb_shown:
    with open(os.path.join(_nb_src, _nb), encoding='utf-8') as f:
        _data = json.load(f)
    _titled = False
    for _cell in _data['cells']:
        if _cell['cell_type'] == 'markdown':
            _cell['source'] = [re.sub(r'\]\(([\w.-]+\.ipynb)\)', _nb_link, line)
                               for line in _cell['source']]
            if not _titled and _cell['source'] and _cell['source'][0].startswith('# '):
                _cell['source'][0] = '# Step-by-step guide: ' + _cell['source'][0][2:]
                _titled = True
    if not _titled:
        raise ValueError(f'{_nb}: its first markdown cell must start with a "# " title')
    with open(os.path.join(_nb_dst, _nb), 'w', encoding='utf-8') as f:
        json.dump(_data, f, ensure_ascii=False, indent=1)

nb_execution_mode = 'off'
# the notebooks write math as $...$, as Jupyter does
myst_enable_extensions = ['dollarmath']

html_favicon = 'pyemaps.ico'

# A class's constructor parameters are documented with the class, not as a separate __init__.
autoclass_content = 'both'

autodoc_default_options = {
    'members': 'var1, var2',
    'member-order': 'bysource',
    'undoc-members': True,
    'autosummary_generate': True,
    # 'exclude-members': '__weakref__'
}
autodoc_mock_imports = ['pyemaps.diffract.emaps', 
                        'pyemaps.scattering.scattering', 
                        'pyemaps.spg.spg']
# Make sure the target is unique
autosectionlabel_prefix_document = True
# The release notes repeat the headings New, Changes and Improvements under every release, so
# their labels can't be unique; nothing links to them. Duplicates in other pages still warn.
suppress_warnings = ['autosectionlabel.rn']
autodoc_preserve_defaults = True

exclude_patterns = ['_build', '**.ipynb_checkpoints']



# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

# html_theme = 'bizstyle'  # Okay, but hard to adjust contents size
# html_theme = 'agogo'
html_theme = 'pydata_sphinx_theme'
html_title = 'pyEMAPS'
# _static/custom.css: brand colours and landing layout. _static/fonts: the self-hosted
# Source fonts (OFL), whose @font-face rules are in fonts/fonts.css.
html_static_path = ['_static']
html_css_files = ['fonts/fonts.css', 'custom.css']
html_theme_options = {
    # the icon, an electron diffraction pattern, also makes pyemaps.ico (the favicon); see
    # _static/pyemaps-logo.svg
    'logo': {'text': 'pyEMAPS', 'image_light': '_static/pyemaps-logo.svg',
             'image_dark': '_static/pyemaps-logo.svg', 'alt_text': 'pyEMAPS - Home'},
    'navbar_align': 'left',
    'header_links_before_dropdown': 7,
    'show_toc_level': 2,
    'show_prev_next': True,
    'secondary_sidebar_items': ['page-toc'],
    'footer_start': ['copyright'],
    'footer_end': [],
    'icon_links': [
        {'name': 'GitHub', 'url': 'https://github.com/emlab-solutions/pyemaps',
         'icon': 'fa-brands fa-github'},
        {'name': 'PyPI', 'url': 'https://pypi.org/project/pyemaps/',
         'icon': 'fa-brands fa-python'},
    ],
}
html_sidebars = {
    'index': [],
    'getting_started': [],
    'examples': [],
    'help': [],
    'free_and_licensed': [],
}
# Copy buttons skip prompts and comments
copybutton_prompt_text = r'\(\.venv\) \$ |\$ '
copybutton_prompt_is_regexp = True


# Python 3.12+ gives Enum classes a long constructor signature, e.g.
# DW(value, names=_not_given, *values, module=None, ...). Show them as
# DW(value), as the docs built on Python 3.7 did.
import enum


def _enum_signature(app, what, name, obj, options, signature, return_annotation):
    if what == 'class' and isinstance(obj, type) and issubclass(obj, enum.Enum):
        return '(value)', return_annotation
    return signature, return_annotation


def setup(app):
    app.connect('autodoc-process-signature', _enum_signature)


# Pages from the old one-page-per-topic layout (pyemaps 2.0.0 and earlier) redirect to
# their new place. _redirect.html also sends old #anchors to the page that now holds them.
redirect_html_template_file = '_redirect.html'
_api_dec = ['bloch_dec', 'csf_dec', 'dif_dec', 'dpgen_dec', 'mxtal_dec', 'powder_dec', 'stereo_dec']
redirects = {
    'overview': 'about.html',
    'requirements': 'getting_started.html#install',
    'usage': 'getting_started.html',
    'visualization': 'user_guide/index.html',
    'modules': 'api/index.html',
    'pyemaps_modules': 'api/index.html',
    'pyemaps': 'api/index.html',
    'pyemaps.crystals': 'api/crystals.html',
    'pyemaps.ddiffs': 'api/dynamic.html',
    'pyemaps.display': 'api/display.html',
    'pyemaps.emcontrols': 'api/controls.html',
    'pyemaps.errors': 'api/errors.html',
    'pyemaps.fileutils': 'api/fileutils.html',
    'pyemaps.kdiffs': 'api/kinematic.html',
    'pyemaps.diffract': 'api/crystals.html',
    'pyemaps.diffract.emaps': 'api/crystals.html',
    'pyemaps.scattering': 'api/index.html',
    'pyemaps.scattering.scattering': 'api/index.html',
    'pyemaps.spg': 'api/index.html',
    'pyemaps.spg.spg': 'api/index.html',
    **{f'pyemaps.diffract.{d}': 'api/crystals.html' for d in _api_dec},
    # The two 4D-STEM pages of pyemaps 2.9 and earlier became the 4D-STEM group, one page per feature.
    'user_guide/indexing': 'stem4d/indexing.html',
    'user_guide/imaging': 'stem4d/imaging.html',
    # The probe page of pyemaps 2.9 and earlier became the probe group, one page per topic.
    'user_guide/probe': 'probe/index.html',
}


# -- Link check (sphinx-build -b linkcheck; the "Link check" workflow) -----------------------
linkcheck_timeout = 30
linkcheck_retries = 2
# Sites that refuse automated requests although the pages exist: Gatan rate-limits them (429)
# and Jmol's and the IUCr's sites answer them with 403.
linkcheck_ignore = [r'https://www\.gatan\.com/', r'https://jmol\.sourceforge\.net/',
                    r'https://(it|www)\.iucr\.org/']
# DOIs forward to the publisher's page, as they should.
linkcheck_allowed_redirects = {r'https://doi\.org/.*': r'https://link\.springer\.com/.*'}
