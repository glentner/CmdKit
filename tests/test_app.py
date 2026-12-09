# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for command-line options declared as methods."""


# standard libs
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import ClassVar, Final, Literal

# external libs
import pytest

# internal libs
from cmdkit.app import Application, ApplicationGroup
from cmdkit.completion import bash_text, completion_text, zsh_text
from cmdkit.config import Configuration
from cmdkit.help import help_text, manual_text, page, usage_text
from cmdkit.options import Options, action, argument, option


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


class Client(Options):
    """Client options."""

    @option('-N')
    def num_threads(self, num: int = 1) -> int:
        """Number of executor threads, 0=auto."""
        self.calls = getattr(self, 'calls', 0) + 1
        if num < 0:
            raise ValueError('cannot be negative')
        return num or 16

    @option('-T')
    def client_timeout(self, sec: float | None = None) -> float | None:
        """Automatically shutdown if no tasks received (default: never)."""
        return sec or None


class ClientApp(Application, Client, Server, TLS):
    """
    Launch client directly, run tasks in parallel.

    Tasks are pulled from server in bundles and run locally.
    """

    name = 'client'
    prefix = 'TH'
    ran: ClassVar = []

    @option('-v')
    def verbose(self, enabled: bool = False) -> bool:
        """Show more messages."""
        ...

    @option('-c')
    def capture(self, enabled: bool = False) -> bool:
        """Capture task output."""
        ...

    @option
    def level(self, name: Literal['debug', 'info'] = 'info') -> str:
        """Lowest level of message to show."""
        ...

    @option('-t')
    def tag(self, *tags: str) -> tuple[str, ...]:
        """Tag to apply to every task."""
        return tags

    def run(self) -> None:
        self.ran.append(self)


class SubmitApp(Application, Server):
    """Submit tasks from a file."""

    name = 'submit'
    prefix = 'TH'
    ran: ClassVar = []

    @argument
    def taskfile(self, file: Path = Path('-')) -> Path:
        """Path to input task file (default: <stdin>)."""
        ...

    @option('-k')
    def auth(self, key: str) -> str:
        """Key to connect to server."""
        ...

    def run(self) -> int:
        self.ran.append(self)
        return 7 if self.auth == 'seven' else 0


class TaskApp(ApplicationGroup):
    """Work with individual tasks."""

    name = 'task'
    prefix = 'TH'
    commands = (SubmitApp,)


class Main(ApplicationGroup):
    """Run tasks from a shared queue on many machines."""

    name = 'th'
    prefix = 'TH'
    commands = (ClientApp, SubmitApp, TaskApp)
    printed: ClassVar = []

    @option('-d')
    def debug(self, enabled: bool = False) -> bool:
        """Show debugging messages."""
        ...

    @action
    def completions(self, shell: Literal['bash', 'zsh']) -> None:
        """Print the completion script for a shell and exit."""
        self.printed.append(shell)


NONE: Final[Configuration] = Configuration()


def run_client(*argv: str, environ: dict | None = None, **layers: dict) -> ClientApp:
    """Run the client on a command line and return the application that ran."""
    ClientApp.ran.clear()
    configuration = Configuration({f'{name}.toml': layer for name, layer in layers.items()})
    assert ClientApp.main(argv, environ=environ or {}, configuration=configuration) == 0
    return ClientApp.ran[0]


def fail_client(capsys: pytest.CaptureFixture, *argv: str, **sources) -> str:
    """Run the client on a bad command line and return what it reported."""
    sources = {'environ': {}, 'configuration': NONE, **sources}
    assert ClientApp.main(argv, **sources) == 2
    return capsys.readouterr().err.strip()


def plain(text: str) -> str:
    """Remove color from text."""
    return re.sub(r'\x1b\[[0-9;]*m', '', text)


# ---------------------------------------------------------------------------------------
# Declaration
# ---------------------------------------------------------------------------------------


