# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for color and style on a terminal."""


# standard libs
import io
import sys

# external libs
import pytest

# internal libs
from cmdkit import ansi
from cmdkit.ansi import Ansi, bold, green, red, strip, style, use_color


class Terminal(io.StringIO):
    """A stream that says it is a terminal."""

    def isatty(self) -> bool:
        if self.closed:
            raise ValueError('I/O operation on closed file')
        return True


@pytest.fixture(autouse=True)
def plain_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ('NO_COLOR', 'FORCE_COLOR', 'TERM'):
        monkeypatch.delenv(name, raising=False)
    # Windows asks the console itself, and the terminals here are not consoles
    monkeypatch.setattr('cmdkit.ansi.understands', lambda stream: True)


def test_a_code_is_its_text() -> None:
    assert f'{Ansi.BOLD}{Ansi.RED}stop{Ansi.RESET}' == '\x1b[1m\x1b[31mstop\x1b[0m'
    assert Ansi.named('bright-red') is Ansi.BRIGHT_RED
    assert Ansi.named(' Bold ') is Ansi.BOLD
    with pytest.raises(ValueError, match=r"no style is called 'loud' \(there are: reset, bold"):
        Ansi.named('loud')


def test_color_is_for_terminals() -> None:
    assert use_color(Terminal())
    assert not use_color(io.StringIO())


def test_the_environment_decides_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('FORCE_COLOR', '1')
    assert use_color(io.StringIO())
    monkeypatch.setenv('NO_COLOR', '1')
    assert not use_color(Terminal())
    monkeypatch.setenv('NO_COLOR', '')  # Set to nothing is not set
    monkeypatch.delenv('FORCE_COLOR')
    assert use_color(Terminal())
    monkeypatch.setenv('TERM', 'dumb')
    assert not use_color(Terminal())


def test_standard_output_is_asked_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, 'stdout', Terminal())
    assert use_color()
    assert red('no') == '\x1b[31mno\x1b[0m'
    monkeypatch.setattr(sys, 'stdout', io.StringIO())
    assert not use_color()
    assert red('no') == 'no'


def test_a_closed_stream_has_no_color() -> None:
    stream = Terminal()
    stream.close()
    assert not use_color(stream)


def test_style_takes_codes_and_names() -> None:
    assert style('stop', 'bold', Ansi.RED, color=True) == '\x1b[1m\x1b[31mstop\x1b[0m'
    assert style('stop', 'bold', Ansi.RED, color=False) == 'stop'
    assert style(3, 'green', color=True) == '\x1b[32m3\x1b[0m'
    assert style('', 'bold', color=True) == ''
    assert style('as it is', color=True) == 'as it is'
    with pytest.raises(ValueError, match='no style is called'):
        style('stop', 'loud', color=True)


def test_color_can_be_the_stream_the_text_is_for() -> None:
    assert bold('x', color=Terminal()) == '\x1b[1mx\x1b[0m'
    assert bold('x', color=io.StringIO()) == 'x'


def test_each_helper_is_named_for_its_style() -> None:
    assert green.__name__ == 'green' and 'green' in (green.__doc__ or '')
    for name in ('bold', 'faint', 'italic', 'underline', 'black', 'red', 'green', 'yellow',
                 'blue', 'magenta', 'cyan', 'white'):
        helper = getattr(ansi, name)
        assert helper('x', color=True) == f'{Ansi.named(name)}x{Ansi.RESET}'
        assert name in ansi.__all__


def test_strip_removes_the_codes() -> None:
    text = f'{bold("Usage:", color=True)} {style("--flag", "cyan", "underline", color=True)}'
    assert strip(text) == 'Usage: --flag'
    assert strip('nothing to remove') == 'nothing to remove'
