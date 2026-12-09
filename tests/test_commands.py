# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for the config command that a program can list among its own."""


# standard libs
import sys
from collections.abc import Callable, Generator
from functools import cached_property
from pathlib import Path
from typing import ClassVar, Final, Literal

# external libs
import pytest

# internal libs
from cmdkit.app import Application, ApplicationGroup
from cmdkit.commands import ConfigCommand, ConfigGet, ConfigWhich
from cmdkit.config import Configuration
from cmdkit.context import Context, Site
from cmdkit.options import Options, option, setting
from cmdkit.types import ByteSize

pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='paths are compared as written')

SAMPLE: Final[str] = '''\
# Settings of the demo

[server]
host = "head-node"   # not the default
# port = 8080
'''


class Server(Options):
    """Server options."""

    @option('-H')
    def host(self, addr: str = 'localhost') -> str:
        """Hostname of the server."""
        ...

    @option('-p')
    def port(self, num: int = 50_001) -> int:
        """Port of the server."""
        if num == 0:
            raise ValueError('0 is not a port')
        return num

    @option
    def secure(self, enabled: bool = False) -> bool:
        """Whether to encrypt."""
        ...

    @option
    def tag(self, *tags: str) -> tuple[str, ...]:
        """Tags to take tasks for."""
        return tags

    @setting
    def auth(self, key: str | None = None) -> str | None:
        """The key that clients must have."""
        ...

    @setting
    def timeout(self, seconds: float | None = None) -> float | None:
        """How long to wait."""
        ...


class Cache(Options, section='server.cache'):
    """Cache options."""

    @setting
    def cache_size(self, size: ByteSize = ByteSize('64MB')) -> ByteSize:
        """How much to keep."""
        ...

    @setting
    def cache_mode(self, mode: Literal['memory', 'disk'] = 'memory') -> str:
        """Where to keep it."""
        ...


class Client(Application, Server, Cache):
    """Run the client."""

    name = 'client'

    def run(self) -> None:
        print(self.host, self.port)


type Run = Callable[..., tuple[int, str, str]]


@pytest.fixture
def demo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Run:
    """Run the demo program in a home of its own: returns the status and what it printed."""

    def site(name: str) -> Site:
        base = tmp_path / name
        return Site(base / 'lib', base / 'log', base / 'config.toml')

    class Demo(ApplicationGroup):
        """A program with a config command."""

        name = 'demo'
        commands = (Client, ConfigCommand)
        config_defaults: ClassVar = {'server': {'cache': {'mode': 'disk'}}}

        @cached_property
        def context(self) -> Context:
            return Context('demo', site('system'), site('user'), site('local'), 'user', 'DEMO_SITE')

    def run(*argv: str, program: type[Application] = Demo, **environ: str) -> tuple[int, str, str]:
        status = program.main(argv, environ=environ)
        said = capsys.readouterr()
        return status, said.out, said.err

    return run


def test_the_command_has_four_commands(demo: Run) -> None:
    status, out, _ = demo('config', '--help')
    assert status == 0
    assert 'demo config [-h] <command> [<args>...]' in out
    for name in ('get ', 'set ', 'which ', 'edit '):
        assert f'\n  {name}' in out
    assert '\n  config ' in demo('--help')[1]
    assert demo('config')[0] == 2


def test_get_shows_what_the_program_would_use(demo: Run, tmp_path: Path) -> None:
    (tmp_path / 'user').mkdir()
    (tmp_path / 'user' / 'config.toml').write_text(SAMPLE)
    assert demo('config', 'get', DEMO_SERVER_PORT='9') == (0, (
        '[server]\nhost = "head-node"\nport = 9\nsecure = false\n\n'
        '[server.cache]\nsize = "64M"\nmode = "disk"\n'), '')
    assert demo('config', 'get', 'server.host') == (0, 'head-node\n', '')
    assert demo('config', 'get', 'server.port') == (0, '50001\n', '')
    assert demo('config', 'get', 'server.secure') == (0, 'false\n', '')
    assert demo('config', 'get', 'server.cache') == (0, '[server.cache]\nsize = "64M"\nmode = "disk"\n', '')
    assert demo('config', 'get', 'server.cache.size') == (0, '64M\n', '')
    assert demo('config', 'get', 'server.tag', DEMO_SERVER_TAG='a') == (0, 'a\n', '')


