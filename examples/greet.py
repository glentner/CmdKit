"""A first program: greet people by name."""

import sys

from cmdkit import Application, argument, option


class Greet(Application):
    """
    Greet people by name.

    Each name is greeted on a line of its own.
    """

    name = 'greet'

    @argument
    def names(self, *names: str) -> tuple[str, ...]:
        """Who to greet (default: world)."""
        return names or ('world',)

    @option('-g')
    def greeting(self, word: str = 'Hello') -> str:
        """Word to greet with."""
        ...

    @option('-n')
    def count(self, num: int = 1) -> int:
        """Number of times to greet each name."""
        if num < 1:
            raise ValueError('must be at least 1')
        return num

    @option('-s')
    def shout(self, enabled: bool = False) -> bool:
        """Greet in capital letters."""
        ...

    def run(self) -> None:
        for name in self.names:
            line = f'{self.greeting}, {name}!'
            for _ in range(self.count):
                print(line.upper() if self.shout else line)


if __name__ == '__main__':
    sys.exit(Greet.main())
