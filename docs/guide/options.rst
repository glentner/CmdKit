Options, arguments and actions
==============================

There are four decorators, all importable from ``cmdkit``:

.. list-table::
    :header-rows: 1
    :widths: 20 80

    * - Decorator
      - The method becomes
    * - `@option <cmdkit.options.option>`
      - A value the user may give with a flag. On a group, it may also come from the
        environment or configuration (see :doc:`configuration`).
    * - `@argument <cmdkit.options.argument>`
      - A value the user gives by position, without a flag.
    * - `@action <cmdkit.options.action>`
      - Something that runs when its flag is given, after which the program exits.
    * - `@setting <cmdkit.options.setting>`
      - A value with no flag, read only from the environment or configuration (see
        :doc:`configuration`).

Each decorator can be used bare (``@option``) or with flags (``@option('-n')``).

Whatever the decorator, the method has the same parts: one parameter after ``self``, a
docstring, and a body. The value is read as an attribute of the program (``self.count``),
and it is worked out once.

Values
------

The annotation of the parameter is the type. Text from the command line is converted by
calling it.

.. code-block:: python

    @option('-H')
    def host(self, addr: str = 'localhost') -> str:
        """Hostname for server."""
        ...

    @option('-w')
    def wait(self, sec: float | None = None) -> float | None:
        """Seconds to wait before trying again."""
        ...

    @option
    def tls_cert(self, path: Path | None = None) -> Path | None:
        """Path to TLS certificate file."""
        ...

- Any class that can be made from a string works: `str`, `int`, `float`,
  `pathlib.Path`, an `enum.Enum` (by value), one of those in `cmdkit.types`, or one of
  your own (see :doc:`types`).
- ``X | None`` means the same type, with `None` allowed as the default.
- A parameter with no annotation is a `str`.
- Text that does not convert is an error: ``--count: expected a whole number, not 'two'``.

The name of the parameter is the placeholder in usage and help, in capitals: ``sec``
is shown as ``SEC``.

Switches
--------

A `bool` parameter makes a switch, which takes no value. Giving the flag flips the default.

.. code-block:: python

    @option('-s')
    def shout(self, enabled: bool = False) -> bool:
        """Greet in capital letters."""
        ...

    @option
    def color(self, enabled: bool = True) -> bool:
        """Do not use color."""
        ...

The first is ``--shout`` and is true when given. The second defaults to true, so its flag
is spelled ``--no-color`` and it is false when given. A switch must have a default.

Choices
-------

A `typing.Literal` lists what is allowed. The choices appear in the manual and are offered
by shell completion.

.. code-block:: python

    @option
    def level(self, name: Literal['debug', 'info', 'warning'] = 'info') -> str:
        """Lowest level of message to show."""
        ...

.. code-block:: console

    $ th client --level loud
    th client: error: --level: expected one of debug, info, warning, not 'loud'

When several options share the choices, give them a name with a ``type`` statement and
annotate with the name:

.. code-block:: python

    type Level = Literal['debug', 'info', 'warning']

    @option
    def level(self, name: Level = 'info') -> Level:
        """Lowest level of message to show."""
        ...

Repeated options
----------------

A ``*`` parameter makes an option that can be given several times. The values arrive
together, in order.

.. code-block:: python

    @option('-t')
    def tag(self, *tag: str) -> tuple[str, ...]:
        """Tag to apply to every task."""
        return tag

``-t a --tag=b`` gives ``('a', 'b')``, and nothing gives ``()``. For any other option
given twice, the last one wins.

The body can return something other than a tuple. With `~cmdkit.types.KeyValue` as the
type, ``return dict(tag)`` makes a dictionary of the pairs.

Required options
----------------

A parameter without a default must be given.

.. code-block:: python

    @option('-k')
    def auth(self, key: str) -> str:
        """Key to connect to server."""
        ...

Usage shows it without brackets (``-k KEY``), and leaving it out is an error:
``--auth is required``. An option of a group is not missing if the environment or a
configuration file sets it.

Flags
-----

The long flag is the method name with underscores as dashes. Flags given to the decorator
are added to it:

.. code-block:: python

    @option('-N')                             # -N, --num-threads
    def num_threads(self, num: int = 1) -> int: ...

    @option('-j', '--jobs', '--num-jobs')     # -j, --jobs, --num-jobs
    def workers(self, num: int = 1) -> int: ...

    @option('--no-tls')                       # --no-tls
    def tls_enabled(self, enabled: bool = True) -> bool: ...

If the decorator names a long flag, the method name is not used as one. That is how a flag
gets a name the method cannot have. A method cannot be called ``name``, ``run``,
``parent`` or anything else an application already has, so write:

.. code-block:: python

    @option('--name')
    def job_name(self, name: str = 'job') -> str:
        """Name of the job."""
        ...

Mutually exclusive options
--------------------------

Pass ``excludes`` the options that cannot be given with this one. They are the methods
themselves, so they must be defined first.

.. literalinclude:: ../../examples/th.py
    :language: python
    :pyobject: TLS
    :lines: 4-
    :dedent: 4

Usage shows the two as alternatives (``[--no-tls | --tls-cert PATH]``), giving both is an
error, and zsh stops offering one once the other is typed.

Arguments
---------

``@argument`` makes a positional argument. Arguments are filled in the order they are
defined.

.. code-block:: python

    @argument
    def source(self, path: Path) -> Path:           # required: SOURCE
        """File to read."""
        ...

    @argument
    def taskfile(self, file: Path = Path('-')) -> Path:   # optional: [FILE]
        """Path to input task file (default: <stdin>)."""
        ...

    @argument
    def names(self, *names: str) -> tuple[str, ...]:      # all that remain: [NAMES...]
        """Who to greet."""
        return names

A required argument cannot follow an optional one, and nothing can follow one that takes
all that remain. To require at least one of those that remain, check in the body:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: LogScan.files
    :dedent: 4

Actions
-------

``@action`` makes a flag that does something and exits, such as ``--version``. The method
is called as soon as the command line has been read, before anything else is checked, and
the exit status is 0.

.. literalinclude:: ../../examples/th.py
    :language: python
    :pyobject: TaskHeron
    :lines: 7-
    :dedent: 4

An action with no parameter is a plain flag. One with a parameter takes a value, which is
converted and checked like any other. ``--help`` and ``--manual`` are actions that every
application has.

Because actions run before anything is checked, ``--help`` works when a required option
is missing and when a configuration file is wrong.

Application or group
--------------------

A method can be defined on the program itself or on a group that the program mixes in
(a subclass of `~cmdkit.options.Options`). The difference matters:

.. list-table::
    :header-rows: 1
    :widths: 30 35 35

    * -
      - On the program
      - On a group
    * - Section of help
      - "Options"
      - The first line of the group's docstring
    * - Shared by several programs
      - No
      - Yes: each mixes the group in
    * - Environment and configuration
      - No: command-line only
      - Yes, for options and settings

:doc:`configuration` is about groups.