def test_get_from_one_place(demo: Run, tmp_path: Path) -> None:
    (tmp_path / 'user').mkdir()
    (tmp_path / 'user' / 'config.toml').write_text(SAMPLE)
    assert demo('config', 'get', '--user', DEMO_SERVER_PORT='9') == (0, '[server]\nhost = "head-node"\n', '')
    assert demo('config', 'get', '--user', 'server.host') == (0, 'head-node\n', '')
    assert demo('config', 'get', '--user', 'server.port') == (
        1, '', 'demo config get: error: server.port is not set\n')
    assert demo('config', 'get', '--default', 'server') == (0, (
        '[server]\nhost = "localhost"\nport = 50001\nsecure = false\n\n'
        '[server.cache]\nsize = "64M"\nmode = "disk"\n'), '')
    assert demo('config', 'get', '--system') == (
        66, '', f'demo config get: error: {tmp_path}/system/config.toml: no such file\n')
    status, _, err = demo('config', 'get', '--user', '--default')
    assert (status, err) == (2, 'demo config get: error: --default cannot be used with --user\n')
    assert demo('config', 'get', '--system', '--local')[0] == 2


def test_get_says_what_is_not_there(demo: Run) -> None:
    assert demo('config', 'get', 'server.auth') == (
        1, '', 'demo config get: error: server.auth is not set\n')
    assert demo('config', 'get', 'server.prot') == (
        2, '', 'demo config get: error: nothing is called server.prot (did you mean server.port?)\n')
    assert demo('config', 'get', 'server.host.name')[0] == 2


def test_get_leaves_a_command_alone_unless_told(demo: Run, tmp_path: Path) -> None:
    (tmp_path / 'user').mkdir()
    (tmp_path / 'user' / 'config.toml').write_text(
        '[server]\nauth_eval = "echo s3cret"\nhost_env = "WHERE"\n')
    assert demo('config', 'get', 'server') == (0, (
        '[server]\nport = 50001\nsecure = false\nauth_eval = "echo s3cret"\nhost_env = "WHERE"\n\n'
        '[server.cache]\nsize = "64M"\nmode = "disk"\n'), '')
    assert demo('config', 'get', 'server.auth_eval') == (0, 'echo s3cret\n', '')
    assert demo('config', 'get', 'server.auth') == (1, '', (
        'demo config get: error: server.auth is set as server.auth_eval: ask for that, or use '
        '--expand for the value it stands for\n'))
    assert demo('config', 'get', '-x', 'server.auth') == (0, 's3cret\n', '')
    assert demo('config', 'get', '--expand', 'server.host', WHERE='there') == (0, 'there\n', '')
    assert demo('config', 'get', '--user', '-x', 'server.auth') == (0, 's3cret\n', '')
    assert demo('config', 'get', '-x', 'server', WHERE='there')[1].startswith(
        '[server]\nhost = "there"\nport = 50001\nsecure = false\nauth = "s3cret"\n')
    assert demo('config', 'get', '-x') == (78, '', (
        f'demo config get: error: {tmp_path}/user/config.toml: server.host_env names WHERE, which '
        f'is not set in the environment\n'))


def test_set_changes_only_the_setting(demo: Run, tmp_path: Path) -> None:
    path = tmp_path / 'user' / 'config.toml'
    path.parent.mkdir()
    path.write_text(SAMPLE)
    assert demo('config', 'set', 'server.port', '9000') == (0, '', '')
    assert demo('config', 'set', 'server.host', 'other') == (0, '', '')
    assert demo('config', 'set', 'server.cache.size', '1GB') == (0, '', '')
    assert path.read_text() == (
        '# Settings of the demo\n\n[server]\nhost = "other"   # not the default\n# port = 8080\n'
        'port = 9000\n\n[server.cache]\nsize = "1GB"\n')
    assert demo('client') == (0, 'other 9000\n', '')


