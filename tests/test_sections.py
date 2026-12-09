# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for sections of configuration that have an entry under each name."""


# standard libs
import sys
from collections.abc import Generator
from pathlib import Path
from typing import Any, ClassVar, Literal

# external libs
import pytest

# internal libs
from cmdkit.app import Application, ApplicationGroup, schema
from cmdkit.commands import ConfigCommand
from cmdkit.config import Configuration, ConfigurationError
from cmdkit.help import manual_text
from cmdkit.options import ArgumentError, Options, Section, option, setting
from cmdkit.types import ByteSize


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
    def shell(self, kind: Literal['bash', 'zsh'] = 'bash') -> str:
        """Which shell is there."""
        ...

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
    def quota(self, **sizes: ByteSize) -> dict[str, ByteSize]:
        """How much each user can keep."""
        ...

    @setting
    def plugin(self, **anything: Any) -> dict[str, Any]:
        """Whatever each plugin wants."""
        ...

    @setting
    def verbose(self, enabled: bool = False) -> bool:
        """Whether to say more."""
        ...


class ListApp(Application, Machines):
    """List the machines."""

    name = 'list'

    def run(self) -> None:
        for name, remote in self.remote.items():
            print(name, remote.address, remote.port, remote.tags, remote.shell, remote.env)
        print(self.alias, self.quota, self.plugin, self.verbose)


class Fleet(ApplicationGroup):
    """Run tasks on a fleet of machines."""

    name = 'fleet'
    config_files: ClassVar = ()
    commands = (ListApp, ConfigCommand)


def fleet(layers: dict[str, Any], *argv: str, **environ: str) -> int:
    """Run the program on configuration that is given, layer by layer."""
    return Fleet.main(argv or ['list'], environ=environ, configuration=Configuration(layers))


def test_entries_are_made_from_every_layer(capsys: pytest.CaptureFixture[str]) -> None:
    layers = {
        'system': {'remote': {'north': {'address': 'n.example.com', 'tags': ['gpu'], 'env': {'A': 1, 'B': 'b'}},
                              'south': {'address_env': 'SOUTH', 'port': 1}},
                   'quota': {'ana': '1G', 'bo': 1024}, 'plugin': {'x': {'a': {'b': 1}, 'c': 2}}},
        'user': {'remote': {'north': {'port': 2222, 'env': {'A': 'a'}}, 'west': {'address': 'w', 'shell': 'zsh'}},
                 'alias': {'big': 'north'}, 'quota': {'bo': '2K'}, 'plugin': {'x': {'a': {'d': 3}}, 'y': 4},
                 'verbose': True},
    }
    assert fleet(layers, SOUTH='s.example.com', FLEET_REMOTE_WEST_PORT='99') == 0
    assert capsys.readouterr().out == (
        "north n.example.com 2222 ('gpu',) bash {'A': 'a', 'B': 'b'}\n"
        "south s.example.com 1 () bash {}\n"
        "west w 99 () zsh {}\n"
        "{'big': 'north'} {'ana': ByteSize('1G'), 'bo': ByteSize('2K')} "
        "{'x': {'a': {'b': 1, 'd': 3}, 'c': 2}, 'y': 4} True\n")
    assert fleet({'file': {'remote': {'my-box': {'address': 'x'}}}}, FLEET_REMOTE_MY_BOX_PORT='7') == 0
    assert capsys.readouterr().out == 'my-box x 7 () bash {}\n{} {} {} False\n'
    assert Fleet(environ={}).variable('remote.my-box.port') == 'FLEET_REMOTE_MY_BOX_PORT'
    assert fleet({}, FLEET_VERBOSE='yes') == 0
    assert capsys.readouterr().out == '{} {} {} True\n'


