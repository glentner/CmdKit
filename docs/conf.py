# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Sphinx configuration for the CmdKit documentation."""

from datetime import date
from importlib.metadata import version as installed_version

project = 'cmdkit'
author = 'Geoffrey Lentner'
copyright = f'2019-{date.today().year} {author}'
release = version = installed_version('cmdkit')

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.intersphinx',
    'sphinx.ext.viewcode',
    'sphinx_copybutton',
]

exclude_patterns = ['_build', 'transcripts']

# Text in single backticks, in these pages and in docstrings, names a Python object
default_role = 'py:obj'

intersphinx_mapping = {'python': ('https://docs.python.org/3', None)}

autodoc_member_order = 'bysource'
autodoc_typehints = 'signature'
add_module_names = False

html_theme = 'shibuya'
html_title = f'CmdKit {release}'
html_baseurl = 'https://cmdkit.readthedocs.io'
html_static_path = ['_static']
html_css_files = ['custom.css']
html_theme_options = {
    'light_logo': '_static/logo_light.png',
    'dark_logo': '_static/logo_dark.png',
    'accent_color': 'blue',
    'github_url': 'https://github.com/glentner/cmdkit',
    'nav_links': [
        {'title': 'Getting started', 'url': 'start/index'},
        {'title': 'User guide', 'url': 'guide/index'},
        {'title': 'Examples', 'url': 'examples/index'},
        {'title': 'Reference', 'url': 'reference/index'},
    ],
    'globaltoc_expand_depth': 1,
    'show_ai_links': False,
}

# Leave the prompt out of what the copy button copies from a console example
copybutton_prompt_text = r'\$ '
copybutton_prompt_is_regexp = True

rst_epilog = f"""
.. |release| replace:: {release}
.. |copyright| replace:: {copyright}
"""
