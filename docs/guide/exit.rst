Exit statuses
=============

When a program ends it gives a number to whoever ran it: the shell, a script, a scheduler
or a service manager. Zero means it worked. Anything else means it did not, and which
number it is says something about why. `~cmdkit.app.Application.main` returns that
number, and it comes from one of three places:

- what `~cmdkit.app.Application.run` returns (nothing means zero);
- the status the program gives to the exception that ended it;
- the status in a `~cmdkit.exit.Failure` that was raised.

.. literalinclude:: ../../examples/mirror.py
    :language: python
    :caption: examples/mirror.py
    :start-at: class Mirror
    :end-before: @argument

.. literalinclude:: ../transcripts/mirror-errors.txt
    :language: console

The names
---------

`~cmdkit.exit.ExitStatus` has a name for each number that already means something. Each
is an `int`, so it can be returned from ``run`` or passed to `sys.exit`.

.. list-table::
    :header-rows: 1
    :widths: 24 10 66

    * - Name
      - Number
      - When
    * - ``SUCCESS``
      - 0
      - The program did what was asked.
    * - ``FAILURE``
      - 1
      - It could not, and there is no better word for why.
    * - ``USAGE``
      - 2
      - The command line could not be used.
    * - ``DATA``
      - 65
      - What the user gave the program to work on is wrong.
    * - ``NO_INPUT``
      - 66
      - A file to read is not there or cannot be read.
    * - ``UNAVAILABLE``
      - 69
      - Something the program needs is not there to answer, such as a server.
    * - ``SOFTWARE``
      - 70
      - A mistake in the program itself was found.
    * - ``CANNOT_CREATE``
      - 73
      - A file to write could not be created.
    * - ``IO_ERROR``
      - 74
      - Reading or writing failed part of the way.
    * - ``TEMPORARY``
      - 75
      - It did not work this time and may work later.
    * - ``NO_PERMISSION``
      - 77
      - The user is not allowed to do this.
    * - ``CONFIG``
      - 78
      - Something in configuration is wrong or missing.
    * - ``TIMEOUT``
      - 124
      - The time allowed ran out.
    * - ``INTERRUPT``
      - 130
      - The user stopped the program from the keyboard.
    * - ``BROKEN_PIPE``
      - 141
      - What read the output of the program stopped reading it.
    * - ``TERMINATED``
      - 143
      - The program was told to end.

The rest are in the :doc:`reference <../reference/exit>`. The numbers are not new. Two is
what nearly every program gives for a command line it cannot use. Those from 64 to 78 are
from ``sysexits.h``, and tell a script or a scheduler what kind of thing went wrong: a
job that ended with ``TEMPORARY`` is worth running again, and one that ended with
``CONFIG`` is not. Those above 128 are what a shell reports for a program that a signal
ended (128 plus the number of the signal), and a program that ends itself for the same
reason says the same. ``ExitStatus.signal(15)`` is 143.

Which exception is which status
-------------------------------

An exception that gets out of ``run`` is looked for in
`~cmdkit.app.Application.exceptions`. If it is there, the user is told what it says in
one line and ``main`` returns the status. If it is not there it is not caught, and Python
shows where it came from, which is what is wanted for a mistake in the program.

.. code-block:: python

    class Client(Application):
        """Run tasks from the server."""

        name = 'client'
        exceptions = {
            ConnectionError: ExitStatus.UNAVAILABLE,
            TimeoutError: ExitStatus.TEMPORARY,
            PermissionError: ExitStatus.NO_PERMISSION,
        }

- An exception is found by its own class, and then by each class it is made from, so
  ``ConnectionError`` is also for ``ConnectionRefusedError``. The closest class decides.
- What a class lists is added to what the classes it is made from list. A program that
  has a base class for its commands can list on it what all of them share.
- An exception that a command does not list goes on to the group above it, which can
  list it for every command.

Every application begins with these:

