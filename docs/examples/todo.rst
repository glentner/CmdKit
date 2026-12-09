todo
====

A list of things to do, kept in a database. It is the program of
:doc:`../start/commands`, and the nearest of the examples to a real application.

What to look for:

- ``Store.database`` is the whole of the storage. It is an option (``--db``), a key of
  configuration (``store.database``), and a resource: it yields an open connection,
  commits only if the command succeeded, and closes either way.
- With no path given, the database goes where the program keeps its data on this
  platform, which ``self.context`` knows.
- ``Display.display_dates`` is a setting, with no flag.
- ``Done`` raises `~cmdkit.options.ArgumentError` from ``run`` for a task that is not
  there, and nothing it did before that is kept.
- ``Config`` is a group within the group, and sets ``config_checked = False`` so that
  its commands run when a configuration file is wrong.
- ``ConfigCheck`` uses `~cmdkit.app.schema` to check the files against every option of
  the program.

.. literalinclude:: ../../examples/todo.py
    :language: python
    :caption: examples/todo.py

Help
----

.. literalinclude:: ../transcripts/todo-help.txt
    :language: console

Running it
----------

.. literalinclude:: ../transcripts/todo.txt
    :language: console

Settings, and a file that is wrong
----------------------------------

.. literalinclude:: ../../examples/typo.toml
    :language: toml
    :caption: examples/typo.toml

.. literalinclude:: ../transcripts/todo-config.txt
    :language: console
