"""A program whose options open files, and close them when it is done."""

import sys
from collections.abc import Generator
from pathlib import Path
from typing import TextIO

from cmdkit import Application, argument, option


class Number(Application):
    """Number the lines of a file."""

    name = 'number'

    @argument
    def source(self, path: Path = Path('-')) -> Generator[TextIO]:
        """Path to read from (default: <stdin>)."""
        if path == Path('-'):
            yield sys.stdin
        elif not path.is_file():
            raise ValueError(f'{path} is not a file')
        else:
            with open(path) as stream:
                yield stream

    @option('-o')
    def output(self, path: Path = Path('-')) -> Generator[TextIO]:
        """Path to write to (default: <stdout>)."""
        if path == Path('-'):
            yield sys.stdout
        else:
            with open(path, 'w') as stream:
                yield stream

    @option('-w')
    def width(self, num: int = 3) -> int:
        """Width of the line number."""
        if num < 1:
            raise ValueError('must be at least 1')
        return num

    def run(self) -> None:
        for number, line in enumerate(self.source, start=1):
            self.output.write(f'{number:>{self.width}}  {line}')


if __name__ == '__main__':
    sys.exit(Number.main())
