# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for configuration files, their loaders, and settings."""


# standard libs
import configparser
import importlib
import json
import os
import sys
import types
from functools import cached_property
from pathlib import Path
from typing import Any, ClassVar, Final

# external libs
import pytest

# internal libs
from cmdkit.app import Application, ApplicationGroup, schema
from cmdkit.completion import bash_text, zsh_text
from cmdkit.config import (
    Configuration,
    ConfigurationError,
    distrust,
    load,
    loaders,
    merge,
    shown,
    spelled,
    stands_for,
)
from cmdkit.context import Context
from cmdkit.exit import ExitStatus
from cmdkit.help import help_text, manual_text, usage_text
from cmdkit.options import Options, action, option, setting

PYTHON: Final[str] = f'"{sys.executable}"'
"""A command that every shell can run, for a value that a command gives."""

# Loaders
# ---------------------------------------------------------------------------------------


def test_load_toml_and_json(tmp_path: Path) -> None:
    (tmp_path / 'a.toml').write_text('[server]\nport = 5\n')
    (tmp_path / 'a.JSON').write_text('{"server": {"port": 6}}')
    assert load(tmp_path / 'a.toml') == {'server': {'port': 5}}
    assert load(str(tmp_path / 'a.JSON')) == {'server': {'port': 6}}


def test_yaml_needs_pyyaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / 'a.yaml').write_text('server:\n  port: 5\n')
    monkeypatch.setitem(sys.modules, 'yaml', None)  # As if it were not installed
    with pytest.raises(ConfigurationError, match=r'a\.yaml: YAML files need the PyYAML '
                                                 r'package, which is not installed'):
        load(tmp_path / 'a.yaml')


def test_yaml_with_pyyaml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    class YAMLError(Exception):
        pass

    def safe_load(stream: Any) -> dict | None:
        text = stream.read()
        if 'bad' in text:
            raise YAMLError('mapping values are not\n  allowed here')
        return {'server': {'port': 5}} if text else None

    fake = types.SimpleNamespace(safe_load=safe_load, YAMLError=YAMLError)
    monkeypatch.setitem(sys.modules, 'yaml', fake)
    (tmp_path / 'a.yaml').write_text('server:\n  port: 5\n')
    (tmp_path / 'a.yml').write_text('')
    (tmp_path / 'b.yml').write_text('bad: : :')
    assert load(tmp_path / 'a.yaml') == {'server': {'port': 5}}
    assert load(tmp_path / 'a.yml') == {}
    with pytest.raises(ConfigurationError, match=r'b\.yml: mapping values are not allowed here'):
        load(tmp_path / 'b.yml')


def test_no_loader_for_extension(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r'a\.ini: no loader for \.ini files '
                                                 r'\(there are loaders for \.json, \.toml'):
        load(tmp_path / 'a.ini')
    with pytest.raises(ConfigurationError, match='no loader for this files'):
        load(tmp_path / 'config')


def load_ini(path: str) -> dict[str, Any]:
    """Read sections of an INI file, where a dot in the name of a section nests it."""
    parser = configparser.ConfigParser()
    parser.read(path)
    return merge(*(nest(name.split('.'), dict(parser[name])) for name in parser.sections()))


def nest(names: list[str], values: dict) -> dict:
    return {names[0]: nest(names[1:], values)} if names else values