def test_set_creates_the_file_and_where_it_goes(demo: Run, tmp_path: Path) -> None:
    assert demo('config', 'set', 'server.port', '9000') == (0, '', '')
    assert (tmp_path / 'user' / 'config.toml').read_text() == '[server]\nport = 9000\n'
    assert demo('config', 'set', '--system', 'server.port', '1') == (0, '', (
        f'demo config set: note: {tmp_path}/user/config.toml sets server.port too, and is used in '
        f'place of what is in {tmp_path}/system/config.toml\n'))
    assert (tmp_path / 'system' / 'config.toml').read_text() == '[server]\nport = 1\n'
    assert demo('config', 'set', '--local', 'server.port', '2', DEMO_SERVER_PORT='3') == (0, '', (
        f'demo config set: note: DEMO_SERVER_PORT is set in the environment, and is used in '
        f'place of what is in {tmp_path}/local/config.toml\n'))
    assert demo('config', 'get', 'server.port') == (0, '2\n', '')


def test_set_writes_each_kind_of_value(demo: Run, tmp_path: Path) -> None:
    for key, *values in [('server.port', '-5'), ('server.secure', 'yes'), ('server.timeout', '30'),
                         ('server.tag', 'a', 'b c'), ('server.cache.size', '2048'),
                         ('server.cache.mode', 'disk'), ('server.host_env', 'WHERE'),
                         ('server.auth_eval', 'pass show demo')]:
        assert demo('config', 'set', '--', key, *values) == (0, '', '')
    assert (tmp_path / 'user' / 'config.toml').read_text() == (
        '[server]\nport = -5\nsecure = true\ntimeout = 30.0\ntag = ["a", "b c"]\n'
        'host_env = "WHERE"\nauth_eval = "pass show demo"\n\n'
        '[server.cache]\nsize = 2048\nmode = "disk"\n')
    assert demo('config', 'set', 'server.tag', 'only')[0] == 0
    assert 'tag = ["only"]' in (tmp_path / 'user' / 'config.toml').read_text()


@pytest.mark.parametrize(('argv', 'status', 'message'), [
    (['server.port', 'many'], 2, "server.port: expected a whole number, not 'many'"),
    (['server.port', '0'], 2, 'server.port: 0 is not a port'),
    (['server.cache.mode', 'tape'], 2, "server.cache.mode: expected one of memory, disk, not 'tape'"),
    (['server.cache.size', 'big'], 2, 'server.cache.size: '),
    (['server.port', '1', '2'], 2, 'server.port takes one value, not 2'),
    (['server.auth_eval', 'a', 'b'], 2, 'server.auth_eval takes one value, not 2'),
    (['server.prot', '1'], 2, 'nothing is called server.prot (did you mean server.port?)'),
    (['server.port'], 2, 'VALUE is required'),
    ([], 2, 'KEY is required'),
    (['server', '1'], 2, 'nothing is called server'),
])
def test_set_refuses_what_the_program_would(demo: Run, tmp_path: Path, argv: list[str],
                                            status: int, message: str) -> None:
    found, out, err = demo('config', 'set', *argv)
    assert (found, out) == (status, '')
    assert err.startswith(f'demo config set: error: {message}')
    assert not (tmp_path / 'user').exists()


def test_set_does_not_open_what_an_option_opens(tmp_path: Path) -> None:
    opened: list[str] = []

    class Store(Options):
        """Where things are kept."""

        @option
        def path(self, path: str = 'store.db') -> Generator[str]:
            """The file to keep things in."""
            opened.append(path)
            yield path

        @option
        def limit(self, count: int = 10) -> int:
            """How many to keep (no more than there is room for)."""
            if count > len(self.path):
                raise ValueError('no room')
            return count

    class Keep(Application, Store):
        """Keep something."""

        name = 'keep'

        def run(self) -> None:
            pass

    class Main(ApplicationGroup):
        """A program that keeps things."""

        name = 'main'
        commands = (Keep, ConfigCommand)
        config_files = (tmp_path / 'main.toml',)

    assert Main.main(['config', 'set', 'store.path', 'other.db'], environ={}) == 0
    assert Main.main(['config', 'set', 'store.limit', '5'], environ={}) == 0
    assert (tmp_path / 'main.toml').read_text() == '[store]\npath = "other.db"\nlimit = 5\n'
    assert opened == ['other.db']  # For the limit to be checked, and closed again


