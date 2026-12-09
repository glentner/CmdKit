Checking and converting
=======================

The body of a method receives the converted value and returns what the program will see.
Raise `ValueError` to reject the value. The message is shown after the name of the
option.

.. literalinclude:: ../../examples/job.py
    :language: python
    :caption: job.py

.. literalinclude:: ../transcripts/job.txt
    :language: console

In one option
-------------

.. literalinclude:: ../../examples/job.py
    :language: python
    :pyobject: Job.memory
    :dedent: 4

Here the user gives text (``4GB``) and ``self.memory`` is a number of bytes: the parameter
has the type that is typed, and the return annotation has the type the program gets. (For
sizes there is a type that does this already, `~cmdkit.types.ByteSize`. The body is
written out here to show the shape.)

Three things to know about the body:

- **Every value passes through it**, whether it came from the command line, the
  environment, configuration, or the default. A check written once applies to all four,
  and the message says where a bad value came from:
  ``--port: 99999 is not a port number (from HS_SERVER_PORT)``.
- **It runs once.** The result is kept, so reading ``self.memory`` again does not call
  the method again.
- **A body with no statements passes the value through unchanged.** End such a body with
  ``...`` after the docstring: Python does not need it, but a type checker will otherwise
  object that a method with a return type returns nothing.

The parameter type can be any class that is made from one piece of text, your own
included. The return type can be anything at all. For a type that is not made from one
piece of text, take `str` and convert it in the body.

Between two options
-------------------

A body can read another option. That option is worked out then, if it has not been
already:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: Filter.until
    :dedent: 4

.. code-block:: console

    $ python logscan.py app.log --since 2026-12-01 --until 2026-11-30
    logscan: error: --until: must be later than --since

The message is given to the option whose body raised it, so put the check in the one the
user should change. Two bodies must not read each other.

Options that cannot be given together need no body at all: see ``excludes`` in
:doc:`options`.

A value made from others
------------------------

Not everything the program reads has to be an option. An ordinary property can combine
several:

.. literalinclude:: ../../examples/job.py
    :language: python
    :pyobject: Job.level
    :dedent: 4

Across several options
----------------------

A rule that belongs to no one option goes in `check <cmdkit.app.Application.check>`,
which works out every option and runs just before
`run <cmdkit.app.Application.run>`. Raise `~cmdkit.options.ArgumentError`, whose message
is shown as it is:

.. literalinclude:: ../../examples/job.py
    :language: python
    :pyobject: Job.check
    :dedent: 4

``super().check()`` is what works out the options, so a rule placed after it sees every
value already checked. If the program has options that open something (see
:doc:`resources`), those are opened by ``super().check()`` too. Put a rule before that
call when it should stop anything from being opened:

.. code-block:: python

    def check(self) -> None:
        if self.wait is not None and not self.retries:
            raise ArgumentError('--wait needs --retries')
        super().check()

The order of things
-------------------

When `main <cmdkit.app.Application.main>` is called:

#. **The command line is read** into text by option. An unknown flag, a flag with no
   value, or an argument too many is an error here.
#. **Actions run.** If the flag of an action was given, its method is called and the
   program exits with status 0. Nothing else is checked.
#. **The configuration files are checked** (see :doc:`files`).
#. **Exclusions are checked.**
#. **Every option is worked out**, in the order written: found, converted to its type,
   and passed through its body. Options that open something come last.
#. **run** is called.

A failure in any of the first five prints ``<program>: error: <message>`` to standard
error. The exit status is 2, or 78 if it was a configuration file that was wrong.

Errors raised in ``run``
------------------------

`~cmdkit.options.ArgumentError` raised in ``run`` is reported in the same way, with exit
status 2. Use it when something the user gave turns out to be wrong only once the work
has started, as when a task number is not in the database.

Any other exception raised by ``run`` is not caught, unless the program says what exit
status goes with it:

.. code-block:: python

    class Client(Application):
        """Run tasks from the server."""

        name = 'client'
        exceptions = {ConnectionError: ExitStatus.UNAVAILABLE}

        def run(self) -> None:
            connect(self.host, self.port)

Then a refused connection is reported in the same one line, and the exit status is 69.
:doc:`exit` has the rest: the names for the statuses, `~cmdkit.exit.Failure` for ending
the program from anywhere, and what happens on Ctrl-C.

Mistakes found when the class is defined
----------------------------------------

Some mistakes are the programmer's and not the user's. These raise `TypeError` when the
module is imported, not when the program is run, so they are found the first time the
program is started at all:

- a method, group or application without a docstring;
- a method with no parameter (unless it is an action), or more than one;
- a flag that is not like ``-x`` or ``--name``;
- a switch without a default;
- a type that text cannot be converted to, or a union of two types;
- a body that yields without a return annotation of ``Generator[...]``, or the reverse;
- the same flag on two options;
- the same method name from two groups;
- a method named for something every application has;
- an argument after one that is optional or takes all that remain;
- a setting defined on a program and not on a group;
- two keys of configuration where one is the other with ``_env`` or ``_eval`` after it.

.. code-block:: pycon

    >>> class Bad(Application):
    ...     """A program."""
    ...     name = 'bad'
    ...     @option
    ...     def run(self, enabled: bool = False) -> bool:
    ...         """Run it."""
    ...
    Traceback (most recent call last):
      ...
    TypeError: Bad.run() would replace the 'run' that every application has - rename the method and name its flag in the decorator, as in @option('--run')