def test_option_is_read_from_method() -> None:
    opt = Client.num_threads
    assert opt.name == 'num_threads'
    assert opt.flags == ('-N', '--num-threads')
    assert opt.metavar == 'NUM'
    assert opt.type is int
    assert opt.default == 1
    assert opt.summary == 'Number of executor threads, 0=auto.'
    assert not opt.switch and not opt.required and not opt.repeat and not opt.passthrough
    assert Server.host.passthrough
    assert Server.port.details == 'Clients and the server must agree on the port.'


def test_kinds_of_parameter() -> None:
    assert ClientApp.verbose.switch and ClientApp.verbose.metavar == ''
    assert ClientApp.level.choices == ('debug', 'info')
    assert ClientApp.tag.repeat and ClientApp.tag.default == ()
    assert Client.client_timeout.type is float
    assert TLS.tls_cert.type is Path and TLS.tls_cert.default is None
    assert SubmitApp.taskfile.flags == () and SubmitApp.taskfile.label == 'FILE'
    assert SubmitApp.auth.required


type Shade = Literal['dark', 'light']
type Depth = int


def test_a_name_made_by_a_type_statement_stands_for_its_type(capsys: pytest.CaptureFixture) -> None:
    class Paint(Application):
        """Paint a wall."""

        name = 'paint'

        @option
        def shade(self, name: Shade = 'light') -> Shade:
            """How dark the paint is."""
            ...

        @option
        def trim(self, name: Shade | None = None) -> Shade | None:
            """How dark the trim is."""
            ...

        @option
        def coats(self, num: Depth = 1) -> Depth:
            """How many coats."""
            ...

        def run(self) -> None:
            pass

    assert Paint.shade.choices == Paint.trim.choices == ('dark', 'light')
    assert Paint.coats.type is int
    given, rest = Paint.parse(['--shade', 'dark', '--coats', '2'])
    app = Paint(given, rest=rest, environ={}, configuration=NONE)
    assert (app.shade, app.trim, app.coats) == ('dark', None, 2)
    assert Paint.main(['--trim', 'grey'], environ={}, configuration=NONE) == 2
    assert capsys.readouterr().err.strip() == "paint: error: --trim: expected one of dark, light, not 'grey'"


def test_long_flag() -> None:
    assert TLS.tls_cert.flags == ('--tls-cert',)
    assert TLS.tls_enabled.flags == ('--no-tls',)

    class Group(Options):
        """Group."""

        @option
        def color(self, enabled: bool = True) -> bool:
            """Do not use color."""
            ...

        @option('-j', '--jobs', '--num-jobs')
        def workers(self, num: int = 1) -> int:
            """Number of jobs."""
            ...

    assert Group.color.flags == ('--no-color',)
    assert Group.workers.flags == ('-j', '--jobs', '--num-jobs')
    assert Group.workers.label == '--jobs'


def test_configuration_key() -> None:
    assert Server.port.key == 'server.port'
    assert TLS.tls_cert.key == 'server.tls.cert'
    assert TLS.tls_enabled.key == 'server.tls.enabled'
    assert Client.client_timeout.key == 'client.timeout'
    assert Client.num_threads.key == 'client.num_threads'
    assert ClientApp.verbose.key is None
    assert SubmitApp.taskfile.key is None
    assert Main.completions.key is None

    class Outer(Options):
        """Outer."""

        class Inner(Options):
            """Inner."""

            @option
            def depth(self, num: int = 0) -> int:
                """How deep."""
                ...

    assert Outer.section == 'outer'
    assert Outer.Inner.depth.key == 'outer.inner.depth'


def test_options_in_order() -> None:
    names = [opt.name for opt in ClientApp.options()]
    assert names == ['verbose', 'capture', 'level', 'tag', 'help', 'manual', 'num_threads',
                     'client_timeout', 'host', 'port', 'tls_cert', 'tls_enabled']
    assert list(ClientApp.sections()) == ['Options', 'Client options', 'Server options',
                                          'TLS options']
    assert [opt.name for opt in SubmitApp.arguments()] == ['taskfile']


