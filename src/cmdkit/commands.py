# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Commands that are written already, for a program to list among its own.

`ConfigCommand` lets the user of a program look at its configuration and change it::

    from cmdkit.commands import ConfigCommand

    class TaskHeron(ApplicationGroup):
        \"\"\"Run tasks from a shared queue on many machines.\"\"\"

        name = 'th'
        commands = (Client, Server, ConfigCommand)

.. code-block:: console

    $ th config get server
    $ th config set server.port 8080
    $ th config set server.port --comment-out
    $ th config which server.port
    $ th config edit

It needs nothing else. What it works on is taken from the top-level application above it:
the files that one reads, the format they are in, the options and settings that the whole
program has, and the names of its environment variables. Its commands run even if a
configuration file cannot be used, so that the file can be put right with them.

To leave a command out, or to add one, make a class from `ConfigCommand` and set its
``commands``. The docstring of each class is what its help shows, as for any application.
"""


# standard libs
import contextlib
import inspect
import os
import shlex
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, ClassVar

# internal libs
from cmdkit import edit
from cmdkit.app import DEFAULTS, Application, ApplicationGroup, schema
from cmdkit.config import Configuration, ConfigurationError, forms, held, load, shown
from cmdkit.edit import drop, flat, put, render
from cmdkit.exit import ExitStatus, Failure
from cmdkit.options import ArgumentError, Option, Section, argument, blank, option, suggest

# public interface
__all__ = ['ConfigCommand', 'ConfigEdit', 'ConfigGet', 'ConfigSet', 'ConfigSite', 'ConfigWhich']


def program(app: Application) -> Application:
    """The top-level application above a command: the one that read the configuration."""
    while app.parent is not None:
        app = app.parent
    return app


def suffix(top: Application) -> str:
    """The extension of the configuration files of a program."""
    if top.config_files:
        return Path(top.config_files[-1]).suffix.lower()
    return f'.{top.config_format}'


def written(value: Any) -> str:
    """A value as it is shown on a line of its own (several, with commas between)."""
    if isinstance(value, list | tuple):
        return ', '.join(map(written, value))
    return str(value).lower() if isinstance(value, bool) else str(value)


def plain(value: Any) -> Any:
    """A value as a file would hold it: one of a type of its own is the text for it."""
    if isinstance(value, Mapping):
        return {name: plain(member) for name, member in value.items() if member is not None}
    if isinstance(value, list | tuple):
        return [plain(member) for member in value]
    if type(value) in (bool, int, float, str):
        return value
    for kind in (int, float):  # A number, unless it is written some other way (64M)
        if isinstance(value, kind):
            try:
                return kind(str(value))
            except ValueError:
                break
    return str(value)


def typed(opt: Option, raw: Any) -> Any:
    """What an option makes of a value, or the value as it is if the option cannot use it."""
    try:
        if opt.repeat:
            return [opt.convert(each) for each in (raw if isinstance(raw, list | tuple) else [raw])]
        return opt.convert(raw)
    except (ValueError, TypeError):
        return raw


def kept(opt: Option, text: str) -> Any:
    """
    What to write in a file for text that the user gave as the value of an option.

    Raises `ValueError` if the option cannot use it. A number is written as a number and
    true or false as that. Anything else is written as the text, which is what the
    option will be given when the file is read.
    """
    made = opt.convert(text)
    if isinstance(made, bool):
        return made
    for kind in (int, float):
        if isinstance(made, kind):
            try:
                number = kind(text)
            except ValueError:
                continue
            if opt.convert(number) == made:
                return number
    return text


def refused(top: Application, opt: Option, texts: Sequence[str]) -> None:
    """
    Raise `ValueError` if the body of an option would refuse what the user gave.

    The body is that of a method of some command of the program, so it is called on that
    command, made as the program would make it, and whatever the body opens by reading
    other options is closed again. An option that itself opens something is not called.
    """
    values = [opt.convert(text) for text in texts]
    if opt.passthrough or opt.resource:
        return
    if issubclass(opt.owner, Section):  # A setting of an entry: called on one with nothing set
        with contextlib.suppress(ArgumentError, ConfigurationError):
            for given in [values] if opt.repeat else [[value] for value in values]:
                opt.method(blank(opt.owner), *given)
        return
    for _, command in type(top).tree():
        if opt in command.options() and not inspect.isabstract(command):
            app = command(parent=top)
            with app.exit_stack, contextlib.suppress(ArgumentError, ConfigurationError):
                for given in [values] if opt.repeat else [[value] for value in values]:
                    opt.method(app, *given)
            return


def guessed(text: str) -> Any:
    """What to write in a file for text that belongs to no option: a number if it is one."""
    if text.lower() in ('true', 'false'):
        return text.lower() == 'true'
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return text


def default_of(top: Application, key: str, opt: Option | None) -> Any:
    """What a setting is when nothing sets it: the program's default, or else the option's."""
    found = Configuration({DEFAULTS: top.config_defaults}).locate(key)
    if found is not None and found[1] == key:
        return found[2] if opt is None else typed(opt, found[2])
    return None if opt is None or opt.default == () else opt.default


def gather(top: Application, source: Configuration, environ: Mapping[str, str], *,
           defaults: bool, expand: str | None = None) -> dict[str, Any]:
    """
    Every setting of a program that has a value, in sections as a file has them.

    The values are those that ``source`` sets, under those that the environment sets,
    and over the defaults of the options if those are wanted. A setting that a file
    gives as ``NAME_env`` or ``NAME_eval`` is left that way, unless it is the setting
    that ``expand`` names or is in the section that it names (all of them, if empty).
    """
    merged = source.merged()
    every = schema(type(top))
    known = {key: opt for key, opt in every.within(merged).items()
             if not opt.table and not every.absent(key, merged)}
    found: dict[str, Any] = {}
    for key, opt in known.items() if defaults else ():
        if opt.default is not None and opt.default != ():
            found = put(found, key.split('.'), opt.default)
    for parts, value in flat(merged):
        found = put(found, parts, value)
    for key, opt in known.items():
        variable = top.variable(key)
        if variable in environ:
            name, value = key, environ[variable]
            with contextlib.suppress(ValueError):  # Else as it is, for the program to refuse
                value = [kept(opt, value)] if opt.repeat else kept(opt, value)
        elif (located := source.locate(key)) is not None:
            _, name, value = located
        else:
            continue
        if name != key and expand is not None and f'{key}.'.startswith(f'{expand}.'.lstrip('.')):
            name, (value, _) = key, source.find(key, top.environ) or (value, '')
        section: Any = found
        for part in key.split('.')[:-1]:
            section = section.get(part) if isinstance(section, dict) else None
        for form in forms(key) if isinstance(section, dict) else ():
            if form != name:
                section.pop(form.rpartition('.')[2], None)  # Under the one name that is used
        found = put(found, name.split('.'), value)
    return plain(found)


def unset(top: Application, key: str) -> Exception:
    """What to raise for a key that has no value: it is not set, or it is not a key at all."""
    known = schema(type(top))
    if known.match(known.plain(key)) or known.above(key) or not top.config_strict:
        return Failure(f'{key} is not set')
    return ArgumentError(f'nothing is called {key}{suggest(key, known.near(key))}')


def warn(app: Application) -> None:
    """Tell the user about each configuration file that could not be used."""
    for error in program(app).configuration.errors:
        print(f'{app.prog}: warning: {error}', file=sys.stderr)


class ConfigSite(Application):
    """
    A command that works on one of the configuration files of the program it is part of.

    The file is the one for the site that the user names with ``--system``, ``--user`` or
    ``--local`` (see `~cmdkit.context.Context`). A program that sets `config_files`
    has no sites: the file is then the last one it lists, which is the one that wins.
    """

    config_checked: ClassVar[bool | None] = False

    @option
    def system(self, chosen: bool = False) -> bool:
        """The file for every user of the machine."""
        ...

    @option(excludes=(system,))
    def user(self, chosen: bool = False) -> bool:
        """The file of the user."""
        ...

    @option(excludes=(system, user))
    def local(self, chosen: bool = False) -> bool:
        """The file of the directory the program is run in."""
        ...

    @property
    def site(self) -> str | None:
        """The site that was named on the command line, if one was."""
        return next((name for name in ('system', 'user', 'local') if getattr(self, name)), None)

    @property
    def file(self) -> Path:
        """
        The configuration file to work on.

        Without a site named, this is the file at the site that the program writes to
        (`Context.default <cmdkit.context.Context.default>`): the user's, unless the
        user is root or has named a local site in the environment.
        """
        top = program(self)
        if top.config_files is None:
            return getattr(top.context, self.site or top.context.default_site).config
        files = ', '.join(shown(Path(path).expanduser()) for path in top.config_files)
        if self.site is not None:
            raise ArgumentError(f'--{self.site}: {top.name} has no file for each site, '
                                f'it reads {files or "no files"}')
        if not top.config_files:
            raise Failure(f'{top.name} reads no configuration files', ExitStatus.CONFIG)
        return Path(top.config_files[-1]).expanduser()


class ConfigGet(ConfigSite):
    """
    Show a setting, a section, or everything.

    What is shown is what the program would use: the value from the environment, or
    else from the configuration files, or else the default. With a file named, it is
    only what that file sets.

    A setting is shown as its value alone, and a list as one item on each line. A
    section is shown as a configuration file would have it written.
    """

    name = 'get'

    @argument
    def key(self, key: str = '') -> str:
        """Setting or section to show, as SECTION.NAME (default: everything)."""
        ...

    @option(excludes=(ConfigSite.system, ConfigSite.user, ConfigSite.local))
    def default(self, chosen: bool = False) -> bool:
        """What the program uses when nothing is set."""
        ...

    @option('-x')
    def expand(self, enabled: bool = False) -> bool:
        """
        Show the value that NAME_env or NAME_eval stands for.

        A file can name an environment variable that holds a value, or a command that
        prints it. Those are shown as they are written unless this is given, and then
        the variable is read or the command is run.
        """
        ...

    def run(self) -> None:
        """Show what was asked for."""
        top = program(self)
        expand = self.key if self.expand else None
        if self.default:
            source = Configuration({DEFAULTS: top.config_defaults})
            found = gather(top, source, {}, defaults=True, expand=expand)
        elif self.site is not None:
            if not self.file.is_file():
                raise Failure(f'{shown(self.file)}: no such file', ExitStatus.NO_INPUT)
            source = Configuration({shown(self.file): load(self.file)})
            found = gather(top, source, {}, defaults=False, expand=expand)
        else:
            warn(self)
            found = gather(top, top.configuration, top.environ, defaults=True, expand=expand)
        parts = self.key.split('.') if self.key else []
        value: Any = found
        for size, part in enumerate(parts, start=1):
            if not isinstance(value, Mapping) or part not in value:
                section = value if isinstance(value, Mapping) and size == len(parts) else {}
                for other in forms(self.key)[1:]:
                    if other.rpartition('.')[2] in section:
                        raise Failure(f'{self.key} is set as {other}: ask for that, or use '
                                      f'--expand for the value it stands for')
                raise unset(top, self.key)
            value = value[part]
        if isinstance(value, Mapping):
            for part in reversed(parts):
                value = {part: value}
            print(render(value, suffix(top)), end='')
        else:
            print(*map(written, value if isinstance(value, list) else [value]), sep='\n')


class ConfigSet(ConfigSite):
    """
    Set a setting in a configuration file, or take one out.

    Only the setting is changed. The rest of the file stays as it is written, with its
    comments and its order, and a file that is not there yet is created.

    The value is checked as it would be on the command line, so a setting cannot be
    given a value that the program would then refuse.

    A setting that is in the file as NAME_env or NAME_eval is set under that name, with
    the name of an environment variable or a command.

    A setting is taken out with --remove, or with --comment-out to keep what it was. For
    either of them KEY can be a section, and no VALUE is given.
    """

    name = 'set'

    @argument
    def key(self, key: str) -> str:
        """Setting to change, as SECTION.NAME."""
        ...

    @argument
    def value(self, *value: str) -> tuple[str, ...]:
        """What to set it to (more than one for a setting that takes several)."""
        return value

    @option
    def comment(self, note: str | None = None) -> str | None:
        """
        Write NOTE after the setting, as a comment on the same line.

        The note takes the place of a comment that is there, and '' takes that comment
        away. Without a VALUE the setting stays as it is, and KEY can be a section.
        """
        if note is not None and not note.replace('\t', ' ').isprintable():
            raise ValueError('a comment is one line of text')
        return note

    @option(excludes=(comment,))
    def comment_out(self, chosen: bool = False) -> bool:
        """Make the setting a comment: it is kept in the file, and no longer set."""
        ...

    @option(excludes=(comment, comment_out))
    def remove(self, chosen: bool = False) -> bool:
        """Take the setting out of the file."""
        ...

    def run(self) -> None:
        """Change the file."""
        top = program(self)
        known = schema(type(top))
        key, texts, path = self.key, list(self.value), self.file
        base = known.plain(key)
        at, opt = known.match(key) or ('', None)
        if self.remove or self.comment_out:
            if texts:
                raise ArgumentError(f'--{"remove" if self.remove else "comment-out"} takes no VALUE')
            self.there(path, key, base)
            (edit.remove if self.remove else edit.comment_out)(path, key)
            if (owner := known.match(base)) is None or owner[1].table:
                return
            if (variable := top.variable(base)) in top.environ:
                print(f'{self.prog}: note: {variable} is set in the environment, and is '
                      f'still used', file=sys.stderr)
            elif (found := top.configure().locate(base)) is not None and found[0] != DEFAULTS:
                print(f'{self.prog}: note: {found[0]} sets {found[1]}, and that is used now',
                      file=sys.stderr)
            return
        if not texts and self.comment is not None:
            self.there(path, key, base)
            edit.comment(path, key, self.comment)
            return
        if not texts:
            raise ArgumentError('VALUE is required')
        if opt is not None and opt.table:  # In a section that has an entry under each name
            if key.count('.') == at.count('.'):
                raise ArgumentError(f'{key} is a section: set something in it, as {key}.NAME')
            if opt.type is Any:
                value = guessed(texts[0]) if len(texts) == 1 else [guessed(text) for text in texts]
            elif len(texts) > 1 or key.count('.') > at.count('.') + 1:
                raise ArgumentError(f'{".".join(key.split(".")[:at.count(".") + 2])} takes one '
                                    f'value, and nothing can be set in it')
            else:
                try:
                    value = kept(opt, texts[0])
                except ValueError as exc:
                    raise ArgumentError(f'{key}: {exc}') from None
        elif opt is not None:
            if len(texts) > 1 and not opt.repeat:
                raise ArgumentError(f'{key} takes one value, not {len(texts)}')
            try:
                values = [kept(opt, text) for text in texts]
                refused(top, opt, texts)
            except ValueError as exc:
                raise ArgumentError(f'{key}: {exc}') from None
            value = values if opt.repeat else values[0]
        elif base != key:  # The name of a variable, or a command
            if len(texts) > 1:
                raise ArgumentError(f'{key} takes one value, not {len(texts)}')
            value = texts[0]
        elif top.config_strict:
            raise ArgumentError(f'nothing is called {key}{suggest(key, known.near(key))}')
        else:
            value = guessed(texts[0]) if len(texts) == 1 else [guessed(text) for text in texts]
        if path.is_file():
            for other in held(load(path), base):
                if other != key:
                    raise ConfigurationError(f'{shown(path)}: {other} is set, and {key} cannot '
                                             f'be set with it - take it out first')
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ConfigurationError(f'{shown(path.parent)}: {exc.strerror or exc}') from None
        edit.update(path, key, value, comment=self.comment)
        if (variable := top.variable(base)) in top.environ:
            print(f'{self.prog}: note: {variable} is set in the environment, and is used in '
                  f'place of what is in {shown(path)}', file=sys.stderr)
        elif (found := top.configure().locate(base)) is not None and found[0] != shown(path):
            print(f'{self.prog}: note: {found[0]} sets {found[1]} too, and is used in place of '
                  f'what is in {shown(path)}', file=sys.stderr)

    @staticmethod
    def there(path: Path, key: str, base: str) -> None:
        """Raise `Failure` for a key that a file does not set, with the name it does set if any."""
        data = load(path) if path.is_file() else {}
        try:
            drop(data, key.split('.'))
        except ConfigurationError:
            others = [other for other in held(data, base) if other != key]
            raise Failure(f'{key} is not set in {shown(path)}'
                          f'{f" ({others[0]} is)" if others else ""}') from None


class ConfigWhich(Application):
    """
    Show where a setting gets its value.

    The value is shown with where it is from: a variable in the environment, a
    configuration file, or the default. With no setting named, the configuration files
    that the program reads are listed, in the order that they are read.
    """

    name = 'which'
    config_checked: ClassVar[bool | None] = False

    @argument
    def key(self, key: str = '') -> str:
        """Setting to look for, as SECTION.NAME (default: list the files)."""
        ...

    def run(self) -> None:
        """Show where the value is from, or the files."""
        top = program(self)
        warn(self)
        if not self.key:
            if top.config_files is None:
                files = list(zip(('system', 'user', 'local'), top.context.config_files, strict=True))
            else:
                files = [('', Path(path).expanduser()) for path in top.config_files]
            for site, path in files:
                missing = '' if path.is_file() else ' (no file)'
                print(f'{site:<8}{shown(path)}{missing}' if site else f'{shown(path)}{missing}')
            return
        opt = (schema(type(top)).match(self.key) or ('', None))[1]
        opt = None if opt is not None and opt.table else opt  # An entry has no default of its own
        default = default_of(top, self.key, opt)
        variable = top.variable(self.key)
        if opt is not None and variable in top.environ:
            value, source = top.environ[variable], variable
        elif (found := top.configuration.locate(self.key)) is not None and found[0] != DEFAULTS:
            label, name, value = found
            source = label if name == self.key else f'{name} in {label}'
        elif default is not None:
            print(f'{written(plain(default))} (default)')
            return
        else:
            raise unset(top, self.key)
        note = '' if default is None else f' | default: {written(plain(default))}'
        print(f'{written(plain(value))} ({source}{note})')


class ConfigEdit(ConfigSite):
    """
    Open a configuration file in an editor.

    The editor is the one named by VISUAL or EDITOR in the environment. When it is
    closed the file is checked, as the program would check it before running.
    """

    name = 'edit'

    def run(self) -> int:
        """Run the editor on the file, then check the file."""
        top = program(self)
        path = self.file
        editor = self.environ.get('VISUAL') or self.environ.get('EDITOR')
        if not editor:
            raise Failure(f'no editor to open {shown(path)} with: set VISUAL or EDITOR in '
                          f'the environment', ExitStatus.UNAVAILABLE)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            done = subprocess.run([*shlex.split(editor, posix=os.name != 'nt'), str(path)],
                                  check=False)
        except OSError as exc:
            raise Failure(f'{exc.filename or editor}: {exc.strerror or exc}',
                          ExitStatus.CANNOT_EXECUTE) from None
        if done.returncode != 0:
            return ExitStatus.of(done.returncode)
        if path.is_file():
            Configuration({shown(path): load(path)}).check(schema(type(top)), strict=top.config_strict)
        return ExitStatus.SUCCESS


class ConfigCommand(ApplicationGroup):
    """
    Show and change configuration.

    A setting is named by its section and its name, as in SECTION.NAME. Its value is
    looked for in the environment, then in the configuration files, and is otherwise
    the default.
    """

    # These run even if a configuration file cannot be used, so that it can be put right

    name = 'config'
    config_checked: ClassVar[bool | None] = False
    commands = (ConfigGet, ConfigSet, ConfigWhich, ConfigEdit)
