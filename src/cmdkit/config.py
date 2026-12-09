# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Configuration files: how each format is read, and how several files are layered.

A file is read by the loader for its extension. TOML and JSON are read by the standard
library, and YAML by PyYAML if it is installed. Any other format needs only a function
that takes the path of a file and returns a dictionary::

    def load_ini(path: str) -> dict[str, Any]:
        parser = configparser.ConfigParser()
        parser.read(path)
        return {name: dict(parser[name]) for name in parser.sections()}

    loaders['.ini'] = load_ini

A file can also say where a value is to be found. In place of ``password``, a file may
set ``password_env`` to the name of an environment variable, or ``password_eval`` to a
shell command whose output is the value (see `Configuration.find`).
"""


# standard libs
import importlib
import inspect
import json
import os
import re
import stat
import subprocess
import tomllib
from collections import UserDict
from collections.abc import Collection, Iterable, Iterator, Mapping
from difflib import get_close_matches
from pathlib import Path
from typing import Any, Final, Protocol, Self

# public interface
__all__ = ['Configuration', 'ConfigurationError', 'Loader', 'Loaders', 'distrust', 'load',
           'loaders', 'merge']


class ConfigurationError(Exception):
    """A configuration file cannot be read, or has something in it that cannot be used."""


class Loader(Protocol):
    """What reads a configuration file: called with its path, returns its contents."""

    def __call__(self, path: str, /) -> dict[str, Any]: ...


class Loaders(UserDict[str, Loader]):
    """The loader for each file extension. Add a format by adding its loader."""

    def __setitem__(self, suffix: str, loader: Loader) -> None:
        """Check the extension and the loader before keeping them."""
        if not isinstance(suffix, str) or not re.fullmatch(r'\.\w+', suffix):
            raise TypeError(f'a loader is kept under a file extension like .toml, not {suffix!r}')
        name = getattr(loader, '__qualname__', repr(loader))
        try:
            inspect.signature(loader).bind('path')
        except ValueError:  # No signature to look at (some functions written in C)
            pass
        except TypeError:
            raise TypeError(f'{name} cannot be the loader for {suffix} files: a loader takes '
                            f'the path of a file and returns a dictionary') from None
        super().__setitem__(suffix.lower(), loader)


def load_toml(path: str) -> dict[str, Any]:
    """Read a TOML file."""
    with open(path, 'rb') as stream:
        return tomllib.load(stream)


def load_json(path: str) -> dict[str, Any]:
    """Read a JSON file."""
    with open(path, encoding='utf-8') as stream:
        return json.load(stream)


def load_yaml(path: str) -> dict[str, Any]:
    """Read a YAML file (needs PyYAML)."""
    try:
        yaml = importlib.import_module('yaml')  # Not a requirement of this package
    except ImportError:
        raise ConfigurationError('YAML files need the PyYAML package, which is not '
                                 'installed (pip install pyyaml)') from None
    try:
        with open(path, encoding='utf-8') as stream:
            return yaml.safe_load(stream) or {}  # An empty file is None
    except yaml.YAMLError as exc:
        raise ValueError(' '.join(str(exc).split())) from None


loaders: Final[Loaders] = Loaders({
    '.toml': load_toml, '.json': load_json, '.yaml': load_yaml, '.yml': load_yaml,
})
"""
The loader for each file extension: ``.toml``, ``.json``, ``.yaml`` and ``.yml`` to begin
with. Add or replace one with ``loaders['.ext'] = function``.
"""


def shown(path: Path) -> str:
    """A path as it is shown in messages, with ``~`` for the home directory."""
    try:
        return f'~{os.sep}{path.relative_to(Path.home())}'
    except (ValueError, RuntimeError):  # Not under home, or no home to compare with
        return str(path)


def distrust(path: str | os.PathLike[str]) -> str | None:
    """
    Why a file should not be read on the user's behalf, or None if it can be.

    This is for a file found where the program happens to be run, which someone else may
    have put there. Such a file can be trusted only if no one else could have written it:

    - it belongs to the user, or to root (and so does the link, if the path is a link);
    - not everyone can write to it;
    - its group cannot write to it, unless that is the user's own group (one with the
      same name as the user, as on systems that give each user a group).

    On Windows nothing is checked and every file can be read.
    """
    if not hasattr(os, 'getuid'):
        return None
    import grp
    import pwd

    def user(uid: int) -> str:
        try:
            return pwd.getpwuid(uid).pw_name
        except KeyError:
            return f'user {uid}'

    def group(gid: int) -> str:
        try:
            return grp.getgrgid(gid).gr_name
        except KeyError:
            return f'group {gid}'

    path = Path(path)
    status = path.stat()
    for found in (path.lstat(), status):
        if found.st_uid not in (0, os.getuid()):
            return f'it belongs to {user(found.st_uid)}'
    if status.st_mode & stat.S_IWOTH:
        return 'anyone can write to it'
    if status.st_mode & stat.S_IWGRP and group(status.st_gid) != user(status.st_uid):
        return f'anyone in {group(status.st_gid)} can write to it'
    return None


def load(path: str | os.PathLike[str]) -> dict[str, Any]:
    """
    Read a configuration file with the loader for its extension.

    Raises `ConfigurationError`, with the path in the message, if there is no loader for
    the extension, the file cannot be read, or its contents are not a dictionary.
    """
    path = Path(path).expanduser()
    suffix = path.suffix.lower()
    if suffix not in loaders:
        known = ', '.join(sorted(loaders))
        raise ConfigurationError(f'{shown(path)}: no loader for {suffix or "this"} files '
                                 f'(there are loaders for {known})')
    try:
        data = loaders[suffix](str(path))
    except OSError as exc:
        raise ConfigurationError(f'{shown(path)}: {exc.strerror or exc}') from None
    except (ValueError, ConfigurationError) as exc:
        raise ConfigurationError(f'{shown(path)}: {exc}') from None
    if not isinstance(data, dict):
        raise ConfigurationError(f'{shown(path)}: expected sections of settings, '
                                 f'not {type(data).__name__}')
    return data


def merge(*mappings: Mapping[str, Any]) -> dict[str, Any]:
    """
    One dictionary from several, where later ones win.

    A dictionary inside is merged with the one it meets under the same key and does not
    replace it, so ``merge({'a': {'x': 1, 'y': 2}}, {'a': {'x': 3}})`` is
    ``{'a': {'x': 3, 'y': 2}}``. The result shares nothing with what it was made from.
    """
    merged: dict[str, Any] = {}
    for mapping in mappings:
        for key, value in mapping.items():
            if isinstance(value, Mapping):
                below = merged.get(key)
                merged[key] = merge(below if isinstance(below, Mapping) else {}, value)
            else:
                merged[key] = value
    return merged


def forms(key: str) -> tuple[str, str, str]:
    """A key and the two other names a file can set it under."""
    return key, f'{key}_env', f'{key}_eval'


def held(layer: Mapping[str, Any], key: str) -> dict[str, Any]:
    """What a layer sets for a dotted key, by the name it is set under."""
    *above, name = key.split('.')
    section: Any = layer
    for part in above:
        section = section.get(part) if isinstance(section, Mapping) else None
    if not isinstance(section, Mapping):
        return {}
    dotted = '.'.join(above)
    return {f'{dotted}.{form}'.lstrip('.'): section[form]
            for form in forms(name) if section.get(form) is not None}


def stands_for(known: str, key: str) -> bool:
    """Whether a known key is a dotted key, where ``*`` in the known key is any one name."""
    pattern, parts = known.split('.'), key.split('.')
    return len(pattern) == len(parts) and all(a in ('*', b) for a, b in zip(pattern, parts, strict=True))


def spelled(layer: Mapping[str, Any], known: str) -> Iterator[str]:
    """Each dotted key that a layer could set for a known key: one for every name at a ``*``."""
    head, star, rest = known.partition('*')
    if not star:
        yield known
        return
    section: Any = layer
    for part in head.rstrip('.').split('.') if head else ():
        section = section.get(part) if isinstance(section, Mapping) else None
    for name, value in section.items() if isinstance(section, Mapping) else ():
        if not rest:
            yield f'{head}{name}'
        for below in spelled(value, rest.lstrip('.')) if rest and isinstance(value, Mapping) else ():
            yield f'{head}{name}.{below}'


def dotted(layer: Mapping[str, Any], known: str, above: str = '') -> tuple[str, str] | None:
    """
    The first name with a dot in it that a layer has where a known key has ``*``, with the
    key of the section it is in. A dotted key could not say which name was meant.
    """
    head, star, rest = known.partition('*')
    section: Any = layer
    for part in head.rstrip('.').split('.') if star and head else ():
        section = section.get(part) if isinstance(section, Mapping) else None
    for name, value in section.items() if star and isinstance(section, Mapping) else ():
        if '.' in name:
            return f'{above}{head}'.rstrip('.'), name
        if isinstance(value, Mapping) and (found := dotted(value, rest.lstrip('.'), f'{above}{head}{name}.')):
            return found
    return None


def no_dot(label: str, section: str, name: str) -> ConfigurationError:
    """The error for a name with a dot in it, in a section that has an entry under each name."""
    return ConfigurationError(f'{label}: {section} has an entry named {name!r}, and a name there '
                              f'cannot have a dot in it')


class Configuration:
    """
    Layers of settings, each a nested dictionary under a label that says where it is from.

    Later layers win::

        config = Configuration({'/etc/th.toml': {'server': {'host': 'a', 'port': 1}},
                                '~/.th/config.toml': {'server': {'port': 2}}})
        config.find('server.port')   # (2, '~/.th/config.toml')
        config.find('server.host')   # ('a', '/etc/th.toml')
        config.merged()              # {'server': {'host': 'a', 'port': 2}}

    The layers are never merged to find a value. Each lookup asks the layers in turn, the
    last one first, so the answer always comes from one layer and that layer is known.
    """

    layers: dict[str, Mapping[str, Any]]
    """The settings from each source, under the label of the source, later ones winning."""

    errors: list[ConfigurationError]
    """What was wrong with each source that could not be used (see `check`)."""

    above: str = ''
    """
    The dotted key of the section that this is, with a dot after it, if it is one section
    of a larger configuration (see `under`). Messages name keys with this before them.
    """

    def __init__(self, layers: Mapping[str, Mapping[str, Any]] | None = None,
                 errors: Iterable[ConfigurationError] = ()) -> None:
        """Initialize from layers by label, in the order they apply."""
        self.layers = dict(layers or {})
        self.errors = list(errors)

    def __repr__(self) -> str:
        return f'{type(self).__name__}({self.layers!r})'

    def __bool__(self) -> bool:
        return bool(self.layers)

    @classmethod
    def from_files(cls, paths: Iterable[str | os.PathLike[str]]) -> Self:
        """
        Read the files that exist, in order, each as a layer labeled with its path.

        A file that is not there is skipped. A file that is there but cannot be used is
        left out, and what was wrong with it is kept in `errors` for `check` to raise.
        So a program can still start, and show its help or repair the file.
        """
        layers, errors = {}, []
        for path in map(Path, paths):
            path = path.expanduser()
            if path.is_file():
                try:
                    layers[shown(path)] = load(path)
                except ConfigurationError as exc:
                    errors.append(exc)
        return cls(layers, errors)

    def locate(self, key: str) -> tuple[str, str, Any] | None:
        """
        Where a dotted key is set: the label of the layer, the name it is set under
        there (the key, or the key with ``_env`` or ``_eval``), and what it is set to.

        The last layer that sets the key under any of its names decides. Raises
        `ConfigurationError` if that layer sets it under more than one.
        """
        for label, layer in reversed(self.layers.items()):
            found = held(layer, key)
            if len(found) > 1:
                both = " and ".join(f'{self.above}{name}' for name in found)
                raise ConfigurationError(f'{label}: {both} are both set - keep one')
            for name, value in found.items():
                return label, name, value
        return None

    def find(self, key: str, environ: Mapping[str, str] | None = None) -> tuple[Any, str] | None:
        """
        The value for a dotted key and where it is from, if any layer sets it.

        A layer can set ``<key>_env`` to the name of an environment variable that holds
        the value, or ``<key>_eval`` to a shell command that prints it. Either way the
        value is text. Raises `ConfigurationError` if the variable is not set or the
        command fails.
        """
        located = self.locate(key)
        if located is None:
            return None
        label, name, value = located
        if name == key:
            return value, label
        name = f'{self.above}{name}'
        if not isinstance(value, str) or not value.strip():
            kind = 'an environment variable' if name.endswith('_env') else 'a command'
            raise ConfigurationError(f'{label}: {name} should name {kind}, not {value!r}')
        if name.endswith('_env'):
            environ = os.environ if environ is None else environ
            if value not in environ:
                raise ConfigurationError(f'{label}: {name} names {value}, which is not set '
                                         f'in the environment')
            return environ[value], f'{value}, named by {name} in {label}'
        done = subprocess.run(value, shell=True, text=True, check=False,
                              stdin=subprocess.DEVNULL, capture_output=True)
        if done.returncode != 0:
            said = done.stderr.strip().splitlines()[-1:]
            raise ConfigurationError(f'{label}: the command for {name} failed with status '
                                     f'{done.returncode}{f" ({said[0]})" if said else ""}')
        return done.stdout.strip(), f'{name} in {label}'

    def under(self, key: str) -> Self:
        """
        The layers again, each with only what it has in the section at a dotted key.

        A layer with no such section is left out. Raises `ConfigurationError` if a layer
        has something there that is not a section. What is returned knows the key it is
        `above`, so that its own messages name each key in full.
        """
        layers: dict[str, Mapping[str, Any]] = {}
        for label, layer in self.layers.items():
            found: Any = layer
            for part in key.split('.'):
                found = found.get(part) if isinstance(found, Mapping) else None
            if found is not None and not isinstance(found, Mapping):
                raise ConfigurationError(f'{label}: {self.above}{key} should be a section, '
                                         f'not {found!r}')
            if found is not None:
                layers[label] = found
        section = type(self)(layers)
        section.above = f'{self.above}{key}.'
        return section

    def merged(self) -> dict[str, Any]:
        """
        All layers as one dictionary (see `merge`).

        Keys ending in ``_env`` and ``_eval`` are kept as written, so this can hold a
        key under two names where `find` would use only the later layer's.
        """
        return merge(*self.layers.values())

    def unknown(self, known: Collection[str]) -> Iterator[tuple[str, str]]:
        """
        Each dotted key that is set but is not one of those known, with its label.

        A known key with ``_env`` or ``_eval`` after it is known too, and one with ``*``
        for a part of it is known under any name there (``remote.*.port``). A key with
        nothing for a value sets nothing, so it is not one of these: a YAML file has such
        a key for a section in which every setting is a comment.
        """
        accepted = {form for key in known for form in forms(key)}
        any_name = [key for key in accepted if '*' in key.split('.')]

        def walk(mapping: Mapping[str, Any], above: str) -> Iterator[str]:
            for name, value in mapping.items():
                key = f'{above}{name}'
                if key in accepted or any(stands_for(other, key) for other in any_name):
                    continue
                if isinstance(value, Mapping):
                    yield from walk(value, f'{key}.')
                elif value is not None:
                    yield key

        for label, layer in self.layers.items():
            for key in walk(layer, ''):
                yield label, key

    def check(self, known: Collection[str], *, strict: bool = True) -> None:
        """
        Raise `ConfigurationError` for the first thing that is wrong, if anything is.

        These are wrong: a file that could not be used, a known key that one layer sets
        under two names, and a name with a dot in it where a known key has ``*``. If
        ``strict``, so is a key that is not known, and a value
        where there should be a section that holds known keys.
        """
        for error in self.errors:
            raise error
        for label, layer in self.layers.items():
            for found in filter(None, (dotted(layer, each) for each in known)):
                raise no_dot(label, *found)
            for key in (key for each in known for key in spelled(layer, each)):
                if len(found := held(layer, key)) > 1:
                    raise ConfigurationError(f'{label}: {" and ".join(found)} are both set - '
                                             f'keep one')
        for label, key in self.unknown(known) if strict else ():
            parts = key.split('.')  # A known key with * in it is tried with the names that this has
            if any(each.count('.') >= len(parts) and stands_for('.'.join(each.split('.')[:len(parts)]), key)
                   for each in known):
                value: Any = self.layers[label]
                for part in parts:
                    value = value[part]
                raise ConfigurationError(f'{label}: {key} should be a section, not {value!r}')
            named = {'.'.join(parts[at] if part == '*' and at < len(parts) else part
                              for at, part in enumerate(each.split('.'))) for each in known}
            close = get_close_matches(key, sorted(named), n=1)
            raise ConfigurationError(f'{label}: nothing is called {key}'
                                     f'{f" (did you mean {close[0]}?)" if close else ""}')
