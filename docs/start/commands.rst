A program with commands
=======================

Larger programs are made of commands, as ``git`` is. Here a command is a program like any
other, and the program that holds them is an `~cmdkit.app.ApplicationGroup`.

``todo`` keeps a list of things to do in a database:

.. literalinclude:: ../transcripts/todo.txt
    :language: console
    :end-before: $ python todo.py list --before

The group
---------

The outermost class lists its commands. It can have options and actions of its own:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Todo

.. literalinclude:: ../transcripts/todo-help.txt
    :language: console
    :end-before: $ python todo.py add --help

The first word on the command line that is not a flag names the command. What comes
before it belongs to the group and what comes after belongs to the command.

A command
---------

Each command is an `~cmdkit.app.Application` with a ``name``. This one takes an argument
and three options, with the kinds of value from the page before:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Add

.. literalinclude:: ../transcripts/todo-help.txt
    :language: console
    :start-at: $ python todo.py add --help
    :end-before: $ python todo.py config --help

``--due`` is a `~cmdkit.types.Date`, so ``tomorrow`` and ``'in 2 weeks'`` work as well as
a date. ``--tag`` can be given more than once, and each is a
`~cmdkit.types.KeyValue`.

Shared options
--------------

``add`` never opens a database, yet ``self.database`` is an open connection. It comes
from a group that three of the commands mix in:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Store

This one method is the whole of the program's storage:

- It is an option, so ``--db`` is on every command that mixes in ``Store``, the key
  ``store.database`` can be set in a configuration file, and so can
  ``TODO_STORE_DATABASE`` in the environment.
- With none of those, the database goes where the program keeps its data on this
  platform. ``self.context`` knows where that is: ``~/.todo/lib`` on Linux and
  ``~/Library/todo`` on macOS.
- Its body yields, so the connection is opened once the command line is known to be
  right, and the rest of the body runs when the command is done.

The line after the ``yield`` is reached only when the command succeeded. So a command
that fails part of the way through leaves nothing behind:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Done

.. literalinclude:: ../transcripts/todo.txt
    :language: console
    :start-at: $ python todo.py done 3 9

Task 3 was marked as done before task 9 was found to be missing, but that was never
committed. `~cmdkit.options.ArgumentError` raised in ``run`` is reported like any other
mistake on the command line, with exit status 2.

A setting
---------

Some things belong in a configuration file and have no place on the command line. A
`@setting <cmdkit.options.setting>` is read like an option but has no flag:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Display

``self.display_dates`` comes from ``display.dates`` in a file, or ``TODO_DISPLAY_DATES``
in the environment, or the default:

.. literalinclude:: ../transcripts/todo-config.txt
    :language: console
    :end-before: $ mkdir .todo

A broken configuration file
---------------------------

A configuration file with a mistake in it stops a command from running, and the message
names the file. It does not stop ``--help`` or ``--version``, and it does not stop a
command that says it must run anyway:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Config

.. literalinclude:: ../transcripts/todo-config.txt
    :language: console
    :start-at: $ mkdir .todo

``Config`` is itself a group, so the command is ``todo config check``. Groups nest to any
depth, and ``config_checked = False`` on a group applies to every command below it.

Next steps
----------

That is the whole library in outline. The :doc:`../guide/index` takes each part in turn:

- :doc:`../guide/options` and :doc:`../guide/validation` for everything a method can say;
- :doc:`../guide/types` for the types, and how to write your own;
- :doc:`../guide/resources` for options that yield;
- :doc:`../guide/configuration`, :doc:`../guide/files` and :doc:`../guide/context` for
  settings and where they live;
- :doc:`../guide/commands` and :doc:`../guide/output` for larger programs;
- :doc:`../guide/testing` for testing all of it.
