Coming from CmdKit 2
====================

Version 3 is a new library under the old name. It keeps the aims of version 2 (a good
entry point, layered configuration, paths for each platform) and replaces the means. This
page says what became of each part, so that a program written for version 2 can be moved.

.. warning::

    Nothing written for version 2 runs unchanged on version 3. A program that is not
    ready to move should require ``cmdkit<3``.

What changed, in one example
----------------------------

In version 2 an application held an ``Interface``, which was an
:class:`argparse.ArgumentParser` given usage and help text written by hand:

.. code-block:: python

    USAGE = """\
    Usage:
      greet [-hv] [-n NUM] NAME
      Greet someone by name.\
    """

    HELP = f"""\
    {USAGE}

    Arguments:
      NAME                  Name of person to greet.

    Options:
      -n, --count     NUM   Number of times to greet (default: 1).
      -v, --version         Print version and exit.
      -h, --help            Print this message and exit.\
    """

    class Greet(Application):
        """Greet someone by name."""

        interface = Interface('greet', USAGE, HELP)
        interface.add_argument('-v', '--version', action='version', version='1.0')

        name: str
        interface.add_argument('name')

        count: int = 1
        interface.add_argument('-n', '--count', type=int, default=count)

        def run(self) -> None:
            if self.count < 1:
                raise ArgumentError('--count must be at least 1')
            for _ in range(self.count):
                print(f'Hello, {self.name}!')

    if __name__ == '__main__':
        sys.exit(Greet.main(sys.argv[1:]))

The option ``--count`` is described four times there: in the usage text, in the help
text, in the annotation, and in ``add_argument``. In version 3 it is described once:

.. code-block:: python

    class Greet(Application):
        """Greet someone by name."""

        name = 'greet'

        @argument
        def who(self, name: str) -> str:
            """Name of person to greet."""
            ...

        @option('-n')
        def count(self, num: int = 1) -> int:
            """Number of times to greet."""
            if num < 1:
                raise ValueError('must be at least 1')
            return num

        @action('-v')
        def version(self) -> None:
            """Print version and exit."""
            print('greet 1.0')

        def run(self) -> None:
            for _ in range(self.count):
                print(f'Hello, {self.who}!')

    if __name__ == '__main__':
        sys.exit(Greet.main())

Note that ``name`` is now what the user types to run the program, so the argument that
was called ``name`` has another name.

The command line
----------------

.. list-table::
    :header-rows: 1
    :widths: 42 58

    * - Version 2
      - Version 3
    * - ``Interface(name, usage_text, help_text)``
      - Gone. The ``name`` attribute and the docstrings: usage and help are written from
        the declarations (:doc:`output`).
    * - ``interface.add_argument(...)`` and a class annotation
      - A method marked ``@option`` or ``@argument`` (:doc:`options`). :doc:`argparse`
        has a table of every keyword of ``add_argument``.
    * - ``action='version'``
      - A method marked ``@action``.
    * - Checks at the top of ``run``
      - The body of the method, or ``check`` (:doc:`validation`).
    * - ``Application.main(sys.argv[1:])``
      - ``Application.main()``. The command line is still accepted as a list.
    * - No arguments prints the usage and returns 1, unless ``ALLOW_NOARGS`` is set
      - No arguments is an ordinary command line. A program with a required argument
        reports it missing; a group with no command prints its usage.
    * - ``from_cmdline``, ``from_namespace``
      - Make the application directly: ``Greet({'count': '2'})`` (:doc:`testing`).
    * - ``ApplicationGroup`` with ``commands = {'name': Class}`` and a ``command``
        argument on its interface
      - ``commands = (Class, ...)``, and each class has its ``name``
        (:doc:`commands`).
    * - ``shared`` passed from a group to its commands
      - ``self.parent`` is the group, and its options are its attributes.
    * - ``__enter__`` and ``__exit__`` around ``run``
      - `~cmdkit.app.Application.exit_stack`, and options that yield
        (:doc:`resources`).

Exit statuses and exceptions
----------------------------

.. list-table::
    :header-rows: 1
    :widths: 42 58

    * - Version 2
      - Version 3
    * - ``exit_status`` (``success``, ``usage``, ``bad_argument``, ``bad_config``, ...)
      - `~cmdkit.exit.ExitStatus`, whose numbers are the ones other programs use: 2 for a
        command line that cannot be used, 78 for configuration, 69 for a server that is
        not there, and so on (:doc:`exit`). The numbers of version 2 (1 to 6) are gone.
    * - ``Application.exceptions``, a mapping from exception type to handler
      - `~cmdkit.app.Application.exceptions`, a mapping from exception type to a status,
        or to a function that returns one. An exception is found by the classes it is
        made from, and what a class lists is added to what its base classes list.
    * - A handler that returns a status without logging
      - `~cmdkit.exit.Failure` with no message.
    * - ``KeyboardInterrupt`` caught and logged
      - Caught, nothing is said, and the status is 130.
    * - ``BrokenPipeError`` left to the program
      - Handled for standard output and standard error: nothing is said, and the status
        is 141.
    * - ``log_critical``, ``log_exception``
      - `~cmdkit.app.Application.report_error`. A program that logs has the message
        logged as critical without being asked.
    * - ``ArgumentError`` from ``cmdkit.cli``
      - `~cmdkit.options.ArgumentError`, importable from ``cmdkit`` as before.

