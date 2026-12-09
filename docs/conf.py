# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Sphinx configuration for the CmdKit documentation."""

from datetime import date
from importlib.metadata import version as installed_version
from typing import Final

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

GITHUB: Final[str] = 'https://github.com/glentner/cmdkit'
GITHUB_MARK: Final[str] = (
    '<svg stroke="currentColor" fill="currentColor" stroke-width="0" viewBox="0 0 16 16">'
    '<path fill-rule="evenodd" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 '
    '0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53'
    '.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 '
    '0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 '
    '2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 '
    '3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z">'
    '</path></svg>'
)

# The blue of the prompt in the logo, for links and for the page that is open
BLUE: Final[str] = '#2563c9'
BLUE_ON_DARK: Final[str] = '#6aa5f5'

html_theme = 'furo'
html_title = f'CmdKit {release}'
html_baseurl = 'https://cmdkit.readthedocs.io'
html_static_path = ['_static']
html_css_files = ['custom.css']
html_favicon = '_static/favicon.svg'
pygments_dark_style = 'github-dark'
html_theme_options = {
    'light_logo': 'logo_light.svg',
    'dark_logo': 'logo_dark.svg',
    'sidebar_hide_name': True,
    'light_css_variables': {'color-brand-primary': BLUE, 'color-brand-content': BLUE},
    'dark_css_variables': {'color-brand-primary': BLUE_ON_DARK, 'color-brand-content': BLUE_ON_DARK},
    'footer_icons': [{'name': 'GitHub', 'url': GITHUB, 'html': GITHUB_MARK, 'class': ''}],
}

# Leave the prompt out of what the copy button copies from a console example
copybutton_prompt_text = r'\$ '
copybutton_prompt_is_regexp = True

# The badge for the version is made here, because the one that asks PyPI shows only the latest
# release that is not an alpha
rst_epilog = f"""
.. |release| replace:: {release}
.. |copyright| replace:: {copyright}
.. |pypi| image:: https://img.shields.io/badge/pypi-v{release}-blue.svg?style=flat
    :target: https://pypi.org/project/cmdkit/{release}/
    :alt: PyPI Version
"""
