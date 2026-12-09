Getting started
===============

These pages build three programs, each a little larger than the last. Every program is a
file in the ``examples`` directory of the repository, and everything shown as output is
what the program printed when these pages were built.

.. list-table::
    :header-rows: 1
    :widths: 30 70

    * - Page
      - What you will have at the end
    * - :doc:`install`
      - The library, and a check that it is there.
    * - :doc:`first`
      - ``greet``: a program with an argument, options, help and error messages.
    * - :doc:`values`
      - ``logscan``: options that take times, sizes, pairs and files, and one that opens
        its output.
    * - :doc:`settings`
      - The same ``logscan``, with its filter set in a file and in the environment,
        without changing a line of it.
    * - :doc:`commands`
      - ``todo``: commands that share a database, with settings and a nested group.

After that, the :doc:`../guide/index` covers each subject in full.

.. toctree::
    :hidden:
    :maxdepth: 1

    install
    first
    values
    settings
    commands
