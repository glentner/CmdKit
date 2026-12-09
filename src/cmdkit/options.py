# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Command-line options declared as methods.

One declaration per option drives the argument parser, the lookup in the environment
and configuration, the usage and help text, the manual page, and shell completion::

    class Server(Options):
        \"\"\"Server options.\"\"\"

        @option('-p')
        def port(self, num: int = 50_001) -> int:
            \"\"\"Port number for server.\"\"\"
            if not 0 < num < 65_536:
                raise ValueError(f'{num} is not a port number')
            return num

    class Client(Application, Server):
        \"\"\"Launch client directly, run tasks in parallel.\"\"\"

        name = 'client'

        def run(self) -> None:
            connect(self.port)

`Options` is a group of such methods and `cmdkit.app.Application` is a program made of
them.

How a method is read:

- Its name is the attribute (``self.port``) and the long flag (``--port``). The decorator
  adds short flags, or names the long flag itself if it should differ.
- Its parameter is what the user gives: the name is the placeholder (``NUM``), the
  annotation is the type (any class that is made from text, such as those in
  `cmdkit.types`), and the default is the default. A ``bool`` is a switch, which
  flips its default (so one that defaults to true is spelled ``--no-...``). A ``Literal``
  lists the allowed choices, and a name given to one with a ``type`` statement stands for
  it. A ``*values`` parameter may be given more than once. A ``**entries`` parameter,
  which only a `setting` can have, is a section of a configuration file with an entry
  under each name (see `Section`).
- Its docstring is the documentation: the first paragraph is the help text and the rest
  appears only in the manual.
- Its body checks and converts the value, wherever the value came from, and returns what
  the program should see. Raise `ValueError` to reject it. A body with no statements
  passes the value through unchanged.
- A body that yields is a resource: what it yields is what the program sees, and the rest
  of the body runs when the program is done (see
  `Application.exit_stack <cmdkit.app.Application.exit_stack>`).

A method cannot have the name of something every application already has (``name``,
``run``, ``parent``, ...). Rename it and name the flag in the decorator, as in
``@option('--name')`` on a method called ``job_name``.

An option defined on an `Options` group can also be set in the environment and in
configuration, under the group's section: ``Server.port`` is ``server.port`` in a
configuration file and ``SERVER_PORT`` in the environment (after the application's
``prefix``). The section is not repeated in the key, so ``Task.task_timeout`` is
``task.timeout``. An option defined on the application itself is command-line only.
A `setting` is the reverse: a method on a group that has no flag, so its value comes
only from the environment or configuration.

