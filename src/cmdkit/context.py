# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Where a program keeps its files on each platform.

A program has three sites, and each site has a directory for data (``lib``), a directory
for logs (``log``) and a configuration file (``config``). For a program named ``MyApp``:

========  ======  ==========================================
Platform  Site    Configuration file
========  ======  ==========================================
Linux     system  ``/etc/myapp.toml``
Linux     user    ``~/.myapp/config.toml``
macOS     system  ``/Library/Preferences/MyApp/config.toml``
macOS     user    ``~/Library/Preferences/MyApp/config.toml``
Windows   system  ``%ProgramData%\\MyApp\\Config.toml``
Windows   user    ``%AppData%\\MyApp\\Config.toml``
========  ======  ==========================================

The local site is the directory ``.myapp`` where the program is run, or the directory
named by the ``MYAPP_SITE`` environment variable.
"""


# standard libs
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal, Self

# public interface
__all__ = ['Context', 'Site', 'is_admin']


NAME: Final[re.Pattern[str]] = re.compile(r'[A-Za-z0-9_-]+')


def is_admin(platform: str = sys.platform) -> bool:
    """Whether the process runs as root (on Windows, as an administrator)."""
    if platform == 'win32':
        import ctypes
        return getattr(ctypes, 'windll').shell32.IsUserAnAdmin() == 1  # noqa: B009
    return os.getuid() == 0


@dataclass(frozen=True)
class Site:
    """The paths a program uses at one site."""

    lib: Path
    """Directory for the data the program keeps."""

    log: Path
    """Directory for log files."""

    config: Path
    """The configuration file."""

    def create(self) -> None:
        """Create the `lib` and `log` directories if they are not there."""
        for directory in (self.lib, self.log):
            directory.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Context:
    """
    The system, user and local sites of a program (see `detect`).

    Nothing is created or read to make a context: call `Site.create` on the site that
    the program is about to write to.
    """

    name: str
    """The name of the program, as it appears in the paths."""

    system: Site
    """Shared by every user of the machine."""

    user: Site
    """Belongs to the user who runs the program."""

    local: Site
    """Belongs to the directory the program is run in (or the one the user names)."""

    default_site: Literal['system', 'user', 'local']
    """Which site the program should write to."""

    variable: str
    """The environment variable that names the local site."""

    @property
    def default(self) -> Site:
        """
        The site the program should write to.

        This is the local site if the user named one in the environment, otherwise the
        system site for root or an administrator, otherwise the user site.
        """
        return getattr(self, self.default_site)

    @property
    def config_files(self) -> tuple[Path, Path, Path]:
        """The configuration files in the order they are read: system, user, local."""
        return self.system.config, self.user.config, self.local.config

    @classmethod
    def detect(cls, name: str, *, config_format: str = 'toml',
               environ: Mapping[str, str] | None = None, variable: str | None = None,
               platform: str = sys.platform, home: Path | None = None,
               cwd: Path | None = None, admin: bool | None = None) -> Self:
        """
        The context of a program on this platform.

        The name is used as given on macOS and Windows and in lowercase elsewhere.
        ``config_format`` is the extension of the configuration files. ``variable`` is the
        environment variable that names the local site (default: the name in capitals,
        then ``_SITE``). The rest say what to detect for, in place of this process: the
        environment, the platform (as in `sys.platform`), the home and working
        directories, and whether the user is an administrator.
        """
        if not NAME.fullmatch(name):
            raise ValueError(f'{name!r} cannot name a program: use letters, digits, - and _')
        environ = os.environ if environ is None else environ
        home = Path.home() if home is None else home
        cwd = Path.cwd() if cwd is None else cwd
        lower = name.lower()
        variable = variable or f'{name.upper().replace("-", "_")}_SITE'
        chosen = environ.get(variable)
        root = Path(chosen).expanduser() if chosen else cwd / f'.{lower}'

        def plain(base: Path) -> Site:
            return Site(base / 'lib', base / 'log', base / f'config.{config_format}')

        def titled(base: Path) -> Site:
            return Site(base / 'Library', base / 'Logs', base / f'Config.{config_format}')

        def library(base: Path) -> Site:
            return Site(base / 'Library' / name, base / 'Library' / 'Logs' / name,
                        base / 'Library' / 'Preferences' / name / f'config.{config_format}')

        if platform == 'win32':
            shared = environ.get('ProgramData') or 'C:\\ProgramData'
            roaming = environ.get('AppData') or home / 'AppData' / 'Roaming'
            system, user = titled(Path(shared) / name), titled(Path(roaming) / name)
            local = titled(root)
        elif platform == 'darwin':
            system, user = library(Path('/')), library(home)
            local = Site(root / 'Library', root / 'Logs', root / f'config.{config_format}')
        else:
            system = Site(Path('/var/lib') / lower, Path('/var/log') / lower,
                          Path('/etc') / f'{lower}.{config_format}')
            user, local = plain(home / f'.{lower}'), plain(root)
        admin = is_admin(platform) if admin is None else admin
        default_site = 'local' if chosen else 'system' if admin else 'user'
        return cls(name, system, user, local, default_site, variable)