def test_loader_for_another_format(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(loaders, '.ini', load_ini)
    (tmp_path / 'a.ini').write_text('[server]\nport = 5\n[server.tls]\nenabled = no\n')
    assert load(tmp_path / 'a.ini') == {'server': {'port': '5', 'tls': {'enabled': 'no'}}}


def test_loader_is_checked_when_added() -> None:
    with pytest.raises(TypeError, match=r"under a file extension like \.toml, not 'ini'"):
        loaders['ini'] = load_ini
    with pytest.raises(TypeError, match=r'cannot be the loader for \.ini files: a loader takes '
                                        r'the path of a file and returns a dictionary'):
        loaders['.ini'] = lambda: {}
    with pytest.raises(TypeError, match=r'5 cannot be the loader for \.ini files'):
        loaders['.ini'] = 5
    with pytest.raises(TypeError, match='cannot be the loader'):
        loaders.update({'.ini': lambda one, two: {}})
    assert '.ini' not in loaders


def test_extension_of_loader_is_lowercase(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(loaders, '.INI', load_ini)
    assert loaders['.ini'] is load_ini
    del loaders['.ini']


def test_file_that_cannot_be_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / 'bad.toml').write_text('[server\n')
    (tmp_path / 'list.json').write_text('[1, 2]')
    with pytest.raises(ConfigurationError, match=r'bad\.toml: .*line 1'):
        load(tmp_path / 'bad.toml')
    with pytest.raises(ConfigurationError, match=r'list\.json: expected sections of settings, '
                                                 r'not list'):
        load(tmp_path / 'list.json')
    with pytest.raises(ConfigurationError, match=r'gone\.toml: No such file or directory'):
        load(tmp_path / 'gone.toml')
    monkeypatch.setitem(loaders, '.ini', lambda path: None)
    with pytest.raises(ConfigurationError, match=r'a\.ini: expected sections of settings, '
                                                 r'not NoneType'):
        load(tmp_path / 'a.ini')


@pytest.mark.skipif(os.name != 'posix' or os.getuid() == 0, reason='needs file permissions')
def test_file_that_cannot_be_read(tmp_path: Path) -> None:
    path = tmp_path / 'secret.toml'
    path.write_text('')
    path.chmod(0)
    with pytest.raises(ConfigurationError, match=r'secret\.toml: Permission denied'):
        load(path)


# Layers
# ---------------------------------------------------------------------------------------


def test_merge() -> None:
    one = {'a': {'x': 1, 'y': {'deep': 1}}, 'b': 1, 'c': {'kept': True}}
    two = {'a': {'x': 2, 'y': {'more': 2}}, 'b': {'now': 'a section'}, 'd': 4}
    merged = merge(one, two)
    assert merged == {'a': {'x': 2, 'y': {'deep': 1, 'more': 2}}, 'b': {'now': 'a section'},
                      'c': {'kept': True}, 'd': 4}
    merged['c']['kept'] = False
    merged['a']['y']['deep'] = 0
    assert one == {'a': {'x': 1, 'y': {'deep': 1}}, 'b': 1, 'c': {'kept': True}}
    assert merge() == {}
    assert merge({'a': {'x': 1}}, {'a': 5}) == {'a': 5}


def test_later_layers_win() -> None:
    config = Configuration({'system': {'server': {'host': 'a', 'port': 1}, 'log': {'level': 1}},
                            'user': {'server': {'port': 2, 'tls': {'cert': 'x'}}}})
    assert config.find('server.port') == (2, 'user')
    assert config.find('server.host') == ('a', 'system')
    assert config.find('server.tls.cert') == ('x', 'user')
    assert config.find('server.tls.key') is None
    assert config.find('server.port.number') is None
    assert config.find('nothing') is None
    assert config.merged() == {'server': {'host': 'a', 'port': 2, 'tls': {'cert': 'x'}},
                               'log': {'level': 1}}
    assert config
    assert not Configuration()
    assert repr(Configuration({'a': {}})) == "Configuration({'a': {}})"


def test_unknown_keys() -> None:
    config = Configuration({'one': {'server': {'port': 1, 'prot': 2, 'tls': {'cert': 'x'}}},
                            'two': {'sever': {'port': 3}, 'top': 4, 'tags': {'any': 'thing'}}})
    known = {'server.port', 'server.tls.cert', 'tags'}
    assert list(config.unknown(known)) == [('one', 'server.prot'), ('two', 'sever.port'),
                                           ('two', 'top')]
    config = Configuration({'one': {'server': {'port': 1, 'cache': None}, 'other': None}})
    assert list(config.unknown(known)) == []  # A key with nothing for a value sets nothing


def test_from_files(tmp_path: Path) -> None:
    (tmp_path / 'one.toml').write_text('[server]\nhost = "a"\nport = 1\n')
    (tmp_path / 'two.json').write_text('{"server": {"port": 2}}')
    (tmp_path / 'folder.toml').mkdir()
    paths = [tmp_path / 'one.toml', tmp_path / 'gone.toml', str(tmp_path / 'two.json'),
             tmp_path / 'folder.toml']
    config = Configuration.from_files(paths)
    assert list(config.layers) == [shown(tmp_path / 'one.toml'), shown(tmp_path / 'two.json')]
    assert config.find('server.port') == (2, shown(tmp_path / 'two.json'))
    assert config.find('server.host') == ('a', shown(tmp_path / 'one.toml'))
    assert config.errors == []
    config.check({'server.port', 'server.host'})


def test_file_that_cannot_be_used_is_left_out(tmp_path: Path) -> None:
    (tmp_path / 'one.toml').write_text('[server]\nport = 1\n')
    (tmp_path / 'bad.toml').write_text('[server\n')
    (tmp_path / 'a.ini').write_text('')
    paths = [tmp_path / 'one.toml', tmp_path / 'bad.toml', tmp_path / 'a.ini']
    config = Configuration.from_files(paths)
    assert list(config.layers) == [shown(tmp_path / 'one.toml')]
    assert config.find('server.port') == (1, shown(tmp_path / 'one.toml'))
    assert [str(error).partition(': ')[0] for error in config.errors] == [
        shown(tmp_path / 'bad.toml'), shown(tmp_path / 'a.ini')]
    with pytest.raises(ConfigurationError, match=r'bad\.toml: .*line 1'):
        config.check({'server.port'})
    with pytest.raises(ConfigurationError, match=r'bad\.toml: .*line 1'):
        config.check({'server.port'}, strict=False)


def test_check() -> None:
    config = Configuration({'one': {'server': {'port': 1}}, 'two': {'server': {'prot': 2}}})
    config.check({'server.port', 'server.prot'})
    config.check({'server.port'}, strict=False)
    with pytest.raises(ConfigurationError, match=r'^two: nothing is called server\.prot '
                                                 r'\(did you mean server\.port\?\)$'):
        config.check({'server.port'})
    with pytest.raises(ConfigurationError, match=r'^one: nothing is called server\.port$'):
        config.check(set())


# Values that a file points to
# ---------------------------------------------------------------------------------------


def test_value_from_named_environment_variable() -> None:
    config = Configuration({'user.toml': {'database': {'password_env': 'PGPASSWORD'}}})
    assert config.locate('database.password') == ('user.toml', 'database.password_env',
                                                  'PGPASSWORD')
    assert config.find('database.password', {'PGPASSWORD': 'secret'}) == (
        'secret', 'PGPASSWORD, named by database.password_env in user.toml')
    with pytest.raises(ConfigurationError, match=r'^user\.toml: database\.password_env names '
                                                 r'PGPASSWORD, which is not set in the '
                                                 r'environment$'):
        config.find('database.password', {})


def test_value_from_command() -> None:
    config = Configuration({'user.toml': {'database': {'password_eval': f'{PYTHON} -c "print(\' secret \')"'},
                                          'top_eval': f'{PYTHON} -c "print(\'a\'); print(\'b\')"'}})
    assert config.find('database.password') == ('secret', 'database.password_eval in user.toml')
    assert config.find('top') == ('a\nb', 'top_eval in user.toml')


def test_command_that_fails() -> None:
    fails = f'{PYTHON} -c "import sys; sys.stderr.write(\'no such key\'); sys.exit(3)"'
    config = Configuration({'user.toml': {'a_eval': fails,
                                          'b_eval': 'exit 1'}})
    with pytest.raises(ConfigurationError, match=r'^user\.toml: the command for a_eval failed '
                                                 r'with status 3 \(no such key\)$'):
        config.find('a')
    with pytest.raises(ConfigurationError, match=r'^user\.toml: the command for b_eval failed '
                                                 r'with status 1$'):
        config.find('b')


@pytest.mark.parametrize('value', [5, '', '  ', True, ['echo', 'x']])
def test_pointer_must_be_text(value: object) -> None:
    config = Configuration({'user.toml': {'a_env': value, 'b_eval': value}})
    with pytest.raises(ConfigurationError, match=r'^user\.toml: a_env should name an '
                                                 r'environment variable, not '):
        config.find('a', {})
    with pytest.raises(ConfigurationError, match=r'^user\.toml: b_eval should name a '
                                                 r'command, not '):
        config.find('b')


def test_last_layer_to_set_a_key_under_any_name_decides() -> None:
    plain = {'database': {'password': 'plain', 'port': 1}}
    named = {'database': {'password_env': 'PGPASSWORD'}}
    run = {'database': {'password_eval': 'echo run'}}
    environ = {'PGPASSWORD': 'named'}

    def find(**layers: dict) -> str:
        found = Configuration(layers).find('database.password', environ)
        assert found is not None
        return found[0]

    assert find(system=plain, user=named) == 'named'
    assert find(system=named, user=plain) == 'plain'
    assert find(system=plain, user=named, local=run) == 'run'
    assert find(system=run, user=named, local=plain) == 'plain'
    assert find(system=named, user={'database': {'port': 2}}) == 'named'
    config = Configuration({'system': plain, 'user': named, 'local': run})
    assert config.merged()['database'] == {'password': 'plain', 'port': 1,
                                           'password_env': 'PGPASSWORD',
                                           'password_eval': 'echo run'}


def test_one_layer_cannot_set_a_key_under_two_names() -> None:
    both = {'database': {'password': 'plain', 'password_eval': 'echo run'}}
    config = Configuration({'system': both, 'user': {'database': {'port': 2}}})
    message = r'^system: database\.password and database\.password_eval are both set - keep one$'
    with pytest.raises(ConfigurationError, match=message):
        config.find('database.password')
    with pytest.raises(ConfigurationError, match=message):
        config.check({'database.password', 'database.port'})
    hidden = Configuration({'system': both, 'user': {'database': {'password': 'later'}}})
    assert hidden.find('database.password') == ('later', 'user')
    with pytest.raises(ConfigurationError, match=message):
        hidden.check({'database.password'}, strict=False)


def test_pointer_to_a_key_is_known() -> None:
    config = Configuration({'user.toml': {'database': {'password_env': 'A', 'port_eval': 'b',
                                                       'name_env': 'C'}}})
    known = {'database.password', 'database.port'}
    assert list(config.unknown(known)) == [('user.toml', 'database.name_env')]


def test_label_of_a_file_under_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    (tmp_path / 'app.toml').write_text('x = 1')
    config = Configuration.from_files(['~/app.toml'])
    assert config.find('x') == (1, f'~{os.sep}app.toml')


# Applications
# ---------------------------------------------------------------------------------------


class Server(Options):
    """Server options."""

    @option('-p')
    def port(self, num: int = 50_001) -> int:
        """Port number for server."""
        if not 0 < num < 65_536:
            raise ValueError(f'{num} is not a port number')
        return num


class Database(Options):
    """Database settings."""

    @setting
    def database_file(self, path: Path | None = None) -> Path | None:
        """
        Path to the database file (default: in memory).

        The file is created if it is not there.
        """
        ...

    @setting
    def database_echo(self, enabled: bool = False) -> bool:
        """Log every statement."""
        ...

    @setting
    def database_pool(self, size: int = 4) -> int:
        """Number of connections to keep."""
        if size < 1:
            raise ValueError('must be at least 1')
        return size

    @setting
    def database_schemas(self, *names: str) -> tuple[str, ...]:
        """Schemas to search."""
        return names


class ServeApp(Application, Server, Database):
    """Run the server."""

    name = 'serve'
    ran: ClassVar[list] = []

    def run(self) -> None:
        self.ran.append(self)


class Demo(ApplicationGroup):
    """A program for the tests."""

    name = 'demo-for-tests'
    prefix = 'DEMO'
    commands = (ServeApp,)
    seen: ClassVar[list] = []

    @action
    def where(self) -> None:
        """Say where files are kept and exit."""
        self.seen.append(self.context)


def serve(*argv: str, environ: dict | None = None, **layers: dict) -> ServeApp:
    """Run the serve command and return the application that ran."""
    ServeApp.ran.clear()
    assert Demo.main(['serve', *argv], environ=environ or {},
                     configuration=Configuration(layers)) == 0
    return ServeApp.ran[0]


def fail(capsys: pytest.CaptureFixture, cls: type[Application], *argv: str, **sources) -> str:
    """Run a program that should report an error and return what it reported."""
    assert cls.main(argv, **{'environ': {}, **sources}) in (ExitStatus.USAGE, ExitStatus.CONFIG)
    return capsys.readouterr().err.strip()


def test_setting_from_configuration_environment_and_default() -> None:
    app = serve()
    assert (app.database_file, app.database_echo, app.database_pool) == (None, False, 4)
    assert app.database_schemas == ()
    user = {'database': {'file': 'a.db', 'echo': True, 'pool': 8, 'schemas': ['a', 'b']}}
    app = serve(user=user)
    assert (app.database_file, app.database_echo, app.database_pool) == (Path('a.db'), True, 8)
    assert app.database_schemas == ('a', 'b')
    app = serve(environ={'DEMO_DATABASE_POOL': '2', 'DEMO_DATABASE_ECHO': 'yes'}, user=user)
    assert (app.database_echo, app.database_pool) == (True, 2)


def test_setting_is_checked_like_an_option(capsys: pytest.CaptureFixture) -> None:
    configuration = Configuration({'user.toml': {'database': {'pool': 0}}})
    assert fail(capsys, Demo, 'serve', configuration=configuration) == (
        'demo-for-tests serve: error: database.pool: must be at least 1 (from user.toml)')
    assert fail(capsys, Demo, 'serve', environ={'DEMO_DATABASE_POOL': 'many'},
                configuration=Configuration()) == (
        "demo-for-tests serve: error: database.pool: expected a whole number, not 'many' "
        "(from DEMO_DATABASE_POOL)")


def test_setting_has_no_flag(capsys: pytest.CaptureFixture) -> None:
    message = fail(capsys, Demo, 'serve', '--database-pool', '2', configuration=Configuration())
    assert message == 'demo-for-tests serve: error: unrecognized option --database-pool'
    assert Database.database_pool.flags == ()
    assert Database.database_pool.key == 'database.pool'
    assert Database.database_pool.label == 'database.pool'
    assert not Database.database_echo.switch


def test_setting_is_only_in_the_manual() -> None:
    app = ServeApp(parent=Demo(environ={}, configuration=Configuration()))
    assert 'database' not in usage_text(ServeApp, 'serve', width=80).lower()
    assert 'database' not in help_text(app, width=80).lower()
    manual = manual_text(app, width=80)
    assert manual[manual.index('CONFIGURATION'):] == '''\
CONFIGURATION
       These can also be set in a configuration file, or in the environment. The
       command line comes first, then the environment, then configuration.

       server.port       DEMO_SERVER_PORT       --port
       database.file     DEMO_DATABASE_FILE
       database.echo     DEMO_DATABASE_ECHO
       database.pool     DEMO_DATABASE_POOL
       database.schemas  DEMO_DATABASE_SCHEMAS

       Settings that have no flag:

       database.file
              Path to the database file (default: in memory).

              The file is created if it is not there.

       database.echo
              Log every statement.

              Default: false.

       database.pool
              Number of connections to keep.

              Default: 4.

       database.schemas
              Schemas to search.

              May be given more than once.
'''


def test_setting_is_not_completed() -> None:
    assert 'database' not in bash_text(Demo)
    assert 'database' not in zsh_text(Demo).lower()


def test_required_setting(capsys: pytest.CaptureFixture) -> None:

    class Queue(Options):
        """Queue settings."""

        @setting
        def queue_key(self, text: str) -> str:
            """Key that clients must present."""
            ...

    class QueueApp(Application, Queue):
        """Run the queue."""

        name = 'queue'
        prefix = 'TH'

        def run(self) -> None:
            assert self.queue_key == 'secret'

    assert fail(capsys, QueueApp, configuration=Configuration()) == (
        'queue: error: queue.key is required: set it in a configuration file, or as '
        'TH_QUEUE_KEY in the environment')
    assert QueueApp.main([], environ={'TH_QUEUE_KEY': 'secret'},
                         configuration=Configuration()) == 0


def test_setting_must_be_on_a_group() -> None:
    with pytest.raises(TypeError, match=r'Lonely\.level\(\) is a setting, and a setting is '
                                        r'kept in a section of configuration'):

        class Lonely(Application):
            """An application with a setting of its own."""

            name = 'lonely'

            @setting
            def level(self, name: str = 'info') -> str:
                """Lowest level of message to show."""
                ...

            def run(self) -> None:
                pass


def test_setting_cannot_have_a_flag() -> None:
    with pytest.raises(TypeError, match=r'level\(\): a setting has no flag - use @option'):

        class Logging(Options):
            """Logging settings."""

            @setting('-l')
            def level(self, name: str = 'info') -> str:
                """Lowest level of message to show."""
                ...


def test_setting_cannot_take_a_name_every_application_has() -> None:
    with pytest.raises(TypeError, match=r"Paths\.context\(\) would replace the 'context' that "
                                        r"every application has - rename the method$"):

        class Paths(Options):
            """Path settings."""

            @setting
            def context(self, name: str = 'x') -> str:
                """Name of the context."""
                ...


def test_schema() -> None:
    assert list(schema(Demo)) == ['server.port', 'database.file', 'database.echo',
                                  'database.pool', 'database.schemas']
    assert schema(Demo)['database.pool'] is Database.database_pool


def test_unknown_key_is_an_error(capsys: pytest.CaptureFixture) -> None:
    configuration = Configuration({'user.toml': {'server': {'prot': 1}}})
    assert fail(capsys, Demo, 'serve', configuration=configuration) == (
        'demo-for-tests serve: error: user.toml: nothing is called server.prot '
        '(did you mean server.port?)')
    configuration = Configuration({'user.toml': {'logging': {'level': 'info'}}})
    assert fail(capsys, Demo, 'serve', configuration=configuration) == (
        'demo-for-tests serve: error: user.toml: nothing is called logging.level')
    assert fail(capsys, ServeApp, configuration=configuration) == (
        'serve: error: user.toml: nothing is called logging.level')
    assert Demo.main([], environ={}, configuration=configuration) == 2
    assert capsys.readouterr().err.startswith('Usage:')


def test_unknown_key_does_not_stop_help(capsys: pytest.CaptureFixture) -> None:
    configuration = Configuration({'user.toml': {'server': {'prot': 1}}})
    assert Demo.main(['--help'], environ={}, configuration=configuration) == 0
    assert Demo.main(['serve', '--help'], environ={}, configuration=configuration) == 0
    assert 'Usage:' in capsys.readouterr().out


def test_unknown_key_can_be_ignored() -> None:

    class Lenient(Demo):
        """A program that ignores what it does not know."""

        config_strict = False

    configuration = Configuration({'user.toml': {'server': {'prot': 1, 'port': 7}}})
    ServeApp.ran.clear()
    assert Lenient.main(['serve'], environ={}, configuration=configuration) == 0
    assert ServeApp.ran[0].port == 7


# Files of an application
# ---------------------------------------------------------------------------------------


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A local site, with a home directory that has nothing in it."""
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('AppData', str(home / 'AppData'))
    site = tmp_path / 'site'
    site.mkdir()
    return site


def config_name(extension: str) -> str:
    return f'Config.{extension}' if sys.platform == 'win32' else f'config.{extension}'


def test_default_files_are_those_of_the_context(site: Path) -> None:
    environ = {'DEMO_SITE': str(site)}
    (site / config_name('toml')).write_text('[server]\nport = 7\n')
    Demo.seen.clear()
    assert Demo.main(['--where'], environ=environ) == 0
    context = Demo.seen[0]
    assert context.name == 'demo-for-tests'
    assert context.default_site == 'local'
    assert context.local.config == site / config_name('toml')
    app = Demo(environ=environ)
    assert app.configuration.find('server.port') == (7, str(site / config_name('toml')))
    assert ServeApp(parent=app).port == 7
    assert ServeApp(parent=app).context is app.context


def test_user_file_and_local_file(site: Path) -> None:
    user = Context.detect('demo-for-tests', environ={}).user.config
    user.parent.mkdir(parents=True)
    user.write_text('[server]\nport = 5\n[database]\npool = 9\n')
    (site / config_name('toml')).write_text('[server]\nport = 7\n')
    app = ServeApp(parent=Demo(environ={'DEMO_SITE': str(site)}))
    assert (app.port, app.database_pool) == (7, 9)
    label = Demo(environ={}).configuration.find('server.port')
    assert label == (5, f'~{os.sep}{user.relative_to(Path.home())}')


def test_config_format(site: Path, monkeypatch: pytest.MonkeyPatch) -> None:

    class JSONDemo(Demo):
        """A program with JSON configuration."""

        config_format = 'json'

    class INIDemo(Demo):
        """A program with INI configuration."""

        config_format = 'ini'

    environ = {'DEMO_SITE': str(site)}
    (site / config_name('toml')).write_text('[server]\nport = 7\n')
    (site / config_name('json')).write_text(json.dumps({'server': {'port': 8}}))
    (site / config_name('ini')).write_text('[server]\nport = 9\n')
    assert ServeApp(parent=JSONDemo(environ=environ)).port == 8
    with pytest.raises(TypeError, match=r"INIDemo\.config_format is 'ini' but there is no "
                                        r"loader for \.ini files"):
        INIDemo(environ=environ)
    monkeypatch.setitem(loaders, '.ini', load_ini)
    assert ServeApp(parent=INIDemo(environ=environ)).port == 9


def test_config_files(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:

    class Fixed(Demo):
        """A program that reads the files it names."""

        config_files = (tmp_path / 'one.toml', tmp_path / 'gone.toml', tmp_path / 'two.json')

    (tmp_path / 'one.toml').write_text('[server]\nport = 1\n[database]\npool = 1\n')
    (tmp_path / 'two.json').write_text('{"server": {"port": 2}}')
    app = ServeApp(parent=Fixed(environ={}))
    assert (app.port, app.database_pool) == (2, 1)
    assert f'(default: 2, from {shown(tmp_path / "two.json")})' in ' '.join(
        help_text(app, width=500).split())


def test_file_that_cannot_be_used_stops_a_command_but_not_help(
        tmp_path: Path, capsys: pytest.CaptureFixture) -> None:

    class RepairApp(Application, Server):
        """Repair the configuration."""

        name = 'repair'
        config_checked = False
        ran: ClassVar[list] = []

        def run(self) -> None:
            self.ran.append((self.port, [str(error) for error in self.configuration.errors]))

    class PlainApp(RepairApp):
        """A tool that says nothing itself about the configuration."""

        name = 'plain'
        config_checked = None

    class CheckedApp(RepairApp):
        """A tool that does need the configuration."""

        name = 'checked'
        config_checked = True

    class Tools(ApplicationGroup):
        """Tools that work whatever the configuration."""

        name = 'tools'
        config_checked = False
        commands = (PlainApp, CheckedApp)

    class Fixed(Demo):
        """A program that reads the files it names."""

        config_files = (tmp_path / 'one.toml', tmp_path / 'two.toml')
        commands = (ServeApp, RepairApp, PlainApp, Tools)

    (tmp_path / 'one.toml').write_text('[server]\nport = 1\n')
    (tmp_path / 'two.toml').write_text('[server\nport = 2\n')
    message = fail(capsys, Fixed, 'serve')
    assert message.startswith(f'demo-for-tests serve: error: {shown(tmp_path / "two.toml")}: ')
    assert message.endswith('(at line 1, column 8)')

    for argv in (['--help'], ['--manual'], ['serve', '--help'], ['serve', '--manual']):
        assert Fixed.main(argv, environ={}) == 0
    said = capsys.readouterr()
    assert said.err == ''
    assert 'Port number for server (default: 1, from' in ' '.join(said.out.split())

    assert Fixed.main(['repair'], environ={}) == 0
    assert Fixed.main(['tools', 'plain'], environ={}) == 0
    assert len(RepairApp.ran) == 2
    assert fail(capsys, Fixed, 'plain').startswith('demo-for-tests plain: error: ')
    port, errors = RepairApp.ran[-1]
    assert port == 1
    assert len(errors) == 1 and errors[0].startswith(f'{shown(tmp_path / "two.toml")}: ')
    message = fail(capsys, Fixed, 'tools', 'checked')
    assert message.startswith(f'demo-for-tests tools checked: error: {shown(tmp_path / "two.toml")}: ')

    (tmp_path / 'two.toml').write_text('[server]\nprot = 2\n')
    assert Fixed.main(['repair'], environ={}) == 0
    assert 'nothing is called server.prot' in fail(capsys, Fixed, 'serve')


def test_no_config_files(site: Path) -> None:

    class Bare(Demo):
        """A program that reads no files."""

        config_files = ()

    (site / config_name('toml')).write_text('[server]\nport = 7\n')
    assert not Bare(environ={'DEMO_SITE': str(site)}).configuration


def test_context_with_another_name(site: Path) -> None:

    class Named(Demo):
        """A program whose files have another name."""

        @cached_property
        def context(self) -> Context:
            return Context.detect('DemoForTests', environ=self.environ)

    app = Named(environ={'DEMOFORTESTS_SITE': str(site)})
    assert app.context.name == 'DemoForTests'
    assert app.context.local.config == site / config_name('toml')
    assert ServeApp(parent=app).context is app.context


# Environment variables of an application
# ---------------------------------------------------------------------------------------


def test_prefix_is_the_name_unless_set() -> None:

    class Plain(Demo):
        """A program with no prefix of its own."""

        name = 'my-app'
        prefix = None

    class Bare(Demo):
        """A program whose variables have no prefix."""

        prefix = ''

    class Own(ServeApp):
        """A command with a prefix of its own."""

        prefix = 'SERVE'

    assert Plain(environ={}).variable('server.port') == 'MY_APP_SERVER_PORT'
    assert ServeApp(parent=Plain(environ={})).variable('server.port') == 'MY_APP_SERVER_PORT'
    assert ServeApp(environ={}).variable('server.port') == 'SERVE_SERVER_PORT'
    assert Demo(environ={}).variable('server.port') == 'DEMO_SERVER_PORT'
    assert Own(parent=Demo(environ={})).variable('server.port') == 'SERVE_SERVER_PORT'
    assert Bare(environ={}).variable('server.port') == 'SERVER_PORT'
    assert ServeApp(parent=Bare(environ={})).variable('server.port') == 'SERVER_PORT'
    app = ServeApp(parent=Plain(environ={'MY_APP_SERVER_PORT': '7'}, configuration=Configuration()))
    assert app.port == 7


def test_site_variable_follows_the_prefix(site: Path) -> None:

    class Plain(Demo):
        """A program with no prefix of its own."""

        name = 'my-app'
        prefix = None

    class Bare(Plain):
        """A program whose variables have no prefix."""

        prefix = ''

    assert Plain(environ={'MY_APP_SITE': str(site)}).context.default_site == 'local'
    assert Bare(environ={'MY_APP_SITE': str(site)}).context.default_site == 'local'
    assert Bare(environ={'SITE': str(site)}).context.default_site != 'local'
    assert Demo(environ={'DEMO_SITE': str(site)}).context.default_site == 'local'


# Values that a file points to, in an application
# ---------------------------------------------------------------------------------------


def test_option_from_command_or_named_variable(tmp_path: Path) -> None:
    app = serve(user={'server': {'port_eval': 'echo 7000'}, 'database': {'pool_env': 'POOL'}},
                environ={'POOL': '3'})
    assert (app.port, app.database_pool) == (7000, 3)
    app = serve(user={'server': {'port_eval': 'echo 7000'}}, environ={'DEMO_SERVER_PORT': '5'})
    assert app.port == 5
    assert serve('-p', '6', user={'server': {'port_eval': 'exit 1'}}).port == 6


def test_message_says_which_pointer_gave_a_bad_value(capsys: pytest.CaptureFixture) -> None:
    configuration = Configuration({'user.toml': {'server': {'port_eval': 'echo http'}}})
    assert fail(capsys, Demo, 'serve', configuration=configuration) == (
        "demo-for-tests serve: error: --port: expected a whole number, not 'http' "
        "(from server.port_eval in user.toml)")
    configuration = Configuration({'user.toml': {'database': {'pool_env': 'POOL'}}})
    assert fail(capsys, Demo, 'serve', configuration=configuration) == (
        'demo-for-tests serve: error: user.toml: database.pool_env names POOL, which is not '
        'set in the environment')
    assert fail(capsys, Demo, 'serve', environ={'POOL': '0'}, configuration=configuration) == (
        'demo-for-tests serve: error: database.pool: must be at least 1 '
        '(from POOL, named by database.pool_env in user.toml)')


def test_help_does_not_run_commands(tmp_path: Path) -> None:
    marker = tmp_path / 'ran'
    command = f'{PYTHON} -c "import pathlib; pathlib.Path(\'{marker.as_posix()}\').touch(); print(7000)"'
    configuration = Configuration({'user.toml': {'server': {'port_eval': command}}})
    app = ServeApp(parent=Demo(environ={}, configuration=configuration))
    text = ' '.join(help_text(app, width=200).split())
    assert 'Port number for server (default: from server.port_eval in user.toml).' in text
    assert not marker.exists()
    assert app.port == 7000
    assert marker.exists()
    app = ServeApp(parent=Demo(environ={'DEMO_SERVER_PORT': '5'}, configuration=configuration))
    assert '(default: 5, from DEMO_SERVER_PORT)' in ' '.join(help_text(app, width=200).split())


def test_key_cannot_end_like_a_pointer_to_another() -> None:
    with pytest.raises(TypeError, match=r'Task\.task_python_env\(\) has the key '
                                        r'task\.python_env, which is how a file names an '
                                        r'environment variable for task\.python '
                                        r'\(Task\.task_python\) - rename one of them'):

        class Task(Options):
            """Task settings."""

            @setting
            def task_python(self, path: str = 'python') -> str:
                """Interpreter to run tasks with."""
                ...

            @setting
            def task_python_env(self, name: str = 'base') -> str:
                """Environment to run tasks in."""
                ...


# A local file that someone else could have written
# ---------------------------------------------------------------------------------------

posix: Final[pytest.MarkDecorator] = pytest.mark.skipif(not hasattr(os, 'getuid'), reason='no owner to compare with')

# Who owns a file is looked up only where files have owners (not on Windows)
grp: Any = importlib.import_module('grp') if hasattr(os, 'getuid') else None
pwd: Any = importlib.import_module('pwd') if hasattr(os, 'getuid') else None


@pytest.fixture
def own_group(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make the group of every file one that is not the user's own."""
    monkeypatch.setattr(grp, 'getgrgid', lambda gid: grp.struct_group(('staff', '*', gid, [])))


@posix
def test_file_that_only_the_user_can_write_is_trusted(tmp_path: Path) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('')
    for mode in (0o600, 0o644, 0o640, 0o444):
        path.chmod(mode)
        assert distrust(path) is None
        assert distrust(str(path)) is None
    (tmp_path / 'link.toml').symlink_to(path)
    assert distrust(tmp_path / 'link.toml') is None


@posix
def test_file_of_another_user_is_not_trusted(tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('')
    owner = pwd.getpwuid(path.stat().st_uid).pw_name
    monkeypatch.setattr(os, 'getuid', lambda: path.stat().st_uid + 1)
    assert distrust(path) == f'it belongs to {owner}'
    monkeypatch.setattr(pwd, 'getpwuid', lambda uid: pwd.getpwnam('no such user'))
    assert distrust(path) == f'it belongs to user {path.stat().st_uid}'


@posix
def test_file_of_root_is_trusted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('')
    real = os.stat

    def as_root(*args, **kwargs) -> os.stat_result:
        found = real(*args, **kwargs)
        return os.stat_result((*found[:4], 0, *found[5:]))

    monkeypatch.setattr(os, 'stat', as_root)
    monkeypatch.setattr(os, 'lstat', as_root)
    monkeypatch.setattr(os, 'getuid', lambda: 1234)
    assert path.stat().st_uid == 0
    assert distrust(path) is None


@posix
def test_file_that_others_can_write_is_not_trusted(tmp_path: Path, own_group: None) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('')
    path.chmod(0o646)
    assert distrust(path) == 'anyone can write to it'
    path.chmod(0o664)
    assert distrust(path) == 'anyone in staff can write to it'


@posix
def test_group_of_the_users_own_can_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('')
    path.chmod(0o664)
    owner = pwd.getpwuid(path.stat().st_uid).pw_name
    monkeypatch.setattr(grp, 'getgrgid', lambda gid: grp.struct_group((owner, '*', gid, [])))
    assert distrust(path) is None
    monkeypatch.setattr(grp, 'getgrgid', lambda gid: grp.getgrnam('no such group'))
    assert distrust(path) == f'anyone in group {path.stat().st_gid} can write to it'


@pytest.fixture
def here(site: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working directory with a local configuration file found by the program."""
    monkeypatch.chdir(site)
    local = Context.detect('demo-for-tests', environ={}).local.config
    local.parent.mkdir()
    local.write_text('[server]\nport = 7\n')
    return local


def test_local_file_is_found_where_the_program_is_run(here: Path) -> None:
    assert here.parent.name == '.demo-for-tests'
    here.chmod(0o600)
    assert ServeApp(parent=Demo(environ={})).port == 7
    assert Demo(environ={}).configuration.errors == []


@posix
def test_local_file_that_is_not_trusted_is_not_read(here: Path, own_group: None,
                                                    capsys: pytest.CaptureFixture) -> None:
    here.chmod(0o666)
    app = Demo(environ={})
    assert not app.configuration
    assert ServeApp(parent=app).port == 50_001
    message = fail(capsys, Demo, 'serve')
    assert message.startswith('demo-for-tests serve: error: ')
    assert message.endswith(f'config.toml: not read, because anyone can write to it (to read '
                            f'it anyway, set DEMO_SITE={here.parent})')
    assert Demo.main(['serve', '--help'], environ={}) == 0
    assert 'Port number for server (default: 50001).' in ' '.join(capsys.readouterr().out.split())


@posix
def test_local_site_named_by_the_user_is_read_whatever_it_is(here: Path, own_group: None) -> None:
    here.chmod(0o666)
    app = Demo(environ={'DEMO_SITE': str(here.parent)})
    assert app.configuration.errors == []
    assert ServeApp(parent=app).port == 7


@posix
def test_only_the_local_file_is_checked(site: Path, own_group: None,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(site)
    user = Context.detect('demo-for-tests', environ={}).user.config
    user.parent.mkdir(parents=True)
    user.write_text('[server]\nport = 5\n')
    user.chmod(0o666)
    app = Demo(environ={})
    assert app.configuration.errors == []
    assert ServeApp(parent=app).port == 5


def test_a_known_key_can_have_any_name_in_it() -> None:
    known = {'remote.*.port', 'remote.*.disk.*.size', 'alias', 'server.host'}
    config = Configuration({
        'one': {'remote': {'a': {'port': 1, 'prt': 2, 'port_env': 'X', 'disk': {'b': {'size': 1, 'sise': 2}}}},
                'alias': {'any': {'thing': 1}}},
        'two': {'remote': {'c': 5}, 'server': 6},
    })
    assert list(config.unknown(known)) == [('one', 'remote.a.prt'), ('one', 'remote.a.disk.b.sise'),
                                           ('two', 'remote.c'), ('two', 'server')]
    assert [stands_for('remote.*.port', key) for key in ('remote.a.port', 'remote.port', 'remote.a.b.port')
            ] == [True, False, False]
    assert list(spelled(config.layers['one'], 'remote.*.disk.*.size')) == ['remote.a.disk.b.size']
    assert list(spelled(config.layers['two'], 'remote.*.port')) == []
    assert list(spelled({}, 'server.host')) == ['server.host']
    with pytest.raises(ConfigurationError, match=r'one: remote\.a\.port and remote\.a\.port_env are both set'):
        config.check(known)
    for layer, message in [
        ({'remote': {'a': {'prt': 2}}}, r'file: nothing is called remote\.a\.prt \(did you mean remote\.a\.port\?\)'),
        ({'remote': {'c': 5}}, r'file: remote\.c should be a section, not 5'),
        ({'remote': 'x'}, r"file: remote should be a section, not 'x'"),
        ({'server': 6}, r'file: server should be a section, not 6'),
    ]:
        with pytest.raises(ConfigurationError, match=message):
            Configuration({'file': layer}).check(known)
    Configuration({'file': {'remote': {'c': 5}, 'server': 6}}).check(known, strict=False)


def test_the_layers_under_a_key() -> None:
    config = Configuration({'one': {'remote': {'a': {'port': 1, 'host_env': 'H'}}},
                            'two': {'other': 1},
                            'three': {'remote': {'a': {'port': 3}, 'b': None}}})
    below = config.under('remote')
    assert below.layers == {'one': {'a': {'port': 1, 'host_env': 'H'}}, 'three': {'a': {'port': 3}, 'b': None}}
    assert below.above == 'remote.'
    entry = below.under('a')
    assert (entry.above, entry.find('port'), entry.find('host', {'H': 'h'})) == (
        'remote.a.', (3, 'three'), ('h', 'H, named by remote.a.host_env in one'))
    assert not config.under('nothing.there') and not below.under('b')
    with pytest.raises(ConfigurationError, match=r'one: remote\.a\.host_env names H, which is not set'):
        entry.find('host', {})
    with pytest.raises(ConfigurationError, match=r'one: remote\.a\.port should be a section, not 1'):
        below.under('a.port')
    with pytest.raises(ConfigurationError, match=r'two: other should be a section, not 1'):
        config.under('other')
