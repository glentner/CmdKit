# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for exit statuses, for what ends a program, and for a program's own defaults."""


# standard libs
import contextlib
import signal
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path
from typing import ClassVar, Final

# external libs
import pytest

# internal libs
from cmdkit.app import Application, ApplicationGroup
from cmdkit.config import Configuration, ConfigurationError
from cmdkit.exit import ExitStatus, Failure
from cmdkit.help import help_text
from cmdkit.options import ArgumentError, Options, option

NONE: Final[Configuration] = Configuration()


class NotReady(Exception):
    """The service is starting."""


class StillNotReady(NotReady):
    """The service has been starting for a long time."""


class Fragile(Application):
    """Fail in the way that is asked for."""

    name = 'fragile'
    exceptions = {
        ConnectionError: ExitStatus.UNAVAILABLE,
        NotReady: ExitStatus.TEMPORARY,
    }
    raised: ClassVar[dict[str, BaseException]] = {
        'argument': ArgumentError('that cannot be used'),
        'config': ConfigurationError('fragile.toml: that is not right'),
        'failure': Failure('no token', ExitStatus.NO_PERMISSION),
        'plain-failure': Failure('it did not work'),
        'quiet': Failure(status=3),
        'interrupt': KeyboardInterrupt(),
        'refused': ConnectionRefusedError('nothing is listening'),
        'not-ready': StillNotReady('try again in a minute'),
        'bug': ZeroDivisionError('division by zero'),
        'pipe': BrokenPipeError(32, 'Broken pipe'),
        'exit': SystemExit(9),
    }

    @option
    def how(self, name: str = '') -> str:
        """How to fail."""
        ...

    def run(self) -> int | None:
        if self.how in self.raised:
            raise self.raised[self.how]
        return int(self.how) if self.how else None


def fragile(how: str) -> int:
    return Fragile.main(['--how', how] if how else [], environ={}, configuration=NONE)


def test_statuses_are_the_numbers_that_are_understood() -> None:
    assert (ExitStatus.SUCCESS, ExitStatus.FAILURE, ExitStatus.USAGE) == (0, 1, 2)
    assert (ExitStatus.DATA, ExitStatus.SOFTWARE, ExitStatus.CONFIG) == (65, 70, 78)
    assert ExitStatus.INTERRUPT == ExitStatus.signal(signal.SIGINT) == 130
    assert ExitStatus.TERMINATED == ExitStatus.signal(signal.SIGTERM) == 143
    assert ExitStatus.CONFIG.name == 'CONFIG' and isinstance(ExitStatus.CONFIG, int)


@pytest.mark.skipif(not hasattr(signal, 'SIGPIPE'), reason='no SIGPIPE on this platform')
def test_broken_pipe_is_the_signal() -> None:
    assert ExitStatus.signal(signal.SIGPIPE) == ExitStatus.BROKEN_PIPE


@pytest.mark.skipif(sys.platform == 'win32', reason='the names are those of Unix')
def test_the_named_statuses_are_those_of_the_system() -> None:
    import os
    names = {'DATA': 'DATAERR', 'NO_INPUT': 'NOINPUT', 'NO_USER': 'NOUSER', 'NO_HOST': 'NOHOST',
             'UNAVAILABLE': 'UNAVAILABLE', 'SOFTWARE': 'SOFTWARE', 'OS_ERROR': 'OSERR',
             'OS_FILE': 'OSFILE', 'CANNOT_CREATE': 'CANTCREAT', 'IO_ERROR': 'IOERR',
             'TEMPORARY': 'TEMPFAIL', 'PROTOCOL': 'PROTOCOL', 'NO_PERMISSION': 'NOPERM',
             'CONFIG': 'CONFIG'}
    for ours, theirs in names.items():
        assert ExitStatus[ours] == getattr(os, f'EX_{theirs}')


def test_status_of_a_process_that_was_run() -> None:
    assert ExitStatus.of(0) == 0
    assert ExitStatus.of(3) == 3
    assert ExitStatus.of(-signal.SIGTERM) == 143
    assert ExitStatus.of(-9) == 137


def test_run_returns_the_status() -> None:
    assert fragile('') == 0
    assert fragile('7') == 7

    class Coded(Application):
        """Say it did not work."""

        name = 'coded'

        def run(self) -> int:
            return ExitStatus.TEMPORARY

    status = Coded.main([], environ={}, configuration=NONE)
    assert status == 75 and type(status) is int