def test_set_keeps_a_setting_under_one_name(demo: Run, tmp_path: Path) -> None:
    assert demo('config', 'set', 'server.auth_eval', 'pass show demo')[0] == 0
    assert demo('config', 'set', 'server.auth', 'key') == (78, '', (
        f'demo config set: error: {tmp_path}/user/config.toml: server.auth_eval is set, and '
        f'server.auth cannot be set with it - take it out first\n'))
    assert demo('config', 'set', 'server.auth_env', 'KEY')[0] == 78
    assert demo('config', 'set', 'server.auth_eval', 'pass show other') == (0, '', '')


def test_set_takes_a_setting_out(demo: Run, tmp_path: Path) -> None:
    path = tmp_path / 'user' / 'config.toml'
    path.parent.mkdir()
    path.write_text(SAMPLE + 'secure = true\n\n[server.cache]\nsize = "1G"\nmode = "disk"\n')
    assert demo('config', 'set', 'server.secure', '--remove') == (0, '', '')
    assert demo('config', 'set', 'server.cache', '--remove') == (0, '', '')
    assert path.read_text() == SAMPLE
    assert demo('config', 'set', 'server.host', '--remove') == (0, '', '')
    assert path.read_text() == '# Settings of the demo\n\n[server]\n# port = 8080\n'
    assert demo('config', 'set', 'server', '--remove') == (0, '', '')
    assert path.read_text() == '# Settings of the demo\n'
    assert demo('config', 'set', 'server.host', '--remove') == (
        1, '', f'demo config set: error: server.host is not set in {path}\n')
    assert demo('config', 'set', 'server.host', '--remove', '--local') == (
        1, '', f'demo config set: error: server.host is not set in {tmp_path}/local/config.toml\n')
    assert not (tmp_path / 'local').exists()


def test_set_makes_a_setting_a_comment(demo: Run, tmp_path: Path) -> None:
    path = tmp_path / 'user' / 'config.toml'
    path.parent.mkdir()
    path.write_text(SAMPLE + 'auth_env = "DEMO_KEY"\n\n[server.cache]\nsize = "1G"\n\n# why\nmode = "disk"\n')
    assert demo('config', 'set', 'server.cache', '--comment-out') == (0, '', '')
    assert demo('config', 'set', 'server.host', '--comment-out') == (0, '', '')
    assert path.read_text() == (
        '# Settings of the demo\n\n[server]\n# host = "head-node"   # not the default\n# port = 8080\n'
        'auth_env = "DEMO_KEY"\n\n# [server.cache]\n# size = "1G"\n\n# # why\n# mode = "disk"\n')
    assert demo('config', 'get', 'server.host') == (0, 'localhost\n', '')
    assert demo('config', 'get', 'server.cache.size') == (0, '64M\n', '')
    assert demo('config', 'set', 'server.host', '--comment-out') == (
        1, '', f'demo config set: error: server.host is not set in {path}\n')
    assert demo('config', 'set', 'server.auth', '--comment-out') == (
        1, '', f'demo config set: error: server.auth is not set in {path} (server.auth_env is)\n')
    assert demo('config', 'set', 'server.auth_env', '--comment-out') == (0, '', '')
    assert '\n# auth_env = "DEMO_KEY"\n' in path.read_text()
    assert demo('config', 'set', 'server.host', 'other') == (0, '', '')
    assert '# port = 8080\n# auth_env = "DEMO_KEY"\nhost = "other"\n\n# [server.cache]' in path.read_text()


def test_set_says_what_is_used_once_a_setting_is_out(demo: Run, tmp_path: Path) -> None:
    for site in ('system', 'user'):
        (tmp_path / site).mkdir()
        (tmp_path / site / 'config.toml').write_text(f'[server]\nhost = "{site}"\nport = 1\n\n[other]\nx = 1\n')
    assert demo('config', 'set', 'server.host', '--remove') == (
        0, '', f'demo config set: note: {tmp_path}/system/config.toml sets server.host, and that is used now\n')
    assert demo('config', 'set', 'server.port', '--comment-out', DEMO_SERVER_PORT='2') == (
        0, '', 'demo config set: note: DEMO_SERVER_PORT is set in the environment, and is still used\n')
    assert demo('config', 'set', 'other', '--comment-out') == (0, '', '')
    assert (tmp_path / 'user' / 'config.toml').read_text() == '[server]\n# port = 1\n\n# [other]\n# x = 1\n'
    assert demo('config', 'get', 'server.host') == (0, 'system\n', '')


