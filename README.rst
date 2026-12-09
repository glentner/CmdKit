CmdKit
======

A command-line toolkit for Python in which an option is a method.

.. image:: https://img.shields.io/badge/license-Apache-yellow.svg?style=flat
    :target: https://www.apache.org/licenses/LICENSE-2.0
    :alt: License

.. image:: https://img.shields.io/github/v/release/glentner/cmdkit.svg?include_prereleases&label=release&style=flat&color=blue
    :target: https://pypi.org/project/cmdkit/#history
    :alt: Latest Release

.. image:: https://img.shields.io/badge/python-3.14%2B-blue.svg?logo=python&logoColor=white&style=flat
    :target: https://pypi.org/project/cmdkit
    :alt: Python Versions

.. image:: https://readthedocs.org/projects/cmdkit/badge/?version=latest&style=flat
    :target: https://cmdkit.readthedocs.io
    :alt: Documentation

.. image:: https://github.com/glentner/cmdkit/actions/workflows/tests.yml/badge.svg?branch=v3-proto
    :target: https://github.com/glentner/cmdkit/actions/workflows/tests.yml
    :alt: Tests

.. image:: https://pepy.tech/badge/cmdkit
    :target: https://pepy.tech/project/cmdkit
    :alt: Downloads

|

.. note::

    This is version 3, which is in alpha: a new library under the old name. It needs
    Python 3.14 or later, nothing written for version 2 runs on it unchanged, and any
    part of it can change before 3.0.0. Version 2 is on the ``master`` and ``develop``
    branches, is what ``pip install cmdkit`` installs, and is documented at
    `cmdkit.readthedocs.io/en/stable <https://cmdkit.readthedocs.io/en/stable/>`_.

|

*CmdKit* has one idea: **an option is a method**. The name of the method is the flag, its
parameter is what the user gives, its docstring is the help text, and its body checks the
value. From that one declaration come the parser, the lookup of the same value in the
environment and in configuration files, the usage and help text, a manual page, and shell
completion.

.. code-block:: python

    import sys
    from cmdkit import Application, argument, option
    from cmdkit.types import TimeDelta


    class Greet(Application):
        """Greet someone by name."""

        name = 'greet'

        @argument
        def who(self, name: str = 'world') -> str:
            """Who to greet (default: world)."""
            ...

        @option('-n')
        def count(self, num: int = 1) -> int:
            """Number of times to greet."""
            if num < 1:
                raise ValueError('must be at least 1')
            return num

        @option('-w')
        def wait(self, time: TimeDelta = TimeDelta('0s')) -> TimeDelta:
            """How long to wait between greetings, such as 2s or 1m30s."""
            ...

        def run(self) -> None:
            for _ in range(self.count):
                print(f'Hello, {self.who}!')


    if __name__ == '__main__':
        sys.exit(Greet.main())

::

    $ python greet.py --help
    Usage:
      greet [-h] [-n NUM] [-w TIME] [NAME]

      Greet someone by name.

    Arguments:
      NAME                Who to greet (default: world).

    Options:
      -n, --count   NUM   Number of times to greet (default: 1).
      -w, --wait    TIME  How long to wait between greetings, such as 2s or 1m30s
                          (default: 0s).
      -h, --help          Show this message and exit.
          --manual        Show the manual page and exit.

    $ python greet.py -n 0
    greet: error: --count: must be at least 1

- **Values that mean something.** Types for sizes (``4G``), lengths of time (``1h30m``),
  times (``yesterday``), pairs (``key=value``), cron schedules, hosts, addresses and
  paths that must exist.
- **Resource options.** A body that yields is a resource: opened only for a
  command line that is right, and closed when the program is done.
- **Configuration without a schema.** A group of options is a section of the
  configuration file, every key has an environment variable, and the system, user and
  local files for the platform are found and layered.
- **User-named sections.** A setting with a ``**entries`` parameter is a
  section with an entry for each name, each one checked against settings of its own, or
  left open to take anything.
- **Commands**, to any depth, that share options, configuration and environment.
- **A ready-made config command**: ``config get``, ``set``, ``which`` and ``edit``
  for the users of a program, which set, remove or comment out a setting in a TOML or
  YAML file without disturbing its comments or its order.
- **Logging** to the terminal in color, to files that are closed by size or on a
  schedule, and to a file of JSON, set up from the program's configuration.
- **Exit statuses that mean something**: a status for each kind of failure, with the
  numbers that shells and schedulers already understand.
- **No dependencies** beyond the standard library.

|

Installation
------------

*CmdKit* can be installed from the `Python Package Index` using `Pip`. An alpha is
installed only when it is asked for, by naming one in the requirement:

::

    $ pip install 'cmdkit>=3.0.0a0'

or, in a project managed by `uv`:

::

    $ uv add 'cmdkit>=3.0.0a0'

Any part of version 3 can change between alphas, so a project that depends on one should
pin it exactly (``cmdkit==3.0.0a1``). YAML configuration files need PyYAML, which the
``yaml`` extra installs (``cmdkit[yaml]``).

|

Documentation
-------------

Documentation for getting started, the user guide, complete examples and the reference
are available at `cmdkit.readthedocs.io <https://cmdkit.readthedocs.io>`_. If you have
used *CmdKit* before version 3, start with
`Migrating from CmdKit 2 <https://cmdkit.readthedocs.io/en/latest/guide/migrating.html>`_.
To build the documentation from a checkout::

    $ uv run --group docs sphinx-build -W -b html docs docs/_build/html

|

Contributions
-------------

Contributions are welcome in the form of suggestions for additional features, pull requests with
new features or bug fixes, etc. If you find bugs or have questions, open an *Issue* here. If and
when the project grows, a code of conduct will be provided along side a more comprehensive set of
guidelines for contributing; until then, just be nice.

|

License
-------

*CmdKit* is released under the
`Apache License, Version 2.0 <https://www.apache.org/licenses/LICENSE-2.0>`_.
