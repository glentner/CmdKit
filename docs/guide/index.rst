User guide
==========

Each page covers one subject in full. They can be read in order or one at a time.

.. list-table::
    :header-rows: 1
    :widths: 30 70

    * - Page
      - What it covers
    * - :doc:`options`
      - Everything a method can declare: values, switches, choices, repeats, required
        options, flags, exclusions, arguments and actions.
    * - :doc:`validation`
      - Checking and converting a value in the body, rules across several options, and
        the mistakes that are found when a class is defined.
    * - :doc:`types`
      - The types in `cmdkit.types`, and how to write one.
    * - :doc:`resources`
      - Options that open a file, a connection or a lock, and how it is closed.
    * - :doc:`configuration`
      - Groups of options as sections of configuration, settings, the environment, and
        the order in which a value is looked for.
    * - :doc:`sections`
      - Configuration in which the user makes up the names: sections with an entry for
        each name, and sections that take anything.
    * - :doc:`files`
      - Configuration files: where they are found, their formats, values kept somewhere
        else, and what happens when a file is wrong.
    * - :doc:`config-command`
      - The ``config`` command that a program can give its users, to look at its
        configuration and change it without disturbing the rest of the file.
    * - :doc:`context`
      - Where a program keeps its data, logs and configuration on each platform.
    * - :doc:`commands`
      - Programs made of commands, and what the commands share.
    * - :doc:`exit`
      - Exit statuses: which number goes with which failure, and how the user is told.
    * - :doc:`logging`
      - Messages on the terminal and in files: levels, styles, files that are closed by
        size or on a schedule, and JSON.
    * - :doc:`output`
      - Help, the manual page, color and shell completion.
    * - :doc:`testing`
      - Testing a program without a process, a home directory or an environment.
    * - :doc:`argparse`
      - How the command line is read, and how each part of :mod:`argparse` is written
        here.
    * - :doc:`migrating`
      - What became of each part of CmdKit 2.

.. toctree::
    :hidden:
    :maxdepth: 1

    options
    validation
    types
    resources
    configuration
    sections
    files
    config-command
    context
    commands
    exit
    logging
    output
    testing
    argparse
    migrating