def test_set_writes_a_note(demo: Run, tmp_path: Path) -> None:
    path = tmp_path / 'user' / 'config.toml'
    path.parent.mkdir()
    path.write_text(SAMPLE)
    assert demo('config', 'set', 'server.port', '7000', '--comment', 'Some note for later') == (0, '', '')
    assert demo('config', 'set', 'server.host', '--comment', 'Still the head node') == (0, '', '')
    assert demo('config', 'set', 'server', '--comment=All of it') == (0, '', '')
    assert path.read_text() == (
        '# Settings of the demo\n\n[server]  # All of it\nhost = "head-node"   # Still the head node\n'
        '# port = 8080\nport = 7000  # Some note for later\n')
    assert demo('config', 'set', 'server.port', '7000', '--comment', '') == (0, '', '')
    assert path.read_text().endswith('# port = 8080\nport = 7000\n')
    assert demo('config', 'set', 'server.secure', '--comment', 'x') == (
        1, '', f'demo config set: error: server.secure is not set in {path}\n')
    assert demo('config', 'set', 'server.port', '0', '--comment', 'x')[0] == 2
    status, _, err = demo('config', 'set', 'server.port', '1', '--comment', 'two\nlines')
    assert (status, err) == (2, 'demo config set: error: --comment: a comment is one line of text\n')
    assert path.read_text().endswith('# port = 8080\nport = 7000\n')


@pytest.mark.parametrize(('argv', 'message'), [
    (['server.port', '1', '--remove'], '--remove takes no VALUE'),
    (['server.port', '1', '--comment-out'], '--comment-out takes no VALUE'),
    (['server.port', '--remove', '--comment-out'], '--remove cannot be used with --comment-out'),
    (['server.port', '--comment', 'x', '--remove'], '--remove cannot be used with --comment'),
    (['server.port', '--comment-out', '--comment', 'x'], '--comment-out cannot be used with --comment'),
    (['server.port'], 'VALUE is required'),
])
def test_set_does_one_thing_at_a_time(demo: Run, tmp_path: Path, argv: list[str], message: str) -> None:
    assert demo('config', 'set', *argv) == (2, '', f'demo config set: error: {message}\n')
    assert not (tmp_path / 'user').exists()
    assert 'demo config set [-h] [--comment NOTE | --comment-out | --remove]' in demo('config', 'set', '-h')[1]


def test_which_says_where_a_value_is_from(demo: Run, tmp_path: Path) -> None:
    path = tmp_path / 'user' / 'config.toml'
    path.parent.mkdir()
    path.write_text('[server]\nport = 9000\nauth_eval = "echo s3cret"\ntag = ["a", "b"]\n')
    assert demo('config', 'which', 'server.port') == (0, f'9000 ({path} | default: 50001)\n', '')
    assert demo('config', 'which', 'server.port', DEMO_SERVER_PORT='1') == (
        0, '1 (DEMO_SERVER_PORT | default: 50001)\n', '')
    assert demo('config', 'which', 'server.host') == (0, 'localhost (default)\n', '')
    assert demo('config', 'which', 'server.cache.mode') == (0, 'disk (default)\n', '')
    assert demo('config', 'which', 'server.auth') == (
        0, f'echo s3cret (server.auth_eval in {path})\n', '')
    assert demo('config', 'which', 'server.tag') == (0, f'a, b ({path})\n', '')
    assert demo('config', 'which', 'server.timeout') == (
        1, '', 'demo config which: error: server.timeout is not set\n')
    assert demo('config', 'which', 'server.prot')[0] == 2


def test_which_lists_the_files(demo: Run, tmp_path: Path) -> None:
    (tmp_path / 'user').mkdir()
    (tmp_path / 'user' / 'config.toml').write_text(SAMPLE)
    assert demo('config', 'which') == (0, (
        f'system  {tmp_path}/system/config.toml (no file)\n'
        f'user    {tmp_path}/user/config.toml\n'
        f'local   {tmp_path}/local/config.toml (no file)\n'), '')


