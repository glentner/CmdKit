logscan
=======

Shows the lines of log files that pass a filter. It is the program of
:doc:`../start/values` and :doc:`../start/settings`.

What to look for:

- ``since`` and ``until`` have no conversion of their own: the annotation
  `~cmdkit.types.DateTime` reads dates, times and words like ``yesterday``.
- ``level`` takes one of four words and returns a number.
- ``until`` reads ``self.since`` to check itself against it.
- ``where`` is given more than once and makes a dictionary of pairs.
- ``files`` must exist, because the annotation is `~cmdkit.types.File`.
- ``output`` yields an open file, which is closed when the program is done.
- The filter options are on a group, so each can be set in a configuration file and in
  the environment.
- ``Message.read`` uses the same types to read the log itself.

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :caption: examples/logscan.py

.. literalinclude:: ../../examples/app.log
    :language: text
    :caption: examples/app.log

.. literalinclude:: ../transcripts/logscan-help.txt
    :language: console

.. literalinclude:: ../transcripts/logscan.txt
    :language: console

Error messages
--------------

.. literalinclude:: ../transcripts/logscan-errors.txt
    :language: console

With a configuration file
-------------------------

.. literalinclude:: ../transcripts/logscan-config.txt
    :language: console
