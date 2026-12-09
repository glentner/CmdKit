"""A program with commands, groups of options, and configuration."""

import sys
from pathlib import Path
from typing import Literal

from cmdkit import Application, ApplicationGroup, Options, action, argument, option, setting
from cmdkit.commands import ConfigCommand
from cmdkit.completion import completion_text


class Server(Options):
    """Server options."""

    @option('-H')
    def host(self, addr: str = 'localhost') -> str:
        """Hostname for server."""
        ...

    @option('-p')
    def port(self, num: int = 50_001) -> int:
        """
        Port number for server.

        Clients and the server must agree on the port.
        """
        if not 0 < num < 65_536:
            raise ValueError(f'{num} is not a port number')
        return num


class TLS(Options, section='server.tls'):
    """TLS options."""

    @option
    def tls_cert(self, path: Path | None = None) -> Path | None:
        """Path to TLS certificate file (default: <auto>)."""
        ...

    @option('--no-tls', excludes=(tls_cert,))
    def tls_enabled(self, enabled: bool = True) -> bool:
        """Disable TLS for queue interface (not recommended)."""
        ...


class Logging(Options):
    """Logging settings."""

    @setting
    def logging_file(self, path: Path | None = None) -> Path | None:
        """
        Path to a file that messages are added to (default: <stderr>).

        The file is created if it is not there.
        """
        ...


class ClientApp(Application, Server, TLS, Logging):
    """
    Launch client directly, run tasks in parallel.

    Tasks are pulled from the server in bundles and run locally.
    """

    name = 'client'

    @option('-N')
    def num_threads(self, num: int = 1) -> int:
        """
        Number of executor threads.

        Each thread runs one task at a time.
        """
        if num < 1:
            raise ValueError('must be at least 1')
        return num

    @option
    def level(self, name: Literal['debug', 'info', 'warning'] = 'info') -> str:
        """Lowest level of message to show."""
        ...

    @option('-t')
    def tag(self, *tag: str) -> tuple[str, ...]:
        """Tag to apply to every task."""
        return tag

    def run(self) -> None:
        print(f'{self.num_threads} threads, server {self.host}:{self.port}, '
              f'tls={self.tls_enabled}, level={self.level}, tags={list(self.tag)}')


class SubmitApp(Application, Server):
    """Submit tasks from a file."""

    name = 'submit'

    @argument
    def taskfile(self, file: Path = Path('-')) -> Path:
        """Path to input task file (default: <stdin>)."""
        ...

    def run(self) -> None:
        print(f'submit {self.taskfile} to {self.host}:{self.port}')


class HyperShell(ApplicationGroup):
    """Process shell commands over a distributed, asynchronous queue."""

    name = 'hs'
    config_files = ('hs.toml',)
    commands = (ClientApp, SubmitApp, ConfigCommand)

    @action('-v')
    def version(self) -> None:
        """Show the version and exit."""
        print('hs 3.0.0')

    @action
    def completions(self, shell: Literal['bash', 'zsh']) -> None:
        """Print the completion script for a shell and exit."""
        print(completion_text(type(self), shell), end='')


if __name__ == '__main__':
    sys.exit(HyperShell.main())
