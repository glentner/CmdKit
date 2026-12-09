# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Changing a configuration file: one setting at a time, with the rest left as it is written.

`update` sets one key of a file and keeps everything else: the comments, the order, the
spacing and the way each value is written::

    from cmdkit.edit import comment_out, remove, update

    update('~/.th/config.toml', 'server.port', 8080)
    update('~/.th/config.toml', 'server.host', 'head-node', comment='The new one')

`remove` takes a key out of a file, `comment_out` turns it into a comment so that it is
kept but not used, and `comment` writes a note after it. Each of them works on a whole
section as well as on one setting::

    comment_out('~/.th/config.toml', 'server.tls')
    remove('~/.th/config.toml', 'logging.file')

A file is changed by the `Editor` for its extension, which is given the text of the file
and returns the new text. The editors for TOML and YAML find where the key is written, or
where it belongs, and change only that. They read enough of each format to find their way
and no more, so nothing is taken on trust: the new text is read with the loader for the
format, and the file is written only if the key is changed as it should be and nothing
else is different. A file written in a way that an editor cannot follow is left alone,
and the user is told to edit it by hand.

JSON has no comments and no choice of layout to keep, so a JSON file is written again
whole. Any other format needs an editor that does for its text what these do::

    editors['.ini'] = INIEditor()
