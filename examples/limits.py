"""A program whose options have the types in cmdkit.types."""

import sys

from cmdkit import Application, option
from cmdkit.types import (
    ByteSize,
    Cron,
    DateTime,
    Host,
    JSONValue,
    KeyValue,
    Port,
    Positive,
    TimeDelta,
)


class Limits(Application):
    """Show what was asked for."""

    name = 'limits'

    @option('-m')
    def memory(self, size: ByteSize = ByteSize('1G')) -> ByteSize:
        """Memory to allow."""
        ...

    @option('-w')
    def wait(self, time: TimeDelta = TimeDelta('5m')) -> TimeDelta:
        """How long to wait for work."""
        ...

    @option('-j')
    def jobs(self, num: Positive = Positive(1)) -> Positive:
        """Number of jobs to run at once."""
        ...

    @option
    def since(self, when: DateTime | None = None) -> DateTime | None:
        """Only work that was submitted after this time."""
        ...

    @option
    def every(self, schedule: Cron | None = None) -> Cron | None:
        """When to look for work again."""
        ...

    @option('-t')
    def tag(self, *tag: KeyValue) -> dict[str, JSONValue]:
        """Tag to apply, as KEY or KEY:VALUE."""
        return dict(tag)

    @option('-H')
    def host(self, name: Host = Host('localhost')) -> Host:
        """Host to report to, by name or address."""
        ...

    @option('-p')
    def port(self, num: Port = Port(8080)) -> Port:
        """Port to report to."""
        ...

    def run(self) -> None:
        print(f'memory  {int(self.memory)} bytes ({self.memory})')
        print(f'wait    {self.wait.total_seconds():g} seconds ({self.wait})')
        print(f'jobs    {self.jobs}')
        print(f'since   {self.since}')
        print(f'every   {self.every}')
        print(f'tags    {self.tag}')
        kind = 'a name' if self.host.address is None else f'an {type(self.host.address).__name__}'
        print(f'report  {self.host}:{self.port} ({kind})')


if __name__ == '__main__':
    sys.exit(Limits.main())
