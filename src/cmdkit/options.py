# SPDX-FileCopyrightText: 2022 CmdKit Developers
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
  it. A ``*values`` parameter may be given more than once.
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
if TYPE_CHECKING:
    from functools import cached_property

    from cmdkit.app import Application
    from cmdkit.context import Context

# public interface
__all__ = ['ArgumentError', 'Option', 'Options', 'action', 'argument', 'option', 'setting',
           'split_doc']


COMMAND_LINE: Final[str] = 'command line'
"""Label for the source of a value given on the command line."""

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
        kind = str if param is None or param.annotation is param.empty else param.annotation
        kind = unalias(kind)
        if get_origin(kind) in (types.UnionType, Union):
            kind, *others = [unalias(member) for member in get_args(kind)
                             if member is not type(None)]
            if others:
                raise TypeError(f'{where}: a parameter can have one type, or one type or None')
        self.choices: tuple = get_args(kind) if get_origin(kind) is Literal else ()
        if not self.choices and not isinstance(kind, type):
            raise TypeError(f'{where}: {kind!r} is not a type that text can be converted to')
        self.method = method
        self.role = role
        self.type = kind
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
        self.required = role != 'action' and not self.repeat and not has_default
        self.default = () if self.repeat else param.default if param and has_default else None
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
        if self.role not in ('option', 'setting') or is_program(self.owner):
            return None
        section = self.owner.section
        leaf = section.rpartition('.')[2]
        return f'{section}.{self.name.removeprefix(f"{leaf}_")}'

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

    def resolve(self, app: Application) -> T:
        """Find the value for an application, convert it and pass it through the method."""
        raw: Any
        raw, source = app.lookup(self)
        try:
            if source is not None and self.repeat:
                raw = list(raw.items()) if isinstance(raw, Mapping) else raw  # A table of pairs
                raw = tuple(map(self.convert, raw if isinstance(raw, list | tuple) else [raw]))
            elif source is not None:
                raw = self.convert(raw)
            if self.passthrough:
                return raw
            given = raw if self.repeat else (raw,)
            if self.enter is not None:  # Runs the body as far as its yield
                return app.exit_stack.enter_context(self.enter(app, *given))
            return self.method(app, *given)
        except ValueError as exc:
            origin = '' if source in (None, COMMAND_LINE) else f' (from {source})'
            raise ArgumentError(f'{self.label}: {exc}{origin}') from None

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
"""


class Options:
    """
    A group of options to mix into applications.

    The body of a method here can use what every application has, such as
    ``self.context`` or ``self.exit_stack``, because a group is only ever used as part of
    an application.

    The first line of the docstring is the title of the group in the help text. The group
    is also a section of configuration, named for the class in lowercase (nested classes
    make nested sections), or by ``section=`` in the class statement.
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
        if section or Options in cls.__bases__:
            cls.section = section or cls.__qualname__.rpartition('<locals>.')[2].lower()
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
