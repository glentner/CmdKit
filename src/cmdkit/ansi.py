# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Color and style for text on a terminal.

Each helper returns the text with the codes around it, or the text alone when color is not
in use, so a program writes the same line either way::

    from cmdkit.ansi import bold, green, red, style

    print(green('ok'), 'all tests pass')
    print(style('3 failed', 'bold', 'red'))
    print(red('error:', color=sys.stderr), message, file=sys.stderr)

Color is in use when the text is going to a terminal, and never when ``NO_COLOR`` is set
(see `use_color`). The helpers decide for standard output unless told otherwise with
``color=``: true or false, or the stream the text is for.
"""


# standard libs
import os
import re
import sys
from enum import StrEnum
from typing import Final, Protocol, TextIO

# public interface
__all__ = ['Ansi', 'black', 'blue', 'bold', 'cyan', 'faint', 'green', 'italic', 'magenta', 'red',
           'strip', 'style', 'underline', 'use_color', 'white', 'yellow']


class Ansi(StrEnum):
    """
    The codes that change how a terminal shows the text after them.

    Each is the text of the code, so it can be written as it is:
    ``f'{Ansi.BOLD}{Ansi.RED}stop{Ansi.RESET}'``.
    """

    RESET = '\x1b[0m'
    BOLD = '\x1b[1m'
    FAINT = '\x1b[2m'
    ITALIC = '\x1b[3m'
    UNDERLINE = '\x1b[4m'
    REVERSE = '\x1b[7m'
    BLACK = '\x1b[30m'
    RED = '\x1b[31m'
    GREEN = '\x1b[32m'
    YELLOW = '\x1b[33m'
    BLUE = '\x1b[34m'
    MAGENTA = '\x1b[35m'
    CYAN = '\x1b[36m'
    WHITE = '\x1b[37m'
    BRIGHT_BLACK = '\x1b[90m'
    BRIGHT_RED = '\x1b[91m'
    BRIGHT_GREEN = '\x1b[92m'
    BRIGHT_YELLOW = '\x1b[93m'
    BRIGHT_BLUE = '\x1b[94m'
    BRIGHT_MAGENTA = '\x1b[95m'
    BRIGHT_CYAN = '\x1b[96m'
    BRIGHT_WHITE = '\x1b[97m'

    @classmethod
    def named(cls, name: str) -> Ansi:
        """The code with a name, written in any case and with ``-`` or ``_`` (``bright-red``)."""
        try:
            return cls[name.strip().upper().replace('-', '_')]
        except KeyError:
            known = ', '.join(member.name.lower().replace('_', '-') for member in cls)
            raise ValueError(f'no style is called {name!r} (there are: {known})') from None


CODES: Final[re.Pattern[str]] = re.compile(r'\x1b\[[0-9;]*m')


def understands(stream: TextIO) -> bool:
    """Whether the terminal a stream writes to acts on the codes (asked only on Windows)."""
    if sys.platform != 'win32':
        return True
    import ctypes
    import msvcrt
    try:
        kernel = getattr(ctypes, 'windll').kernel32  # noqa: B009
        console = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_ulong()
        if not kernel.GetConsoleMode(console, ctypes.byref(mode)):
            return False
        processed = 0x0004  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        if mode.value & processed:
            return True
        return bool(kernel.SetConsoleMode(console, mode.value | processed))
    except (OSError, ValueError, AttributeError):
        return False


def use_color(stream: TextIO | None = None) -> bool:
    """
    Whether to color text written to a stream (default: standard output).

    Never if ``NO_COLOR`` is set in the environment, and always if ``FORCE_COLOR`` is.
    Otherwise, only if the stream is a terminal, and not one that says it is ``dumb``.
    """
    found: TextIO = sys.stdout if stream is None else stream
    if os.environ.get('NO_COLOR'):
        return False
    if os.environ.get('FORCE_COLOR'):
        return True
    try:
        terminal = found.isatty()
    except (AttributeError, ValueError):  # Not a file, or one that is closed
        return False
    return terminal and os.environ.get('TERM') != 'dumb' and understands(found)


def style(text: object, *styles: Ansi | str, color: bool | TextIO | None = None) -> str:
    """
    Text in one or more styles, each an `Ansi` code or its name (``'bold'``, ``'red'``).

    The codes are added only if color is in use: ``color`` is true or false, or the stream
    that the text is for, and is otherwise decided for standard output (see `use_color`).
    """
    text = str(text)
    codes = ''.join(code if isinstance(code, Ansi) else Ansi.named(code) for code in styles)
    if not text or not codes:
        return text
    wanted = color if isinstance(color, bool) else use_color(color)
    return f'{codes}{text}{Ansi.RESET}' if wanted else text


def strip(text: str) -> str:
    """Text without any of the codes in it, as it would be written to a file."""
    return CODES.sub('', text)


class Styler(Protocol):
    """A function that puts text in one style: what `bold`, `red` and the rest are."""

    __name__: str

    def __call__(self, text: object, *, color: bool | TextIO | None = None) -> str: ...


def styler(code: Ansi) -> Styler:
    """A function that puts text in one style (see `style`)."""

    def apply(text: object, *, color: bool | TextIO | None = None) -> str:
        return style(text, code, color=color)

    apply.__name__ = apply.__qualname__ = code.name.lower()
    apply.__doc__ = (f'Text in {code.name.lower()}, if color is in use: ``color`` is true or '
                     f'false, or the stream that the text is for (see `style`).')
    return apply


bold: Final[Styler] = styler(Ansi.BOLD)
faint: Final[Styler] = styler(Ansi.FAINT)
italic: Final[Styler] = styler(Ansi.ITALIC)
underline: Final[Styler] = styler(Ansi.UNDERLINE)
black: Final[Styler] = styler(Ansi.BLACK)
red: Final[Styler] = styler(Ansi.RED)
green: Final[Styler] = styler(Ansi.GREEN)
yellow: Final[Styler] = styler(Ansi.YELLOW)
blue: Final[Styler] = styler(Ansi.BLUE)
magenta: Final[Styler] = styler(Ansi.MAGENTA)
cyan: Final[Styler] = styler(Ansi.CYAN)
white: Final[Styler] = styler(Ansi.WHITE)