"""


# standard libs
import json
import math
import os
import re
import shutil
from collections import UserDict
from collections.abc import Callable, Iterator, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from typing import Any, Final

# internal libs
from cmdkit.config import ConfigurationError, load, loaders, shown

# public interface
__all__ = ['Editor', 'Editors', 'JSONEditor', 'TOMLEditor', 'YAMLEditor', 'comment', 'comment_out',
           'drop', 'editors', 'put', 'remove', 'render', 'update']


class Editor:
    """
    What changes the text of a configuration file in one format.

    Each method is given the text of the file and the key as its parts
    (``('server', 'port')``), and returns the text with the change made. Raise
    `ValueError` for text that cannot be changed.

    A format has to be able to `set`. The rest is for it to take up or leave, and what it
    leaves is refused for the user with what the `NotImplementedError` says.
    """

    def set(self, text: str, key: Sequence[str], value: Any) -> str:
        """
        Set the key. The value is true or false, a number, text, or a list of those,
        and the text is empty for a file that is not there yet.
        """
        raise NotImplementedError('there is no way to set anything in a file of this kind')

    def remove(self, text: str, key: Sequence[str]) -> str:
        """Take the key out, with all that is in it if it is a section."""
        raise NotImplementedError('there is no way to take anything out of a file of this kind')

    def comment_out(self, text: str, key: Sequence[str]) -> str:
        """Turn the key into a comment, with all that is in it if it is a section."""
        raise NotImplementedError('there is no way to write a comment in a file of this kind')

    def comment(self, text: str, key: Sequence[str], note: str) -> str:
        """
        Write a note as a comment after the key, in place of the comment that is there.
        With no note, take that comment away.
        """
        raise NotImplementedError('there is no way to write a comment in a file of this kind')


class Editors(UserDict[str, Editor]):
    """The editor for each file extension. Add a format by adding its editor."""

    def __setitem__(self, suffix: str, editor: Editor) -> None:
        """Check the extension and the editor before keeping it."""
        if not isinstance(suffix, str) or not re.fullmatch(r'\.\w+', suffix):
            raise TypeError(f'an editor is kept under a file extension like .toml, not {suffix!r}')
        if not isinstance(editor, Editor):
            raise TypeError(f'the editor for {suffix} files has to be an Editor, not {editor!r}')
        super().__setitem__(suffix.lower(), editor)


def escaped(text: str) -> str:
    """Text in double quotes, as TOML, YAML and JSON all read it."""
    return json.dumps(text, ensure_ascii=False).replace('\x7f', '\\u007f')


def without(text: str, start: int, end: int) -> str:
    """Text with the lines from one place to another taken out, and no gap left for them."""
    above, below = text[:start], text[end:]
    if not above or re.search(r'(?:\A|\n)[ \t]*\r?\n\Z', above):
        below = re.sub(r'\A[ \t]*\r?\n', '', below)  # Not two blank lines where there was one
    if not below:
        above = re.sub(r'(?:\A|(?<=\n))(?:[ \t]*\r?\n)+\Z', '', above)
    return above + below


def one_line(note: str) -> str:
    """A note that can be written as a comment. Raises `ValueError` for one that cannot."""
    if not note.replace('\t', ' ').isprintable():
        raise ValueError('a comment is one line of text')
    return note


def commented(text: str, start: int, end: int) -> str:
    """Text with the lines from one place to another made comments, indented as the first is."""
    lines = text[start:end].splitlines(keepends=True)
    indent = len(lines[0]) - len(lines[0].lstrip(' \t'))
    for number, line in enumerate(lines):
        if line.strip():
            at = min(indent, len(line) - len(line.lstrip(' \t')))
            lines[number] = f'{line[:at]}# {line[at:]}'
    return text[:start] + ''.join(lines) + text[end:]


def noted(text: str, at: int, note: str) -> str:
    """Text with a comment at the end of a line, where at most a comment follows ``at``."""
    end = text.find('\n', at)
    end = len(text) if end < 0 else end
    if end > at and text[end - 1] == '\r':
        end -= 1
    after = re.fullmatch(r'([ \t]*)(#.*)?', text[at:end])
    if after is None:
        raise ValueError('more than a comment follows it on the line')
    space = after[1] if after[2] else '  '
    return text[:at] + (f'{space}# {one_line(note)}' if note else '') + text[end:]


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
    start: int = 0  # Where the header starts,
    head: int = 0   # and where it ends: after the bracket that closes it


@dataclass
class Entry:
    """A key of a TOML file: where its value starts and ends, and the table it is in."""

    path: tuple[str, ...]
    start: int
    end: int
    key: int = 0                # Where the key is written
    table: Table | None = None  # None for a key inside an inline table
    inline: bool = False        # Whether the value is an inline table,
    last: int | None = None     # and then where the last thing in it ends (None if empty)


class Scan:
    """
    Where each table and key of a TOML file is written.

    The file is one that `tomllib` has read, so it is known to be right and nothing is
    checked. What belongs to an array of tables is left out, because a key cannot say
    which of them it means: such a table is only among the ``headers``.
    """

    def __init__(self, text: str) -> None:
        """Read the text from start to end."""
        self.text = text
        self.root = Table((), 0)
        self.tables: list[Table] = [self.root]
        self.headers: list[Table] = []
        self.entries: list[Entry] = []
        arrays: set[tuple[str, ...]] = set()
        current, hidden, at = self.root, False, 0
        while at < len(text):
            if text[at] in ' \t\r\n':
                at += 1
            elif text[at] == '#':
                at = self.line(at)
            elif text[at] == '[':
                start, several = at, text.startswith('[[', at)
                path, at = self.key(at + 1 + several)
                head = text.index(']', at) + 1 + several
                at = self.line(head)
                if several:
                    arrays.add(path)
                hidden = any(path[:size] in arrays for size in range(1, len(path) + 1))
                current = Table(path, at, start, head)
                self.headers.append(current)
                if not hidden:
                    self.tables.append(current)
            else:
                start = at
                name, at = self.key(at)
                inside: list[Entry] = []
                entry = self.value(self.blank(text.index('=', at) + 1), current.path + name, inside)
                entry.key, entry.table = start, current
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

    def above(self, at: int) -> int:
        """Where the line that this is on starts."""
        return self.text.rfind('\n', 0, at) + 1

    def lines(self, path: tuple[str, ...]) -> list[tuple[int, int]]:
        """The lines that a key is written on, with all that is in it if it is a table."""
        size = len(path)
        found = [(self.above(table.start), self.comments(table.end))
                 for table in self.headers if table.path[:size] == path]
        found += [(self.above(entry.key), self.line(entry.end))
                  for entry in self.entries if entry.table is not None and entry.path[:size] == path]
        joined: list[tuple[int, int]] = []
        for start, end in sorted(found):
            if joined and start <= joined[-1][1]:
                joined[-1] = joined[-1][0], max(end, joined[-1][1])
            else:
                joined.append((start, end))
        return joined

    def members(self, path: tuple[str, ...]) -> list[tuple[int, int]]:
        """Where a key is written inside braces, other than on the `lines` that it has."""
        lines = self.lines(path)
        found = [entry for entry in self.entries
                 if entry.table is None and entry.path[:len(path)] == path
                 and not any(start <= entry.key < end for start, end in lines)]
        places: list[tuple[int, int]] = []
        for entry in found:
            if any(other.key <= entry.key and entry.end <= other.end for other in found
                   if other is not entry):
                continue  # In a table that is itself inside the key
            start, after = entry.key, self.gap(entry.end)
            while self.text[start - 1] in ' \t\r\n':
                start -= 1
            if self.text[after] == ',':  # With the comma that follows it,
                places.append((entry.key, self.gap(after + 1)))
            elif self.text[start - 1] == ',':  # or else the one before it
                places.append((start - 1, entry.end))
            else:
                places.append((start, after))
        return places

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
                start = end
                name, end = self.key(end)
                member = self.value(self.blank(text.index('=', end) + 1), path + name, inside)
                member.key = start
                inside.append(member)
                last = member.end
                end = self.gap(last)
                if text[end] == ',':
                    end = self.gap(end + 1)
            return Entry(path, at, end + 1, inline=True, last=last)
        if (word := WORD.match(text, at)) is not None:
            return Entry(path, at, word.end())
        raise ValueError(f'no value at {at}')


class TOMLEditor(Editor):
    """
    Changes to a TOML file.

    A key that is set and is there has its value replaced where it is. One that is not
    is added to its table, at the end; and if the table is not there either, the table
    is added after the last one beside it (``[logging.file]`` after ``[logging]``).

    A key that is removed or made a comment goes with the comment on its own line, and
    not with those on the lines above it. A table goes with every table in it, with
    what is between its header and its last key, and with the comments right after that.
    """

    def set(self, text: str, key: Sequence[str], value: Any) -> str:
        """Set a key."""
        path, written = tuple(key), toml_value(value)
        newline = '\r\n' if '\r\n' in text else '\n'
        scan = Scan(text)

        def insert(at: int, lines: str, table: bool = False) -> str:
            above, below = text[:at], text[at:]
            if above and not above.endswith('\n'):
                above += newline
            if table and above and not above.endswith(('\n\n', '\n\r\n')):
                above += newline
            if below[:1] not in ('', '\r', '\n') and (table or below[:1] == '[' or not above):
                lines += newline  # A blank line before the table that is next, or the comment on it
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

    def remove(self, text: str, key: Sequence[str]) -> str:
        """Take a key out, or a table."""
        scan = Scan(text)
        lines, members = scan.lines(tuple(key)), scan.members(tuple(key))
        if not lines and not members:
            raise ValueError(f'{toml_key(key)} is not written where it can be found')
        for start, end in sorted(lines + members, reverse=True):
            text = without(text, start, end) if (start, end) in lines else text[:start] + text[end:]
        return text

    def comment_out(self, text: str, key: Sequence[str]) -> str:
        """Make a key a comment, or a table."""
        scan = Scan(text)
        lines = scan.lines(tuple(key))
        if scan.members(tuple(key)):
            raise ValueError(f'{toml_key(key)} is written inside braces, on a line with other things')
        if not lines:
            raise ValueError(f'{toml_key(key)} is not written where it can be found')
        for start, end in reversed(lines):
            text = commented(text, start, end)
        return text

    def comment(self, text: str, key: Sequence[str], note: str) -> str:
        """Write a note after a key, or after the header of a table."""
        scan, path = Scan(text), tuple(key)
        for entry in scan.entries:
            if entry.path == path and entry.table is not None:
                return noted(text, entry.end, note)
        for table in scan.tables[1:]:
            if table.path == path:
                return noted(text, table.head, note)
        raise ValueError(f'{toml_key(key)} is not written on a line of its own')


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
    """
    What is written after a key in a YAML file: the value, and the comment after it with
    the space that sets it apart.
    """
    quote = ''
    for at, char in enumerate(rest):
        if quote:
            quote = '' if char == quote and rest[at - 1] != '\\' else quote
        elif char in '"\'' and (at == 0 or rest[at - 1] in ' \t[{,'):
            quote = char
        elif char == '#' and (at == 0 or rest[at - 1] in ' \t'):
            value = rest[:at].rstrip()
            return value, rest[len(value):] if value else f' {rest}'
    return rest.rstrip(), ''


class Walk:
    """
    The way to a key of a YAML file, as far as it goes, by how the lines are indented.

    The parts of the key that are not there are the ``rest``. The last part that is
    there is ``found``, as the number of its line and what is written on it (None if
    there is no such part), and what it holds is the lines from ``start`` to ``stop``.
    """

    def __init__(self, text: str, key: Sequence[str]) -> None:
        """Follow the key into the text."""
        self.newline = '\r\n' if '\r\n' in text else '\n'
        self.lines = lines = text.splitlines(keepends=True)
        self.start, self.stop, self.indent, self.step = 0, len(lines), -1, 2
        self.found: tuple[int, re.Match[str]] | None = None
        self.rest = list(key)
        while self.rest:
            marks = ('---', '%') if self.indent < 0 else ()
            inside = [index for index in range(self.start, self.stop) if self.meant(lines[index])
                      and not lines[index].startswith(marks)]
            below = self.depth(lines[inside[0]]) if inside else None
            found = None
            for index in inside:
                entry = YAML_ENTRY.fullmatch(lines[index].rstrip('\r\n'))
                if entry and self.depth(lines[index]) == below and yaml_name(entry['key']) == self.rest[0]:
                    found = index, entry
            if found is None or below is None:
                break
            index, entry = found
            value, _ = apart(entry['rest'] or '')
            end = self.within(index + 1, self.stop, below, bare=not value)
            self.step = below - self.indent if self.indent >= 0 else self.step
            self.start, self.stop, self.indent, self.found = index + 1, end, below, found
            self.rest.pop(0)

    @staticmethod
    def meant(line: str) -> bool:
        """Whether a line says something: it is not blank, and not a comment."""
        return bool(line.strip()) and not line.lstrip().startswith('#')

    @staticmethod
    def depth(line: str) -> int:
        """How far a line is indented."""
        return len(line) - len(line.lstrip(' '))

    @staticmethod
    def item(line: str) -> bool:
        """Whether a line is an item of a list."""
        return line.strip() == '-' or line.lstrip().startswith('- ')

    def within(self, start: int, stop: int, indent: int, bare: bool) -> int:
        """Where the value of the key on the line before ``start`` ends."""
        end = start
        for index in range(start, stop):
            line = self.lines[index]
            deeper = self.depth(line) > indent or (bare and self.depth(line) == indent and self.item(line))
            if self.meant(line) and not deeper:
                break
            if self.meant(line):
                end = index + 1
        return end

    def line(self) -> tuple[int, re.Match[str]]:
        """The line that the key is on, as its number and what is written on it."""
        if self.rest or self.found is None:
            raise ValueError('it is not written where it can be found')
        return self.found

    def last(self) -> int:
        """Where what the key holds ends, with the comments after it that are indented as it is."""
        stop = self.stop
        while stop < len(self.lines) and self.lines[stop].lstrip().startswith('#') \
                and self.depth(self.lines[stop]) > self.indent:
            stop += 1
        return stop

    def place(self) -> tuple[int, int]:
        """Where the key starts and ends in the text, with all that it holds."""
        index, _ = self.line()
        return sum(map(len, self.lines[:index])), sum(map(len, self.lines[:self.last()]))


class YAMLEditor(Editor):
    """
    Changes to a YAML file.

    A key that is set and is there has its value replaced where it is, and a list that
    is written with an item on each line stays that way. One that is not there is added
    at the end of its section, with the sections above it if those are missing too.

    A key that is removed or made a comment goes with the comment on its own line, and
    with all the lines that are indented under it, but not with comments on the lines
    above it.
    """

    def set(self, text: str, key: Sequence[str], value: Any) -> str:
        """Set a key."""
        walk = Walk(text, key)
        lines, newline = walk.lines, walk.newline
        if not walk.rest and walk.found is not None:
            index, entry = walk.found
            value_text, comment = apart(entry['rest'] or '')
            head = f'{entry["indent"]}{entry["key"]}:'
            first = next((line for line in lines[index + 1:walk.stop] if walk.meant(line)), '')
            if isinstance(value, list | tuple) and value and not value_text and walk.item(first):
                pad = ' ' * walk.depth(first)  # A list that has a line for each item keeps them
                lines[index:walk.stop] = [f'{head}{comment}{newline}',
                                          *(f'{pad}- {yaml_value(each)}{newline}' for each in value)]
            else:
                lines[index:walk.stop] = [f'{head} {yaml_value(value)}{comment}{newline}']
            return ''.join(lines)
        # What is left of the key is not there: it goes at the end of the section that is
        indent, step = walk.indent, walk.step
        inside = [index for index in range(walk.start, walk.stop) if walk.meant(lines[index])]
        if walk.found is not None and not inside:
            index, entry = walk.found
            value_text, comment = apart(entry['rest'] or '')
            if value_text not in YAML_EMPTY:
                raise ValueError(f'{yaml_name(entry["key"])} is not a section')
            if value_text:
                lines[index] = f'{entry["indent"]}{entry["key"]}:{comment}{newline}'
        at = inside[-1] + 1 if inside else walk.last() if walk.found is not None else len(lines)
        pad = walk.depth(lines[inside[0]]) if inside else indent + step if walk.found is not None else 0
        step = pad - indent if inside and walk.found is not None else step  # As the file indents
        if at > 0 and not lines[at - 1].endswith('\n'):
            lines[at - 1] += newline
        added = [f'{" " * (pad + step * level)}{yaml_text(name)}:' for level, name in enumerate(walk.rest)]
        added[-1] += f' {yaml_value(value)}'
        lines[at:at] = [f'{line}{newline}' for line in added]
        return ''.join(lines)

    def remove(self, text: str, key: Sequence[str]) -> str:
        """Take a key out, or a section."""
        return without(text, *Walk(text, key).place())

    def comment_out(self, text: str, key: Sequence[str]) -> str:
        """Make a key a comment, or a section."""
        return commented(text, *Walk(text, key).place())

    def comment(self, text: str, key: Sequence[str], note: str) -> str:
        """Write a note after a key, or after the name of a section."""
        walk = Walk(text, key)
        (start, _), (index, entry) = walk.place(), walk.line()
        _, comment = apart(entry['rest'] or '')
        line = walk.lines[index].rstrip()
        return noted(text, start + len(line[:len(line) - len(comment)].rstrip()), note)


# ------------------------------------------------------------------------------------ JSON


class JSONEditor(Editor):
    """
    Changes to a JSON file. The file is written again, indented as it was.

    JSON has no comments, so nothing can be made a comment in such a file.
    """

    def set(self, text: str, key: Sequence[str], value: Any) -> str:
        """Set a key."""
        return self.written(text, put(json.loads(text) if text.strip() else {}, key, value))

    def remove(self, text: str, key: Sequence[str]) -> str:
        """Take a key out, or a section."""
        return self.written(text, drop(json.loads(text) if text.strip() else {}, key))

    def comment_out(self, text: str, key: Sequence[str]) -> str:
        """Refuse: there are no comments."""
        raise NotImplementedError('JSON has no comments')

    def comment(self, text: str, key: Sequence[str], note: str) -> str:
        """Refuse: there are no comments."""
        raise NotImplementedError('JSON has no comments')

    @staticmethod
    def written(text: str, data: Mapping[str, Any]) -> str:
        """The file with something else in it, indented as the text is."""
        indent = re.search(r'\n([ \t]+)"', text)
        return json.dumps(data, indent=indent[1] if indent else 4, ensure_ascii=False) + '\n'


editors: Final[Editors] = Editors({
    '.toml': TOMLEditor(), '.json': JSONEditor(), '.yaml': YAMLEditor(), '.yml': YAMLEditor(),
})
"""
The editor for each file extension: ``.toml``, ``.json``, ``.yaml`` and ``.yml`` to begin
with. Add or replace one with ``editors['.ext'] = SomeEditor()``.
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