The groups are therefore the schema of the configuration files. The top-level application
reads them (see `Application.configure <cmdkit.app.Application.configure>`): by default
the system, user and local file for the platform, in the format named by its
``config_format``.
"""


# standard libs
import contextlib
import inspect
import re
import types
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from difflib import get_close_matches
from itertools import pairwise
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Final,
    Literal,
    Self,
    TypeAliasType,
    Union,
    get_args,
    get_origin,
    overload,
)

# internal libs
from cmdkit.config import Configuration, no_dot

if TYPE_CHECKING:
    from functools import cached_property

    from cmdkit.app import Application
    from cmdkit.context import Context

# public interface
__all__ = ['ArgumentError', 'Option', 'Options', 'Section', 'action', 'argument', 'option', 'setting',
           'split_doc']


COMMAND_LINE: Final[str] = 'command line'
"""Label for the source of a value given on the command line."""

GIVEN: Final[str] = 'what was given'
"""Label for the source of the settings that a `Section` is made from directly."""

FLAG: Final[re.Pattern[str]] = re.compile(r'-[A-Za-z0-9]|--[A-Za-z0-9][A-Za-z0-9-]*')
TRUE: Final[frozenset[str]] = frozenset(['1', 'true', 'yes', 'on'])
FALSE: Final[frozenset[str]] = frozenset(['0', 'false', 'no', 'off'])
TYPE_NAMES: Final[dict[type, str]] = {int: 'a whole number', float: 'a number'}


class ArgumentError(Exception):
    """A value from the command line, the environment or configuration cannot be used."""


def _only_docstring() -> None:
    """Reference for a method body with no statements."""


def _only_pass() -> None:
    pass


# Compared with a method's own code to tell whether its body has any statements
NO_STATEMENTS: Final[frozenset[bytes]] = frozenset({_only_docstring.__code__.co_code, _only_pass.__code__.co_code})


def split_doc(doc: str | None) -> tuple[str, str]:
    """Split a docstring into its first paragraph (on one line) and the rest."""
    summary, _, details = inspect.cleandoc(doc or '').partition('\n\n')
    return ' '.join(summary.split()), details


def suggest(word: str, known: Sequence[str]) -> str:
    """Text to add to an error about an unknown word, if a known one is close."""
    close = get_close_matches(word, known, n=1)
    return f' (did you mean {close[0]}?)' if close else ''


def unalias(kind: Any) -> Any:
    """What a name made by a ``type`` statement stands for (anything else is itself)."""
    while isinstance(kind, TypeAliasType):
        kind = kind.__value__
    return kind


def is_program(owner: type) -> bool:
    """Whether a class is a program (`cmdkit.app.Application`) and not a group to mix in."""
    return getattr(owner, 'is_program', False)


class Reserved:
    """The names that every program has, which a method of a program cannot take."""

    framework: ClassVar[type | None] = None
    annotated: ClassVar[frozenset[str]] = frozenset()

    @classmethod
    def has(cls, opt: Option) -> bool:
        """Whether an option would replace something that every program has."""
        framework = cls.framework
        if framework is None or opt.owner in framework.__mro__:
            return False
        return hasattr(framework, opt.name) or opt.name in cls.annotated


def reserve(framework: type, annotated: Iterable[str] = ()) -> None:
    """
    Keep the names of a class (and those only annotated on it) from being used for options.

    `cmdkit.app` calls this with the last class it defines, so that an option cannot
    replace ``run``, ``name``, ``parent`` or anything else an application relies on.
    """
    Reserved.framework = framework
    Reserved.annotated = frozenset(annotated)


class Option[T]:
    """
    One parameter of a program, made from a method by `option`, `argument`, `action` or
    `setting`.

    Reading it on an application (``self.port``) gives the value, worked out once: from
    the command line, else the environment, else configuration, else the default.
    """

    def __init__(self, method: Callable[..., T], role: str, flags: Sequence[str] = (),
                 excludes: Sequence[Option] = ()) -> None:
        """Read the syntax and documentation of the parameter from the method."""
        where = f'{method.__qualname__}()'
        params = list(inspect.signature(method, eval_str=True).parameters.values())[1:]
        if len(params) > 1 or (not params and role != 'action'):
            raise TypeError(f'{where} must take one parameter after self: what the user gives')
        if not method.__doc__:
            raise TypeError(f'{where} needs a docstring: its first paragraph is the help text')
        for flag in flags:
            if not FLAG.fullmatch(flag):
                raise TypeError(f'{where}: {flag!r} is not a flag like -x or --name')
        if role == 'setting' and (flags or excludes):
            raise TypeError(f'{where}: a setting has no flag - use @option for something '
                            f'that can be given on the command line')
        param = params[0] if params else None
        self.table = param is not None and param.kind is param.VAR_KEYWORD
        if self.table and role != 'setting':
            raise TypeError(f'{where}: only a setting can take **{param.name if param else ""}, '
                            f'which is a section of a configuration file - use @setting')
        kind = str if param is None or param.annotation is param.empty else param.annotation
        kind = unalias(kind)
        if kind is Any and not self.table:
            raise TypeError(f'{where}: Any is not a type that text can be converted to - only '
                            f'**entries can be anything at all')
        if get_origin(kind) in (types.UnionType, Union):
            kind, *others = [unalias(member) for member in get_args(kind)
                             if member is not type(None)]
            if others:
                raise TypeError(f'{where}: a parameter can have one type, or one type or None')
        self.choices: tuple = get_args(kind) if get_origin(kind) is Literal else ()
        if not self.choices and not isinstance(kind, type):
            raise TypeError(f'{where}: {kind!r} is not a type that text can be converted to')
        made: Any = kind
        self.nested = not self.table and isinstance(made, type) and issubclass(made, Section)
        if self.nested and role != 'setting':
            raise TypeError(f'{where}: only a setting can be a {made.__name__}, which is a section of a '
                            f'configuration file - use @setting')
        if self.nested and param is not None and param.kind is param.VAR_POSITIONAL:
            raise TypeError(f'{where}: a section is one section - use **{param.name} for one under each '
                            f'name that a file gives')
        if self.nested and param is not None and param.default not in (param.empty, None):
            raise TypeError(f'{where}: the defaults of a section are those of its settings, so the only '
                            f'default it can have is None, for when no file has the section')
        self.method = method
        self.role = role
        self.type: Any = kind
        self.excludes = tuple(excludes)
        self.repeat = param is not None and param.kind is param.VAR_POSITIONAL
        self.switch = param is None or (kind is bool and role in ('option', 'action'))
        self.metavar = param.name.upper() if param and not self.switch else ''
        self.passthrough = method.__code__.co_code in NO_STATEMENTS
        self.resource = inspect.isgeneratorfunction(method)
        returns = inspect.signature(method, eval_str=True).return_annotation
        if self.resource != (get_origin(returns) is Generator):
            raise TypeError(f'{where}: a body that yields is a resource and must be annotated '
                            f'as returning Generator[...], and only such a body can be')
        if self.resource and role == 'action':
            raise TypeError(f'{where}: an action cannot yield')
        yields: Any = method  # Then the method returns a generator of T, not T
        self.enter = contextlib.contextmanager(yields) if self.resource else None
        self.summary, self.details = split_doc(method.__doc__)
        has_default = param is not None and param.default is not param.empty
        if self.switch and param is not None and not has_default:
            raise TypeError(f'{where}: a switch needs a default (False, or True for --no-...)')
        self.optional = self.nested and has_default
        self.required = (role != 'action' and not has_default
                         and not (self.repeat or self.table or self.nested))
        self.default = () if self.repeat else param.default if param and has_default else None
        self.default = {} if self.table else self.default
        self.flags: tuple[str, ...] = tuple(flags)

    def __set_name__(self, owner: type, name: str) -> None:
        """Take the name of the method as the attribute and the long flag."""
        self.owner = owner
        self.name = name
        if self.role in ('argument', 'setting'):
            self.flags = ()
        elif not any(flag.startswith('--') for flag in self.flags):
            negate = 'no-' if self.switch and self.default is True else ''
            self.flags = (*self.flags, f'--{negate}{name.replace("_", "-")}')

    def __repr__(self) -> str:
        return f'<{self.role} {self.owner.__name__}.{self.name}>'

    @property
    def label(self) -> str:
        """How to refer to this parameter in a message: its long flag, placeholder or key."""
        if self.role == 'setting':
            return self.key or self.name
        return next((flag for flag in self.flags if flag.startswith('--')), self.metavar)

    @property
    def key(self) -> str | None:
        """Where this option is found in configuration (None if command-line only)."""
        section = getattr(self.owner, 'section', None)
        if self.role not in ('option', 'setting') or is_program(self.owner) or section is None:
            return None
        leaf = section.rpartition('.')[2]
        return f'{section}.{self.name.removeprefix(f"{leaf}_") if leaf else self.name}'.lstrip('.')

    def convert(self, raw: object) -> Any:
        """Turn text, or a value from configuration, into the declared type."""
        kind: Any = self.type
        if self.choices:
            if raw in self.choices:
                return raw
            raise ValueError(f'expected one of {", ".join(map(str, self.choices))}, not {raw!r}')
        if kind is bool:
            if isinstance(raw, bool):
                return raw
            if isinstance(raw, str) and raw.lower() in TRUE | FALSE:
                return raw.lower() in TRUE
            raise ValueError(f'expected true or false, not {raw!r}')
        if isinstance(raw, kind) and not isinstance(raw, bool):
            return raw
        is_number = isinstance(raw, int | float) and not isinstance(raw, bool)
        said = ''
        if kind.__module__ != 'builtins' and not isinstance(raw, str):
            try:  # A type of its own says what it can be made from
                return kind(raw)
            except ValueError as exc:
                said = str(exc)
            except TypeError:
                pass
        elif isinstance(raw, str) or (is_number and self.type in (str, float)):
            try:
                return kind(raw)
            except ValueError as exc:
                said = str(exc) if kind.__module__ != 'builtins' else ''
            except TypeError as exc:
                where = f'{self.owner.__name__}.{self.name}()'
                raise TypeError(f'{where}: {kind.__name__} cannot be made from text - annotate '
                                f'the parameter as str and convert it in the body') from exc
        raise ValueError(said or f'expected {TYPE_NAMES.get(kind, kind.__name__)}, not {raw!r}')

    def entries(self, app: Application | Section) -> dict[str, Any]:
        """
        What the configuration has under each name in the section of a ``**entries``
        setting, made what the parameter says each is: a `Section`, or a value.
        """
        label = named(app, self)
        if isinstance(app, Section):
            top, below = app._app, app._settings.under(self.name)
        else:
            top, below = app, app.configuration.under(label)
        kind: Any = self.type
        if kind is Any:
            return below.merged()
        made: dict[str, Any] = {}
        for name in dict.fromkeys(name for layer in below.layers.values() for name in layer):
            found = {source: layer[name] for source, layer in below.layers.items()
                     if layer.get(name) is not None}
            if not found:
                continue
            if isinstance(kind, type) and issubclass(kind, Section):
                if '.' in name:
                    raise no_dot(next(iter(found)), label, name)
                made[name] = kind(below.under(name), label=f'{label}.{name}', app=top)
                continue
            source, raw = list(found.items())[-1]
            try:
                made[name] = self.convert(raw)
            except ValueError as exc:
                raise ArgumentError(f'{label}.{name}: {exc} (from {source})') from None
        return made

    def section(self, app: Application | Section) -> Section | None:
        """
        The section that a setting annotated with a `Section` is, made from what the
        configuration has at its key. None if no file has the section and the default of
        the parameter is None.
        """
        label = named(app, self)
        if isinstance(app, Section):
            top, below = app._app, app._settings.under(self.name)
        else:
            top, below = app, app.configuration.under(label)
        if self.optional and not below.layers:
            return None
        return self.type(below, label=label, app=top)

    def resolve(self, app: Application | Section) -> T:
        """Find the value for an application, convert it and pass it through the method."""
        raw: Any
        source: str | None = None
        entries: dict[str, Any] = {}
        try:
            if self.table:
                raw = entries = self.entries(app)
            elif self.nested:
                raw = self.section(app)
            else:
                raw, source = sought(app, self)
            if source is not None and self.repeat:
                raw = list(raw.items()) if isinstance(raw, Mapping) else raw  # A table of pairs
                raw = tuple(map(self.convert, raw if isinstance(raw, list | tuple) else [raw]))
            elif source is not None:
                raw = self.convert(raw)
            if self.passthrough:
                return raw
            given = () if self.table else raw if self.repeat else (raw,)
            if self.enter is not None and not isinstance(app, Section):  # Runs the body as far as its yield
                return app.exit_stack.enter_context(self.enter(app, *given, **entries))
            return self.method(app, *given, **entries)
        except ValueError as exc:
            origin = '' if source in (None, COMMAND_LINE) else f' (from {source})'
            raise ArgumentError(f'{named(app, self)}: {exc}{origin}') from None

    def act(self, app: Application, raw: object) -> None:
        """Call the method of an action that was given on the command line."""
        if self.switch:
            self.method(app)
            return
        try:
            self.method(app, self.convert(raw))
        except ValueError as exc:
            raise ArgumentError(f'{self.label}: {exc}') from None

    @overload
    def __get__(self, app: None, cls: type) -> Self: ...
    @overload
    def __get__(self, app: object, cls: type) -> T: ...
    def __get__(self, app, cls=None):
        """The option itself on a class; its value (worked out once) on an application."""
        if app is None:
            return self
        if self.role == 'action':
            return types.MethodType(self.method, app)
        value = vars(app)[self.name] = self.resolve(app)
        return value


def blank(kind: type[Section]) -> Section:
    """An entry with nothing set and nothing worked out, to call the body of a setting on."""
    entry = kind.__new__(kind)
    entry._settings, entry._label, entry._app = Configuration(), '', None
    return entry


def named(app: Application | Section, opt: Option) -> str:
    """How to refer to an option in a message, for the application or section it is read on."""
    if isinstance(app, Section):
        return f'{app._label}.{opt.name}'.lstrip('.')
    return opt.label


def sought(app: Application | Section, opt: Option) -> tuple[Any, str | None]:
    """The unconverted value for an option and where it came from (None: the default)."""
    if not isinstance(app, Section):
        return app.lookup(opt)
    label, top = named(app, opt), app._app
    variable = top.variable(label) if top is not None and app._label else None
    if top is not None and variable is not None and variable in top.environ:
        return top.environ[variable], variable
    if (found := app._settings.find(opt.name, None if top is None else top.environ)) is not None:
        return found
    if opt.required and variable is not None:
        raise ArgumentError(f'{label} is required: set it in a configuration file, or as '
                            f'{variable} in the environment')
    if opt.required:
        raise ArgumentError(f'{label} is required')
    return opt.default, None


class Declare:
    """A decorator that turns a method into an `Option`, with or without arguments."""

    def __init__(self, role: str) -> None:
        self.role = role

    @overload
    def __call__[V](self, method: Callable[[Any, V], None], /) -> Option[V]: ...
    @overload
    def __call__[R](self, method: Callable[..., Generator[R]], /) -> Option[R]: ...
    @overload
    def __call__[R](self, method: Callable[..., R], /) -> Option[R]: ...
    @overload
    def __call__(self, *flags: str, excludes: Sequence[Option] = ()) -> Self: ...
    def __call__(self, *flags: Any, excludes: Sequence[Option] = ()) -> Any:
        if flags and callable(flags[0]):
            return Option(flags[0], self.role)
        return lambda method: Option(method, self.role, flags, excludes)


option: Final[Declare] = Declare('option')
"""
Mark a method as an option: ``@option``, ``@option('-N')`` or ``@option('--no-tls')``.