@pytest.mark.parametrize('source, message', [
    ('''
     @option
     def port(self, num: int = 1) -> int:
         return num
     ''', r'port\(\) needs a docstring'),
    ('''
     @option
     def port(self) -> int:
         """Port."""
     ''', r'port\(\) must take one parameter after self'),
    ('''
     @option
     def port(self, low: int, high: int) -> int:
         """Port."""
     ''', r'port\(\) must take one parameter after self'),
    ('''
     @option('p')
     def port(self, num: int = 1) -> int:
         """Port."""
     ''', r"'p' is not a flag like -x or --name"),
    ('''
     @option
     def port(self, num: int | str = 1) -> int:
         """Port."""
     ''', r'one type, or one type or None'),
    ('''
     @option
     def port(self, num: list[int] = ()) -> int:
         """Port."""
     ''', r'is not a type that text can be converted to'),
    ('''
     @option
     def quiet(self, enabled: bool) -> bool:
         """Quiet."""
     ''', r'a switch needs a default'),
    ('''
     @option('-p')
     def port(self, num: int = 1) -> int:
         """Port."""

     @option('-p')
     def path(self, path: str = '') -> str:
         """Path."""
     ''', r'Bad uses -p for both port and path'),
    ('''
     @argument
     def first(self, *names: str) -> tuple:
         """First."""

     @argument
     def second(self, name: str) -> str:
         """Second."""
     ''', r'argument second cannot follow first'),
    ('''
     @argument
     def first(self, name: str = '') -> str:
         """First."""

     @argument
     def second(self, name: str) -> str:
         """Second."""
     ''', r'argument second cannot follow first'),
])
def test_mistakes_found_when_class_is_defined(source: str, message: str) -> None:
    code = 'class Bad(Options):\n    """Bad."""\n' + source.replace('\n     ', '\n    ')
    with pytest.raises(TypeError, match=message):
        exec(code, {'Options': Options, 'option': option, 'argument': argument})


@pytest.mark.parametrize('name', ['name', 'prefix', 'run', 'main', 'parent', 'rest', 'given',
                                  'commands', 'help', 'options', 'section'])
def test_name_that_every_application_has(name: str) -> None:
    code = f'''
class Bad(Options):
    """Bad."""

    @option
    def {name}(self, value: str = '') -> str:
        """Clash."""
'''
    message = rf"Bad\.{name}\(\) would replace the '{name}' that every application has"
    with pytest.raises(TypeError, match=message):
        exec(code, {'Options': Options, 'option': option})


def test_flag_can_have_a_name_the_method_cannot() -> None:
    seen = []

    class Named(Application):
        """Run something with a name."""

        name = 'named'

        @option('--name')
        def job_name(self, name: str = 'job') -> str:
            """Name of the job."""
            ...

        def run(self) -> None:
            seen.append((self.name, self.job_name))

    assert Named.main(['--name', 'nightly']) == 0
    assert seen == [('named', 'nightly')]


def test_defining_classes_leaves_subclass_checks_right() -> None:
    assert issubclass(ApplicationGroup, Application)
    assert issubclass(ClientApp, Application) and issubclass(Main, ApplicationGroup)
    assert not issubclass(ClientApp, ApplicationGroup)
    assert not issubclass(Server, Application)


def test_group_needs_docstring() -> None:
    with pytest.raises(TypeError, match='Quiet needs a docstring'):
        type('Quiet', (Options,), {})


def test_same_name_from_two_groups() -> None:

    class Task(Options):
        """Task options."""

        @option
        def port(self, num: int = 1) -> int:
            """Another port."""
            ...

    with pytest.raises(TypeError, match='Both gets port from both Task and Server'):
        type('Both', (Task, Server), {'__doc__': 'Both.'})

    class Override(Server):
        """An option may be replaced in a subclass."""

        @option('-p')
        def port(self, num: int = 2) -> int:
            """Replaced port."""
            ...

    assert Override.port.default == 2
    assert Override.port.key == 'server.port'


# ---------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------