def editor(tmp_path: Path, body: str) -> str:
    """A command that changes the file it is given, as someone at an editor would."""
    script = tmp_path / 'editor.py'
    script.write_text(f'import sys\nfrom pathlib import Path\npath = Path(sys.argv[-1])\n{body}\n')
    return f'{sys.executable} {script}'


def test_edit_opens_the_file_and_checks_it(demo: Run, tmp_path: Path) -> None:
    path = tmp_path / 'user' / 'config.toml'
    good = editor(tmp_path, "path.write_text('[server]\\nport = 7\\n')")
    assert demo('config', 'edit', VISUAL=good, EDITOR='false') == (0, '', '')
    assert path.read_text() == '[server]\nport = 7\n'
    assert demo('config', 'edit', '--local', EDITOR=good) == (0, '', '')
    assert (tmp_path / 'local' / 'config.toml').is_file()
    typo = editor(tmp_path, "path.write_text('[server]\\nprot = 7\\n')")
    assert demo('config', 'edit', VISUAL=typo) == (78, '', (
        f'demo config edit: error: {path}: nothing is called server.prot (did you mean '
        f'server.port?)\n'))
    broken = editor(tmp_path, "path.write_text('[server\\n')")
    status, _, err = demo('config', 'edit', VISUAL=broken)
    assert status == 78 and err.startswith(f'demo config edit: error: {path}: ')


def test_edit_needs_an_editor_that_works(demo: Run, tmp_path: Path) -> None:
    assert demo('config', 'edit') == (69, '', (
        f'demo config edit: error: no editor to open {tmp_path}/user/config.toml with: set VISUAL '
        f'or EDITOR in the environment\n'))
    assert demo('config', 'edit', EDITOR=editor(tmp_path, 'sys.exit(3)')) == (3, '', '')
    status, _, err = demo('config', 'edit', EDITOR='/no/such/editor')
    assert status == 126 and err.startswith('demo config edit: error: /no/such/editor: ')


def test_a_file_that_cannot_be_used_can_be_put_right(demo: Run, tmp_path: Path) -> None:
    path = tmp_path / 'user' / 'config.toml'
    path.parent.mkdir()
    path.write_text('[server]\nprot = 1\n')
    assert demo('client')[0] == 78
    assert demo('config', 'get', 'server.port') == (0, '50001\n', '')
    assert demo('config', 'set', 'server.port', '2') == (0, '', '')
    path.write_text('[server\n')
    status, out, err = demo('config', 'get', 'server.port')
    assert (status, out) == (0, '50001\n')
    assert err.startswith(f'demo config get: warning: {path}: ')
    status, _, err = demo('config', 'set', 'server.port', '2')
    assert status == 78 and err.startswith(f'demo config set: error: {path}: ')
    fixed = editor(tmp_path, "path.write_text('[server]\\nport = 3\\n')")
    assert demo('config', 'edit', VISUAL=fixed) == (0, '', '')
    assert demo('client') == (0, 'localhost 3\n', '')


def test_a_program_that_names_its_files(demo: Run, tmp_path: Path) -> None:
    class Named(ApplicationGroup):
        """A program that reads the files it names."""

        name = 'named'
        commands = (Client, ConfigCommand)
        config_files = (tmp_path / 'base.json', tmp_path / 'named.json')
        config_strict = False

    assert demo('config', 'set', 'server.port', '9', program=Named) == (0, '', '')
    assert demo('config', 'set', 'other.thing', '1.5', program=Named) == (0, '', '')
    assert demo('config', 'set', 'other.words', 'a', 'true', program=Named) == (0, '', '')
    assert not (tmp_path / 'base.json').exists()
    assert (tmp_path / 'named.json').read_text() == (
        '{\n    "server": {\n        "port": 9\n    },\n    "other": {\n        "thing": 1.5,\n'
        '        "words": [\n            "a",\n            true\n        ]\n    }\n}\n')
    assert demo('config', 'get', 'other', program=Named) == (0, (
        '{\n    "other": {\n        "thing": 1.5,\n        "words": [\n            "a",\n'
        '            true\n        ]\n    }\n}\n'), '')
    assert demo('config', 'get', 'other.thing', program=Named) == (0, '1.5\n', '')
    assert demo('config', 'get', 'other.nothing', program=Named) == (
        1, '', 'named config get: error: other.nothing is not set\n')
    assert demo('config', 'which', program=Named) == (
        0, f'{tmp_path}/base.json (no file)\n{tmp_path}/named.json\n', '')
    assert demo('config', 'which', 'other.thing', program=Named) == (
        0, f'1.5 ({tmp_path}/named.json)\n', '')
    assert demo('config', 'set', '--user', 'server.port', '9', program=Named) == (2, '', (
        f'named config set: error: --user: named has no file for each site, it reads '
        f'{tmp_path}/base.json, {tmp_path}/named.json\n'))
    assert demo('config', 'set', 'other', '--remove', program=Named) == (0, '', '')
    assert (tmp_path / 'named.json').read_text() == '{\n    "server": {\n        "port": 9\n    }\n}\n'
    for argv in (['--comment-out'], ['--comment', 'x'], ['8', '--comment', 'x']):
        done = 'commented out' if argv == ['--comment-out'] else 'given a comment' if len(argv) == 2 else 'set'
        assert demo('config', 'set', 'server.port', *argv, program=Named) == (78, '', (
            f'named config set: error: {tmp_path}/named.json: server.port cannot be {done} here: '
            f'JSON has no comments\n'))
    assert (tmp_path / 'named.json').read_text() == '{\n    "server": {\n        "port": 9\n    }\n}\n'