def test_a_wrong_command_line_and_wrong_configuration_differ(capsys: pytest.CaptureFixture) -> None:
    assert fragile('argument') == ExitStatus.USAGE
    assert capsys.readouterr().err == 'fragile: error: that cannot be used\n'
    assert fragile('config') == ExitStatus.CONFIG
    assert capsys.readouterr().err == 'fragile: error: fragile.toml: that is not right\n'
    assert Fragile.main(['--nope'], environ={}, configuration=NONE) == ExitStatus.USAGE
    assert capsys.readouterr().err == 'fragile: error: unrecognized option --nope\n'
    wrong = Configuration({'fragile.toml': {'nothing': {'here': 1}}})
    assert Fragile.main([], environ={}, configuration=wrong) == ExitStatus.CONFIG
    assert capsys.readouterr().err == ('fragile: error: fragile.toml: nothing is called '
                                       'nothing.here\n')


def test_failure_has_its_own_status(capsys: pytest.CaptureFixture) -> None:
    assert fragile('failure') == ExitStatus.NO_PERMISSION
    assert capsys.readouterr().err == 'fragile: error: no token\n'
    assert fragile('plain-failure') == ExitStatus.FAILURE
    assert capsys.readouterr().err == 'fragile: error: it did not work\n'
    assert Failure().status == 1 and Failure('x', 9).status == 9


def test_failure_with_no_message_says_nothing(capsys: pytest.CaptureFixture) -> None:
    assert fragile('quiet') == 3
    assert capsys.readouterr() == ('', '')


def test_interrupt_ends_quietly(capsys: pytest.CaptureFixture) -> None:
    assert fragile('interrupt') == ExitStatus.INTERRUPT
    assert capsys.readouterr() == ('', '')


def test_the_program_says_which_exception_is_which_status(capsys: pytest.CaptureFixture) -> None:
    assert fragile('refused') == ExitStatus.UNAVAILABLE  # Found by a class it is made from
    assert capsys.readouterr().err == 'fragile: error: nothing is listening\n'
    assert fragile('not-ready') == ExitStatus.TEMPORARY
    assert capsys.readouterr().err == 'fragile: error: try again in a minute\n'


