.. _blog:

Release notes
=============

Announcements and release notes for the project.

.. note::

    Version 3 is in alpha. The notes for version 2 are below it, and the names in them
    are those of version 2. :doc:`../guide/migrating` says what became of each.

-----

:ref:`Release Notes (v3.0.0a1) <20261209_3_0_0a1_release>`
----------------------------------------------------------

`December 9, 2026`

The v3.0.0a1 release lets a setting be one section of configuration under a fixed name.

- A parameter annotated with a ``Section`` is that section, with its settings checked like any others.
- With ``| None = None`` the value is None where no file has the section.

-----

:ref:`Release Notes (v3.0.0a0) <20261209_3_0_0a0_release>`
----------------------------------------------------------

`December 9, 2026`

The v3.0.0a0 release is the first alpha of version 3, a new library under the old name.

- An option is a method: the parser, configuration, help, manual page and completion come from it.
- It needs Python 3.14 or later, and is installed only when asked for: ``pip install 'cmdkit==3.0.0a0'``.
- ``pip install cmdkit`` still installs version 2.

-----

:ref:`Release Notes (v2.8.0) <20261111_2_8_0_release>`
------------------------------------------------------

`November 11, 2026`

The v2.8.0 release fixes two long-standing failures by default and moves the project's
build to uv.

- A value and its ``_env`` and ``_eval`` variants are one key across configuration layers.
- With no logging configured, argument errors are written to `stderr`.
- Build, lock, test and publish with uv; CI covers Python 3.9 to 3.14 on Linux, plus macOS and Windows.

-----

:ref:`Release Notes (v2.7.7) <20241226_2_7_7_release>`
------------------------------------------------------

`December 26, 2024`

The v2.7.7 release retroactively allows for Python 3.9.

-----

:ref:`Release Notes (v2.7.6) <20241206_2_7_6_release>`
------------------------------------------------------

`December 6, 2024`

The v2.7.6 release switches to ``tomli`` and ``tomli-w`` for TOML language support.

-----

:ref:`Release Notes (v2.7.5) <20240417_2_7_5_release>`
------------------------------------------------------

`April 17, 2024`

The v2.7.5 release updates the ``ansi`` module to address minor issues.

-----

:ref:`Release Notes (v2.7.4) <20240123_2_7_4_release>`
------------------------------------------------------

`January 23, 2024`

The v2.7.4 release fixes a few issues and makes improvements to
the ``ansi`` module.

-----

:ref:`Release Notes (v2.7.3) <20231012_2_7_3_release>`
------------------------------------------------------

`October 12, 2023`

The v2.7.3 release fixes a bug in how ``_env`` and ``_eval`` get expanded
(`Issue 21 <https://github.com/glentner/CmdKit/issues/21>`_)

-----

:ref:`Release Notes (v2.7.1) <20230927_2_7_1_release>`
------------------------------------------------------

`September 28, 2023`

The v2.7.1 release includes major new features along with numerous fixes and improvements.

- Automatic rich colorization of usage text with ``NO_COLOR`` support (see `no-color.org <https://no-color.org>`_).
- Automatic platform support honoring conventions for `Windows` and `macOS`.
- Extensions to the standard ``logging`` module.
- Expose major features in top-level API.
- Various fixes and improvements.

-----

.. toctree::
    :hidden:
    :maxdepth: 1

    20261209_3_0_0a1_release
    20261209_3_0_0a0_release
    20261111_2_8_0_release
    20241226_2_7_7_release
    20241206_2_7_6_release
    20240417_2_7_5_release
    20240123_2_7_4_release
    20231012_2_7_3_release
    20230927_2_7_1_release
