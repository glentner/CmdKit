# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Programs: an `Application` is a class whose options are its methods.

The docstring of the class describes the program, `Application.run` does the work and
`Application.main` is the entry point::

    class Client(Application, Server):
        \"\"\"Launch client directly, run tasks in parallel.\"\"\"

        name = 'client'

        @option('-N')
        def num_threads(self, num: Positive = Positive(1)) -> Positive:
            \"\"\"Number of executor threads.\"\"\"
            ...

        def run(self) -> None:
            connect(self.host, self.port, threads=self.num_threads)

    if __name__ == '__main__':
        sys.exit(Client.main())

An `ApplicationGroup` is a program made of commands, each of them an application. The
top-level application reads the configuration files (see `Application.configure`) and
every command below it shares what was read. How a method becomes an option is described
in `cmdkit.options`.
"""


# standard libs
import contextlib
import os
import re
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Mapping, Sequence
from functools import cached_property
from typing import Any, ClassVar, Final, final

# internal libs
from cmdkit.config import (
    Configuration,
    ConfigurationError,
    distrust,
    loaders,
    shown,
    spelled,
    stands_for,
)
from cmdkit.context import Context
from cmdkit.exit import ExitStatus, Failure, broken_pipe, describe, interrupted
from cmdkit.options import (
    COMMAND_LINE,
    ArgumentError,
    Option,
    Options,
    Section,
    action,
    reserve,
    suggest,
)

# public interface
__all__ = ['Application', 'ApplicationGroup', 'Schema', 'schema']


DEFAULTS: Final[str] = "the program's defaults"
"""Label for the source of a value from `Application.config_defaults`."""


class Application(Options, ABC):
    """
    A program: the docstring describes it, `run` does the work, `main` is the entry point.

    Set `name` to what the user types to run it. The names of its environment variables
    start with `prefix`, which is the name in capitals unless it is set (``name = 'th'``
    gives ``TH_SERVER_PORT``, and ``prefix = 'TASKHERON'`` gives
    ``TASKHERON_SERVER_PORT``). A command has the prefix of the application above it,
    unless it sets its own. With ``prefix = ''`` the variables have no prefix.

    The top-level application reads the configuration files, and its commands share what
    it read. Set these on it to change what is read:

    - `config_format` is the extension of the files at the usual places for the platform
      (default ``'toml'``). There must be a loader for it in
      `~cmdkit.config.loaders`.
    - `config_files` lists the files to read in place of those, later ones winning.
    - `config_strict` says whether a key in a file that belongs to no option or setting
      of the program is an error (default) or is ignored.

    - `config_defaults` holds the program's own defaults for options that groups define.

    Override `context` to change the name in the usual places, and `configure` to get
    configuration from anywhere else.

    What ends the program decides its exit status: `exceptions` says which status goes
    with which exception, and `report_error` is how the user is told.

    Nothing that is wrong with the configuration files stops the program from starting:
    it is reported by `check`, just before `run`, so actions such as ``--help`` always
    work. Set `config_checked` to false on a command that must run even then, such as one
    that edits the files. Commands below it do the same unless they set it themselves.
    """

    name: ClassVar[str]
    """What the user types to run the program, or the command."""

    prefix: ClassVar[str | None] = None
    """
    What the names of the program's environment variables start with. None means that of
    the application above, or `name` in capitals for the top-level application.
    """

    is_program: ClassVar[bool] = True

    config_format: ClassVar[str] = 'toml'
    """The extension of the configuration files at the usual places for the platform."""

    config_files: ClassVar[Sequence[str | os.PathLike[str]] | None] = None
    """The configuration files to read in place of the usual ones, later ones winning."""

    config_strict: ClassVar[bool] = True
    """Whether a key in a configuration file that belongs to nothing is an error."""

    config_checked: ClassVar[bool | None] = None
    """
    Whether the configuration files are checked before the command runs. None means as
    for the application above, and true for the top-level application.
    """

    config_defaults: ClassVar[Mapping[str, Any]] = {}
    """
    The program's own defaults, written as a configuration file would be once it is read.

    A group of options can be shared by programs that want different defaults from it.
    What is set here is used when the command line, the environment and the files say
    nothing, in place of the default the group gives::

        config_defaults = {'logging': {'level': 'info'}}

    Those of the top-level application are used, and a key that belongs to nothing is
    reported as it would be in a file.
    """

    exceptions: ClassVar[Mapping[type[BaseException],
                                 int | Callable[[BaseException], int | None]]] = {
        ArgumentError: ExitStatus.USAGE,
        ConfigurationError: ExitStatus.CONFIG,
        Failure: ExitStatus.FAILURE,
        KeyboardInterrupt: interrupted,
        BrokenPipeError: broken_pipe,
    }
    """
    The exit status for each kind of exception that can end the program.

    An exception that gets out of `run` (or of anything before it) is looked for here, by
    its own class and then by each class that is made from, and `main` returns the status
    found. First the user is told what the exception says, by `report_error`. An exception that
    is not found is not caught, so Python shows where it came from.

    What a class sets here is added to what the classes it is made from set, so a program
    lists only its own::

        exceptions = {
            ConnectionRefusedError: ExitStatus.UNAVAILABLE,
            PermissionError: ExitStatus.NO_PERMISSION,
        }

    In place of a status there can be a function that is given the exception and returns
    the status, to tell the user some other way or not at all. If it returns None the
    exception is not caught.

    To begin with: `~cmdkit.options.ArgumentError` is `~cmdkit.exit.ExitStatus.USAGE` and
    `~cmdkit.config.ConfigurationError` is `~cmdkit.exit.ExitStatus.CONFIG`; a
    `~cmdkit.exit.Failure` has the status it was raised with; `KeyboardInterrupt` ends the
    program quietly with `~cmdkit.exit.ExitStatus.INTERRUPT`; and so does a
    `BrokenPipeError` with `~cmdkit.exit.ExitStatus.BROKEN_PIPE`, if it was the reader of
    the program's output that went away.
    """

    given: dict[str, Any]
    """The text given on the command line, by the name of each option."""

    parent: Application | None
    """The group this is a command of, or None for the top-level application."""

    rest: list[str]
    """The words of the command line that are left for a command to read."""

    environ: Mapping[str, str]
    """The environment that values are looked for in."""

    configuration: Configuration
    """The configuration that was read (see `configure`)."""

    exit_stack: contextlib.ExitStack
    """
    What to undo when the program is done. `main` closes it after `run`, however `run`
    ends, undoing the most recent first.

    An option whose body yields is entered on it, so the rest of that body runs then. Add
    anything else that needs closing with ``self.exit_stack.enter_context(...)`` or
    ``self.exit_stack.callback(...)``. An application made without `main` is not closed
    for you: use ``with app.exit_stack:`` or call ``app.exit_stack.close()``.
    """

    def __init__(self, given: Mapping[str, Any] | None = None, *,
                 parent: Application | None = None, rest: Sequence[str] = (),
                 environ: Mapping[str, str] | None = None,
                 configuration: Configuration | None = None) -> None:
        """Initialize with values from the command line (see `main`)."""
        self.given = dict(given or {})
        self.parent = parent
        self.rest = list(rest)
        self.exit_stack = contextlib.ExitStack()
        if parent is not None:
            self.environ, self.configuration = parent.environ, parent.configuration
        else:
            self.environ = os.environ if environ is None else environ
            found = self.configure() if configuration is None else configuration
            if self.config_defaults and DEFAULTS not in found.layers:  # Under all that was read
                layers = {DEFAULTS: self.config_defaults, **found.layers}
                found = Configuration(layers, found.errors)
            self.configuration = found

    @abstractmethod
    def run(self) -> int | None:
        """Do the work of the program (the return value is the exit status, None for 0)."""

    @cached_property
    def context(self) -> Context:
        """
        Where the program keeps its files on this platform (that of the top-level application).

        The paths are made from `name`, and the local site can be named in the environment
        by ``<PREFIX>_SITE``. Each site has a ``lib`` directory, a ``log`` directory and a
        ``config`` file: ``self.context.default.lib`` is where to keep data. Override this
        on the top-level application if the paths should have another name::

            @cached_property
            def context(self) -> Context:
                return Context.detect('TaskHeron', environ=self.environ)
        """
        if self.parent is not None:
            return self.parent.context
        variable = self.variable('site') if self.prefix != '' else None
        return Context.detect(self.name, config_format=self.config_format,
                              environ=self.environ, variable=variable)

    def configure(self) -> Configuration:
        """
        Read the configuration (called once, by the top-level application).

        This reads `config_files` if that is set, otherwise the system, user and local
        file of the `context`. Files that are not there are skipped, and where two files
        set the same key the later one wins. A file that cannot be used does not raise
        here: `check` reports it. Override to get configuration from anywhere else.

        The local file is found wherever the program is run, so it is read only if no one
        else could have written it (see `~cmdkit.config.distrust`). The user can
        name the local site in the environment to have its file read whatever it is.
        """
        if self.config_files is not None:
            return Configuration.from_files(self.config_files)
        if f'.{self.config_format}' not in loaders:
            raise TypeError(f'{type(self).__name__}.config_format is {self.config_format!r} '
                            f'but there is no loader for .{self.config_format} files - add '
                            f'one to cmdkit.config.loaders')
        context = self.context
        files, refused = list(context.config_files), []
        local = context.local.config
        if context.default_site != 'local' and local.is_file() and (why := distrust(local)):
            files.remove(local)
            refused.append(ConfigurationError(
                f'{shown(local)}: not read, because {why} (to read it anyway, set '
                f'{context.variable}={local.parent})'))
        configuration = Configuration.from_files(files)
        configuration.errors += refused
        return configuration

    @property
    def prog(self) -> str:
        """Everything the user types to reach this program (``th client``)."""
        return self.name if self.parent is None else f'{self.parent.prog} {self.name}'

    def variable(self, key: str) -> str:
        """
        The name of the environment variable for a configuration key.

        It starts with the `prefix`: that of this application, else of the one above it,
        else the name of the top-level application. A character that a variable cannot
        have in its name, as the name of an entry might (``rcac-docs``), is ``_``.
        """
        app = self
        while app.prefix is None and app.parent is not None:
            app = app.parent
        prefix = re.sub(r'\W', '_', app.name) if app.prefix is None else app.prefix
        return '_'.join(filter(None, [prefix, *re.sub(r'[^\w.]', '_', key).split('.')])).upper()

    def lookup(self, opt: Option) -> tuple[Any, str | None]:
        """The unconverted value for an option and where it came from (None: the default)."""
        if opt.name in self.given:
            return self.given[opt.name], COMMAND_LINE
        if (key := opt.key) is not None:
            if (variable := self.variable(key)) in self.environ:
                return self.environ[variable], variable
            if (found := self.configuration.find(key, self.environ)) is not None:
                return found
        if opt.required and opt.role == 'setting':
            raise ArgumentError(f'{opt.key} is required: set it in a configuration file, or '
                                f'as {self.variable(opt.label)} in the environment')
        if opt.required:
            raise ArgumentError(f'{opt.label} is required')
        return opt.default, None

    def check(self) -> None:
        """
        Work out every option, so that all of them are valid before `run`.

        The command that is about to run first checks the configuration files (see
        `Configuration.check <cmdkit.config.Configuration.check>`): that each
        could be read, and that every key belongs to an option or setting somewhere in
        the program (unless the top-level application sets `config_strict` to false).
        A command with `config_checked` false skips this.

        Options whose bodies yield are worked out last, in the order written, so that
        nothing is opened for a command line that turns out to be wrong.
        """
        top = checked = self
        while top.parent is not None:
            top = top.parent
        while checked.config_checked is None and checked.parent is not None:
            checked = checked.parent
        if checked.config_checked is not False and not isinstance(self, ApplicationGroup):
            self.configuration.check(schema(type(top)), strict=top.config_strict)
        for opt in self.options():
            for other in opt.excludes:
                if opt.name in self.given and other.name in self.given:
                    raise ArgumentError(f'{opt.label} cannot be used with {other.label}')
        values = [opt for opt in self.options() if opt.role != 'action']
        for opt in sorted(values, key=lambda opt: opt.resource):  # Keeps the order written
            getattr(self, opt.name)

    @classmethod
    def tree(cls, prog: str | None = None) -> Iterator[tuple[str, type[Application]]]:
        """This program and every command below it, each with what the user types for it."""
        prog = prog or cls.name
        yield prog, cls
        for command in getattr(cls, 'commands', ()):
            yield from command.tree(f'{prog} {command.name}')

    @classmethod
    def parse(cls, argv: Sequence[str]) -> tuple[dict[str, Any], list[str]]:
        """
        Read the command line into unconverted values by option name.

        Also returns the words left for a command to read, if this is a group of commands.
        """
        table = {flag: opt for opt in cls.options() for flag in opt.flags}
        given: dict[str, Any] = {}
        words: list[str] = []
        args = list(argv)

        def find(flag: str) -> Option:
            if flag not in table:
                raise ArgumentError(f'unrecognized option {flag}{suggest(flag, list(table))}')
            return table[flag]

        def take(opt: Option, flag: str, value: str | None) -> None:
            if opt.switch:
                given[opt.name] = True if opt.role == 'action' else not opt.default
                return
            if value is None:
                if not args:
                    raise ArgumentError(f'{flag} expects {opt.metavar}')
                value = args.pop(0)
            if opt.repeat:
                given.setdefault(opt.name, []).append(value)
            else:
                given[opt.name] = value

        while args:
            arg = args.pop(0)
            is_number = arg[1:].replace('.', '', 1).isdigit() and arg[:2] not in table
            if arg == '--':
                words += args
                break
            if arg.startswith('--'):
                flag, joined, value = arg.partition('=')
                opt = find(flag)
                if joined and opt.switch:
                    raise ArgumentError(f'{flag} does not take a value')
                take(opt, flag, value if joined else None)
            elif arg.startswith('-') and len(arg) > 1 and not is_number:
                letters = arg[1:]
                while letters:  # Switches can be run together, and the last can take a value
                    flag, letters = f'-{letters[0]}', letters[1:]
                    opt = find(flag)
                    take(opt, flag, letters or None)
                    letters = letters if opt.switch else ''
            elif issubclass(cls, ApplicationGroup):
                return given, [arg, *args]
            else:
                words.append(arg)
        for opt in cls.arguments():
            if opt.repeat:
                given[opt.name], words = words, []
            elif words:
                given[opt.name] = words.pop(0)
        if words:
            raise ArgumentError(f'unexpected argument {words[0]!r}')
        return given, []

    @classmethod
    def main(cls, argv: Sequence[str] | None = None, *, parent: Application | None = None,
             environ: Mapping[str, str] | None = None,
             configuration: Configuration | None = None) -> int:
        """
        Run the program on a command line (default: that of the process).

        Returns the exit status: that of `run`, or the one that `exceptions` gives for
        what went wrong, after the user is told (see `report_error`). An exception that is not
        listed there is raised. Whatever is on the `exit_stack` is closed before this
        returns or raises, after the user is told, and is given the exception as before.
        """
        argv = sys.argv[1:] if argv is None else argv
        prog = cls.name if parent is None else f'{parent.prog} {cls.name}'
        told: tuple[BaseException, int | None] | None = None
        try:
            given, rest = cls.parse(argv)
            app = cls(given, parent=parent, rest=rest, environ=environ, configuration=configuration)
            with app.exit_stack:
                try:
                    for opt in cls.options():
                        if opt.role == 'action' and opt.name in given:
                            opt.act(app, given[opt.name])
                            return ExitStatus.SUCCESS.value
                    app.check()
                    status = int(app.run() or 0)
                    with contextlib.suppress(AttributeError, ValueError):
                        sys.stdout.flush()  # Now, while a reader that has gone can be handled
                    return status
                except BaseException as exc:
                    # The user is told while everything is still open, and what was opened
                    # is then closed knowing that the program failed
                    told = (exc, cls.exit_status(prog, exc))
                    raise
        except BaseException as exc:
            status = told[1] if told and told[0] is exc else cls.exit_status(prog, exc)
            if status is None:
                raise
            return status
        # Something that was open took the exception as its own to deal with
        return ExitStatus.FAILURE.value if told is None or told[1] is None else told[1]

    @classmethod
    def exit_status(cls, prog: str, exc: BaseException) -> int | None:
        """
        The exit status for an exception that ended the program, once the user is told.

        This is what `exceptions` gives for it, or None if nothing there is for an
        exception of its kind (and then it should be raised).
        """
        known: dict[type[BaseException], Any] = {}
        for base in reversed(cls.__mro__):
            known.update(vars(base).get('exceptions', {}))
        found = next((known[kind] for kind in type(exc).__mro__ if kind in known), None)
        if found is None:
            return None
        if callable(found):
            status: Any = found(exc)
            return None if status is None else int(status)
        if str(exc):
            cls.report_error(prog, exc)
        return exc.status if isinstance(exc, Failure) else int(found)

    @classmethod
    def report_error(cls, prog: str, exc: BaseException) -> None:
        """
        Tell the user what went wrong: ``prog: error: what the exception says`` (see
        `~cmdkit.exit.describe`).

        A program that logs with `cmdkit.logging` has what ended it logged instead, as a
        critical message to everywhere its messages go, and so in the style of the
        others. The line is still written to standard error if no messages are shown
        there, and always for a command line or configuration that could not be used.
        """
        logging = sys.modules.get('cmdkit.logging')
        usage = isinstance(exc, ArgumentError | ConfigurationError)
        if usage or logging is None or not logging.report(prog, describe(exc)):
            print(f'{prog}: error: {describe(exc)}', file=sys.stderr)

    @action('-h')
    def help(self) -> None:
        """Show this message and exit."""
        from cmdkit.ansi import use_color
        from cmdkit.help import help_text
        print(help_text(self, color=use_color(sys.stdout)))

    @action
    def manual(self) -> None:
        """Show the manual page and exit."""
        from cmdkit.ansi import use_color
        from cmdkit.help import manual_text, page
        page(manual_text(self, color=use_color(sys.stdout)))


class ApplicationGroup(Application):
    """A program that is a group of commands: list their classes in `commands`."""

    commands: ClassVar[Sequence[type[Application]]] = ()
    """The application for each command, in the order that help lists them."""

    @final
    def run(self) -> int:
        """Run the command named on the command line."""
        if not self.rest:
            from cmdkit.ansi import use_color
            from cmdkit.help import usage_text
            print(usage_text(type(self), self.prog, color=use_color(sys.stderr)), file=sys.stderr)
            return ExitStatus.USAGE
        name, *argv = self.rest
        for command in self.commands:
            if command.name == name:
                return command.main(argv, parent=self)
        names = [command.name for command in self.commands]
        raise ArgumentError(f'unrecognized command {name!r}{suggest(name, names)}')


# Every name defined above belongs to the framework: a method of a program cannot have it
reserve(ApplicationGroup, Application.__annotations__)


class Schema(dict[str, Option]):
    """
    Every key of the configuration of a program, with the option or setting it belongs to.

    A setting that takes ``**entries`` is a section with an entry under each name. If
    the entries are a `~cmdkit.options.Section`, each setting of that has a key here
    with ``*`` where the name goes (``remote.*.port``). Otherwise the key is that of the
    section, and whatever is in the section belongs to it. A setting that is itself one
    `~cmdkit.options.Section` has a key for each setting of that (``remote.*.login.user``).
    """

    optional: list[str]
    """The keys of sections that are None where no file has them, each as it is written here."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.optional = []

    def absent(self, key: str, data: Mapping[str, Any]) -> bool:
        """Whether a dotted key is in a section that is None, since the data has no such section."""
        parts = key.split('.')
        for known in self.optional:
            size = known.count('.') + 1
            if len(parts) > size and stands_for(known, '.'.join(parts[:size])):
                found: Any = data
                for part in parts[:size]:
                    found = found.get(part) if isinstance(found, Mapping) else None
                if not isinstance(found, Mapping):
                    return True
        return False

    def match(self, key: str) -> tuple[str, Option] | None:
        """
        What a dotted key belongs to: the key as it is here, and the option or setting.

        That is the key itself, or one with ``*`` for some of its names, or the key of
        the ``**entries`` that it is somewhere inside.
        """
        if key in self:
            return key, self[key]
        for known, opt in self.items():
            if stands_for(known, key):
                return known, opt
        for known, opt in self.items():
            if opt.table and stands_for(known, '.'.join(key.split('.')[:known.count('.') + 1])):
                return known, opt
        return None

    def within(self, data: Mapping[str, Any]) -> dict[str, Option]:
        """The keys with ``*`` given every name that nested dictionaries have there."""
        return {key: opt for known, opt in self.items() for key in spelled(data, known)}

    def near(self, key: str) -> list[str]:
        """The keys here to offer for one that is not, with its own names in place of each ``*``."""
        parts = key.split('.')
        return sorted({'.'.join(parts[at] if part == '*' and at < len(parts) else part
                                for at, part in enumerate(known.split('.'))) for known in self})

    def above(self, key: str) -> bool:
        """Whether a dotted key is a section that holds some of the keys here."""
        size = key.count('.') + 1
        return any(known.count('.') >= size and stands_for('.'.join(known.split('.')[:size]), key)
                   for known in self)

    def plain(self, key: str) -> str:
        """A dotted key without the ``_env`` or ``_eval`` it ends in, if it is a setting without."""
        for ending in ('_env', '_eval'):
            found = self.match(key.removesuffix(ending)) if key.endswith(ending) else None
            if found is not None and not found[1].table:
                return key.removesuffix(ending)
        return key


def schema(cls: type[Application]) -> Schema:
    """
    Every key of the configuration of a program, with the option or setting it belongs to.

    These are the keys of the application itself and of every command below it.
    """
    found = Schema()

    def add(key: str, opt: Option) -> None:
        if isinstance(opt.type, type) and issubclass(opt.type, Section):
            if opt.optional:
                found.optional.append(key)
            for inner in opt.type.settings():
                add(f'{key}.*.{inner.name}' if opt.table else f'{key}.{inner.name}', inner)
        else:
            found[key] = opt

    for _, command in cls.tree():
        for opt in command.options():
            if opt.key:
                add(opt.key, opt)
    return found
