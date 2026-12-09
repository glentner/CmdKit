Logging
=======

`cmdkit.logging` is for a program that says what it is doing as it goes: on the terminal
in color, in a file that is closed and started again by size or on a schedule, and in a
file of JSON that other programs read. It adds to the :mod:`logging` module of Python and
does not replace it, so every logger and every library that logs already works with it.

Mix `~cmdkit.logging.Logging` into an application and there is nothing to set up:

.. literalinclude:: ../../examples/mirror.py
    :language: python
    :caption: examples/mirror.py

.. literalinclude:: ../transcripts/mirror.txt
    :language: console
    :start-at: $ python mirror.py site backup

What the group adds
-------------------

Three options, and a ``logging`` section in the program's configuration files. Each of
these can also be set in the environment (``MIRROR_LOGGING_LEVEL``,
``MIRROR_LOGGING_FILE_ROTATE``), as with any group (see :doc:`configuration`).

.. list-table::
    :header-rows: 1
    :widths: 28 16 56

    * - Key
      - Flag
      - What it is
    * - ``logging.level``
      - ``--log-level``
      - Least severe message to show on the terminal: ``trace``, ``debug``, ``info``,
        ``warning`` (the default), ``error`` or ``critical``.
    * - ``logging.style``
      -
      - How messages look on the terminal (see `Styles`_).
    * - ``logging.file.path``
      - ``--log-file``
      - A file to write messages to as well.
    * - ``logging.file.level``
      -
      - Least severe message to write to the file (default: ``debug``).
    * - ``logging.file.style``
      -
      - How messages look in the file (default: ``system``).
    * - ``logging.file.rotate``
      -
      - When to close the file and start another: a size or a schedule.
    * - ``logging.file.compress``
      -
      - Compress the closed files: ``gzip``, ``bzip2``, ``xz`` or ``zstd``.
    * - ``logging.file.keep``
      -
      - How many closed files to keep (default: all of them).
    * - ``logging.json.path``
      - ``--log-json``
      - A file to write messages to as lines of JSON.
    * - ``logging.json.level``, ``.rotate``, ``.compress``, ``.keep``
      -
      - As for ``logging.file``.

The terminal, the file and the JSON file each have a level of their own, so a program can
show warnings and keep everything.

Messages go to standard error, which leaves standard output for what the program was
asked to produce. The handlers are set up just before ``run`` and taken away after it, so
nothing is opened for ``--help`` or for a command line that is wrong.

The three parts are groups of their own. A program that only wants the terminal mixes in
`~cmdkit.logging.Console`, and `~cmdkit.logging.LogFile` and `~cmdkit.logging.LogJSON`
are the other two.

Loggers and levels
------------------

`~cmdkit.logging.get_logger` gives the same logger that `logging.getLogger` gives for a
name, with two things more. It has `~cmdkit.logging.Logger.trace`, for messages below
``debug`` that are only worth seeing when following every step. And it keeps whatever is
given by name with a message, for the file of JSON (see `JSON`_).

.. code-block:: python

    from cmdkit.logging import get_logger

    log = get_logger(__name__)

    log.trace('Asking %s for work', host)
    log.debug('Got %d tasks', len(tasks))
    log.info('Started task %s', task.id, task=task.id, attempt=2)
    log.warning('Task %s is taking a long time', task.id)
    log.error('Task %s failed with status %d', task.id, status)

A module that uses `logging.getLogger` works just the same, and so does a library that
knows nothing about CmdKit.

The program's own defaults
--------------------------

The group shows warnings and writes no files unless told to. A program that wants
something else says so in `~cmdkit.app.Application.config_defaults`, which is written as
a configuration file would be once it is read:

.. code-block:: python

    class Server(Application, Logging):
        """Serve tasks to clients."""

        name = 'server'
        config_defaults = {
            'logging': {
                'level': 'info',
                'file': {'path': '{log}/{name}-{host}.log', 'rotate': '@daily', 'keep': 30},
            },
        }

The command line, the environment and the files all come before these, and help shows
them as the defaults. This works for any group and not only this one (see
:doc:`configuration`).

Styles
------