def test_defaults() -> None:
    app = run_client()
    assert app.num_threads == 1
    assert app.client_timeout is None
    assert (app.host, app.port) == ('localhost', 50_001)
    assert app.tls_enabled is True and app.tls_cert is None
    assert app.verbose is False and app.level == 'info' and app.tag == ()


@pytest.mark.parametrize('argv', [['-N4'], ['-N', '4'], ['--num-threads', '4'],
                                  ['--num-threads=4'], ['-vN4'], ['-cvN', '4']])
def test_ways_to_give_a_value(argv: list[str]) -> None:
    assert run_client(*argv).num_threads == 4


def test_switches() -> None:
    app = run_client('-vc', '--no-tls')
    assert app.verbose is True and app.capture is True and app.tls_enabled is False


def test_values_are_converted_and_checked() -> None:
    app = run_client('-N0', '-T', '2.5', '--tls-cert', 'a.pem', '--level', 'debug')
    assert app.num_threads == 16
    assert app.client_timeout == 2.5
    assert app.tls_cert == Path('a.pem')
    assert app.level == 'debug'
    assert run_client('-T0').client_timeout is None


def test_repeated_option() -> None:
    assert run_client('-t', 'a', '--tag=b', '-tc').tag == ('a', 'b', 'c')


def test_last_value_wins() -> None:
    assert run_client('-N2', '-N3').num_threads == 3


def test_value_is_worked_out_once() -> None:
    app = run_client('-N4')
    assert (app.num_threads, app.num_threads, app.calls) == (4, 4, 1)


@pytest.mark.parametrize('argv, message', [
    (['-N', 'four'], "client: error: --num-threads: expected a whole number, not 'four'"),
    (['-N-1'], 'client: error: --num-threads: cannot be negative'),
    (['-p', '70000'], 'client: error: --port: 70000 is not a port number'),
    (['--level', 'loud'], "client: error: --level: expected one of debug, info, not 'loud'"),
    (['-N'], 'client: error: -N expects NUM'),
    (['--port'], 'client: error: --port expects NUM'),
    (['--verbose=yes'], 'client: error: --verbose does not take a value'),
    (['--num-thread', '4'],
     'client: error: unrecognized option --num-thread (did you mean --num-threads?)'),
    (['-x'], 'client: error: unrecognized option -x'),
    (['extra'], "client: error: unexpected argument 'extra'"),
    (['--no-tls', '--tls-cert', 'a.pem'],
     'client: error: --no-tls cannot be used with --tls-cert'),
])
def test_bad_command_line(capsys: pytest.CaptureFixture, argv: list[str], message: str) -> None:
    assert fail_client(capsys, *argv) == message


def test_arguments() -> None:
    SubmitApp.ran.clear()
    assert SubmitApp.main(['-k', 'key', 'tasks.txt'], environ={}, configuration=NONE) == 0
    assert SubmitApp.main(['-k', 'key'], environ={}, configuration=NONE) == 0
    assert SubmitApp.main(['-k', 'key', '--', '-odd-name'], environ={}, configuration=NONE) == 0
    assert [app.taskfile for app in SubmitApp.ran] == [Path('tasks.txt'), Path('-'),
                                                        Path('-odd-name')]


def test_argument_that_takes_all_and_negative_number() -> None:
    seen = []

    class Sum(Application):
        """Add numbers."""

        name = 'sum'

        @argument
        def scale(self, factor: float) -> float:
            """Factor to multiply by."""
            ...

        @argument
        def numbers(self, *nums: int) -> tuple[int, ...]:
            """Numbers to add."""
            return nums

        def run(self) -> None:
            seen.append(self.scale * sum(self.numbers))

    assert Sum.main(['-1.5', '2', '-4']) == 0
    assert Sum.main(['2']) == 0
    assert seen == [3.0, 0]


def test_required(capsys: pytest.CaptureFixture) -> None:
    assert SubmitApp.main([], environ={}, configuration=NONE) == 2
    assert capsys.readouterr().err.strip() == 'submit: error: --auth is required'