@pytest.mark.parametrize(('layer', 'status', 'message'), [
    ({'remote': {'a': {'address': 'x', 'prt': 5}}}, 78,
     'file: nothing is called remote.a.prt (did you mean remote.a.port?)'),
    ({'remote': {'a': {'address': 'x', 'port': 'many'}}}, 2,
     "remote.a.port: expected a whole number, not 'many' (from file)"),
    ({'remote': {'a': {'address': 'x', 'port': 0}}}, 2, 'remote.a.port: 0 is not a port number (from file)'),
    ({'remote': {'a': {'address': 'x', 'shell': 'fish'}}}, 2,
     "remote.a.shell: expected one of bash, zsh, not 'fish' (from file)"),
    ({'remote': {'a': {'port': 5}}}, 2, 'remote.a.address is required: set it in a configuration file, '
                                        'or as FLEET_REMOTE_A_ADDRESS in the environment'),
    ({'remote': {'a': 5}}, 78, 'file: remote.a should be a section, not 5'),
    ({'remote': 5}, 78, 'file: remote should be a section, not 5'),
    ({'remote': {'a': {'address': 'x', 'env': 1}}}, 78, 'file: remote.a.env should be a section, not 1'),
    ({'remote': {'a': {'address': 'x', 'address_env': 'Y'}}}, 78,
     'file: remote.a.address and remote.a.address_env are both set - keep one'),
    ({'remote': {'a': {'address_env': 'NOPE'}}}, 78,
     'file: remote.a.address_env names NOPE, which is not set in the environment'),
    ({'alias': {'b': 'nope'}}, 2, 'alias: b is for nope, and there is no such machine'),
    ({'quota': {'ana': 'lots'}}, 2, "quota.ana: expected a size like 512M or 4G, not 'lots' (from file)"),
    ({'other': {'a': 1}}, 78, 'file: nothing is called other.a'),
    ({'remote': {'a.b': {'address': 'x'}}}, 78,
     "file: remote has an entry named 'a.b', and a name there cannot have a dot in it"),
    ({'remote': {'a': {'address': 'x', 'env': {'b.c': 1}}}}, 0, ''),
])
def test_what_is_wrong_with_an_entry_is_said_in_full(capsys: pytest.CaptureFixture[str], layer: dict[str, Any],
                                                     status: int, message: str) -> None:
    assert fleet({'file': layer}) == status
    assert capsys.readouterr().err == (f'fleet list: error: {message}\n' if message else '')


def test_a_key_of_no_setting_is_let_be_if_the_program_is_not_strict(capsys: pytest.CaptureFixture[str]) -> None:
    class Loose(Fleet):
        """A program that takes what it is given."""

        config_strict = False

    layers = Configuration({'file': {'remote': {'a': {'address': 'x', 'prt': 5}}, 'other': 1}})
    assert Loose.main(['list'], environ={}, configuration=layers) == 0
    assert capsys.readouterr().out == "a x 22 () bash {}\n{} {} {} False\n"


def test_a_section_made_directly() -> None:
    remote = Remote({'address': 'localhost', 'port': '2222', 'tags': ['a'], 'env': {'X': 1}})
    assert (remote.address, remote.port, remote.tags, remote.env) == ('localhost', 2222, ('a',), {'X': '1'})
    assert vars(remote) == {'address': 'localhost', 'port': 2222, 'tags': ('a',), 'shell': 'bash',
                            'env': {'X': '1'}}
    assert repr(remote) == '<Remote>'
    assert repr(Remote({'address': 'x'}, label='remote.north')) == '<Remote remote.north>'
    assert [opt.name for opt in Remote.settings()] == ['address', 'port', 'tags', 'shell', 'env']
    with pytest.raises(ArgumentError, match=r'^address is required$'):
        Remote()
    with pytest.raises(ArgumentError, match=r'^port: 0 is not a port number \(from what was given\)$'):
        Remote({'address': 'x', 'port': 0})
    with pytest.raises(ConfigurationError, match=r'what was given: env should be a section, not 1'):
        Remote({'address': 'x', 'env': 1})


