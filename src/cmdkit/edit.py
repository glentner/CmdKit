# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Changing a configuration file: one setting at a time, with the rest left as it is written.

`update` sets one key of a file and keeps everything else: the comments, the order, the
spacing and the way each value is written::

    from cmdkit.edit import update

    update('~/.hs/config.toml', 'server.port', 8080)

A file is changed by the editor for its extension, which is given the text of the file
and returns the text with the key set. The editors for TOML and YAML find where the key is
written, or where it belongs, and change only that. They read enough of each format to
find their way and no more, so nothing is taken on trust: `update` reads the new text with
the loader for the format, and writes the file only if the key is set and nothing else is
different. A file written in a way that an editor cannot follow is left alone, and the
user is told to edit it by hand.

JSON has no comments and no choice of layout to keep, so a JSON file is written again
whole. Any other format needs a function that does for its text what these do::

    editors['.ini'] = edit_ini
"""


# standard libs
import json
import math
import os
import re
import shutil
from collections import UserDict
from collections.abc import Iterator, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from typing import Any, Final, Protocol

# internal libs
from cmdkit.config import ConfigurationError, load, loaders, shown

# public interface
__all__ = ['Editor', 'Editors', 'edit_json', 'edit_toml', 'edit_yaml', 'editors', 'put', 'render',
           'update']


class Editor(Protocol):
    """
    What changes a configuration file: called with the text of the file, the key as its
    parts (``('server', 'port')``) and the value, returns the text with the key set.

    The value is true or false, a number, text, or a list of those. The text is empty
    for a file that is not there yet. Raise `ValueError` for text that cannot be changed.
    """

    def __call__(self, text: str, key: Sequence[str], value: Any, /) -> str: ...


class Editors(UserDict[str, Editor]):
    """The editor for each file extension. Add a format by adding its editor."""

    def __setitem__(self, suffix: str, editor: Editor) -> None:
        """Check the extension before keeping the editor."""
        if not isinstance(suffix, str) or not re.fullmatch(r'\.\w+', suffix):
            raise TypeError(f'an editor is kept under a file extension like .toml, not {suffix!r}')
        super().__setitem__(suffix.lower(), editor)


def escaped(text: str) -> str:
    """Text in double quotes, as TOML, YAML and JSON all read it."""
    return json.dumps(text, ensure_ascii=False).replace('\x7f', '\\u007f')


# ------------------------------------------------------------------------------------ TOML


BARE: Final[re.Pattern[str]] = re.compile(r'[A-Za-z0-9_-]+')
WORD: Final[re.Pattern[str]] = re.compile(r'\d{4}-\d\d-\d\d \d\d:[^\s,\]}#]*|[^\s,\]}#]+')
COMMENT: Final[re.Pattern[str]] = re.compile(r'[ \t]*#[^\n]*(?:\n|$)')


def toml_key(parts: Sequence[str]) -> str:
    """A key as TOML writes it, with quotes around a part that needs them."""
    return '.'.join(part if BARE.fullmatch(part) else escaped(part) for part in parts)


def toml_value(value: Any) -> str:
    """A value as TOML writes it."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float) and not math.isfinite(value):
        return 'nan' if math.isnan(value) else 'inf' if value > 0 else '-inf'
    if isinstance(value, int | float):
        return repr(float(value) if isinstance(value, float) else int(value))
    if isinstance(value, str):
        return escaped(value)
    if isinstance(value, date | time):
        return value.isoformat()
    if isinstance(value, list | tuple):
        return f'[{", ".join(map(toml_value, value))}]'
    if isinstance(value, Mapping):
        members = [f'{toml_key([name])} = {toml_value(member)}' for name, member in value.items()]
        return f'{{ {", ".join(members)} }}' if members else '{}'
    raise ValueError(f'{type(value).__name__} is not something a TOML file can hold')


@dataclass
class Table:
    """A table of a TOML file that has a header: its key, and where its last line ends."""

    path: tuple[str, ...]
    end: int


@dataclass
class Entry:
    """A key of a TOML file: where its value starts and ends, and the table it is in."""

    path: tuple[str, ...]
    start: int
    end: int
    table: Table | None = None  # None for a key inside an inline table
    inline: bool = False        # Whether the value is an inline table,
    last: int | None = None     # and then where the last thing in it ends (None if empty)


