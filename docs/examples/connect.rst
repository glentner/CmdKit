connect
=======

A program that needs a user and a password, and a configuration file that holds neither.
See :doc:`../guide/files`.

What to look for:

- ``database_password`` is a `@setting <cmdkit.options.setting>`: it has no flag, so a
  password cannot be typed on the command line. It has no default either, so it is
  required.
- ``user`` is required too, and the file says to take it from the variable ``DB_USER``.
- The file gives the password as a command. The command runs when the program reads the
  password, and not when it prints its help.
- The body of ``database_password`` checks the password wherever it came from.

.. literalinclude:: ../../examples/connect.py
    :language: python
    :caption: examples/connect.py

.. literalinclude:: ../transcripts/connect.txt
    :language: console
