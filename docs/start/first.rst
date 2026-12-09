A first program
===============

A program is a class. This one greets people by name:

.. literalinclude:: ../../examples/greet.py
    :language: python
    :caption: greet.py

Everything the program needs to know about its command line is in that class:

- The **class docstring** describes the program. Its first paragraph is the summary.
- ``name`` is what the user types to run it.
- Each method marked `@option <cmdkit.options.option>` is an option, and the one marked
  `@argument <cmdkit.options.argument>` is a positional argument.
- `run <cmdkit.app.Application.run>` does the work. Inside it, each option is an
  attribute: ``self.count`` is an `int` that has already been checked.
- `main <cmdkit.app.Application.main>` reads the command line, runs the program and
  returns the exit status.

Help
----

The help text is written from the class:

.. literalinclude:: ../transcripts/greet-help.txt
    :language: console

Nobody wrote that text, so it cannot fall out of step with what the program accepts.
``--help`` and ``--manual`` are there without being asked for.

Running it
----------

It runs as you would expect. Short switches can be run together, and the last flag in
such a run can take a value (``-sn2``):

.. literalinclude:: ../transcripts/greet-run.txt
    :language: console

Error messages
--------------

A value that cannot be used is reported with the name of its option, and the exit status
is 2:

.. literalinclude:: ../transcripts/greet-errors.txt
    :language: console

The first message is from the body of ``count``. The second is from the annotation: ``two``
is not an `int`. The third and fourth are from the parser, which knows the flags and what
each one takes.

Anatomy of a method
-------------------

Take ``count`` from the program above:

.. literalinclude:: ../../examples/greet.py
    :language: python
    :pyobject: Greet.count
    :dedent: 4

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Part of the method
      - What it says
    * - The name, ``count``
      - The attribute is ``self.count`` and the long flag is ``--count``.
    * - ``@option('-n')``
      - There is also a short flag, ``-n``.
    * - The parameter name, ``num``
      - The value is shown as ``NUM`` in usage and help.
    * - The annotation, ``int``
      - Text from the user is converted to a whole number.
    * - The default, ``1``
      - The option is not required, and help says ``(default: 1)``.
    * - The docstring
      - The first paragraph is the help text.
    * - The body
      - Checks the value and returns what ``self.count`` will be.

Two of the methods have no body to speak of. ``greeting`` and ``shout`` end in ``...``
because there is nothing to check: the value is passed through as it is.

Next, :doc:`values` gives options better types than `str` and `int`.
