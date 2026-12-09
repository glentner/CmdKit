mirror
======

Copies the files that have changed from one directory to another, and says what it did.
See :doc:`../guide/logging` and :doc:`../guide/exit`.

What to look for:

- ``Logging`` is mixed in, which is all it takes for ``--log-level``, ``--log-file``,
  ``--log-json`` and the ``logging`` section of configuration.
- ``config_defaults`` gives this program defaults of its own for two of the group's
  options.
- ``exceptions`` says which exit status goes with which exception, and ``Failure`` ends
  the program with a status where there is no exception.
- ``file=`` and ``bytes=``, given with a message, are values in the JSON file to ask for.
- ``style`` colors a number in the last line, on a terminal.

.. literalinclude:: ../../examples/mirror.py
    :language: python
    :caption: examples/mirror.py

.. literalinclude:: ../transcripts/mirror.txt
    :language: console

Exit statuses
-------------

The first three are logged, because they ended the program while it was running. The
last two are mistakes on the command line.

.. literalinclude:: ../transcripts/mirror-errors.txt
    :language: console

Log files
---------

With a configuration file, warnings are shown, everything is written to a file, and what
was copied is written to a file of JSON:

.. literalinclude:: ../transcripts/mirror-files.txt
    :language: console
