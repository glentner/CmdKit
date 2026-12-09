Examples
========

Complete programs, each in one file in the ``examples`` directory of the
`repository <https://github.com/glentner/cmdkit>`_. Every page has the whole program and
what it prints. The output is checked by the tests, so it is what the program does.

.. list-table::
    :header-rows: 1
    :widths: 18 82

    * - Program
      - What it shows
    * - :doc:`greet`
      - The least there is: an argument, three options, help, and error messages.
    * - :doc:`logscan`
      - Options whose values are times, sizes, pairs and files. A choice turned into a
        number, a check between two options, and an option that opens its output. A
        group whose options can be set in a file.
    * - :doc:`limits`
      - Every type in `cmdkit.types`, and what each says when the text is wrong.
    * - :doc:`job`
      - A conversion written by hand, switches that exclude each other, a property over
        two options, a rule across options, and a version flag.
    * - :doc:`number`
      - Options that yield: files opened only for a command line that is right, and
        closed when the program is done.
    * - :doc:`connect`
      - A required setting with no flag, and values that a file keeps in an environment
        variable and behind a command.
    * - :doc:`mirror`
      - Logging to the terminal, a file and a file of JSON, an exit status for each kind
        of failure, a program's own defaults for a group, and color.
    * - :doc:`th`
      - Commands, groups of options, a nested section, a setting, a configuration file,
        the manual page and shell completion.
    * - :doc:`fleet`
      - Sections of configuration with an entry for each name: entries with settings of
        their own, entries that are one value, and a section that takes anything.
    * - :doc:`todo`
      - A whole small application: commands that share a database through a group, a
        group within a group, settings, and commands that run when a file is wrong.

To run them, be in the ``examples`` directory:

.. code-block:: console

    $ cd examples
    $ python logscan.py app.log --level warning

.. toctree::
    :hidden:
    :maxdepth: 1

    greet
    logscan
    limits
    job
    number
    connect
    mirror
    th
    fleet
    todo