class Scan:
    """
    Where each table and key of a TOML file is written.

    The file is one that `tomllib` has read, so it is known to be right and nothing is
    checked. What belongs to an array of tables is left out, because a key cannot say
    which of them it means.
    """

    def __init__(self, text: str) -> None:
        """Read the text from start to end."""
        self.text = text
        self.root = Table((), 0)
        self.tables: list[Table] = [self.root]
        self.entries: list[Entry] = []
        arrays: set[tuple[str, ...]] = set()
        current, hidden, at = self.root, False, 0
        while at < len(text):
            if text[at] in ' \t\r\n':
                at += 1
            elif text[at] == '#':
                at = self.line(at)
            elif text[at] == '[':
                several = text.startswith('[[', at)
                path, at = self.key(at + 1 + several)
                at = self.line(text.index(']', at))
                if several:
                    arrays.add(path)
                hidden = any(path[:size] in arrays for size in range(1, len(path) + 1))
                current = Table(path, at)
                if not hidden:
                    self.tables.append(current)
            else:
                name, at = self.key(at)
                inside: list[Entry] = []
                entry = self.value(self.blank(text.index('=', at) + 1), current.path + name, inside)
                entry.table = current
                current.end = at = self.line(entry.end)
                if not hidden:
                    self.entries += [*inside, entry]

    def line(self, at: int) -> int:
        """Where the next line starts."""
        found = self.text.find('\n', at)
        return len(self.text) if found < 0 else found + 1

    def blank(self, at: int) -> int:
        """Where the spaces from here on end."""
        while self.text[at:at + 1] in (' ', '\t'):
            at += 1
        return at

    def gap(self, at: int) -> int:
        """Where the spaces, lines and comments from here on end."""
        while self.text[at] in ' \t\r\n#':
            at = self.line(at) if self.text[at] == '#' else at + 1
        return at

    def comments(self, at: int) -> int:
        """Where the comments that follow a table end, if a blank line sets them apart."""
        end = at
        while (found := COMMENT.match(self.text, end)) is not None:
            end = found.end()
        return end if self.text[end:end + 1] in ('', '\r', '\n') else at

    def basic(self, at: int) -> int:
        """Where the text that opens with a double quote here ends."""
        at += 1
        while self.text[at] != '"':
            at += 2 if self.text[at] == '\\' else 1
        return at + 1

    def key(self, at: int) -> tuple[tuple[str, ...], int]:
        """The parts of the key written here, and where it ends."""
        parts: list[str] = []
        while True:
            at = self.blank(at)
            if self.text[at] == '"':
                end = self.basic(at)
                parts.append(json.loads(self.text[at:end]))
            elif self.text[at] == "'":
                end = self.text.index("'", at + 1) + 1
                parts.append(self.text[at + 1:end - 1])
            elif (bare := BARE.match(self.text, at)) is not None:
                end = bare.end()
                parts.append(bare.group())
            else:
                raise ValueError(f'no key at {at}')
            at = self.blank(end)
            if self.text[at:at + 1] != '.':
                return tuple(parts), at
            at += 1

    def value(self, at: int, path: tuple[str, ...], inside: list[Entry]) -> Entry:
        """The value written here, for a key. Keys in it, if it is a table, go in ``inside``."""
        text = self.text
        for quotes in ('"""', "'''"):
            if text.startswith(quotes, at):
                end = at + 3
                while True:
                    end = text.index(quotes, end)
                    slashes = len(text[:end]) - len(text[:end].rstrip('\\'))
                    if quotes == "'''" or slashes % 2 == 0:
                        break
                    end += 1
                end += 3
                for _ in range(2):  # As many as two more quotes can be the end of the text
                    end += text.startswith(quotes[0], end)
                return Entry(path, at, end)
        if text[at] == '"':
            return Entry(path, at, self.basic(at))
        if text[at] == "'":
            return Entry(path, at, text.index("'", at + 1) + 1)
        if text[at] == '[':
            end = self.gap(at + 1)
            while text[end] != ']':
                end = self.gap(self.value(end, (), []).end)
                if text[end] == ',':
                    end = self.gap(end + 1)
            return Entry(path, at, end + 1)
        if text[at] == '{':
            end, last = self.gap(at + 1), None
            while text[end] != '}':
                name, end = self.key(end)
                member = self.value(self.blank(text.index('=', end) + 1), path + name, inside)
                inside.append(member)
                last = member.end
                end = self.gap(last)
                if text[end] == ',':
                    end = self.gap(end + 1)
            return Entry(path, at, end + 1, inline=True, last=last)
        if (word := WORD.match(text, at)) is not None:
            return Entry(path, at, word.end())
        raise ValueError(f'no value at {at}')


