# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""The tests shown in the guide to testing a program, kept here so that they are run."""


# standard libs
from collections.abc import Generator
from pathlib import Path
from typing import Final, TextIO

# external libs
import pytest

# internal libs
from cmdkit import Application, ArgumentError, Configuration, Options, option
from cmdkit.types import Port


class Server(Options):
    """Server options."""

    @option('-p')
    def port(self, num: Port = Port(8080)) -> Port:
        """Port to listen on."""
        if num < 1024:
            raise ValueError('ports below 1024 need privileges')
        return num


class Serve(Application, Server):
    """Serve the files in a directory."""

    name = 'serve'

    @option('-l')
    def log(self, path: Path | None = None) -> Generator[TextIO | None]:
        """Path to write a line to for each request."""
        if path is None:
            yield None
        else:
            with open(path, 'a') as stream:
                yield stream

    def run(self) -> None:
        print(f'serving on port {self.port}')
        if self.log:
            print('started', file=self.log)


NOTHING: Final[Configuration] = Configuration()


def run(*argv: str, environ: dict[str, str] | None = None,
        configuration: Configuration = NOTHING) -> int:
    """Run the program as a user would, but in this process and with nothing of ours."""
    return Serve.main(argv, environ=environ or {}, configuration=configuration)


def test_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert run('--port', '9000') == 0
    assert capsys.readouterr().out == 'serving on port 9000\n'


def test_rejects_a_bad_port(capsys: pytest.CaptureFixture[str]) -> None:
    assert run('-p', '80') == 2
    assert capsys.readouterr().err == 'serve: error: --port: ports below 1024 need privileges\n'


def test_reads_the_environment(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(environ={'SERVE_SERVER_PORT': '9001'}) == 0
    assert capsys.readouterr().out == 'serving on port 9001\n'


def test_reads_configuration(capsys: pytest.CaptureFixture[str]) -> None:
    settings = Configuration({'test': {'server': {'port': 9002}}})
    assert run(configuration=settings) == 0
    assert run('-p', '9003', configuration=settings) == 0
    assert capsys.readouterr().out == 'serving on port 9002\nserving on port 9003\n'


def test_reads_a_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / 'serve.toml'
    path.write_text('[server]\nport = 80\n')
    assert run(configuration=Configuration.from_files([path])) == 2
    message = capsys.readouterr().err
    assert 'ports below 1024 need privileges (from ' in message and 'serve.toml' in message


def test_one_option() -> None:
    app = Serve({'port': '9000'}, environ={}, configuration=NOTHING)
    assert app.port == 9000
    with pytest.raises(ArgumentError, match='--port: expected a whole number from 1 to 65535'):
        _ = Serve({'port': 'http'}, environ={}, configuration=NOTHING).port


def test_closes_what_it_opened(tmp_path: Path) -> None:
    app = Serve({'log': str(tmp_path / 'requests.log')}, environ={}, configuration=NOTHING)
    with app.exit_stack:
        app.check()
        stream = app.log
        assert stream is not None and not stream.closed
        app.run()
    assert stream.closed
    assert (tmp_path / 'requests.log').read_text() == 'started\n'


def test_help(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('COLUMNS', '80')
    monkeypatch.setenv('NO_COLOR', '1')
    assert run('--help') == 0
    assert '-p, --port    NUM   Port to listen on (default: 8080).' in capsys.readouterr().out