def test_a_section_can_hold_sections() -> None:
    class Disk(Section):
        """A disk."""

        @setting
        def size(self, size: ByteSize) -> ByteSize:
            """How big it is."""
            ...

    class Host(Section):
        """A machine."""

        @setting
        def disk(self, **disks: Disk) -> dict[str, Disk]:
            """Its disks."""
            ...

    class Hosts(Options):
        """The machines."""

        @setting
        def hosts_named(self, **hosts: Host) -> dict[str, Host]:
            """Each machine."""
            ...

    class Show(Application, Hosts):
        """Show the machines."""

        name = 'show'

        def run(self) -> None:
            print({name: {disk: str(found.size) for disk, found in host.disk.items()}
                   for name, host in self.hosts_named.items()})

    assert list(schema(Show)) == ['hosts.named.*.disk.*.size']
    assert schema(Show).match('hosts.named.a.disk.b.size') == ('hosts.named.*.disk.*.size', Disk.size)
    assert schema(Show).within({'hosts': {'named': {'a': {'disk': {'b': {}, 'c': {}}}, 'd': 1}}}) == {
        'hosts.named.a.disk.b.size': Disk.size, 'hosts.named.a.disk.c.size': Disk.size}
    layers = Configuration({'file': {'hosts': {'named': {'a': {'disk': {'b': {'size': '1G'}, 'c': {}}}}}}})
    with pytest.raises(ArgumentError, match=r'hosts\.named\.a\.disk\.c\.size is required: .* SHOW_HOSTS_NAMED_A_'):
        Show(configuration=layers, environ={}).check()
    assert Show(configuration=layers, environ={'SHOW_HOSTS_NAMED_A_DISK_C_SIZE': '5'}).hosts_named['a'].disk[
        'c'].size == 5


def test_the_schema_has_a_key_for_any_name() -> None:
    known = schema(Fleet)
    assert list(known) == ['remote.*.address', 'remote.*.port', 'remote.*.tags', 'remote.*.shell',
                           'remote.*.env', 'alias', 'quota', 'plugin', 'verbose']
    assert known.match('remote.north.port') == ('remote.*.port', Remote.port)
    assert known.match('remote.north.env.HOME') == ('remote.*.env', Remote.env)
    assert known.match('alias.big') == ('alias', Machines.alias)
    assert known.match('plugin.x.y.z') == ('plugin', Machines.plugin)
    assert known.match('verbose') == ('verbose', Machines.verbose)
    for key in ('remote', 'remote.north', 'remote.north.prt', 'verbose.x', 'other'):
        assert known.match(key) is None, key
    assert [key for key in ('remote', 'remote.north', 'remote.north.port', 'alias', 'other') if known.above(key)
            ] == ['remote', 'remote.north']
    assert known.plain('remote.north.address_env') == 'remote.north.address'
    assert known.plain('alias.big_env') == 'alias.big_env'
    assert 'remote.north.port' in known.near('remote.north.prt')
    assert Machines.remote.key == 'remote' and Machines.remote.table and Machines.remote.default == {}
    assert Remote.port.key is None


def test_the_manual_lists_what_an_entry_can_have() -> None:
    text = manual_text(ListApp(environ={}, configuration=Configuration()), width=80)
    assert ('       remote.NAME\n'
            '       remote.NAME.address   LIST_REMOTE_NAME_ADDRESS\n'
            '       remote.NAME.port      LIST_REMOTE_NAME_PORT\n') in text
    assert '       remote.NAME.env.NAME\n       alias.NAME\n' in text
    assert '       remote.NAME.port\n              Port to connect to.\n\n              Default: 22.\n' in text
    assert '       plugin.NAME\n              Whatever each plugin wants.\n\n       verbose' in text