def edit_toml(text: str, key: Sequence[str], value: Any) -> str:
    """
    Set a key of a TOML file.

    A key that is there has its value replaced where it is. One that is not is added to
    its table, at the end; and if the table is not there either, the table is added
    after the last one beside it (``[logging.file]`` after ``[logging]``).
    """
    path, written = tuple(key), toml_value(value)
    newline = '\r\n' if '\r\n' in text else '\n'
    scan = Scan(text)

    def insert(at: int, lines: str, table: bool = False) -> str:
        above, below = text[:at], text[at:]
        if above and not above.endswith('\n'):
            above += newline
        if table and above and not above.endswith(('\n\n', '\n\r\n')):
            above += newline
        if below[:1] not in ('', '\r', '\n') and (table or below[:1] == '['):
            lines += newline  # A blank line before the table that is next
        return f'{above}{lines}{newline}{below}'

    for entry in scan.entries:
        if entry.path == path:
            return text[:entry.start] + written + text[entry.end:]
    section = f'[{toml_key(path[:-1])}]{newline}{toml_key(path[-1:])} = {written}'
    for size in range(len(path) - 1, 0, -1):
        prefix, rest = path[:size], path[size:]
        for entry in scan.entries:
            if entry.path == prefix and entry.inline:
                member = f'{toml_key(rest)} = {written}'
                if entry.last is None:
                    return f'{text[:entry.start]}{{ {member} }}{text[entry.end:]}'
                return f'{text[:entry.last]}, {member}{text[entry.last:]}'
        beside = [entry for entry in scan.entries if entry.table is not None
                  and entry.path[:size] == prefix and len(entry.table.path) < size]
        if beside and (table := beside[-1].table) is not None:  # Written with dotted keys
            return insert(scan.line(beside[-1].end), f'{toml_key(path[len(table.path):])} = {written}')
        related = [table for table in scan.tables[1:] if table.path[:size] == prefix]
        for table in related:
            if table.path == path[:-1]:
                return insert(scan.comments(table.end), f'{toml_key(rest)} = {written}')
        if related:
            return insert(scan.comments(related[-1].end), section, table=True)
    if len(path) == 1:
        return insert(scan.comments(scan.root.end), f'{toml_key(path)} = {written}')
    return insert(len(text), section, table=True)


# ------------------------------------------------------------------------------------ YAML


YAML_ENTRY: Final[re.Pattern[str]] = re.compile(
    r'''(?P<indent>[ ]*)(?P<key>"(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s:#'"{}\[\],&*!|>%@`?-][^\s:#]*)'''
    r'''[ \t]*:(?:[ \t]+(?P<rest>.*?))?[ \t]*''')
YAML_PLAIN: Final[re.Pattern[str]] = re.compile(r'~?[A-Za-z/][A-Za-z0-9_./@+-]*')
YAML_WORDS: Final[frozenset[str]] = frozenset({'true', 'false', 'yes', 'no', 'on', 'off', 'y', 'n',
                                               'null', 'nan', 'inf'})
YAML_EMPTY: Final[frozenset[str]] = frozenset({'', '{}', '~', 'null', 'Null', 'NULL'})


def yaml_text(text: str) -> str:
    """Text as YAML writes it: as it is, if YAML would read that as the same text."""
    plain = YAML_PLAIN.fullmatch(text) is not None and text.lower() not in YAML_WORDS
    return text if plain else escaped(text)


def yaml_value(value: Any) -> str:
    """A value as YAML writes it on one line."""
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, float) and not math.isfinite(value):
        return '.nan' if math.isnan(value) else '.inf' if value > 0 else '-.inf'
    if isinstance(value, float):
        digits, _, power = repr(float(value)).partition('e')
        return f'{digits}{"" if "." in digits else ".0"}{f"e{power}" if power else ""}'
    if isinstance(value, int):
        return repr(int(value))
    if isinstance(value, str):
        return yaml_text(value)
    if isinstance(value, date | time):
        return value.isoformat()
    if isinstance(value, list | tuple):
        return f'[{", ".join(map(yaml_value, value))}]'
    if isinstance(value, Mapping):
        members = (f'{yaml_text(str(name))}: {yaml_value(member)}' for name, member in value.items())
        return f'{{{", ".join(members)}}}'
    raise ValueError(f'{type(value).__name__} is not something a YAML file can hold')


def yaml_name(written: str) -> str:
    """The key that a YAML file means by what it has written."""
    if written.startswith('"'):
        try:
            return json.loads(written)
        except ValueError:
            return written[1:-1]
    return written[1:-1].replace("''", "'") if written.startswith("'") else written