A style is a name for a format:

.. list-table::
    :header-rows: 1
    :widths: 14 86

    * - Style
      - A message in it
    * - ``default``
      - ``WARNING [mirror] Slow disk``, with the level in color and the name faint.
    * - ``brief``
      - ``WARNING Slow disk``
    * - ``detailed``
      - ``2026-03-01 09:30:00.250 node7  WARNING [mirror] Slow disk``
    * - ``system``
      - ``2026-03-01 09:30:00.250 node7 4415  WARNING [mirror] Slow disk``, with the number
        of the process and never any color.

In place of a name there can be a format, written as for `logging.Formatter`:

.. code-block:: toml

    [logging]
    style = "%(elapsed_hms)s %(levelname)s %(message)s"

A format can show anything a `logging.LogRecord` has (``asctime``, ``levelname``,
``name``, ``message``, ``process``, ``threadName``, ...) and these as well:

.. list-table::
    :header-rows: 1
    :widths: 36 64

    * - Name
      - What it is
    * - ``hostname``, ``hostname_short``
      - The name of the machine, in full and up to the first dot.
    * - ``relative_name``
      - The name of the logger after its first part (``server`` for ``th.server``).
    * - ``elapsed``, ``elapsed_ms``, ``elapsed_hms``
      - Time since the program started: in seconds, in whole milliseconds, and as
        ``dd-hh:mm:ss.sss``.
    * - ``app_id``
      - An identifier that this run of the program has and no other does.
    * - ``ansi_level``
      - The color for the level of the message.
    * - ``ansi_reset``, ``ansi_bold``, ``ansi_faint``, ``ansi_red``, ...
      - Each code in `~cmdkit.ansi.Ansi`.

The ``ansi_`` names are empty when color is not in use, so one format does for a terminal
and for a pipe. Color is used when standard error is a terminal, and ``NO_COLOR`` and
``FORCE_COLOR`` are honored (see :doc:`output`). A file never has color.

A program can add a style of its own to `~cmdkit.logging.STYLES`.

A log file
----------

.. literalinclude:: ../transcripts/mirror-files.txt
    :language: console
    :end-before: $ python -c

The path can have these in it:

.. list-table::
    :header-rows: 1
    :widths: 16 84

    * - Written
      - What it becomes
    * - ``{log}``
      - The directory the program keeps logs in on this platform (see :doc:`context`).
    * - ``{name}``
      - The name of the program, and of the command with ``-`` between
        (``th-server``).
    * - ``{host}``
      - The short name of the machine.
    * - ``{pid}``
      - The number of the process.

Directories that are not there are made. Messages are added to a file that exists, and
each one is written to the file as it is logged.

Starting a new file
-------------------

``rotate`` says when to close the file and start another. It is a size or a schedule:

.. code-block:: toml

    [logging.file]
    path = "{log}/{name}-{host}.log"
    rotate = "512MB"        # or "@daily", "@hourly", "@weekly", "0 1 * * 0"
    compress = "zstd"
    keep = 12

- A **size** is written as for `~cmdkit.types.ByteSize`. The file is closed before the
  message that would take it past the size.
- A **schedule** is written as for `~cmdkit.types.Cron`. The file is closed by the first
  message after each time on the schedule. If the program was not running at that time,
  the file it finds from before is closed by its first message.

The closed file has the time it was closed at after its name
(``th-server-node7.log.20260301-000000``), so the closed files sort in the order they
were written. With ``keep`` only that many of the latest are kept. With ``compress`` they
are compressed, with what the standard library has: nothing needs installing.

Closed files are tidied in the background, so that a program that is busy does not wait
for a large file to be compressed. When the program ends it waits for what is under way.
If it is killed first, nothing is lost: a file is compressed under another name and takes
its own name only when it is whole, and what was cut short is done again the next time
the file is opened.

`~cmdkit.logging.FileHandler.start_new` closes the file at once, for a program that has
a reason of its own to start another.

One writer for a file
---------------------

