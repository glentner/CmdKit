"""Search log files: options whose values are times, sizes, pairs and open files."""

import sys
from collections.abc import Generator, Iterator
from itertools import islice
from pathlib import Path
from typing import Final, Literal, NamedTuple, TextIO

from cmdkit import Application, Options, argument, option
from cmdkit.types import ByteSize, DateTime, File, JSONValue, KeyValue, Positive

LEVELS: Final[tuple[str, ...]] = ('debug', 'info', 'warning', 'error')


class Message(NamedTuple):
    """One line of a log: a time, a level, and words, some of them NAME=VALUE fields."""

    time: DateTime
    level: str
    text: str
    fields: dict[str, JSONValue]

    @classmethod
    def read(cls, line: str) -> Message:
        time, level, *words = line.split()
        text = ' '.join(word for word in words if '=' not in word)
        fields = dict(KeyValue(word) for word in words if '=' in word)
        return cls(DateTime(time), level, text, fields)

    def __str__(self) -> str:
        fields = ' '.join(f'{name}={value}' for name, value in self.fields.items())
        return f'{self.time:%Y-%m-%d %H:%M:%S}  {self.level:<7}  {self.text}  {fields}'.rstrip()


class Filter(Options):
    """Filter options."""

    @option('-l')
    def level(self, name: Literal['debug', 'info', 'warning', 'error'] = 'info') -> int:
        """Lowest level of message to show."""
        return LEVELS.index(name)

    @option('-s')
    def since(self, when: DateTime | None = None) -> DateTime | None:
        """Only messages from this time on, such as 09:00, yesterday or '2 hours ago'."""
        ...

    @option('-u')
    def until(self, when: DateTime | None = None) -> DateTime | None:
        """Only messages before this time."""
        if when and self.since and when <= self.since:
            raise ValueError('must be later than --since')
        return when

    @option('-w')
    def where(self, *field: KeyValue) -> dict[str, JSONValue]:
        """Only messages with this field, as NAME=VALUE."""
        return dict(field)

    def passes(self, message: Message) -> bool:
        """Whether a message is one to show."""
        return (LEVELS.index(message.level) >= self.level
                and (self.since is None or message.time >= self.since)
                and (self.until is None or message.time < self.until)
                and all(message.fields.get(name) == value for name, value in self.where.items()))


class LogScan(Application, Filter):
    """
    Show the messages in log files that pass a filter.

    Each line of a log is a time, a level and a message. Words of the
    message that look like NAME=VALUE are its fields.
    """

    name = 'logscan'

    @argument
    def files(self, *files: File) -> tuple[File, ...]:
        """Log files to read."""
        if not files:
            raise ValueError('name at least one file')
        return files

    @option('-m')
    def max_size(self, size: ByteSize = ByteSize('10M')) -> ByteSize:
        """Leave out files larger than this."""
        ...

    @option('-n')
    def limit(self, num: Positive | None = None) -> Positive | None:
        """Stop after this many messages."""
        ...

    @option('-o')
    def output(self, path: Path = Path('-')) -> Generator[TextIO]:
        """Path to write to (default: <stdout>)."""
        if path == Path('-'):
            yield sys.stdout
        else:
            with open(path, 'w') as stream:
                yield stream

    def messages(self) -> Iterator[Message]:
        """The messages to show, from every file in turn."""
        for path in self.files:
            if path.stat().st_size > self.max_size:
                print(f'{self.prog}: left out {path}, which is larger than {self.max_size}',
                      file=sys.stderr)
                continue
            with open(path) as lines:
                yield from filter(self.passes, map(Message.read, lines))

    def run(self) -> None:
        for message in islice(self.messages(), self.limit):
            print(message, file=self.output)


if __name__ == '__main__':
    sys.exit(LogScan.main())
