th
==

TaskHeron, a made-up program that runs tasks from a queue: a group of two commands that
share options for the server they talk to, and the ``config`` command that comes with
CmdKit. It is the example of :doc:`../guide/configuration`, :doc:`../guide/commands` and
:doc:`../guide/output`.

What to look for:

- ``Server`` is mixed into both commands, so ``--host`` and ``--port`` are on both and
  are the section ``[server]`` of the configuration file.
- ``TLS`` names its section, ``server.tls``, and its two options exclude each other.
- ``Logging`` has a setting, which appears in the manual page but not in the help.
- ``config_files`` makes the program read one file beside it, in place of the usual
  three.
- ``--completions`` is an action that takes a value.
- ``ConfigCommand`` is listed with the commands, and that is all there is to it (see
  :doc:`../guide/config-command`).

.. literalinclude:: ../../examples/th.py
    :language: python
    :caption: examples/th.py

.. literalinclude:: ../../examples/th.toml
    :language: toml
    :caption: examples/th.toml

Help
----

.. literalinclude:: ../transcripts/th-help.txt
    :language: console

Running it
----------

.. literalinclude:: ../transcripts/th-run.txt
    :language: console

Where a value comes from
------------------------

.. literalinclude:: ../transcripts/th-sources.txt
    :language: console

Changing the configuration
--------------------------

.. literalinclude:: ../transcripts/th-config.txt
    :language: console

.. literalinclude:: ../transcripts/th-config-errors.txt
    :language: console

A setting can be given a note, made a comment, or taken out:

.. literalinclude:: ../transcripts/th-config-remove.txt
    :language: console

The manual page
---------------

.. literalinclude:: ../transcripts/th-manual.txt
    :language: console

Completion
----------

.. literalinclude:: ../transcripts/th-completion.txt
    :language: console
