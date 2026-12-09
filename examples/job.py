"""Checks and conversions: on one option, between two, and across several."""

import sys

from cmdkit import Application, ArgumentError, action, option


class Job(Application):
    """Run a job."""

    name = 'job'

    @option('-m')
    def memory(self, size: str = '1GB') -> int:
        """Memory to allow, like 512MB or 4GB."""
        units = {'KB': 1, 'MB': 2, 'GB': 3}
        number, unit = size[:-2], size[-2:].upper()
        if unit not in units or not number.isdigit():
            raise ValueError(f'expected a size like 512MB, not {size!r}')
        return int(number) * 1024 ** units[unit]

    @option('-q')
    def quiet(self, enabled: bool = False) -> bool:
        """Show only warnings."""
        ...

    @option('-d', excludes=(quiet,))
    def debug(self, enabled: bool = False) -> bool:
        """Show debugging messages."""
        ...

    @property
    def level(self) -> str:
        """Lowest level of message to show, from the two switches."""
        return 'debug' if self.debug else 'warning' if self.quiet else 'info'

    @option('-r')
    def retries(self, num: int = 0) -> int:
        """Number of times to try again after a failure."""
        ...

    @option('-w')
    def wait(self, sec: float | None = None) -> float | None:
        """Seconds to wait before trying again."""
        ...

    @action('-V')
    def version(self) -> None:
        """Show the version and exit."""
        print('job 1.0')

    def check(self) -> None:
        super().check()
        if self.wait is not None and not self.retries:
            raise ArgumentError('--wait needs --retries')

    def run(self) -> None:
        print(f'memory={self.memory} level={self.level} retries={self.retries}')


if __name__ == '__main__':
    sys.exit(Job.main())