def drop(data: Mapping[str, Any], key: Sequence[str], label: str = '') -> dict[str, Any]:
    """
    A copy of nested dictionaries with one key taken out (the key as its parts), and all
    that is in it if it is a section.

    Raises `~cmdkit.config.ConfigurationError` if the key is not there. The label is
    where the dictionaries are from, for the message.
    """
    result = deepcopy(dict(data))
    section: Any = result
    for part in key[:-1]:
        section = section.get(part) if isinstance(section, dict) else None
    if not isinstance(section, dict) or key[-1] not in section:
        raise ConfigurationError(f'{f"{label}: " if label else ""}{".".join(key)} is not set')
    del section[key[-1]]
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
        text = editor.set(text, key, value)
    return text


def exactly(data: Mapping[str, Any]) -> str:
    """Text that is the same for two dictionaries only if they hold the same (1 is not true)."""
    return json.dumps(data, sort_keys=True, default=repr)


def filled(data: Mapping[str, Any]) -> dict[str, Any]:
    """Nested dictionaries without the sections that have nothing in them."""
    found: dict[str, Any] = {}
    for name, value in data.items():
        member = filled(value) if isinstance(value, Mapping) else value
        if member is not None and member != {}:
            found[name] = member
    return found


def change(path: str | os.PathLike[str], key: str, done: str,
           wanted: Callable[[dict[str, Any], str], dict[str, Any]],
           edit: Callable[[Editor, str, bool], str], *, sections: bool = True) -> None:
    """
    Change one key of a configuration file, and nothing else in it.

    What the file should hold afterwards is what ``wanted`` makes of what it holds now
    (and of the label for the file, for a message). The text is changed by ``edit``,
    which is given the editor for the file, the text, and whether the two differ. The
    new text is read back, and replaces the file in one step, only if it holds what is
    wanted; a section with nothing in it counts for nothing unless ``sections`` is true.
    ``done`` is what was to be done to the key, for a message.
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
    after = wanted(before, label)
    same = exactly if sections else (lambda data: exactly(filled(data)))
    partial = target.with_name(f'.{target.stem}.{os.getpid()}{target.suffix}')
    try:
        text = ''
        if there:
            with open(target, encoding='utf-8', newline='') as stream:
                text = stream.read()
        differs = exactly(after) != exactly(before)
        try:
            changed = edit(editors[suffix], text, differs)
        except NotImplementedError as exc:
            raise ConfigurationError(f'{label}: {key} cannot be {done} here: {exc}') from None
        except (ValueError, LookupError) as exc:
            raise ConfigurationError(f'{label}: {key} cannot be {done} here: the file is written '
                                     f'in a way that has to be edited by hand ({exc})') from None
        if changed == text and not differs:
            return
        with open(partial, 'w', encoding='utf-8', newline='') as stream:
            stream.write(changed)
        try:
            result = load(partial)
        except ConfigurationError:
            result = None
        if result is None or same(result) != same(after):
            raise ConfigurationError(f'{label}: {key} cannot be {done} here without changing '
                                     f'something else: the file has to be edited by hand')
        if there:
            shutil.copymode(target, partial)
        os.replace(partial, target)
    except OSError as exc:
        raise ConfigurationError(f'{label}: {exc.strerror or exc}') from None
    finally:
        partial.unlink(missing_ok=True)


def update(path: str | os.PathLike[str], key: str, value: Any, *, comment: str | None = None) -> None:
    """
    Set one key of a configuration file (``server.port``), and leave the rest as it is.

    The value is true or false, a number, text, or a list of those. A file that is not
    there is created, though not the directory it is in. Nothing is written if the key
    already has the value.

    With a comment, that is written after the value as a note
    (``port = 8080  # Some note``) in place of the comment that is there, or with ``''``
    that comment is taken away.

    The new text is read back before it replaces the file, and it does so in one step, so
    the file is never left half written or with anything else in it changed. Raises
    `~cmdkit.config.ConfigurationError`, with the path in the message, if the file
    cannot be read as it is, if there is no editor for its extension, or if the key
    cannot be set without changing something else. Raises `ValueError` for a comment
    that is not one line of text.
    """
    parts, note = key.split('.'), None if comment is None else one_line(comment)

    def edit(editor: Editor, text: str, differs: bool) -> str:
        text = editor.set(text, parts, value) if differs else text
        return text if note is None else editor.comment(text, parts, note)

    change(path, key, 'set', lambda before, label: put(before, parts, value, label), edit)


def remove(path: str | os.PathLike[str], key: str) -> None:
    """
    Take one key out of a configuration file, and leave the rest as it is.

    A section is taken out with all that is in it. A comment on the same line goes too;
    comments on the lines above stay. Raises `~cmdkit.config.ConfigurationError` if the
    key is not set in the file, or for any reason that `update` does.
    """
    parts = key.split('.')
    change(path, key, 'removed', lambda before, label: drop(before, parts, label),
           lambda editor, text, _: editor.remove(text, parts), sections=False)


def comment_out(path: str | os.PathLike[str], key: str) -> None:
    """
    Make one key of a configuration file a comment, so it is kept but no longer set.

    Every line of the key starts with ``#`` afterwards, and those of a section with all
    that is in it. Raises `~cmdkit.config.ConfigurationError` if the key is not set in the
    file, if the file cannot have comments (JSON), or for any reason that `update` does.
    """
    parts = key.split('.')
    change(path, key, 'commented out', lambda before, label: drop(before, parts, label),
           lambda editor, text, _: editor.comment_out(text, parts), sections=False)


def comment(path: str | os.PathLike[str], key: str, note: str) -> None:
    """
    Write a note after one key of a configuration file, as a comment on the same line.

    The note takes the place of a comment that is there, and ``''`` takes that comment
    away. The key can be a section, if the file has a line that names it. Raises
    `~cmdkit.config.ConfigurationError` if the key is not set in the file, if the file
    cannot have comments (JSON), or for any reason that `update` does. Raises
    `ValueError` for a note that is not one line of text.
    """
    parts, note = key.split('.'), one_line(note)

    def wanted(before: dict[str, Any], label: str) -> dict[str, Any]:
        drop(before, parts, label)  # To refuse a key that is not there
        return before

    change(path, key, 'given a comment', wanted, lambda editor, text, _: editor.comment(text, parts, note))