def apart(rest: str) -> tuple[str, str]:
    """What is written after a key in a YAML file: the value, and the comment after it."""
    quote = ''
    for at, char in enumerate(rest):
        if quote:
            quote = '' if char == quote and rest[at - 1] != '\\' else quote
        elif char in '"\'' and (at == 0 or rest[at - 1] in ' \t[{,'):
            quote = char
        elif char == '#' and (at == 0 or rest[at - 1] in ' \t'):
            value = rest[:at].rstrip()
            return value, rest[len(value):]
    return rest.rstrip(), ''


def edit_yaml(text: str, key: Sequence[str], value: Any) -> str:
    """
    Set a key of a YAML file.

    A key that is there has its value replaced where it is, and a list that is written
    with an item on each line stays that way. One that is not there is added at the end
    of its section, with the sections above it if those are missing too.
    """
    newline = '\r\n' if '\r\n' in text else '\n'
    lines = text.splitlines(keepends=True)

    def meant(line: str) -> bool:
        return bool(line.strip()) and not line.lstrip().startswith('#')

    def depth(line: str) -> int:
        return len(line) - len(line.lstrip(' '))

    def item(line: str) -> bool:
        return line.strip() == '-' or line.lstrip().startswith('- ')

    def within(start: int, stop: int, indent: int, bare: bool) -> int:
        """Where the value of the key on the line before ``start`` ends."""
        end = start
        for index in range(start, stop):
            deeper = depth(lines[index]) > indent or (bare and depth(lines[index]) == indent
                                                      and item(lines[index]))
            if meant(lines[index]) and not deeper:
                break
            if meant(lines[index]):
                end = index + 1
        return end

    start, stop, indent, step = 0, len(lines), -1, 2
    holder: tuple[int, re.Match[str]] | None = None
    path = list(key)
    while path:
        marks = ('---', '%') if indent < 0 else ()
        inside = [index for index in range(start, stop) if meant(lines[index])
                  and not lines[index].startswith(marks)]
        below = depth(lines[inside[0]]) if inside else None
        found = None
        for index in inside:
            entry = YAML_ENTRY.fullmatch(lines[index].rstrip('\r\n'))
            if entry and depth(lines[index]) == below and yaml_name(entry['key']) == path[0]:
                found = index, entry
        if found is None or below is None:
            break
        index, entry = found
        value_text, comment = apart(entry['rest'] or '')
        end = within(index + 1, stop, below, bare=not value_text)
        if len(path) == 1:
            head = f'{entry["indent"]}{entry["key"]}:'
            first = next((line for line in lines[index + 1:end] if meant(line)), '')
            if isinstance(value, list | tuple) and value and not value_text and item(first):
                pad = ' ' * depth(first)  # A list that has a line for each item keeps them
                lines[index:end] = [f'{head}{comment}{newline}',
                                    *(f'{pad}- {yaml_value(each)}{newline}' for each in value)]
            else:
                lines[index:end] = [f'{head} {yaml_value(value)}{comment}{newline}']
            return ''.join(lines)
        step = below - indent if indent >= 0 else step
        start, stop, indent, holder = index + 1, end, below, found
        path.pop(0)
    # What is left of the key is not there: it goes at the end of the section that is
    inside = [index for index in range(start, stop) if meant(lines[index])]
    if holder is not None and not inside:
        index, entry = holder
        value_text, comment = apart(entry['rest'] or '')
        if value_text not in YAML_EMPTY:
            raise ValueError(f'{yaml_name(entry["key"])} is not a section')
        lines[index] = f'{entry["indent"]}{entry["key"]}:{comment}{newline}'
    at = inside[-1] + 1 if inside else stop if holder is not None else len(lines)
    pad = depth(lines[inside[0]]) if inside else indent + step if holder is not None else 0
    step = pad - indent if inside and holder is not None else step  # As the file indents
    if at > 0 and not lines[at - 1].endswith('\n'):
        lines[at - 1] += newline
    added = [f'{" " * (pad + step * level)}{yaml_text(name)}:' for level, name in enumerate(path)]
    added[-1] += f' {yaml_value(value)}'
    lines[at:at] = [f'{line}{newline}' for line in added]
    return ''.join(lines)


# ------------------------------------------------------------------------------------ JSON


def edit_json(text: str, key: Sequence[str], value: Any) -> str:
    """Set a key of a JSON file. The file is written again, indented as it was."""
    data = json.loads(text) if text.strip() else {}
    indent = re.search(r'\n([ \t]+)"', text)
    return json.dumps(put(data, key, value), indent=indent[1] if indent else 4,
                      ensure_ascii=False) + '\n'


editors: Final[Editors] = Editors({
    '.toml': edit_toml, '.json': edit_json, '.yaml': edit_yaml, '.yml': edit_yaml,
})
"""
The editor for each file extension: ``.toml``, ``.json``, ``.yaml`` and ``.yml`` to begin
with. Add or replace one with ``editors['.ext'] = function``.
"""