def test_exit_status_from_run() -> None:
    assert SubmitApp.main(['-k', 'seven'], environ={}, configuration=NONE) == 7


# ---------------------------------------------------------------------------------------
# Environment and configuration
# ---------------------------------------------------------------------------------------


def test_order_of_sources() -> None:
    user = {'server': {'port': 3}, 'client': {'num_threads': 3}}
    site = {'server': {'port': 4, 'host': 'site'}, 'client': {'num_threads': 4}}
    environ = {'TH_SERVER_PORT': '2'}
    app = run_client('-p', '1', environ=environ, site=site, user=user)
    assert (app.port, app.num_threads, app.host) == (1, 3, 'site')
    assert run_client(environ=environ, site=site, user=user).port == 2
    assert run_client(site=site, user=user).port == 3
    assert run_client(user=user, site=site).port == 4
    assert run_client(site=site).port == 4


def test_environment_and_configuration_values() -> None:
    environ = {'TH_SERVER_TLS_ENABLED': 'no', 'TH_CLIENT_TIMEOUT': '30'}
    user = {'server': {'tls': {'cert': 'a.pem'}}, 'client': {'timeout': 5}}
    app = run_client(environ=environ, user=user)
    assert app.tls_enabled is False
    assert app.client_timeout == 30.0
    assert app.tls_cert == Path('a.pem')
    assert run_client(user=user).client_timeout == 5.0


def test_application_options_are_command_line_only() -> None:
    environ = {'TH_VERBOSE': '1', 'TH_CLIENT_VERBOSE': '1', 'TH_CLIENTAPP_VERBOSE': '1'}
    assert run_client(environ=environ).verbose is False


def test_message_says_where_bad_value_came_from(capsys: pytest.CaptureFixture) -> None:
    message = fail_client(capsys, environ={'TH_SERVER_PORT': '99999'})
    assert message == 'client: error: --port: 99999 is not a port number (from TH_SERVER_PORT)'
    user = Configuration({'user.toml': {'server': {'port': 'http'}}})
    message = fail_client(capsys, configuration=user)
    assert message == ("client: error: --port: expected a whole number, not 'http' "
                       "(from user.toml)")
    user = Configuration({'user.toml': {'server': {'port': True}}})
    message = fail_client(capsys, configuration=user)
    assert message == 'client: error: --port: expected a whole number, not True (from user.toml)'
    message = fail_client(capsys, environ={'TH_SERVER_TLS_ENABLED': 'maybe'})
    assert message == ("client: error: --no-tls: expected true or false, not 'maybe' "
                       "(from TH_SERVER_TLS_ENABLED)")


def test_configure_method() -> None:

    class Configured(ClientApp):
        """Client with its own configuration."""

        def configure(self) -> Configuration:
            return Configuration({'built-in': {'server': {'host': 'configured'}}})

    Configured.ran.clear()
    assert Configured.main([], environ={}) == 0
    assert Configured.ran[0].host == 'configured'


# ---------------------------------------------------------------------------------------
# Commands and actions
# ---------------------------------------------------------------------------------------


def test_commands() -> None:
    ClientApp.ran.clear()
    SubmitApp.ran.clear()
    assert Main.main(['-d', 'client', '-N4'], environ={}, configuration=NONE) == 0
    assert Main.main(['task', 'submit', '-k', 'key', 'a.txt'], environ={}, configuration=NONE) == 0
    client, submit = ClientApp.ran[0], SubmitApp.ran[0]
    assert (client.prog, client.num_threads, client.parent.debug) == ('th client', 4, True)
    assert (submit.prog, submit.taskfile) == ('th task submit', Path('a.txt'))
    assert [prog for prog, _ in Main.tree()] == ['th', 'th client', 'th submit', 'th task',
                                                 'th task submit']


def test_command_gets_environment_and_configuration() -> None:
    ClientApp.ran.clear()
    configuration = Configuration({'user.toml': {'server': {'host': 'configured'}}})
    environ = {'TH_SERVER_PORT': '7'}
    assert Main.main(['client'], environ=environ, configuration=configuration) == 0
    assert (ClientApp.ran[0].host, ClientApp.ran[0].port) == ('configured', 7)


