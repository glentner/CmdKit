# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for the platform-specific paths of a program."""


# standard libs
from pathlib import Path
from typing import Final

# external libs
import pytest

# internal libs
from cmdkit.context import Context, Site, is_admin

HOME: Final[Path] = Path('/home/me')
CWD: Final[Path] = Path('/work')


def detect(name: str = 'MyApp', **given) -> Context:
    """The context of a program for a user who is not an administrator."""
    given = {'environ': {}, 'home': HOME, 'cwd': CWD, 'admin': False, **given}
    return Context.detect(name, **given)


def test_linux_paths() -> None:
    context = detect(platform='linux')
    assert context.system == Site(lib=Path('/var/lib/myapp'), log=Path('/var/log/myapp'),
                                  config=Path('/etc/myapp.toml'))
    assert context.user == Site(lib=HOME / '.myapp/lib', log=HOME / '.myapp/log',
                                config=HOME / '.myapp/config.toml')
    assert context.local == Site(lib=CWD / '.myapp/lib', log=CWD / '.myapp/log',
                                 config=CWD / '.myapp/config.toml')


def test_macos_paths() -> None:
    context = detect(platform='darwin')
    assert context.system == Site(lib=Path('/Library/MyApp'), log=Path('/Library/Logs/MyApp'),
                                  config=Path('/Library/Preferences/MyApp/config.toml'))
    assert context.user == Site(lib=HOME / 'Library/MyApp', log=HOME / 'Library/Logs/MyApp',
                                config=HOME / 'Library/Preferences/MyApp/config.toml')
    assert context.local == Site(lib=CWD / '.myapp/Library', log=CWD / '.myapp/Logs',
                                 config=CWD / '.myapp/config.toml')


def test_windows_paths() -> None:
    environ = {'ProgramData': 'C:/ProgramData', 'AppData': 'C:/Users/me/AppData/Roaming'}
    context = detect(platform='win32', environ=environ)
    shared, roaming = Path('C:/ProgramData/MyApp'), Path('C:/Users/me/AppData/Roaming/MyApp')
    assert context.system == Site(lib=shared / 'Library', log=shared / 'Logs',
                                  config=shared / 'Config.toml')
    assert context.user == Site(lib=roaming / 'Library', log=roaming / 'Logs',
                                config=roaming / 'Config.toml')
    assert context.local == Site(lib=CWD / '.myapp/Library', log=CWD / '.myapp/Logs',
                                 config=CWD / '.myapp/Config.toml')
    assert detect(platform='win32').user.lib == HOME / 'AppData/Roaming/MyApp/Library'


def test_any_other_platform_is_like_linux() -> None:
    assert detect(platform='freebsd14') == detect(platform='linux')


@pytest.mark.parametrize('platform', ['linux', 'darwin', 'win32'])
def test_config_format_is_the_extension(platform: str) -> None:
    context = detect(platform=platform, config_format='yaml')
    assert [path.suffix for path in context.config_files] == ['.yaml'] * 3


def test_config_files_are_in_the_order_read() -> None:
    context = detect(platform='linux')
    assert context.config_files == (Path('/etc/myapp.toml'), HOME / '.myapp/config.toml',
                                    CWD / '.myapp/config.toml')


def test_local_site_from_environment() -> None:
    context = detect(platform='linux', environ={'MYAPP_SITE': '/data/site'})
    assert context.local.config == Path('/data/site/config.toml')
    assert context.local.lib == Path('/data/site/lib')
    assert detect(platform='linux', environ={'MYAPP_SITE': ''}).local.lib == CWD / '.myapp/lib'
    assert detect('my-app', platform='linux',
                  environ={'MY_APP_SITE': '/data'}).local.lib == Path('/data/lib')
    context = detect(platform='linux', environ={'APP_SITE': '/data'}, variable='APP_SITE')
    assert context.local.lib == Path('/data/lib')
    assert context.variable == 'APP_SITE'
    assert detect('my-app').variable == 'MY_APP_SITE'


def test_default_site() -> None:
    assert detect(platform='linux').default_site == 'user'
    assert detect(platform='linux').default == detect(platform='linux').user
    assert detect(platform='linux', admin=True).default_site == 'system'
    named = detect(platform='linux', admin=True, environ={'MYAPP_SITE': '/data'})
    assert named.default_site == 'local'
    assert named.default.lib == Path('/data/lib')


def test_detect_for_this_process() -> None:
    context = Context.detect('MyApp', environ={})
    assert context.name == 'MyApp'
    assert context.default_site == ('system' if is_admin() else 'user')
    assert context.user.config.is_relative_to(Path.home())
    assert context.local.config.is_relative_to(Path.cwd())


@pytest.mark.parametrize('name', ['', 'my app', 'a/b', '../etc', 'app.py'])
def test_name_must_be_safe_in_a_path(name: str) -> None:
    with pytest.raises(ValueError, match='cannot name a program'):
        detect(name)


def test_site_create(tmp_path: Path) -> None:
    context = detect(platform='linux', environ={'MYAPP_SITE': str(tmp_path / 'site')})
    assert not context.local.lib.exists()
    context.local.create()
    context.local.create()
    assert context.local.lib.is_dir()
    assert context.local.log.is_dir()
    assert not context.local.config.exists()