def test_an_exception_that_is_not_listed_is_raised(capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(ZeroDivisionError):
        fragile('bug')
    with pytest.raises(SystemExit) as raised:
        fragile('exit')
    assert raised.value.code == 9
    assert capsys.readouterr() == ('', '')


def test_what_a_class_lists_is_added_to_what_it_is_made_from(capsys: pytest.CaptureFixture) -> None:

    class Patient(Fragile):
        """Fail, but think better of some of it."""

        exceptions = {
            StillNotReady: ExitStatus.TIMEOUT,  # The closest class decides
            ZeroDivisionError: ExitStatus.SOFTWARE,
        }

    def patient(how: str) -> int:
        return Patient.main(['--how', how], environ={}, configuration=NONE)

    assert patient('not-ready') == ExitStatus.TIMEOUT
    assert patient('refused') == ExitStatus.UNAVAILABLE
    assert patient('argument') == ExitStatus.USAGE
    assert patient('bug') == ExitStatus.SOFTWARE
    assert capsys.readouterr().err.splitlines()[-1] == 'fragile: error: division by zero'
    assert Fragile.exit_status('fragile', ZeroDivisionError()) is None


def test_a_function_can_decide(capsys: pytest.CaptureFixture) -> None:
    seen: list[BaseException] = []

    def note(exc: BaseException) -> int | None:
        seen.append(exc)
        return None if 'really' in str(exc) else 42

    class Noted(Fragile):
        """Fail, and have a function look at it."""

        exceptions = {ZeroDivisionError: note, NotReady: note}
        raised: ClassVar[dict[str, BaseException]] = {
            **Fragile.raised, 'really': NotReady('really not ready')}

    assert Noted.main(['--how', 'bug'], environ={}, configuration=NONE) == 42
    assert len(seen) == 1 and isinstance(seen[0], ZeroDivisionError)
    assert capsys.readouterr() == ('', '')  # The function is how the user is told
    with pytest.raises(NotReady, match='really'):  # None: the exception is not caught
        Noted.main(['--how', 'really'], environ={}, configuration=NONE)
    assert len(seen) == 2


def test_a_pipe_broken_somewhere_else_is_not_hidden() -> None:
    with pytest.raises(BrokenPipeError):
        fragile('pipe')


@pytest.mark.skipif(sys.platform == 'win32', reason='pipes close differently on Windows')
def test_reader_that_stops_reading_ends_the_program_quietly(tmp_path: Path) -> None:
    script = tmp_path / 'numbers.py'
    script.write_text('''
import sys
from cmdkit import Application

class Numbers(Application):
    """Print numbers for ever."""
    name = 'numbers'
    def run(self) -> None:
        number = 0
        while True:
            print(number)
            number += 1

sys.exit(Numbers.main())
''')
    with subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process:
        assert process.stdout is not None and process.stderr is not None
        assert process.stdout.readline() == b'0\n'
        process.stdout.close()
        status = process.wait(timeout=30)
        said = process.stderr.read()
    assert status == ExitStatus.BROKEN_PIPE
    assert said == b''


@pytest.mark.skipif(sys.platform == 'win32', reason='pipes close differently on Windows')
def test_reader_that_is_gone_before_anything_is_written(tmp_path: Path) -> None:
    script = tmp_path / 'late.py'
    script.write_text('''
import sys
from cmdkit import Application

class Late(Application):
    """Print one line, once told to."""
    name = 'late'
    def run(self) -> None:
        sys.stdin.readline()
        print('too late')

sys.exit(Late.main())
''')
    with subprocess.Popen([sys.executable, str(script)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        assert process.stdin and process.stdout and process.stderr
        process.stdout.close()
        process.stdin.write(b'go\n')
        process.stdin.close()
        status = process.wait(timeout=30)
        said = process.stderr.read()
    assert status == ExitStatus.BROKEN_PIPE
    assert said == b''  # Nothing from Python about a flush that failed, either


def test_what_was_opened_is_closed_knowing_that_it_failed(capsys: pytest.CaptureFixture) -> None:
    events: list[str] = []

    class Careful(Fragile):
        """Fail with something open."""

        @option
        def store(self, name: str = 'db') -> Generator[str]:
            """What to keep things in."""
            try:
                yield name
            except ConnectionError as exc:
                events.append(f'undo ({exc})')
                raise
            else:
                events.append('keep')
            finally:
                events.append(f'close after {capsys.readouterr().err.strip()!r}')

    assert Careful.main([], environ={}, configuration=NONE) == 0
    assert events == ['keep', "close after ''"]
    events.clear()
    assert Careful.main(['--how', 'refused'], environ={}, configuration=NONE) == 69
    # The user was told before anything was closed
    assert events == ['undo (nothing is listening)',
                      "close after 'fragile: error: nothing is listening'"]


def test_something_open_can_take_the_exception_as_its_own() -> None:

    class Forgiving(Fragile):
        """Fail with something open that does not mind."""

        @option
        def net(self, name: str = 'net') -> Generator[str]:
            """What to fall into."""
            with contextlib.suppress(ConnectionError, ZeroDivisionError):
                yield name

    assert Forgiving.main(['--how', 'refused'], environ={}, configuration=NONE) == 69
    assert Forgiving.main(['--how', 'bug'], environ={}, configuration=NONE) == 1


def test_error_in_closing_is_reported_too(capsys: pytest.CaptureFixture) -> None:

    class Leaky(Fragile):
        """Fail when done."""

        @option
        def store(self, name: str = 'db') -> Generator[str]:
            """What to keep things in."""
            yield name
            raise Failure('could not save', ExitStatus.IO_ERROR)

    assert Leaky.main([], environ={}, configuration=NONE) == ExitStatus.IO_ERROR
    assert capsys.readouterr().err == 'fragile: error: could not save\n'


def test_a_program_can_tell_the_user_its_own_way(capsys: pytest.CaptureFixture) -> None:

    class Loud(Fragile):
        """Fail loudly."""

        @classmethod
        def report_error(cls, prog: str, exc: BaseException) -> None:
            print(f'{prog.upper()} FAILED: {exc}')

    assert Loud.main(['--how', 'refused'], environ={}, configuration=NONE) == 69
    assert capsys.readouterr() == ('FRAGILE FAILED: nothing is listening\n', '')


def test_a_group_handles_what_its_commands_do_not(capsys: pytest.CaptureFixture) -> None:

    class Tools(ApplicationGroup):
        """Tools that fail."""

        name = 'tools'
        commands = (Fragile,)
        exceptions = {ZeroDivisionError: ExitStatus.SOFTWARE}

    def tools(*argv: str) -> int:
        return Tools.main(argv, environ={}, configuration=NONE)

    assert tools('fragile', '--how', 'refused') == ExitStatus.UNAVAILABLE
    assert capsys.readouterr().err == 'tools fragile: error: nothing is listening\n'
    assert tools('fragile', '--how', 'bug') == ExitStatus.SOFTWARE
    assert capsys.readouterr().err == 'tools: error: division by zero\n'
    assert tools() == ExitStatus.USAGE
    assert capsys.readouterr().err.startswith('Usage:')
    assert tools('nope') == ExitStatus.USAGE


# A program's own defaults
# ---------------------------------------------------------------------------------------


class Output(Options):
    """Output."""

    @option
    def output_format(self, name: str = 'text') -> str:
        """How to write results."""
        ...

    @option
    def output_width(self, columns: int = 80) -> int:
        """Columns to write in."""
        ...


class Report(Application, Output):
    """Write a report."""

    name = 'report'
    config_defaults = {'output': {'format': 'json', 'width': '120'}}
    ran: ClassVar[list[tuple[str, int]]] = []

    def run(self) -> None:
        self.ran.append((self.output_format, self.output_width))


def report(*argv: str, environ: dict[str, str] | None = None,
           configuration: Configuration = NONE) -> tuple[str, int]:
    Report.ran.clear()
    assert Report.main(argv, environ=environ or {}, configuration=configuration) == 0
    return Report.ran[0]


def test_the_program_has_defaults_of_its_own() -> None:
    assert report() == ('json', 120)  # In place of text and 80, and converted like any other


def test_everything_else_comes_before_them() -> None:
    files = Configuration({'user.toml': {'output': {'format': 'yaml'}}})
    assert report(configuration=files) == ('yaml', 120)
    assert report(environ={'REPORT_OUTPUT_FORMAT': 'csv'}, configuration=files) == ('csv', 120)
    assert report('--output-format', 'html', environ={'REPORT_OUTPUT_FORMAT': 'csv'},
                  configuration=files) == ('html', 120)
    assert files.layers == {'user.toml': {'output': {'format': 'yaml'}}}  # Not changed


def test_help_shows_them_as_the_defaults() -> None:
    text = help_text(Report(environ={}, configuration=NONE), width=100)
    assert 'How to write results (default: json).' in text
    assert 'Columns to write in (default: 120).' in text
    files = Configuration({'user.toml': {'output': {'format': 'yaml'}}})
    text = help_text(Report(environ={}, configuration=files), width=100)
    assert 'How to write results (default: yaml, from user.toml).' in text


def test_a_default_that_belongs_to_nothing_is_reported(capsys: pytest.CaptureFixture) -> None:

    class Mistaken(Report):
        """Write a report, with a default for nothing."""

        config_defaults = {'output': {'colour': True}}

    assert Mistaken.main([], environ={}, configuration=NONE) == ExitStatus.CONFIG
    assert capsys.readouterr().err == ("report: error: the program's defaults: nothing is "
                                       "called output.colour (did you mean output.format?)\n")


def test_a_default_that_is_wrong_says_where_it_is_from(capsys: pytest.CaptureFixture) -> None:

    class Mistaken(Report):
        """Write a report, with a default that is not a number."""

        config_defaults = {'output': {'width': 'wide'}}

    assert Mistaken.main([], environ={}, configuration=NONE) == ExitStatus.USAGE
    assert capsys.readouterr().err == ("report: error: --output-width: expected a whole number, "
                                       "not 'wide' (from the program's defaults)\n")


def test_commands_have_the_defaults_of_the_top_level_application() -> None:

    class Suite(ApplicationGroup):
        """Reports of every kind."""

        name = 'suite'
        commands = (Report,)
        config_defaults = {'output': {'format': 'pdf'}}

    Report.ran.clear()
    assert Suite.main(['report'], environ={}, configuration=NONE) == 0
    assert Report.ran == [('pdf', 80)]  # Those of the command are not used below a group