Configuration
-------------

Version 2 had a dictionary of defaults, a ``Namespace`` for each file, an ``Environ``,
and a ``Configuration`` that merged them, all wired to the command line by hand. Version
3 has no dictionary of defaults: a group of options is a section of the configuration
(:doc:`configuration`).

.. list-table::
    :header-rows: 1
    :widths: 42 58

    * - Version 2
      - Version 3
    * - A default ``Namespace`` of every setting
      - The default of each parameter.
    * - ``config.server.port``
      - ``self.port``, an option or setting of a group, converted and checked.
    * - ``Configuration.from_local(env=True, prefix=..., system=..., user=..., local=...)``
        and ``Configuration.from_context(name)``
      - What the top-level application does when nothing is said (:doc:`files`).
    * - ``Environ(prefix).expand()``
      - Nothing to write. Each key has a variable, named for it exactly, so there is no
        guessing where underscores divide.
    * - ``Namespace.from_local``, ``from_toml``, ``from_yaml``, ``from_json``
      - `cmdkit.config.load`, by extension, and `cmdkit.config.loaders` to add a format.
    * - ``Namespace.update`` (a merge that goes into sections)
      - `cmdkit.config.merge`. Layers are not merged to find a value.
    * - ``Configuration.which('server', 'port')``
      - ``configuration.find('server.port')`` gives the value and where it is from.
    * - ``Configuration.extend``, ``update``, attribute assignment
      - A `~cmdkit.config.Configuration` is not changed after it is read. Build one from
        layers in ``configure``.
    * - A section read as a dictionary, with whatever keys the user gave it
      - A setting with a ``**entries`` parameter: ``Any`` to take the section as it is,
        or a `~cmdkit.options.Section` to say what each entry has (:doc:`sections`).
    * - ``Namespace.to_local``, ``to_toml``, ``to_yaml``, ``to_json``
      - Not there: files are read, not written.
    * - ``whereis``, ``duplicates``
      - Not there. An unknown key is an error that names its file, which is what these
        were mostly used to find.

Keys ending in ``_env`` and ``_eval`` are still understood, with firmer rules:

- A variable named by ``_env`` that is not set is an error. In version 2 the value was
  `None`.
- The last file that sets a key under any of its three names decides, and a file that
  sets two of them is an error wherever it is read.
- A command is run only when the option is first read, and never for ``--help``.
- A local file that someone else could have written is not read at all (:doc:`files`).

Paths
-----

.. list-table::
    :header-rows: 1
    :widths: 42 58

    * - Version 2
      - Version 3
    * - ``AppContext.default(name)``
      - ``self.context``, or `Context.detect(name) <cmdkit.context.Context.detect>`
        (:doc:`context`).
    * - ``create_dirs=True`` by default
      - Nothing is created until `Site.create <cmdkit.context.Site.create>` is called.
    * - ``ctx.path.user.config``, a string
      - ``context.user.config``, a `~pathlib.Path`.
    * - ``ctx.default_path``
      - ``context.default``
    * - ``ctx.default_site``
      - The same.

The paths themselves are the same on each platform, so a program finds the files it
already has.

Logging and color
-----------------

.. list-table::
    :header-rows: 1
    :widths: 42 58

    * - Version 2
      - Version 3
    * - ``Logger.default(name)``
      - `~cmdkit.logging.get_logger`, which gives the logger that Python has for the
        name.
    * - ``Logger`` set as the class of every logger when the module is imported
      - Nothing is changed for the whole process. Any logger works.
    * - The levels ``TRACE``, ``NOTICE`` and ``DEVEL``
      - `~cmdkit.logging.TRACE` only.
    * - ``logging_styles``, a dictionary of formats for the program to choose from
      - `~cmdkit.logging.STYLES`, and the `~cmdkit.logging.Logging` group, which lets
        the user choose one with ``logging.style`` in configuration (:doc:`logging`).
    * - A log record class with ``hostname``, ``elapsed``, ``app_id`` and the ``ansi_``
        names, set for the whole process
      - The same names, so a format written for version 2 still works.
        `~cmdkit.logging.Formatter` adds them when it lays out a message and leaves the
        record alone. ``elapsed_delta`` is gone.
    * - Nothing for log files
      - `~cmdkit.logging.FileHandler`: files with one writer, closed by size or on a
        schedule, compressed and kept, as text or as JSON.
    * - ``cmdkit.ansi``: ``Ansi``, ``bold``, ``red``, ``colorize_usage``, ...
      - `cmdkit.ansi` has the codes and a helper for each style. Usage and help are
        colored by `cmdkit.help`. ``NO_COLOR`` and ``FORCE_COLOR`` are honored.

Not in version 3
----------------

``cmdkit.contrib.builder`` has no counterpart.

Version 3 needs Python 3.14 or later, where version 2 ran on 3.9. The ``toml`` extra is
gone, because TOML is read by the standard library.
