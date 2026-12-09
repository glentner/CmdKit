"""A list of things to do: commands, shared options, settings and a database."""

import json
import sqlite3
import sys
from collections.abc import Generator
from contextlib import closing
from pathlib import Path
from typing import Final, Literal

from cmdkit import (
    Application,
    ApplicationGroup,
    ArgumentError,
    ConfigurationError,
    Options,
    action,
    argument,
    option,
    setting,
)
from cmdkit.app import schema
from cmdkit.completion import completion_text
from cmdkit.types import Date, JSONValue, KeyValue, Positive

TABLE: Final[str] = """
CREATE TABLE IF NOT EXISTS task (
    id INTEGER PRIMARY KEY, title TEXT, due TEXT, priority TEXT, tags TEXT, done INTEGER)
"""
PRIORITIES: Final[tuple[str, ...]] = ('high', 'normal', 'low')


class Store(Options):
    """Storage options."""

    @option('--db')
    def database(self, path: Path | None = None) -> Generator[sqlite3.Connection]:
        """Path to the database (default: todo.db where the program keeps its data)."""
        if path is None:
            site = self.context.default
            site.create()
            path = site.lib / 'todo.db'
        with closing(sqlite3.connect(path)) as connection:
            connection.execute(TABLE)
            yield connection
            connection.commit()  # Reached only when the command has succeeded


class Display(Options):
    """Display settings."""

    @setting
    def display_dates(self, style: str = '%Y-%m-%d') -> str:
        """How to write a day, in the notation of strftime."""
        if '%' not in style:
            raise ValueError(f'expected a format like %d %b %Y, not {style!r}')
        return style


class Add(Application, Store):
    """Add a task."""

    name = 'add'

    @argument
    def title(self, text: str) -> str:
        """What there is to do."""
        if not text.strip():
            raise ValueError('cannot be empty')
        return text.strip()

    @option('-d')
    def due(self, day: Date | None = None) -> Date | None:
        """Day the task is due, such as 2026-12-24, tomorrow or 'in 2 weeks'."""
        ...

    @option('-p')
    def priority(self, level: Literal['high', 'normal', 'low'] = 'normal') -> str:
        """How much the task matters."""
        ...

    @option('-t')
    def tag(self, *tag: KeyValue) -> dict[str, JSONValue]:
        """Tag to apply, as NAME or NAME=VALUE."""
        return dict(tag)

    def run(self) -> None:
        due = self.due.isoformat() if self.due else None
        added = self.database.execute(
            'INSERT INTO task (title, due, priority, tags, done) VALUES (?, ?, ?, ?, 0)',
            (self.title, due, self.priority, json.dumps(self.tag)))
        print(f'added {added.lastrowid}: {self.title}')


class Show(Application, Store, Display):
    """
    List tasks, the most important first.

    Tasks of the same priority are listed in the order they are due.
    """

    name = 'list'

    @option('-a')
    def all(self, enabled: bool = False) -> bool:
        """Include tasks that are done."""
        ...

    @option('-b')
    def before(self, day: Date | None = None) -> Date | None:
        """Only tasks that are due before this day."""
        ...

    @option('-t')
    def tag(self, *tag: KeyValue) -> dict[str, JSONValue]:
        """Only tasks with this tag, as NAME (any value) or NAME=VALUE."""
        return dict(tag)

    def run(self) -> None:
        tasks = self.database.execute('SELECT id, title, due, priority, tags, done FROM task')
        for number, title, due, priority, tags, done in sorted(
                tasks, key=lambda task: (PRIORITIES.index(task[3]), task[2] or '9999')):
            tags = json.loads(tags)
            if done and not self.all:
                continue
            if self.before and not (due and Date(due) < self.before):
                continue
            if any(name not in tags or value not in (None, tags[name])
                   for name, value in self.tag.items()):
                continue
            day = Date(due).strftime(self.display_dates) if due else '-'
            labels = ' '.join(name if value is None else f'{name}={value}'
                              for name, value in tags.items())
            print(f'{"x" if done else " "} {number:>3}  {priority:<6}  {day:<10}  {title}  '
                  f'{labels}'.rstrip())


class Done(Application, Store):
    """Mark tasks as done."""

    name = 'done'

    @argument
    def numbers(self, *numbers: Positive) -> tuple[Positive, ...]:
        """Numbers of the tasks, as shown by list."""
        if not numbers:
            raise ValueError('name at least one task')
        return numbers

    def run(self) -> None:
        for number in self.numbers:
            changed = self.database.execute('UPDATE task SET done = 1 WHERE id = ?', (number,))
            if not changed.rowcount:
                raise ArgumentError(f'there is no task {number}')
        print(f'done: {", ".join(map(str, self.numbers))}')


class ConfigCheck(Application):
    """Say whether the configuration files can be used."""

    name = 'check'

    def run(self) -> int:
        try:
            self.configuration.check(schema(Todo))
        except ConfigurationError as error:
            print(error)
            return 1
        print('nothing is wrong')
        return 0


class ConfigPath(Application):
    """Show where the configuration files are looked for, in the order they are read."""

    name = 'path'

    def run(self) -> None:
        for path in self.context.config_files:
            print(path)


class Config(ApplicationGroup):
    """Look at the configuration files."""

    name = 'config'
    config_checked = False  # These commands must run even when a file is wrong
    commands = (ConfigCheck, ConfigPath)


class Todo(ApplicationGroup):
    """Keep a list of things to do."""

    name = 'todo'
    commands = (Add, Show, Done, Config)

    @action('-V')
    def version(self) -> None:
        """Show the version and exit."""
        print('todo 1.0')

    @action
    def completions(self, shell: Literal['bash', 'zsh']) -> None:
        """Print the completion script for a shell and exit."""
        print(completion_text(type(self), shell), end='')


if __name__ == '__main__':
    sys.exit(Todo.main())