def test_yaml_files(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    pytest.importorskip('yaml')

    class Yaml(ApplicationGroup):
        """A program that keeps YAML."""

        name = 'yam'
        commands = (Client, ConfigCommand)
        config_files = (tmp_path / 'yam.yaml',)

    (tmp_path / 'yam.yaml').write_text('# Settings\nserver:\n  host: here  # for now\n')
    assert Yaml.main(['config', 'set', 'server.port', '9'], environ={}) == 0
    assert Yaml.main(['config', 'set', 'server.host', 'no'], environ={}) == 0
    assert Yaml.main(['config', 'set', 'server.cache.size', '1GB'], environ={}) == 0
    assert (tmp_path / 'yam.yaml').read_text() == (
        '# Settings\nserver:\n  host: "no"  # for now\n  port: 9\n  cache:\n    size: "1GB"\n')
    assert Yaml.main(['config', 'get', 'server.cache'], environ={}) == 0
    assert capsys.readouterr().out == 'server:\n  cache:\n    size: "1GB"\n    mode: memory\n'
    assert Yaml.main(['config', 'set', 'server.cache', '--comment', 'Kept on disk'], environ={}) == 0
    assert Yaml.main(['config', 'set', 'server.cache.size', '--comment-out'], environ={}) == 0
    assert Yaml.main(['config', 'set', 'server.host', '--remove'], environ={}) == 0
    assert (tmp_path / 'yam.yaml').read_text() == (
        '# Settings\nserver:\n  port: 9\n  cache:  # Kept on disk\n    # size: "1GB"\n')
    assert Yaml.main(['config', 'get', 'server.cache.size'], environ={}) == 0
    assert Yaml.main(['client'], environ={}) == 0
    assert capsys.readouterr().out == '64M\nlocalhost 9\n'
    assert Yaml.main(['config', 'set', 'server.cache.mode', 'disk', '--comment', 'For now'], environ={}) == 0
    assert Yaml.main(['config', 'set', 'server', '--comment-out'], environ={}) == 0
    assert (tmp_path / 'yam.yaml').read_text() == (
        '# Settings\n# server:\n#   port: 9\n#   cache:  # Kept on disk\n#     # size: "1GB"\n'
        '#     mode: disk  # For now\n')
    assert capsys.readouterr() == ('', '')


def test_commands_can_be_chosen(capsys: pytest.CaptureFixture[str]) -> None:
    class ReadOnly(ConfigCommand):
        """Show configuration."""

        commands = (ConfigGet, ConfigWhich)

    class Main(ApplicationGroup):
        """A program whose configuration is only shown."""

        name = 'ro'
        commands = (ReadOnly,)

    assert Main.main(['config', 'which'], environ={}, configuration=Configuration()) == 0
    assert Main.main(['config', 'set', 'a.b', '1'], environ={}, configuration=Configuration()) == 2
    assert "unrecognized command 'set'" in capsys.readouterr().err