Two programs that write to one file cannot each close it and start it again without
losing what the other wrote. So a file has one writer. While a program has a log file
open it holds a lock on a small file beside it (``server.log.lock``), and a second
program that is given the same path writes to ``server-2.log``, a third to
``server-3.log``, and so on. The option gives the path that was used:

.. code-block:: python

    def run(self) -> None:
        log.info('Logging to %s', self.file_path)

The lock belongs to the operating system and goes when the process does, however it ends,
so nothing needs clearing up after a crash. Things to know:

- A lock is only sure to be seen by programs on the same machine. For a program that
  runs on many machines and logs to a shared directory, put ``{host}`` in the path. Then
  each machine has its own files and the lock keeps apart the programs on each one.
- Where files cannot be locked at all (some network file systems) the path is used as it
  is.
- A process made by ``os.fork`` does not write to the file of the process it came from.
  It takes a file of its own with its first message.
- Closed files are tidied by the program that holds the file they came from.

JSON
----

``--log-json`` or ``logging.json.path`` gives a file with one JSON object on each line:

.. code-block:: json

    {"time": "2026-03-01T09:30:00.250-05:00", "level": "INFO", "name": "mirror",
     "message": "Copying index.txt", "host": "node7", "pid": 4415,
     "file": "index.txt", "bytes": 33}

(It is one line in the file.) The first six are in every line. The rest is whatever the
program gave by name with the message, which is the reason to have such a file: what
would have been words in a sentence is a value that can be asked for.

.. literalinclude:: ../../examples/mirror.py
    :language: python
    :start-at: log.info('Copying
    :end-before: if not self.dry_run
    :dedent: 12

.. literalinclude:: ../transcripts/mirror-files.txt
    :language: console
    :start-at: $ python -c
    :end-before: $ python mirror.py site backup --log-level debug

Any name will do except one that every message already has, such as ``name``, ``level``,
``host``, ``process`` or ``module``. Giving one of those is a `TypeError`, so that a
value is never quietly lost. Values are given this way to a logger from
`~cmdkit.logging.get_logger`. To any other logger they are given as Python has always had
it, ``extra={'file': ..., 'bytes': ...}``, and both end up in the same place.

An exception that is logged (``log.exception(...)``) is under ``exception``, as the text
Python shows for it. A value that JSON cannot hold, such as a path or a time, is written
as its text. The time has the offset from UTC in it, so lines from machines in different
places can be put in order.

The file is closed and started again, compressed and kept just as the other is.

What ends the program
---------------------

When an exception that the program has a status for ends it (see :doc:`exit`), the
message is logged as critical, to the terminal and to the files, in place of the plain
``<program>: error: ...`` line. So the last line of a log says why the program stopped.
A command line that could not be used is reported in the plain way and is not logged.

Commands
--------

Mix the group into the commands, or into the group they belong to, so that the options
are written where they read best: ``th server --log-level debug`` for the first and ``th
--log-level debug server`` for the second. If both have it, a message is still shown
once: the command's settings are used while it runs.

The parts on their own
----------------------

The group is made of handlers and formatters for :mod:`logging` that can be used without
it, in a program that sets up logging itself:

.. code-block:: python

    import logging
    from cmdkit.logging import (FileHandler, Formatter, JSONFormatter, Rotation,
                                StreamHandler)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(StreamHandler(level=logging.INFO, style='brief'))
    root.addHandler(FileHandler('work.log', rotate=Rotation('@daily'), keep=7))
    root.addHandler(FileHandler('work.jsonl', formatter=JSONFormatter(),
                                rotate=Rotation('100MB'), compress='gzip'))

.. list-table::
    :header-rows: 1
    :widths: 30 70

    * - Class
      - What it is
    * - `~cmdkit.logging.StreamHandler`
      - Messages on a stream, colored if it is a terminal.
    * - `~cmdkit.logging.FileHandler`
      - Messages in a file with one writer, closed and started again.
    * - `~cmdkit.logging.Formatter`
      - A style, or a format with the names above.
    * - `~cmdkit.logging.JSONFormatter`
      - A line of JSON.
    * - `~cmdkit.logging.Rotation`
      - A size or a schedule.
    * - `~cmdkit.logging.Claim`
      - The lock that gives a file one writer.
