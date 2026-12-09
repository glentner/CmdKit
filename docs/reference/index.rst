Reference
=========

Each page here is written from the docstrings of a module. The names that most programs
need are also in the package itself, so that one import is enough:

.. code-block:: python

    from cmdkit import Application, ApplicationGroup, Options
    from cmdkit import option, argument, action, setting
    from cmdkit import ArgumentError, Configuration, ConfigurationError, Context
    from cmdkit import ExitStatus, Failure

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Module
      - What is in it
    * - :doc:`cmdkit.options <options>`
      - The decorators that turn a method into an option, and `~cmdkit.options.Options`,
        a group of them.
    * - :doc:`cmdkit.app <app>`
      - `~cmdkit.app.Application` and `~cmdkit.app.ApplicationGroup`: programs and
        programs made of commands.
    * - :doc:`cmdkit.types <types>`
      - Types for values that are made from text: sizes, times, pairs, hosts, paths.
    * - :doc:`cmdkit.config <config>`
      - Configuration files: the loader for each format, and layers of settings.
    * - :doc:`cmdkit.edit <edit>`
      - Changing one setting of a configuration file, with the rest left as it is written.
    * - :doc:`cmdkit.commands <commands>`
      - `~cmdkit.commands.ConfigCommand`: the ``config`` command, for a program to list
        among its own.
    * - :doc:`cmdkit.context <context>`
      - Where a program keeps its files on each platform.
    * - :doc:`cmdkit.exit <exit>`
      - `~cmdkit.exit.ExitStatus` and `~cmdkit.exit.Failure`: what a program says when it
        ends.
    * - :doc:`cmdkit.logging <logging>`
      - Logging on the terminal and in files, as text and as JSON.
    * - :doc:`cmdkit.ansi <ansi>`
      - Color and style for text on a terminal.
    * - :doc:`cmdkit.help <help>`
      - Usage, help and manual text.
    * - :doc:`cmdkit.completion <completion>`
      - Completion scripts for bash and zsh.

``cmdkit.__version__`` is the version of the library that is installed.

.. toctree::
    :hidden:
    :maxdepth: 1

    options
    app
    types
    config
    edit
    commands
    context
    exit
    logging
    ansi
    help
    completion
