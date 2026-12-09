Settings from files and the environment
=======================================

The four filter options of ``logscan`` are not defined on the program. They are defined
on a group, which the program mixes in:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: Filter
    :end-before: @option('-s')

.. code-block:: python

    class LogScan(Application, Filter):
        ...

A group does two things. Its docstring is the title of a section of the help text
(``Filter options:``), and the group is a section of configuration. Every option of a
group can be set in three places:

.. list-table::
    :header-rows: 1
    :widths: 28 22 30 20

    * - Method
      - Flag
      - Environment variable
      - Key in a file
    * - ``Filter.level``
      - ``--level``
      - ``LOGSCAN_FILTER_LEVEL``
      - ``filter.level``
    * - ``Filter.since``
      - ``--since``
      - ``LOGSCAN_FILTER_SINCE``
      - ``filter.since``
    * - ``Filter.until``
      - ``--until``
      - ``LOGSCAN_FILTER_UNTIL``
      - ``filter.until``
    * - ``Filter.where``
      - ``--where``
      - ``LOGSCAN_FILTER_WHERE``
      - ``filter.where``

The section is the name of the class in lowercase, the key is the name of the method, and
the variable is the two in capitals after the name of the program. Nothing was written to
make this so.

A configuration file
--------------------

A program looks for its configuration in three places: one for the whole machine, one for
the user, and one in the directory where it is run. For ``logscan`` on Linux those are
``/etc/logscan.toml``, ``~/.logscan/config.toml`` and ``./.logscan/config.toml``. Here is
the third:

.. literalinclude:: ../transcripts/logscan-config.txt
    :language: console
    :end-before: $ LOGSCAN_FILTER_LEVEL=error

With no ``--level`` on the command line, the level is the one in the file. The
environment comes before the file, and the command line before both:

.. literalinclude:: ../transcripts/logscan-config.txt
    :language: console
    :start-at: $ LOGSCAN_FILTER_LEVEL=error
    :end-before: $ python logscan.py --help

A value is taken from the first of these that has one:

#. the command line;
#. the environment;
#. the configuration files, the local one first, then the user's, then the system's;
#. the default in the method.

Defaults in help
----------------

Help shows the default that is in effect, and where it is from:

.. literalinclude:: ../transcripts/logscan-config.txt
    :language: console
    :start-at: $ python logscan.py --help
    :end-before: $ LOGSCAN_FILTER_LEVEL=loud

And every value passes through the same annotation and the same body, so a bad value is
caught wherever it was set, and the message says where that was:

.. literalinclude:: ../transcripts/logscan-config.txt
    :language: console
    :start-at: $ LOGSCAN_FILTER_LEVEL=loud

Command-line-only options
-------------------------

``--max-size``, ``--limit`` and ``--output`` are defined on ``LogScan`` itself, so they
are command-line only: there is no ``LOGSCAN_LIMIT``. That is the rule. An option on a
group can be configured, and an option on the program cannot. Arguments such as
``FILES`` are never configured.

A key in a file that belongs to no option is an error that names the file and suggests
what was meant, so a typing mistake in a file does not pass in silence.

:doc:`../guide/configuration` covers groups and settings, and :doc:`../guide/files`
covers the files: other formats, where they are found, and values kept in a variable or
behind a command.

Next, :doc:`commands` builds a program made of commands.