def test_bad_command(capsys: pytest.CaptureFixture) -> None:
    assert Main.main(['clint'], environ={}, configuration=NONE) == 2
    assert capsys.readouterr().err.strip() == ("th: error: unrecognized command 'clint' "
                                               "(did you mean client?)")
    assert Main.main(['client', '-N', 'x'], environ={}, configuration=NONE) == 2
    assert capsys.readouterr().err.startswith('th client: error: --num-threads')
    assert Main.main([], environ={}, configuration=NONE) == 2
    assert capsys.readouterr().err.strip() == ('Usage:\n  th [-h] [-d] [--completions SHELL] '
                                               '<command> [<args>...]')


def test_action(capsys: pytest.CaptureFixture) -> None:
    Main.printed.clear()
    assert Main.main(['--completions', 'zsh'], environ={}, configuration=NONE) == 0
    assert Main.printed == ['zsh']
    assert Main.main(['--completions', 'fish'], environ={}, configuration=NONE) == 2
    assert capsys.readouterr().err.strip() == ("th: error: --completions: expected one of "
                                               "bash, zsh, not 'fish'")


def test_help_comes_before_checks(capsys: pytest.CaptureFixture) -> None:
    assert SubmitApp.main(['--help'], environ={}, configuration=NONE) == 0
    assert capsys.readouterr().out.startswith('Usage:\n  submit [-h] -k KEY [-H ADDR] [-p NUM]')
    assert Main.main(['submit', '-h'], environ={}, configuration=NONE) == 0
    assert capsys.readouterr().out.startswith('Usage:\n  th submit [-h]')


# ---------------------------------------------------------------------------------------
# Usage, help and manual
# ---------------------------------------------------------------------------------------


def test_usage() -> None:
    assert usage_text(ClientApp, 'th client', width=64) == '''\
Usage:
  th client [-h] [-v] [-c] [--level NAME] [-t TAGS]... [-N NUM]
            [-T SEC] [-H ADDR] [-p NUM]
            [--no-tls | --tls-cert PATH]'''
    assert usage_text(SubmitApp, 'submit') == '''\
Usage:
  submit [-h] -k KEY [-H ADDR] [-p NUM] [FILE]'''


def test_usage_of_several_options_that_each_exclude_the_rest() -> None:
    class Pick(Application):
        """Pick one."""

        name = 'pick'

        @option
        def one(self, chosen: bool = False) -> bool:
            """The first."""
            ...

        @option(excludes=(one,))
        def two(self, count: int = 0) -> int:
            """The second."""
            ...

        @option(excludes=(one, two))
        def three(self, chosen: bool = False) -> bool:
            """The third."""
            ...

        @option('-x')
        def other(self, chosen: bool = False) -> bool:
            """Something else."""
            ...

        def run(self) -> None: ...

    class Mixed(Pick):
        """Pick one, or four with two or three."""

        @option(excludes=(Pick.one,))
        def four(self, chosen: bool = False) -> bool:
            """The fourth."""
            ...

    assert usage_text(Pick, 'pick') == 'Usage:\n  pick [-h] [--one | --two COUNT | --three] [-x]'
    assert usage_text(Mixed, 'pick', width=100) == (
        'Usage:\n  pick [-h] [--four | --one] [--two COUNT | --one] [--three | [--one] [--two COUNT]] [-x]')