def test_what_cannot_be_declared() -> None:
    with pytest.raises(TypeError, match=r'only a setting can take \*\*pairs, which is a section of a '
                                        r'configuration file - use @setting'):
        class Wrong(Options):
            """Options."""

            @option
            def define(self, **pairs: str) -> dict[str, str]:
                """Pairs."""
                ...

    with pytest.raises(TypeError, match=r'Any is not a type that text can be converted to - only \*\*entries'):
        class Vague(Options):
            """Options."""

            @setting
            def thing(self, value: Any = None) -> Any:
                """Anything."""
                ...

    with pytest.raises(TypeError, match=r'Flagged\.port\(\) is on a section of configuration, which has only '
                                        r'settings - use @setting'):
        class Flagged(Section):
            """A section."""

            @option
            def port(self, num: int = 1) -> int:
                """Port."""
                ...

    with pytest.raises(TypeError, match=r'Opened\.log\(\) is on a section of configuration, and cannot yield'):
        class Opened(Section):
            """A section."""

            @setting
            def log(self, path: Path = Path('x')) -> Generator[Path]:
                """Log."""
                yield path

    with pytest.raises(TypeError, match=r'Taken\.settings\(\) would replace the settings\(\) that every section'):
        class Taken(Section):
            """A section."""

            @setting
            def settings(self, value: int = 1) -> int:
                """Settings."""
                ...