# ------------------------------------------------------------------------- Any of them


def put(data: Mapping[str, Any], key: Sequence[str], value: Any, label: str = '') -> dict[str, Any]:
    """
    A copy of nested dictionaries with one key set (the key as its parts).

    Raises `~cmdkit.config.ConfigurationError` if the key is a section, or is inside
    something that is not one. The label is where the dictionaries are from, for the
    message.
    """
    where = f'{label}: ' if label else ''
    result = deepcopy(dict(data))
    section: dict[str, Any] = result
    for size, part in enumerate(key[:-1], start=1):
        if section.get(part) is None:
            section[part] = {}
        if not isinstance(section[part], dict):
            raise ConfigurationError(f'{where}{".".join(key[:size])} is set to a value, so '
                                     f'{".".join(key)} cannot be set in it')
        section = section[part]
    if isinstance(section.get(key[-1]), dict) and not isinstance(value, Mapping):
        raise ConfigurationError(f'{where}{".".join(key)} is a section: set one of the '
                                 f'settings in it')
    section[key[-1]] = list(value) if isinstance(value, tuple) else value
    return result


def flat(data: Mapping[str, Any], above: tuple[str, ...] = ()) -> Iterator[tuple[tuple[str, ...], Any]]:
    """Each key that nested dictionaries set, as its parts, with what it is set to."""
    for name, value in data.items():
        if isinstance(value, Mapping):
            yield from flat(value, (*above, name))
        elif value is not None:
            yield (*above, name), value


def render(data: Mapping[str, Any], suffix: str) -> str:
    """
    Settings as a file with the given extension would have them written.

    This is the text that results from setting each key in turn, in a file that starts
    empty, so it is in the format that the program's own files are in. Where there is no
    editor for the extension, each key is on a line of its own (``server.port = 8080``).
    """
    editor = editors.get(suffix.lower())
    if editor is None:
        return ''.join(f'{".".join(key)} = {toml_value(value)}\n' for key, value in flat(data))
    text = ''
    for key, value in flat(data):
        text = editor(text, key, value)
    return text


def exactly(data: Mapping[str, Any]) -> str:
    """Text that is the same for two dictionaries only if they hold the same (1 is not true)."""
    return json.dumps(data, sort_keys=True, default=repr)


def update(path: str | os.PathLike[str], key: str, value: Any) -> None:
    """
    Set one key of a configuration file (``server.port``), and leave the rest as it is.

    The value is true or false, a number, text, or a list of those. A file that is not
    there is created, though not the directory it is in. Nothing is written if the key
    already has the value.

    The new text is read back before it replaces the file, and it does so in one step, so
    the file is never left half written or with anything else in it changed. Raises
    `~cmdkit.config.ConfigurationError`, with the path in the message, if the file
    cannot be read as it is, if there is no editor for its extension, or if the key
    cannot be set without changing something else.
    """
    path = Path(path).expanduser()
    label = shown(path)
    target = path.resolve() if path.is_symlink() else path  # What a link names is replaced
    suffix = target.suffix.lower()
    if suffix not in editors or suffix not in loaders:
        known = ', '.join(sorted(set(editors) & set(loaders)))
        raise ConfigurationError(f'{label}: no way to change {suffix or "this kind of"} files '
                                 f'(there are editors for {known})')
    there = target.is_file()
    before = load(target) if there else {}
    after = put(before, key.split('.'), value, label)
    if exactly(after) == exactly(before):
        return
    partial = target.with_name(f'.{target.stem}.{os.getpid()}{target.suffix}')
    try:
        text = ''
        if there:
            with open(target, encoding='utf-8', newline='') as stream:
                text = stream.read()
        try:
            changed = editors[suffix](text, key.split('.'), value)
        except (ValueError, LookupError) as exc:
            raise ConfigurationError(f'{label}: {key} cannot be set here: the file is written '
                                     f'in a way that has to be edited by hand ({exc})') from None
        with open(partial, 'w', encoding='utf-8', newline='') as stream:
            stream.write(changed)
        try:
            result = load(partial)
        except ConfigurationError:
            result = None
        if result is None or exactly(result) != exactly(after):
            raise ConfigurationError(f'{label}: {key} cannot be set here without changing '
                                     f'something else: the file has to be edited by hand')
        if there:
            shutil.copymode(target, partial)
        os.replace(partial, target)
    except OSError as exc:
        raise ConfigurationError(f'{label}: {exc.strerror or exc}') from None
    finally:
        partial.unlink(missing_ok=True)
