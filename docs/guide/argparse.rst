Coming from argparse
====================

Nothing here uses :mod:`argparse`. The command line is read by
`Application.parse <cmdkit.app.Application.parse>`, which is about sixty lines,
and the rest is the declarations. This page says how the command line is read, how each
thing you would write for an ``ArgumentParser`` is written here, and what is not
supported.

How a command line is read
--------------------------

Words are read from left to right.

.. list-table::
    :header-rows: 1
    :widths: 30 70

    * - The user types
      - It is read as
    * - ``--count 2``, ``--count=2``
      - The option with that long flag, and its value.
    * - ``-n 2``, ``-n2``
      - The option with that short flag, and its value.
    * - ``-s``, ``--shout``
      - A switch. It takes no value (``--shout=yes`` is an error).
    * - ``-sv``
      - Several short switches run together.
    * - ``-sn2``, ``-sn 2``
      - Switches run together, the last flag taking a value.
    * - ``tasks.txt``
      - A positional argument, or the name of a command. These can come before, after or
        between options.
    * - ``-5``, ``-1.5``
      - A positional argument, since it is a number and no flag is spelled that way.
    * - ``-``
      - A positional argument.
    * - ``--``
      - Everything after it is positional, whatever it looks like.

Then, in this order:

#. **Actions.** If the flag of an action was given, its method is called and the program
   exits with status 0. Nothing else is checked, so ``--help`` works even when a required
   option is missing.
#. **Exclusions.** Two options that exclude each other, both on the command line, is an
   error.
#. **Values.** Every option and argument is worked out, in the order defined: found (on
   the command line, else in the environment, else in configuration, else the default),
   converted to its type, and passed through the body of its method.
#. **check**, then **run**.

Any failure in the first three prints ``<program>: error: <option>: <message>`` and the
exit status is 2.

Some things are stricter than argparse, on purpose:

- A flag must be typed in full. ``--num`` does not stand for ``--num-threads``; it is an
  error that suggests the full name.
- An unknown flag is always an error. There is nothing like ``parse_known_args``.
- A value given to a flag is whatever follows it, even if it starts with a dash:
  ``--pattern -x`` gives ``-x``.
- ``-n=2`` is not a way to write a value. The value would be ``=2``.

What you write
--------------

.. list-table::
    :header-rows: 1
    :widths: 42 58

    * - With argparse
      - Here
    * - ``ArgumentParser(prog=..., description=...)``
      - A subclass of `~cmdkit.app.Application`: its ``name`` and its docstring.
    * - ``epilog=...``
      - The rest of the class docstring, after the first paragraph.
    * - ``add_argument('-n', '--count')``
      - A method called ``count`` marked ``@option('-n')``.
    * - ``add_argument('path')``
      - A method marked ``@argument``.
    * - ``dest='count'``
      - The name of the method. Name the flag in the decorator if it should differ.
    * - ``type=int``
      - The annotation of the parameter.
    * - ``type=some_function``
      - Annotate the parameter ``str`` and convert in the body, or use a class that is
        made from text (see :doc:`types`).
    * - ``type=argparse.FileType('w')``
      - A body that yields the open file, which is closed after ``run``
        (see :ref:`resources`).
    * - ``default=1``
      - The default of the parameter.
    * - ``metavar='NUM'``
      - The name of the parameter.
    * - ``help='...'``
      - The first paragraph of the docstring.
    * - ``required=True``
      - A parameter with no default.
    * - ``choices=['a', 'b']``
      - ``Literal['a', 'b']`` as the annotation.
    * - ``action='store_true'``
      - ``enabled: bool = False``
    * - ``action='store_false'``
      - ``enabled: bool = True``, and the flag is spelled ``--no-...``.
    * - ``action='append'``
      - A ``*values`` parameter.
    * - ``action='version'``, or a custom ``Action`` that prints and exits
      - A method marked ``@action``.
    * - ``action='store_const'``
      - Switches and a property (see below).
    * - ``nargs='?'`` on a positional
      - An argument whose parameter has a default.
    * - ``nargs='*'`` on a positional
      - An argument with a ``*values`` parameter.
    * - ``add_mutually_exclusive_group()``
      - ``excludes=(other, ...)`` in the decorator.
    * - ``add_argument_group('title')``
      - A subclass of `~cmdkit.options.Options`; its docstring is the title.
    * - ``parents=[...]``
      - Mix the groups into the application.
    * - ``add_subparsers()``
      - `~cmdkit.app.ApplicationGroup` and its ``commands``.
    * - ``set_defaults(func=...)``
      - `run <cmdkit.app.Application.run>`
    * - ``parser.error('...')``
      - Raise `ValueError` in the body of an option, or
        `~cmdkit.options.ArgumentError` in
        `check <cmdkit.app.Application.check>`.
    * - ``args = parser.parse_args()``
      - `main <cmdkit.app.Application.main>`. The values are attributes of
        ``self``.
    * - Reading ``os.environ`` or a file for a default
      - Define the option on a group (:doc:`configuration`).

The same things, written out
----------------------------

This program has a conversion that argparse would do with ``type=``, two switches that
argparse would point at one ``dest`` with ``store_const``, a version flag, and a rule
about two options:

.. literalinclude:: ../../examples/job.py
    :language: python

.. literalinclude:: ../transcripts/job.txt
    :language: console

- ``memory`` takes text and returns bytes. The conversion is the body, so it also applies
  to a value from the environment or from configuration.
- ``level`` is an ordinary property over two switches that exclude each other. This is the
  nearest thing to several flags storing different constants in one place.
- ``version`` is an action: it runs and the program exits.
- ``check`` holds the rule that involves two options.

Not supported
-------------

These are things argparse does that this does not do. Where there is a way to get close,
it is given.

.. list-table::
    :header-rows: 1
    :widths: 40 60

    * - argparse
      - Here
    * - A flag whose value is optional (``nargs='?'`` with ``const=``), as in ``--color``
        or ``--color=always``
      - Not supported: an option either always takes a value or never does. Use a switch
        and a second option that takes the value.
    * - Several values after one flag (``nargs=2``, ``nargs='+'``, ``nargs='*'``), as in
        ``--range 1 10``
      - Not supported: a flag takes one value. Give the flag more than once (``*values``),
        or take one value and split it in the body.
    * - One or more positionals (``nargs='+'``)
      - ``*values`` accepts none. Check for at least one in the body.
    * - A pair of flags to turn a switch on and off (``BooleanOptionalAction``)
      - Not supported: a switch only flips its default. If configuration turns a switch
        on, there is no flag to turn it back off.
    * - Counting a flag (``action='count'``), as in ``-vvv``
      - Not supported.
    * - Several flags that store into one place (``action='store_const'``)
      - Switches and a property, as above.
    * - Requiring one of a group of exclusive options
      - ``excludes`` only forbids. Require one of them in ``check``.
    * - A hidden flag (``help=SUPPRESS``) or a deprecated one
      - Not supported: every flag is shown, including an alias kept for old scripts.
    * - Another name for a command (``aliases=``)
      - Not supported.
    * - Shortened flags (``allow_abbrev``)
      - Left out on purpose.
    * - Arguments read from a file (``fromfile_prefix_chars``)
      - Not supported.
    * - A list or dictionary as the type of one value
      - Not supported. Take text and convert it in the body.

CmdKit before version 3 was built on argparse. :doc:`migrating` says what became of each
part of it.