Pass ``excludes=(other, ...)`` to name options that cannot be given with this one.
"""

argument: Final[Declare] = Declare('argument')
"""Mark a method as a positional argument: required unless its parameter has a default."""

action: Final[Declare] = Declare('action')
"""
Mark a method as an action: when its flag is given the method is called and the program
exits, before anything else is checked. Take a parameter for an action that needs a value.
"""

setting: Final[Declare] = Declare('setting')
"""
Mark a method of an `Options` group as a setting: read like an option, but with no flag,
so its value comes from the environment, configuration, or its default.

A setting whose parameter is ``**entries`` is a whole section of configuration, with an
entry under each name that a file gives it. The annotation says what each entry is: a
`Section` with settings of its own, a type that a value is converted to, or ``Any`` for
whatever the file has.

A setting whose parameter is annotated with a `Section` is one section under the name of
the setting, with the settings of that class in it.
"""


class Section:
    """
    One entry of a section of configuration that has an entry under each name, with
    settings of its own.

    The settings are methods marked with `setting`, as on a group of `Options`, and a
    setting on a group that takes ``**entries`` of the class has one for each name in the
    configuration files::

        class Remote(Section):
            \"\"\"A machine to run tasks on.\"\"\"

            @setting
            def address(self, host: str) -> str:
                \"\"\"Where to reach it.\"\"\"
                ...

            @setting
            def port(self, num: int = 22) -> int:
                \"\"\"Port to connect to.\"\"\"
                if not 0 < num < 65_536:
                    raise ValueError(f'{num} is not a port number')
                return num

        class Fleet(Options, section=''):
            \"\"\"The machines.\"\"\"

            @setting
            def remote(self, **remotes: Remote) -> dict[str, Remote]:
                \"\"\"Each machine, under a name of its own.\"\"\"
                return remotes

    .. code-block:: toml

        [remote.north]
        address = "north.example.com"

        [remote.south]
        address = "south.example.com"
        port = 2222

    Then ``self.remote['south'].port`` is 2222. Every setting of every entry is worked
    out when the setting that holds them is, so all of them are valid before the program
    runs, and a key in an entry that is not one of its settings is an error like any
    other key that belongs to nothing.

    A setting is found as on an application: in the environment (``remote.south.port``
    is ``<PREFIX>_REMOTE_SOUTH_PORT``), or else in the configuration files, where it can
    be given as ``port_env`` or ``port_eval`` too, or else it is its default. An entry
    itself is only ever made by a configuration file. ``vars(entry)`` is the settings of
    an entry as a dictionary.

    A setting can also be one `Section` under a name that is fixed, which is the name of
    the setting. Annotate the parameter with the class (``def login(self, login: Login)``)
    and ``[remote.south.login]`` has the settings of ``Login``. With ``Login | None =
    None`` the value is None where no file has the section.

    Made directly, from a dictionary, an entry is something to test with:
    ``Remote({'address': 'localhost'})``.
    """

    __slots__ = ('_app', '_label', '_settings')

    __settings: ClassVar[tuple[Option, ...]] = ()

    def __init_subclass__(cls, **kwargs) -> None:
        """Check the settings, when the class is defined."""
        super().__init_subclass__(**kwargs)
        found: dict[str, Option] = {}
        for base in cls.__mro__:
            for name, value in vars(base).items():
                if isinstance(value, Option):
                    found.setdefault(name, value)
        for opt in found.values():
            where = f'{opt.owner.__name__}.{opt.name}()'
            if opt.role != 'setting':
                raise TypeError(f'{where} is on a section of configuration, which has only '
                                f'settings - use @setting')
            if opt.resource:
                raise TypeError(f'{where} is on a section of configuration, and cannot yield')
            if opt.name == 'settings':
                raise TypeError(f'{where} would replace the settings() that every section has - '
                                f'rename the method')
        cls.__settings = tuple(found.values())

    def __init__(self, settings: Mapping[str, Any] | Configuration | None = None, *,
                 label: str = '', app: Application | None = None) -> None:
        """
        Initialize from what the entry is set to, and work out every setting.

        The settings are a dictionary, or the layers of a `~cmdkit.config.Configuration`
        that each hold some. The label is the key of the entry (``remote.south``), for
        messages and the names of environment variables, which are read only if the
        application that the entry is for is given too.
        """
        given = settings if isinstance(settings, Configuration) else Configuration({GIVEN: settings or {}})
        self._settings, self._label, self._app = given, label, app
        for opt in self.settings():
            getattr(self, opt.name)

    def __repr__(self) -> str:
        return f'<{type(self).__name__} {self._label}>'.replace(' >', '>')

    @classmethod
    def settings(cls) -> tuple[Option, ...]:
        """Every setting of the class, its own first."""
        return cls.__settings


class Options:
    """
    A group of options to mix into applications.

    The body of a method here can use what every application has, such as
    ``self.context`` or ``self.exit_stack``, because a group is only ever used as part of
    an application.

    The first line of the docstring is the title of the group in the help text. The group
    is also a section of configuration, named for the class in lowercase (nested classes
    make nested sections), or by ``section=`` in the class statement. With ``section=''``
    the group is no section at all: its options are at the top of a configuration file.
    """

    section: ClassVar[str]

    is_program: ClassVar[bool] = False
    """Whether the class is a program (`cmdkit.app.Application`) and not a group to mix in."""

    __options: ClassVar[tuple[Option, ...]] = ()

    if TYPE_CHECKING:
        # What the application that a group is mixed into has. Declared here so that the
        # body of a method of a group can use it and still pass a type checker.
        name: ClassVar[str]
        parent: Application | None
        environ: Mapping[str, str]
        exit_stack: contextlib.ExitStack

        @cached_property
        def context(self) -> Context: ...

        @property
        def prog(self) -> str: ...

    def __init_subclass__(cls, section: str | None = None, **kwargs) -> None:
        """Name the section and check the options, when the class is defined."""
        super().__init_subclass__(**kwargs)
        if not cls.__doc__:
            raise TypeError(f'{cls.__name__} needs a docstring: its first line is shown in help')
        found: dict[str, Option] = {}
        for base in cls.__mro__:
            for name, value in vars(base).items():
                first = found.setdefault(name, value) if isinstance(value, Option) else value
                if first is not value and base not in first.owner.__mro__:
                    raise TypeError(f'{cls.__name__} gets {name} from both '
                                    f'{first.owner.__name__} and {base.__name__}')
        # NOTE: issubclass() is not used here: on a class that is still being created it
        # leaves a wrong answer in the cache that abc.ABC keeps for the parent class.
        for opt in found.values():
            taken = Reserved.has(opt)
            if taken and opt.role == 'setting':
                raise TypeError(f'{opt.owner.__name__}.{opt.name}() would replace the '
                                f'{opt.name!r} that every application has - rename the method')
            if taken:
                flag = f'--{opt.name.replace("_", "-")}'
                raise TypeError(f'{opt.owner.__name__}.{opt.name}() would replace the '
                                f'{opt.name!r} that every application has - rename the method '
                                f'and name its flag in the decorator, as in @option({flag!r})')
            if opt.role == 'setting' and is_program(opt.owner):
                raise TypeError(f'{opt.owner.__name__}.{opt.name}() is a setting, and a setting '
                                f'is kept in a section of configuration - define it on a '
                                f'group of Options and mix that into the application')
        flags: dict[str, Option] = {}
        for opt in found.values():
            for flag in opt.flags:
                if flags.setdefault(flag, opt) is not opt:
                    raise TypeError(f'{cls.__name__} uses {flag} for both '
                                    f'{flags[flag].name} and {opt.name}')
        arguments = [opt for opt in found.values() if opt.role == 'argument']
        for before, after in pairwise(arguments):
            if before.repeat or (after.required and not before.required):
                raise TypeError(f'{cls.__name__}: argument {after.name} cannot follow '
                                f'{before.name}, which is optional or takes all that remain')
        cls.__options = tuple(found.values())
        if section is not None:
            cls.section = section
        elif Options in cls.__bases__:
            cls.section = cls.__qualname__.rpartition('<locals>.')[2].lower()
        keys = {opt.key: opt for opt in found.values() if opt.key}
        for key, opt in keys.items():
            for ending, meaning in (('_env', 'an environment variable'), ('_eval', 'a command')):
                if (other := keys.get(f'{key}{ending}')) is not None:
                    raise TypeError(f'{other.owner.__name__}.{other.name}() has the key '
                                    f'{key}{ending}, which is how a file names {meaning} '
                                    f'for {key} ({opt.owner.__name__}.{opt.name}) - '
                                    f'rename one of them')

    @classmethod
    def options(cls) -> tuple[Option, ...]:
        """Every option, argument, action and setting of the class, its own first."""
        return cls.__options

    @classmethod
    def arguments(cls) -> list[Option]:
        """The positional arguments, in order."""
        return [opt for opt in cls.__options if opt.role == 'argument']

    @classmethod
    def sections(cls) -> dict[str, list[Option]]:
        """Options and actions by the title of the group that defines them."""
        found: dict[str, list[Option]] = {'Options': []}
        for opt in cls.__options:
            if opt.flags:
                is_own = is_program(opt.owner)
                title = 'Options' if is_own else split_doc(opt.owner.__doc__)[0].rstrip('.')
                found.setdefault(title, []).append(opt)
        return {title: section for title, section in found.items() if section}