def test_help() -> None:
    configuration = Configuration({'user.toml': {'client': {'num_threads': 8}}})
    app = ClientApp({'num_threads': '2'}, environ={'TH_SERVER_PORT': '7'},
                    configuration=configuration)
    assert help_text(app, width=80) == '''\
Usage:
  client [-h] [-v] [-c] [--level NAME] [-t TAGS]... [-N NUM] [-T SEC] [-H ADDR]
         [-p NUM] [--no-tls | --tls-cert PATH]

  Launch client directly, run tasks in parallel.

  Tasks are pulled from server in bundles and run locally.

Options:
  -v, --verbose               Show more messages.
  -c, --capture               Capture task output.
      --level           NAME  Lowest level of message to show (default: info).
  -t, --tag             TAGS  Tag to apply to every task.
  -h, --help                  Show this message and exit.
      --manual                Show the manual page and exit.

Client options:
  -N, --num-threads     NUM   Number of executor threads, 0=auto (default: 8,
                              from user.toml).
  -T, --client-timeout  SEC   Automatically shutdown if no tasks received
                              (default: never).

Server options:
  -H, --host            ADDR  Hostname for server (default: localhost).
  -p, --port            NUM   Port number for server (default: 7, from
                              TH_SERVER_PORT).

TLS options:
      --tls-cert        PATH  Path to TLS certificate file (default: <auto>).
      --no-tls                Disable TLS for queue interface (not recommended).'''


def test_help_for_arguments_and_commands() -> None:
    text = help_text(SubmitApp(environ={}, configuration=NONE), width=80)
    assert 'Arguments:\n  FILE                Path to input task file (default: <stdin>).' in text
    assert '  -k, --auth    KEY   Key to connect to server.' in text
    text = help_text(Main(environ={}, configuration=NONE), width=80)
    assert 'Commands:\n  client                    Launch client directly, run tasks' in text
    assert '  task                      Work with individual tasks.' in text


def test_manual() -> None:
    text = manual_text(ClientApp(parent=Main(environ={}, configuration=NONE)), width=80)
    assert text.startswith('NAME\n       th client - Launch client directly, run tasks in '
                           'parallel\n\nSYNOPSIS\n       th client [-h] [-v]')
    assert 'DESCRIPTION\n       Tasks are pulled from server in bundles' in text
    assert ('       -p, --port NUM\n              Port number for server.\n\n'
            '              Clients and the server must agree on the port.\n\n'
            '              Default: 50001.') in text
    assert '   TLS options\n       --tls-cert PATH' in text
    assert 'One of: debug, info. Default: info.' in text
    assert 'May be given more than once.' in text
    assert 'server.tls.enabled  TH_SERVER_TLS_ENABLED  --no-tls' in text
    assert 'client.timeout      TH_CLIENT_TIMEOUT      --client-timeout' in text
    text = manual_text(SubmitApp(environ={}, configuration=NONE), width=80)
    assert 'ARGUMENTS\n       FILE\n              Path to input task file' in text
    assert '       -k, --auth KEY\n              Key to connect to server.\n\n' in text
    assert 'Required.' in text
    text = manual_text(Main(environ={}, configuration=NONE), width=80)
    assert 'COMMANDS\n       client\n              Launch client directly' in text
    assert 'CONFIGURATION' not in text


def test_manual_is_written_when_not_on_a_terminal(capsys: pytest.CaptureFixture) -> None:
    assert Main.main(['client', '--manual'], environ={}, configuration=NONE) == 0
    assert capsys.readouterr().out.startswith('NAME\n       th client - ')
    page('plain text\n')
    assert capsys.readouterr().out == 'plain text\n'


def test_color() -> None:
    app = ClientApp(environ={}, configuration=NONE)
    colored = help_text(app, width=80, color=True)
    assert '\x1b[1mUsage:\x1b[0m' in colored
    assert '\x1b[36m--level\x1b[0m \x1b[33mNAME\x1b[0m' in colored
    assert plain(colored) == help_text(app, width=80)
    assert plain(manual_text(app, width=80, color=True)) == manual_text(app, width=80)


# ---------------------------------------------------------------------------------------
# Completion
# ---------------------------------------------------------------------------------------


def complete_bash(tmp_path: Path, *words: str) -> list[str]:
    """What the bash completion script offers for the last of the words typed."""
    script = tmp_path / 'completion.bash'
    script.write_text(bash_text(Main))
    typed = ' '.join(f"'{word}'" for word in words)
    code = (f'source {script}; COMP_WORDS=({typed}); COMP_CWORD={len(words) - 1}; _th; '
            'printf "%s\\n" "${COMPREPLY[@]}"')
    done = subprocess.run(['bash', '-c', code], capture_output=True, text=True, cwd=tmp_path,
                          check=True)
    return sorted(filter(None, done.stdout.splitlines()))


