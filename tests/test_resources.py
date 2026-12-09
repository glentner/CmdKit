# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for options whose bodies yield, and for what an application undoes when done."""


# standard libs
from collections.abc import Generator, Iterator
from pathlib import Path
from typing import ClassVar, Final, TextIO

# external libs
import pytest

# internal libs
from cmdkit.app import Application, ApplicationGroup
from cmdkit.config import Configuration
from cmdkit.help import help_text
from cmdkit.options import Options, action, argument, option, setting

NONE: Final[Configuration] = Configuration()


class Copy(Application):
    """Copy a file."""

    name = 'copy'
    events: ClassVar[list] = []

    @argument
    def source(self, path: Path) -> Generator[TextIO]:
        """Path to read from."""
        self.events.append('open source')
        try:
            with open(path) as stream:
                yield stream
        finally:
            self.events.append('close source')

    @option('-o')
    def output(self, path: Path = Path('out.txt')) -> Generator[TextIO]:
        """Path to write to."""
        if path.suffix != '.txt':
            raise ValueError('must end in .txt')
        self.events.append('open output')
        try:
            with open(path, 'w') as stream:
                yield stream
        finally:
            self.events.append('close output')

    @option('-n')
    def count(self, num: int = 1) -> int:
        """Number of times to copy."""
        if num < 1:
            raise ValueError('must be at least 1')
        self.events.append('count')
        return num

    @option
    def fail(self, enabled: bool = False) -> bool:
        """Fail after copying."""
        ...

    def run(self) -> None:
        self.events.append('run')
        assert self.output is self.output
        assert not self.source.closed and not self.output.closed
        self.output.write(self.source.read() * self.count)
        self.streams = (self.source, self.output)
        if self.fail:
            raise RuntimeError('failed')


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working directory with something to copy and something to keep."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'in.txt').write_text('line\n')
    (tmp_path / 'keep.txt').write_text('keep\n')
    Copy.events.clear()
    return tmp_path


def copy(*argv: str) -> int:
    return Copy.main(argv, environ={}, configuration=NONE)


def test_what_is_yielded_is_the_value(files: Path) -> None:
    assert copy('in.txt', '-n', '2') == 0
    assert (files / 'out.txt').read_text() == 'line\nline\n'
    assert Copy.source.required
    assert Copy.output.resource and not Copy.count.resource


def test_opened_last_and_closed_in_reverse_after_run(files: Path) -> None:
    assert copy('in.txt', '-o', 'new.txt') == 0
    assert Copy.events == ['count', 'open source', 'open output', 'run', 'close output',
                           'close source']


def test_closed_when_run_raises(files: Path) -> None:
    with pytest.raises(RuntimeError, match='failed'):
        copy('in.txt', '--fail')
    assert Copy.events[-2:] == ['close output', 'close source']
    assert (files / 'out.txt').read_text() == 'line\n'


def test_body_sees_the_exception_from_run(files: Path) -> None:

    class Careful(Copy):
        """Copy a file, and say how it went."""

        @option
        def report(self, path: Path = Path('report.txt')) -> Generator[TextIO]:
            """Path to write a report to."""
            with open(path, 'w') as stream:
                try:
                    yield stream
                except RuntimeError as exc:
                    stream.write(f'error: {exc}\n')
                    raise
                stream.write('done\n')  # Not reached when run raises

    assert Careful.main(['in.txt'], environ={}, configuration=NONE) == 0
    assert (files / 'report.txt').read_text() == 'done\n'
    with pytest.raises(RuntimeError, match='failed'):
        Careful.main(['in.txt', '--fail'], environ={}, configuration=NONE)
    assert (files / 'report.txt').read_text() == 'error: failed\n'


def test_nothing_is_opened_for_a_bad_command_line(files: Path,
                                                  capsys: pytest.CaptureFixture) -> None:
    assert copy('in.txt', '-o', 'keep.txt', '-n', '0') == 2
    assert capsys.readouterr().err.strip() == 'copy: error: --count: must be at least 1'
    assert Copy.events == []
    assert (files / 'keep.txt').read_text() == 'keep\n'
    assert copy('-o', 'keep.txt') == 2
    assert capsys.readouterr().err.strip() == 'copy: error: PATH is required'
    assert (files / 'keep.txt').read_text() == 'keep\n'


