"""Values that a configuration file keeps somewhere else: in a variable, or behind a command."""

import sys

from cmdkit import Application, Options, option, setting
from cmdkit.types import Host, Port


class Database(Options):
    """Database options."""

    @option('-H')
    def host(self, name: Host = Host('localhost')) -> Host:
        """Host of the database."""
        ...

    @option('-p')
    def port(self, num: Port = Port(5432)) -> Port:
        """Port of the database."""
        ...

    @option('-u')
    def user(self, name: str) -> str:
        """Name to sign in with."""
        ...

    @setting
    def database_password(self, text: str) -> str:
        """
        Password to sign in with.

        There is no flag for this, so that a password is never typed on a command line.
        """
        if len(text) < 12:
            raise ValueError('must be at least 12 characters')
        return text


class Connect(Application, Database):
    """Sign in to a database."""

    name = 'connect'
    config_files = ('connect.toml',)

    def run(self) -> None:
        hidden = '*' * len(self.database_password)
        print(f'{self.user}@{self.host}:{self.port} with password {hidden}')


if __name__ == '__main__':
    sys.exit(Connect.main())
