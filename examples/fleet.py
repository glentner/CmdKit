"""A program whose configuration has sections with an entry under each name."""

import sys
from typing import Any

from cmdkit import Application, ApplicationGroup, Options, Section, setting
from cmdkit.commands import ConfigCommand


class Remote(Section):
    """A machine to run tasks on."""

    @setting
    def address(self, host: str) -> str:
        """Where to reach it."""
        ...

    @setting
    def port(self, num: int = 22) -> int:
        """Port to connect to."""
        if not 0 < num < 65_536:
            raise ValueError(f'{num} is not a port number')
        return num

    @setting
    def tags(self, *tags: str) -> tuple[str, ...]:
        """What it is good for."""
        return tags

    @setting
    def env(self, **variables: str) -> dict[str, str]:
        """Variables to set there."""
        return variables


class Machines(Options, section=''):
    """The machines."""

    @setting
    def remote(self, **remotes: Remote) -> dict[str, Remote]:
        """Each machine, under a name of its own."""
        return remotes

    @setting
    def alias(self, **names: str) -> dict[str, str]:
        """Other names for machines."""
        for alias, name in names.items():
            if name not in self.remote:
                raise ValueError(f'{alias} is for {name}, and there is no such machine')
        return names

    @setting
    def plugin(self, **anything: Any) -> dict[str, Any]:
        """Whatever each plugin wants."""
        return anything


class ListApp(Application, Machines):
    """List the machines."""

    name = 'list'

    def run(self) -> None:
        for name, remote in self.remote.items():
            also = [alias for alias, other in self.alias.items() if other == name]
            print(f'{name}: {remote.address} port {remote.port}', *remote.tags,
                  *(f'{key}={value}' for key, value in remote.env.items()),
                  *(f'(also {alias})' for alias in also))
        for name, plugin in self.plugin.items():
            print(f'plugin {name}: {plugin}')


class Fleet(ApplicationGroup):
    """Run tasks on a fleet of machines."""

    name = 'fleet'
    config_files = ('fleet.toml',)
    commands = (ListApp, ConfigCommand)


if __name__ == '__main__':
    sys.exit(Fleet.main())