def test_body_can_reject_before_it_yields(files: Path, capsys: pytest.CaptureFixture) -> None:
    assert copy('in.txt', '-o', 'out.dat') == 2
    assert capsys.readouterr().err.strip() == 'copy: error: --output: must end in .txt'
    assert Copy.events == ['count', 'open source', 'close source']


def test_help_opens_nothing(files: Path, capsys: pytest.CaptureFixture) -> None:
    assert copy('in.txt', '-o', 'keep.txt', '--help') == 0
    assert '(default: out.txt)' in capsys.readouterr().out
    assert Copy.events == []
    assert (files / 'keep.txt').read_text() == 'keep\n'
    assert not (files / 'out.txt').exists()


def test_application_made_without_main_is_closed_by_hand(files: Path) -> None:
    app = Copy({'source': 'in.txt'}, environ={}, configuration=NONE)
    assert 'Path to write to (default: out.txt).' in help_text(app, width=80)
    assert Copy.events == []
    with app.exit_stack:
        assert app.source.read() == 'line\n'
        assert Copy.events == ['open source']
    assert app.source.closed
    assert Copy.events == ['open source', 'close source']


def test_exit_stack_is_for_anything_else_to_undo(files: Path) -> None:

    class Tidy(Copy):
        """Copy a file and say so."""

        def run(self) -> None:
            self.exit_stack.callback(self.events.append, 'tidy')
            super().run()

    assert Tidy.main(['in.txt'], environ={}, configuration=NONE) == 0
    assert Copy.events[-3:] == ['tidy', 'close output', 'close source']


class Logging(Options):
    """Logging settings."""

    @setting
    def logging_file(self, path: Path | None = None) -> Generator[TextIO | None]:
        """Path to a file that messages are added to."""
        if path is None:
            yield None
        else:
            with open(path, 'a') as stream:
                yield stream
            Tool.events.append('close log')


class ShowApp(Application):
    """Show that the log of the group is open."""

    name = 'show'

    def run(self) -> None:
        assert isinstance(self.parent, Tool)
        log = self.parent.logging_file
        assert log is not None and not log.closed
        log.write('shown\n')
        Tool.events.append('run')


class Tool(ApplicationGroup, Logging):
    """A group that keeps a log open for its commands."""

    name = 'tool'
    commands = (ShowApp,)
    events: ClassVar[list] = []


def test_resource_of_a_group_is_open_while_its_command_runs(tmp_path: Path) -> None:
    Tool.events.clear()
    configuration = Configuration({'user.toml': {'logging': {'file': str(tmp_path / 'log')}}})
    assert Tool.main(['show'], environ={}, configuration=configuration) == 0
    assert Tool.events == ['run', 'close log']
    assert (tmp_path / 'log').read_text() == 'shown\n'
    assert Tool(environ={}, configuration=NONE).logging_file is None


def test_body_that_yields_must_say_so() -> None:
    with pytest.raises(TypeError, match=r'output\(\): a body that yields is a resource and '
                                        r'must be annotated as returning Generator'):

        class Wrong(Options):
            """Options with a resource that is annotated as something else."""

            @option
            def output(self, path: Path = Path('-')) -> Iterator[TextIO]:
                """Path to write to."""
                with open(path, 'w') as stream:
                    yield stream

    with pytest.raises(TypeError, match=r'output\(\): a body that yields is a resource'):

        class Never(Options):
            """Options with something annotated as a resource that is not one."""

            @option
            def output(self, path: Path = Path('-')) -> Generator[TextIO]:  # ty: ignore
                """Path to write to."""
                return open(path, 'w')


def test_action_cannot_yield() -> None:
    with pytest.raises(TypeError, match=r'show\(\): an action cannot yield'):

        class Wrong(Options):
            """Options with an action that yields."""

            @action
            def show(self) -> Generator[None]:
                """Show something and exit."""
                yield