@pytest.mark.skipif(sys.platform == 'win32', reason='paths are compared as written')
def test_the_config_command_knows_the_entries(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    class Filed(Fleet):
        """A fleet with a file."""

        config_files = (tmp_path / 'fleet.toml',)

    def run(*argv: str, **environ: str) -> tuple[int, str, str]:
        status = Filed.main(['config', *argv], environ=environ)
        said = capsys.readouterr()
        return status, said.out, said.err

    path = tmp_path / 'fleet.toml'
    path.write_text('# The machines\n[remote.north]\naddress_env = "NORTH"\n')
    assert run('set', 'remote.south.address', 's.example.com') == (0, '', '')
    assert run('set', 'remote.south.tags', 'gpu', 'large', '--comment', 'For now') == (0, '', '')
    assert run('set', 'remote.south.env.TMPDIR', '/scratch') == (0, '', '')
    assert run('set', 'alias.big', 'south') == (0, '', '')
    assert run('set', 'quota.ana', '1G') == (0, '', '')
    assert run('set', 'plugin.metrics.every.seconds', '5') == (0, '', '')
    assert run('set', 'verbose', 'true') == (0, '', '')
    assert path.read_text() == (
        'verbose = true\n\n# The machines\n[remote.north]\naddress_env = "NORTH"\n\n'
        '[remote.south]\naddress = "s.example.com"\ntags = ["gpu", "large"]  # For now\n\n'
        '[remote.south.env]\nTMPDIR = "/scratch"\n\n[alias]\nbig = "south"\n\n[quota]\nana = "1G"\n\n'
        '[plugin.metrics.every]\nseconds = 5\n')
    for argv, message in [
        (['remote.south.port', '0'], 'remote.south.port: 0 is not a port number'),
        (['remote.south.port', 'many'], "remote.south.port: expected a whole number, not 'many'"),
        (['remote.south.port', '1', '2'], 'remote.south.port takes one value, not 2'),
        (['remote.south.prt', '1'], 'nothing is called remote.south.prt (did you mean remote.south.port?)'),
        (['remote.south', '1'], 'nothing is called remote.south (did you mean remote.south.env?)'),
        (['alias', 'x'], 'alias is a section: set something in it, as alias.NAME'),
        (['alias.a.b', 'x'], 'alias.a takes one value, and nothing can be set in it'),
        (['quota.bo', 'lots'], "quota.bo: expected a size like 512M or 4G, not 'lots'"),
    ]:
        assert run('set', *argv) == (2, '', f'fleet config set: error: {message}\n'), argv
    assert run('get', 'remote.south') == (0, (
        '[remote.south]\nport = 22\nshell = "bash"\naddress = "s.example.com"\ntags = ["gpu", "large"]\n\n'
        '[remote.south.env]\nTMPDIR = "/scratch"\n'), '')
    assert run('get', 'remote.south.port', FLEET_REMOTE_SOUTH_PORT='7') == (0, '7\n', '')
    assert run('get', '-x', 'remote.north.address', NORTH='n.example.com') == (0, 'n.example.com\n', '')
    assert run('get', 'remote.east.port') == (1, '', 'fleet config get: error: remote.east.port is not set\n')
    assert run('get', 'remote.south.prt') == (2, '', (
        'fleet config get: error: nothing is called remote.south.prt (did you mean remote.south.port?)\n'))
    assert run('which', 'remote.south.port') == (0, '22 (default)\n', '')
    assert run('which', 'remote.north.address') == (
        0, f'NORTH (remote.north.address_env in {path})\n', '')
    assert run('which', 'alias.big') == (0, f'south ({path})\n', '')
    assert run('set', 'remote.south', '--comment-out') == (0, '', '')
    assert run('set', 'quota', '--remove') == (0, '', '')
    assert path.read_text() == (
        'verbose = true\n\n# The machines\n[remote.north]\naddress_env = "NORTH"\n\n'
        '# [remote.south]\n# address = "s.example.com"\n# tags = ["gpu", "large"]  # For now\n\n'
        '# [remote.south.env]\n# TMPDIR = "/scratch"\n\n[alias]\nbig = "south"\n\n'
        '[plugin.metrics.every]\nseconds = 5\n')
    assert Filed.main(['list'], environ={'NORTH': 'n'}) == 2
    assert capsys.readouterr().err == 'fleet list: error: alias: big is for south, and there is no such machine\n'


# One section under a fixed name
# ---------------------------------------------------------------------------------------


class Login(Section):
    """How to log in."""

    @setting
    def user(self, name: str) -> str:
        """Who to log in as."""
        ...

    @setting
    def method(self, kind: Literal['key', 'password'] = 'key') -> str:
        """How to prove it."""
        ...


class Disk(Section):
    """A disk."""

    @setting
    def size(self, size: int = 1) -> int:
        """How big it is."""
        if size < 1:
            raise ValueError('must be at least 1')
        return size


class Host(Section):
    """A machine."""

    @setting
    def root(self, disk: Disk) -> Disk:
        """The disk it starts from."""
        ...

    @setting
    def login(self, login: Login | None = None) -> Login | None:
        """How to log in, where that is needed."""
        ...

    @setting
    def disk(self, **disks: Disk) -> dict[str, Disk]:
        """Its other disks, each under a name of its own."""
        ...


class Cluster(Options, section=''):
    """The machines."""

    @setting
    def host(self, **hosts: Host) -> dict[str, Host]:
        """Each machine, under a name of its own."""
        ...


class Gateway(Options):
    """The way in."""

    @setting
    def login(self, login: Login | None = None) -> Login | None:
        """How to log in to the gateway."""
        if login is not None and login.user == 'root':
            raise ValueError('not as root')
        return login


class ShowApp(Application, Cluster, Gateway):
    """Show the machines."""

    name = 'show'

    def run(self) -> None:
        print({name: (host.root.size, host.login and vars(host.login)) for name, host in self.host.items()},
              self.login and vars(self.login))


class Rack(ApplicationGroup):
    """Look after a rack of machines."""

    name = 'rack'
    config_files: ClassVar = ()
    commands = (ShowApp, ConfigCommand)


def rack(layer: dict[str, Any], *argv: str, **environ: str) -> int:
    """Run the program on what one file has."""
    return Rack.main(argv or ['show'], environ=environ, configuration=Configuration({'file': layer}))


def test_a_setting_can_be_one_section(capsys: pytest.CaptureFixture[str]) -> None:
    assert rack({'host': {'a': {'root': {'size': 5}, 'login': {'user': 'ana'}}, 'b': {}},
                 'gateway': {'login': {'user': 'bo', 'method': 'password'}}}) == 0
    assert capsys.readouterr().out == (
        "{'a': (5, {'user': 'ana', 'method': 'key'}), 'b': (1, None)} {'user': 'bo', 'method': 'password'}\n")
    assert rack({'host': {'a': {'root': {'size': 5}, 'login': {'method': 'key'}}}},
                RACK_HOST_A_ROOT_SIZE='9', RACK_HOST_A_LOGIN_USER='cy') == 0
    assert capsys.readouterr().out == "{'a': (9, {'user': 'cy', 'method': 'key'})} None\n"


def test_a_section_that_no_file_has(capsys: pytest.CaptureFixture[str]) -> None:
    # One that can be None is None, whatever the environment says: only a file makes it
    assert rack({'host': {'a': {}}}, RACK_HOST_A_LOGIN_USER='cy', RACK_GATEWAY_LOGIN_USER='di',
                RACK_HOST_A_ROOT_SIZE='7') == 0
    assert capsys.readouterr().out == "{'a': (7, None)} None\n"
    host = Host({'login': {'user': 'ana'}})
    assert (host.root.size, host.login is not None and host.login.user, repr(host.root)) == (1, 'ana', '<Disk root>')
    assert Host().login is None


@pytest.mark.parametrize(('layer', 'status', 'message'), [
    ({'host': {'a': {'root': {'sise': 5}}}}, 78,
     'file: nothing is called host.a.root.sise (did you mean host.a.root.size?)'),
    ({'host': {'a': {'root': {'size': 'big'}}}}, 2,
     "host.a.root.size: expected a whole number, not 'big' (from file)"),
    ({'host': {'a': {'root': {'size': 0}}}}, 2, 'host.a.root.size: must be at least 1 (from file)'),
    ({'host': {'a': {'root': 5}}}, 78, 'file: host.a.root should be a section, not 5'),
    ({'host': {'a': {'login': {'method': 'key'}}}}, 2,
     'host.a.login.user is required: set it in a configuration file, or as RACK_HOST_A_LOGIN_USER in the '
     'environment'),
    ({'gateway': {'login': {'user': 'ana', 'method': 'token'}}}, 2,
     "gateway.login.method: expected one of key, password, not 'token' (from file)"),
    ({'gateway': {'login': {'user': 'root'}}}, 2, 'gateway.login: not as root'),
    ({'gateway': {'login': 'ana'}}, 78, "file: gateway.login should be a section, not 'ana'"),
    ({'gateway': {'login': {'user': 'ana', 'user_env': 'WHO'}}}, 78,
     'file: gateway.login.user and gateway.login.user_env are both set - keep one'),
])
def test_what_is_wrong_in_one_section_is_said_in_full(capsys: pytest.CaptureFixture[str], layer: dict[str, Any],
                                                      status: int, message: str) -> None:
    assert rack(layer) == status
    assert capsys.readouterr().err == f'rack show: error: {message}\n'


def test_the_schema_goes_into_one_section() -> None:
    known = schema(Rack)
    assert list(known) == ['host.*.root.size', 'host.*.login.user', 'host.*.login.method', 'host.*.disk.*.size',
                           'gateway.login.user', 'gateway.login.method']
    assert known.optional == ['host.*.login', 'gateway.login']
    assert known.match('host.a.login.user') == ('host.*.login.user', Login.user)
    assert known.match('host.a.root') is None and known.above('host.a.root') and known.above('gateway.login')
    data = {'host': {'a': {'login': {}}, 'b': {}}}
    assert [key for key in ('host.a.login.user', 'host.b.login.user', 'host.b.root.size', 'gateway.login.user')
            if known.absent(key, data)] == ['host.b.login.user', 'gateway.login.user']
    assert Host.root.nested and not Host.root.optional and not Host.root.required and Host.root.default is None
    assert Host.login.nested and Host.login.optional and not Host.disk.nested
    text = manual_text(ShowApp(environ={}, configuration=Configuration()), width=80)
    assert ('       host.NAME.root\n'
            '       host.NAME.root.size       SHOW_HOST_NAME_ROOT_SIZE\n'
            '       host.NAME.login\n'
            '       host.NAME.login.user      SHOW_HOST_NAME_LOGIN_USER\n') in text
    assert '       gateway.login\n       gateway.login.user        SHOW_GATEWAY_LOGIN_USER\n' in text
    assert '       host.NAME.login\n              How to log in, where that is needed.\n' in text


def test_one_section_cannot_be_declared_in_these_ways() -> None:
    with pytest.raises(TypeError, match=r'only a setting can be a Login, which is a section of a configuration '
                                        r'file - use @setting'):
        class Flagged(Options):
            """Options."""

            @option
            def login(self, login: Login) -> Login:
                """Login."""
                ...

    with pytest.raises(TypeError, match=r'a section is one section - use \*\*logins for one under each name'):
        class Several(Options):
            """Options."""

            @setting
            def login(self, *logins: Login) -> tuple[Login, ...]:
                """Logins."""
                ...

    with pytest.raises(TypeError, match=r'the only default it can have is None, for when no file has the section'):
        class Given(Options):
            """Options."""

            @setting
            def disk(self, disk: Disk = Disk()) -> Disk:  # noqa: B008
                """Disk."""
                ...


@pytest.mark.skipif(sys.platform == 'win32', reason='paths are compared as written')
def test_the_config_command_knows_one_section(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    class Filed(Rack):
        """A rack with a file."""

        config_files = (tmp_path / 'rack.toml',)

    def run(*argv: str, **environ: str) -> tuple[int, str, str]:
        status = Filed.main(['config', *argv], environ=environ)
        said = capsys.readouterr()
        return status, said.out, said.err

    path = tmp_path / 'rack.toml'
    path.write_text('[host.a]\n')
    assert run('set', 'host.a.root.size', '5') == (0, '', '')
    assert run('set', 'host.a.login.user', 'ana') == (0, '', '')
    assert run('set', 'gateway.login.method', 'password') == (0, '', '')
    assert path.read_text() == ('[host.a]\n\n[host.a.root]\nsize = 5\n\n[host.a.login]\nuser = "ana"\n\n'
                                '[gateway.login]\nmethod = "password"\n')
    for argv, message in [
        (['host.a.root.size', '0'], 'host.a.root.size: must be at least 1'),
        (['host.a.root.sise', '1'], 'nothing is called host.a.root.sise (did you mean host.a.root.size?)'),
        (['gateway.login.method', 'token'], "gateway.login.method: expected one of key, password, not 'token'"),
        (['gateway.login', 'ana'], 'nothing is called gateway.login (did you mean gateway.login.user?)'),
    ]:
        assert run('set', *argv) == (2, '', f'rack config set: error: {message}\n'), argv
    assert run('get', 'host.a.root') == (0, '[host.a.root]\nsize = 5\n', '')
    assert run('get', 'host.a.login') == (0, '[host.a.login]\nmethod = "key"\nuser = "ana"\n', '')
    assert run('get', 'host.a.login.method') == (0, 'key\n', '')
    assert run('which', 'host.a.login.method') == (0, 'key (default)\n', '')
    assert run('which', 'host.a.root.size', RACK_HOST_A_ROOT_SIZE='9') == (
        0, '9 (RACK_HOST_A_ROOT_SIZE | default: 1)\n', '')
    assert run('set', 'host.a.login', '--remove') == (0, '', '')
    # Nothing is shown for a section that would be None, though its settings have defaults
    assert run('get', 'host.a') == (0, '[host.a.root]\nsize = 5\n', '')
    assert Filed.main(['show'], environ={}) == 2
    assert capsys.readouterr().err == ('rack show: error: gateway.login.user is required: set it in a configuration '
                                       'file, or as RACK_GATEWAY_LOGIN_USER in the environment\n')
