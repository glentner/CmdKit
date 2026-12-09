CmdKit
======

Release v\ |release|.

|license| |pypi| |python| |docs| |tests| |downloads|

.. |license| image:: https://img.shields.io/badge/license-Apache-yellow.svg?style=flat
    :target: https://www.apache.org/licenses/LICENSE-2.0
    :alt: License

.. |python| image:: https://img.shields.io/badge/python-3.14%2B-blue.svg?logo=python&logoColor=white&style=flat
    :target: https://pypi.org/project/cmdkit
    :alt: Python Versions

.. |docs| image:: https://readthedocs.org/projects/cmdkit/badge/?version=latest&style=flat
    :target: https://cmdkit.readthedocs.io
    :alt: Documentation

.. |tests| image:: https://github.com/glentner/cmdkit/actions/workflows/tests.yml/badge.svg?branch=v3-proto
    :target: https://github.com/glentner/cmdkit/actions/workflows/tests.yml
    :alt: Tests

.. |downloads| image:: https://pepy.tech/badge/cmdkit
    :target: https://pepy.tech/project/cmdkit
    :alt: Downloads

.. note::

    These pages are for version 3, which is in alpha. The documentation for version 2 is
    at `cmdkit.readthedocs.io/en/stable <https://cmdkit.readthedocs.io/en/stable/>`_.

*CmdKit* is a library for writing command-line programs in Python. It has one idea:
**an option is a method**.

.. code-block:: python

    @option('-p')
    def port(self, num: int = 8080) -> int:
        """Port to listen on."""
        if not 0 < num < 65_536:
            raise ValueError(f'{num} is not a port number')
        return num

The name of the method is the flag (``--port``) and the attribute (``self.port``). Its
parameter is what the user gives: the name is the placeholder in help (``NUM``), the
annotation is the type, and the default is the default. Its docstring is the help text.
Its body checks the value and returns what the program will see.

From that one declaration come:

- the **parser** for the command line;
- the **lookup** of the same value in the environment and in configuration files, when
  the command line does not give it;
- the **usage and help text**, and a **manual page**;
- **shell completion** for bash and zsh.

There is no second place where the option is described, so the parser, the help and the
configuration cannot disagree.

A complete program
------------------

.. literalinclude:: ../examples/greet.py
    :language: python

.. literalinclude:: transcripts/greet-run.txt
    :language: console
    :lines: 1-7

Features
--------

Values that mean something
    Annotate a parameter with `~cmdkit.types.ByteSize`, `~cmdkit.types.TimeDelta`,
    `~cmdkit.types.DateTime`, `~cmdkit.types.Host` or `~cmdkit.types.File`, and the user
    can type ``4G``, ``1h30m``, ``yesterday``, ``node1.example.org`` or a path that must
    exist. The program gets an `int`, a `~datetime.timedelta`, a `~datetime.datetime`, a
    `str` or a `~pathlib.Path`. See :doc:`guide/types`.

Checks in one place
    The body of the method sees every value, whether it came from the command line, the
    environment, a file or the default, and the error says which. See
    :doc:`guide/validation`.

Resource options
    A body that yields is a resource: a file, a connection or a lock is opened only once
    the whole command line is known to be right, and is closed when the program is done.
    See :doc:`guide/resources`.

Configuration without a schema
    Put options in a group and the group is a section of the configuration file. The
    system, user and local files for the platform are found and layered, and every key
    has an environment variable. See :doc:`guide/configuration`.

Commands
    A program can be a group of commands, to any depth, that share options, configuration
    and environment. See :doc:`guide/commands`.

User-named sections
    A setting with a ``**entries`` parameter is a section of configuration with an entry
    for each name, such as ``[remote.north]`` and ``[remote.south]``. Each entry has
    settings of its own that are checked like any other, or the section is left open to
    take anything. See :doc:`guide/sections`.

A ready-made config command
    List one class among the commands and the users of the program have ``config get``,
    ``set``, ``which`` and ``edit``. A setting is changed where it is written, or taken out,
    or made a comment, and the comments and order of the file are left alone. See
    :doc:`guide/config-command`.

Logging
    Mix in one group and the program logs to the terminal in color, to files that are
    closed by size or on a schedule, and to a file of JSON, wherever the user's
    configuration says. See :doc:`guide/logging`.

Exit statuses that mean something
    Say which exit status goes with which exception, using the numbers that shells and
    schedulers already understand. Ctrl-C and a closed pipe end the program quietly. See
    :doc:`guide/exit`.

No dependencies
    The library needs only the standard library of Python 3.14 or later.

Where to start
--------------

:doc:`start/index` builds three programs, each a little larger than the last, and takes
about twenty minutes. The :doc:`guide/index` covers each subject in full, and the
:doc:`examples/index` are complete programs to read and run. If you know :mod:`argparse`,
:doc:`guide/argparse` says how each thing you are used to is written here. If you have
used CmdKit before version 3, read :doc:`guide/migrating`: this version is a new library
under the old name.

.. code-block:: console

    $ pip install 'cmdkit>=3.0.0a0'

Version 3 is in alpha, and has to be asked for in this way: see :doc:`start/install`.

.. toctree::
    :hidden:
    :maxdepth: 2

    start/index
    guide/index
    examples/index
    reference/index
    blog/index
    contributing
    license