.. list-table::
    :header-rows: 1
    :widths: 40 60

    * - Exception
      - What happens
    * - `~cmdkit.options.ArgumentError`
      - Reported, and the status is ``USAGE``.
    * - `~cmdkit.config.ConfigurationError`
      - Reported, and the status is ``CONFIG``.
    * - `~cmdkit.exit.Failure`
      - Reported, and the status is the one it was raised with.
    * - `KeyboardInterrupt`
      - Nothing is said, and the status is ``INTERRUPT``.
    * - `BrokenPipeError`
      - Nothing is said, and the status is ``BROKEN_PIPE``, if it was the reader of the
        program's output that went away.

Failure
-------

`~cmdkit.exit.Failure` ends the program from anywhere, with a message and a status, when
there is no exception to give a status to:

.. literalinclude:: ../../examples/mirror.py
    :language: python
    :start-at: files = sorted
    :end-before: copied = 0
    :dedent: 8

With no message nothing is said. That is how to pass on the status of another program
that has already said what went wrong:

.. code-block:: python

    done = subprocess.run(command)
    if done.returncode != 0:
        raise Failure(status=ExitStatus.of(done.returncode))

`ExitStatus.of <cmdkit.exit.ExitStatus.of>` is there because `subprocess` gives a
process that a signal ended the number of the signal below zero, and an exit status
cannot be below zero. It becomes what a shell would have said: -15 becomes 143.

A function in place of a status
-------------------------------

Where a status would be, there can be a function. It is given the exception and returns
the status, and telling the user is then up to it. If it returns None the exception is
not caught.

.. code-block:: python

    def crashed(exc: BaseException) -> int:
        path = Path.home() / f'client-{datetime.now():%Y%m%d-%H%M%S}.txt'
        path.write_text(''.join(traceback.format_exception(exc)))
        print(f'client: something went wrong: the details are in {path}', file=sys.stderr)
        return ExitStatus.SOFTWARE

    class Client(Application):
        ...
        exceptions = {Exception: crashed}

Listing ``Exception`` catches everything that is not listed more closely, so the user
never sees a traceback. Do this only for a program that keeps the traceback somewhere, as
this one does.

How the user is told
--------------------

`~cmdkit.app.Application.report_error` writes ``<program>: error: <message>`` to
standard error. The message is what the exception says. An error from the operating
system is put the way programs usually put it, with the file first
(``nowhere: No such file or directory``).

A program that logs with `cmdkit.logging` has the message logged instead, as a critical
message, so that it is in the log file as well as on the terminal. That is why the
errors at the top of this page look as they do. A command line that could not be used is
always reported in the plain way and is not logged. See :doc:`logging`.

Override ``report_error`` to tell the user some other way.

Interrupts and pipes
--------------------

When the user presses Ctrl-C, Python raises `KeyboardInterrupt` in ``run``. Everything
the program opened is closed (see :doc:`resources`), nothing is printed, and the status
is 130.

When the output of a program is piped to another that stops reading (``mirror ... |
head``), the next write fails with `BrokenPipeError`. That is not a mistake by anyone, so
nothing is printed, and the status is 141, which is what the shell reports for any
program that ends this way. Output is flushed before ``main`` returns, so that this is
found while it can still be handled and not when Python exits. A `BrokenPipeError` from
anything other than standard output or standard error is treated like any other
exception.

A program that would sooner call this success can say so:

.. code-block:: python

    exceptions = {BrokenPipeError: lambda exc: ExitStatus.SUCCESS}

What is closed, and when
------------------------

The user is told what went wrong while everything the program opened is still open, and
then it is closed. An option that yields sees the exception at its ``yield``, whether or
not the program has a status for it, so it can undo what should not be kept:

.. code-block:: python

    @option('--db')
    def database(self, path: Path = Path('tasks.db')) -> Generator[Connection]:
        """Path to the database."""
        with closing(connect(path)) as connection:
            yield connection
            connection.commit()  # Not reached if the program failed

In tests
--------

``main`` returns the status and does not exit, so a test compares it:

.. code-block:: python

    def test_missing_directory(capsys):
        assert Mirror.main(['nowhere', 'backup'], environ={}) == ExitStatus.NO_INPUT
        assert 'No such file or directory' in capsys.readouterr().err
