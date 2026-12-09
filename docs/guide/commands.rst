Commands
========

A program made of commands is an `~cmdkit.app.ApplicationGroup`. List the
application for each command in ``commands``:

.. literalinclude:: ../../examples/hs.py
    :language: python
    :pyobject: HyperShell

Each command is an application with a ``name``, here ``client`` and ``submit``. A group
has no ``run`` of its own to write: it runs the command that was named.

.. literalinclude:: ../transcripts/hs-run.txt
    :language: console

How the words are divided
-------------------------

The first word that is not a flag names the command. Everything before it belongs to the
group, and everything after it belongs to the command:

.. code-block:: text

    hs --debug client -N4
       ^^^^^^^        ^^^
       group          command

- An option of the group must come before the command name.
- A command reads its group through ``self.parent``, so ``self.parent.debug`` is the
  group's option.
- The command gets the same environment and configuration as the group.
- ``self.prog`` is everything the user typed to reach the command (``hs client``). It
  starts error messages and the usage line.

With no command the group prints its usage and the exit status is 2. A name that is not a
command is an error, with the closest name suggested.

What commands share
-------------------

The top-level application reads the configuration, and every command below it uses the
same configuration, the same environment, the same ``prefix`` for environment variables
(unless the command sets its own) and the same ``context``. So ``prefix``,
``config_format`` and ``config_files`` are set once, on the group.

Options that several commands take go in a group that each of them mixes in, as
``Server`` is in the example. A group of options can hold more than values: the ``Store``
group of the ``todo`` example gives each command that mixes it in an open database (see
:doc:`resources`).

Groups within groups
--------------------

A command can itself be a group, to any depth. In the ``todo`` example, ``config`` is a
group with two commands of its own:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :start-at: class ConfigCheck
    :end-before: @action

.. literalinclude:: ../transcripts/todo-help.txt
    :language: console
    :start-at: $ python todo.py config --help

A class attribute set on a group is seen by the commands below it where that makes sense:
``prefix`` and ``config_checked`` are inherited down the commands, not down the classes.
``ConfigCheck`` does not set ``config_checked``, and gets it from ``Config`` because it is
one of its commands.

A command for each module
-------------------------

Because a command is just a class, each can live in its own module, and the group only
imports them:

.. code-block:: python

    # todo/__init__.py
    from todo.add import Add
    from todo.show import Show
    from todo.done import Done

    class Todo(ApplicationGroup):
        """Keep a list of things to do."""

        name = 'todo'
        commands = (Add, Show, Done)

    def main() -> int:
        return Todo.main()

and in ``pyproject.toml``:

.. code-block:: toml

    [project.scripts]
    todo = "todo:main"

Running
-------

Call `main <cmdkit.app.Application.main>` on the outermost application and exit
with what it returns:

.. code-block:: python

    def main() -> int:
        return HyperShell.main()

.. list-table::
    :header-rows: 1
    :widths: 20 80

    * - Exit status
      - When
    * - 0
      - `run <cmdkit.app.Application.run>` returned `None` or 0, or an action ran.
    * - 2
      - The command line, the environment or configuration could not be used, or no
        command was named.
    * - anything else
      - Whatever `run <cmdkit.app.Application.run>` returned.

An exception raised by ``run`` is not caught, apart from
`~cmdkit.options.ArgumentError`, which is reported like any other bad value.
