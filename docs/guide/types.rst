Types for values
================

The annotation of a parameter can be any class that is made from one piece of text.
`cmdkit.types` has the ones that command lines need again and again:

.. literalinclude:: ../../examples/limits.py
    :language: python
    :pyobject: Limits

Almost nothing here needs a body: the type converts the text, says what was expected when
it cannot, and shows the default in help the way it would be typed.

.. literalinclude:: ../transcripts/limits.txt
    :language: console

What each type reads
--------------------

.. list-table::
    :header-rows: 1
    :widths: 18 22 60

    * - Type
      - Value is a
      - Text it reads
    * - `~cmdkit.types.ByteSize`
      - `int` (bytes)
      - ``512``, ``512M``, ``4G``, ``1.5GB``, ``2GiB``. Units are K, M, G, T, P and E,
        each 1024 of the one before, however it is written.
    * - `~cmdkit.types.TimeDelta`
      - `~datetime.timedelta`
      - ``90`` (seconds), ``90s``, ``15m``, ``2h``, ``1d``, ``1w``, ``1h30m``,
        ``2 days``, ``01:30:00``, ``1-12:00:00``.
    * - `~cmdkit.types.DateTime`
      - `~datetime.datetime`
      - ``2026-12-06``, ``2026-12-06 10:30``, ``10:30`` (today), ``now``, ``today``,
        ``yesterday``, ``tomorrow``, ``2 hours ago``, ``in 3 days``.
    * - `~cmdkit.types.Date`
      - `~datetime.date`
      - ``2026-12-06``, ``today``, ``yesterday``, ``tomorrow``, ``3 days ago``,
        ``in 1w``.
    * - `~cmdkit.types.KeyValue`
      - `tuple` of a key and a value
      - ``name=value`` or ``name:value``, divided at the first of the two. The value is
        read as a number, ``true``, ``false``, ``null`` or JSON if it is one, and is
        text otherwise. ``name`` alone has the value None.
    * - `~cmdkit.types.Cron`
      - schedule
      - ``*/15 9-17 * * mon-fri``, ``0 0 1 * *``, ``@hourly``, ``@daily``,
        ``@weekly``, ``@monthly``, ``@yearly``.
    * - `~cmdkit.types.Positive`, `~cmdkit.types.NonNegative`,
        `~cmdkit.types.Port`
      - `int`
      - A whole number of at least 1, of at least 0, and from 1 to 65535.
    * - `~cmdkit.types.Host`
      - `str`
      - The name of a machine (``localhost``, ``node1.example.org``) or its address
        (``192.168.1.20``, ``2001:db8::1``). ``.address`` is the address, or None for a
        name.
    * - `~cmdkit.types.IPv4`, `~cmdkit.types.IPv6`
      - `~ipaddress.IPv4Address`, `~ipaddress.IPv6Address`
      - ``192.168.1.20``, and ``2001:db8::1`` or ``[2001:db8::1]``.
    * - `~cmdkit.types.File`, `~cmdkit.types.Directory`
      - `~pathlib.Path`
      - A path to a file, or to a directory, that is there. ``~`` is the home
        directory. Shell completion offers paths. For a path that need not be there,
        such as one to write to, use `~pathlib.Path` itself.

A value is the type in the second column, so it is used as one: ``self.memory // 1024``,
``self.since + self.wait``, ``self.host.upper()``.

Words like ``yesterday`` count from the moment the option is read. A time has no time
zone unless the text names one.

Several pairs
-------------

A `~cmdkit.types.KeyValue` is a tuple of two, so the pairs from an option that is
given more than once make a dictionary:

.. literalinclude:: ../../examples/limits.py
    :language: python
    :pyobject: Limits.tag
    :dedent: 4

To divide the text at one thing only, name it in a subclass. Then the other can be part
of a value:

.. code-block:: python

    class Variable(KeyValue, sep='='):
        """An environment variable, as NAME=VALUE."""

    Variable('PATH=/bin:/usr/bin')    # ('PATH', '/bin:/usr/bin')

A pair has a ``key`` and a ``value``, and is a tuple of the two.

Whole numbers within limits work the same way, and a limit that is not named is kept:

.. code-block:: python

    class Percent(Integer, least=0, most=100):
        """A percentage."""

    class Unprivileged(Port, least=1024):
        """A port that anyone can listen on (still at most 65535)."""

What is not checked
-------------------

These types check what the text says, not the world. A `~cmdkit.types.Port` is a
number in range, whether or not something is listening there. A
`~cmdkit.types.Host` is a name that could exist, and nothing is looked up. Whether
a port is free or a host answers can change between the check and the use, so the program
finds out when it listens or connects. `~cmdkit.types.File` and
`~cmdkit.types.Directory` are the exception, because a path that is not there is
nearly always a mistake in typing.

Schedules
---------

A `~cmdkit.types.Cron` reads the five parts of a line of cron and answers two
questions:

.. code-block:: python

    schedule = Cron('*/15 9-17 * * mon-fri')
    schedule.matches(datetime(2026, 12, 7, 9, 15))    # True
    schedule.after(datetime(2026, 12, 5, 12, 0))      # datetime(2026, 12, 7, 9, 0)

``after`` with no argument is the next time from now. A schedule that names a day that
never comes (the 31st of February) is rejected when it is read.

In configuration and the environment
------------------------------------

Text from the environment is read as text from the command line is. A configuration file
can hold the text too, or a value of its own kind where the format has one:

.. code-block:: toml

    [limits]
    memory = "4G"                  # or a number of bytes: 4294967296
    wait = 90                      # a number is seconds, or "1h30m"
    since = 2026-12-01T08:15:00    # a TOML date and time, or "yesterday"

    [limits.tag]                   # a table, for an option that takes several pairs
    cores = 4
    site = "north"

Defaults
--------

Write a default as the text it would be typed as, so that it reads the same in the code
and in help: ``size: ByteSize = ByteSize('1G')`` is shown as ``(default: 1G)``.

A default that depends on when or where the program runs should be None, with the real
value worked out in the body. ``DateTime('yesterday')`` as a default would be worked out
once, when the class is defined, and ``File('data.txt')`` would have to be there for the
program to start at all.

.. note::

    Some linters object to a call in the default of a parameter (flake8-bugbear's B008),
    because it runs once. That is harmless for these types, whose values cannot be
    changed. In ruff, list them under ``lint.flake8-bugbear.extend-immutable-calls``.

Your own
--------

A type of your own needs only to be made from one piece of text, and to raise `ValueError`
with a message that says what was expected:

.. code-block:: python

    class Version(tuple):
        """A version, such as 3.14."""

        def __new__(cls, text: str) -> Self:
            if not re.fullmatch(r'\d+(\.\d+)*', text):
                raise ValueError(f'expected a version like 3.14, not {text!r}')
            return super().__new__(cls, map(int, text.split('.')))

        def __str__(self) -> str:
            return '.'.join(map(str, self))

Give it a ``__str__`` that returns text it can be made from, and its default reads well in
help. A value from a configuration file that is not text is passed to the type as it is.