def test_completion_text() -> None:
    assert completion_text(Main, 'bash') == bash_text(Main)
    assert completion_text(Main, 'zsh') == zsh_text(Main)
    with pytest.raises(ValueError, match="expected one of bash, zsh, not 'fish'"):
        completion_text(Main, 'fish')


@pytest.mark.skipif(sys.platform == 'win32' or not shutil.which('bash'), reason='needs bash, and paths it can read')
def test_bash_completion(tmp_path: Path) -> None:
    (tmp_path / 'tasks.txt').touch()
    (tmp_path / 'other.pem').touch()
    assert complete_bash(tmp_path, 'th', '') == ['client', 'submit', 'task']
    assert complete_bash(tmp_path, 'th', 'cl') == ['client']
    assert complete_bash(tmp_path, 'th', '--') == ['--completions', '--debug', '--help',
                                                   '--manual']
    assert complete_bash(tmp_path, 'th', '--completions', '') == ['bash', 'zsh']
    assert complete_bash(tmp_path, 'th', 'client', '--n') == ['--no-tls', '--num-threads']
    assert complete_bash(tmp_path, 'th', 'client', '--level', '') == ['debug', 'info']
    assert complete_bash(tmp_path, 'th', 'client', '--level', '=', 'd') == ['debug']
    assert complete_bash(tmp_path, 'th', 'client', '--level', '=') == ['debug', 'info']
    assert complete_bash(tmp_path, 'th', 'client', '--tls-cert', 'o') == ['other.pem']
    assert complete_bash(tmp_path, 'th', 'client', '-N', 'task') == []
    assert complete_bash(tmp_path, 'th', '-d', 'task', '') == ['submit']
    assert complete_bash(tmp_path, 'th', 'task', 'submit', '-') == [
        '--auth', '--help', '--host', '--manual', '--port', '-H', '-h', '-k', '-p']
    assert complete_bash(tmp_path, 'th', 'task', 'submit', '-k', 'key', 't') == ['tasks.txt']


def test_zsh_completion(tmp_path: Path) -> None:
    text = zsh_text(Main)
    assert text.startswith('#compdef th\n')
    for spec in [
        "'(-N --num-threads)'{-N+,--num-threads=}'[Number of executor threads, 0=auto]:NUM: '",
        "'(--level)'--level='[Lowest level of message to show]:NAME:(debug info)'",
        "'(--tls-cert --no-tls)'--tls-cert="
        "'[Path to TLS certificate file (default\\: <auto>)]:PATH:_files'",
        "'(--no-tls --tls-cert)'--no-tls"
        "'[Disable TLS for queue interface (not recommended)]'",
        "'*'{-t+,--tag=}'[Tag to apply to every task]:TAGS: '",
        "'(- *)'{-h,--help}'[Show this message and exit]'",
        "'::FILE:_files'",
        "'client:Launch client directly, run tasks in parallel'",
        'submit) _th_task_submit ;;',
    ]:
        assert spec in text
    if shutil.which('zsh'):
        script = tmp_path / '_th'
        script.write_text(text)
        subprocess.run(['zsh', '-n', str(script)], check=True)


def test_parameter_type_that_cannot_be_made_from_text() -> None:
    from datetime import datetime

    class When(Application):
        """Show a time."""

        name = 'when'

        @option
        def since(self, time: datetime | None = None) -> datetime | None:
            """Earliest time."""
            ...

        def run(self) -> None:
            pass

    assert When.main([], environ={}, configuration=NONE) == 0
    with pytest.raises(TypeError, match=r'When\.since\(\): datetime cannot be made from text - '
                                        r'annotate the parameter as str and convert it in'):
        When.main(['--since', '2026-12-06'], environ={}, configuration=NONE)
