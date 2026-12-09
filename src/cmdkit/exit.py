# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
What a program tells whoever ran it when it ends: its exit status.

`ExitStatus` names the numbers that shells, schedulers and other programs already
understand. An application maps the exceptions that can end it to these (see
`Application.exceptions <cmdkit.app.Application.exceptions>`), and `Failure` ends a
program from anywhere with a message and a status::

    class Client(Application):
        \"\"\"Run tasks from the server.\"\"\"

        name = 'client'
        exceptions = {
            ConnectionRefusedError: ExitStatus.UNAVAILABLE,
            TimeoutError: ExitStatus.TEMPORARY,
        }

        def run(self) -> None:
            if not self.token:
                raise Failure('no token for this server', ExitStatus.NO_PERMISSION)
            ...
"""


# standard libs
import contextlib
import os
import sys
from enum import IntEnum

# public interface
__all__ = ['ExitStatus', 'Failure', 'describe']


class ExitStatus(IntEnum):
    """
    The exit statuses that mean something to whoever ran the program.

    Zero is success and anything else is failure. One is failure of any kind, and two is
    what almost every program gives for a command line it could not use. Those from 64 to
    78 are the ones that ``sysexits.h`` gave names to, which say what kind of thing went
    wrong, so that a script or a scheduler can tell a mistake that will happen again from
    trouble that may pass. A shell reports a program that a signal ended as 128 plus the
    number of the signal, and a program that ends itself for the same reason says the same.

    Each is an `int`, so it is what `Application.run <cmdkit.app.Application.run>` returns
    and what `sys.exit` takes.
    """

    SUCCESS = 0
    """The program did what was asked."""

    FAILURE = 1
    """What was asked could not be done, and there is no better word for why."""

    USAGE = 2
    """The command line could not be used: an unknown option, a value that is not valid."""

    DATA = 65
    """What the user gave the program to work on is wrong (``EX_DATAERR``)."""

    NO_INPUT = 66
    """A file to read is not there or cannot be read (``EX_NOINPUT``)."""

    NO_USER = 67
    """A user that was named does not exist (``EX_NOUSER``)."""

    NO_HOST = 68
    """A host that was named does not exist (``EX_NOHOST``)."""

    UNAVAILABLE = 69
    """Something the program needs is not there to answer, such as a server (``EX_UNAVAILABLE``)."""

    SOFTWARE = 70
    """The program itself is wrong: a mistake in it was found (``EX_SOFTWARE``)."""

    OS_ERROR = 71
    """The operating system could not do something, such as start a process (``EX_OSERR``)."""

    OS_FILE = 72
    """A file that belongs to the system is missing or wrong (``EX_OSFILE``)."""

    CANNOT_CREATE = 73
    """A file to write could not be created (``EX_CANTCREAT``)."""

    IO_ERROR = 74
    """Reading or writing failed part of the way (``EX_IOERR``)."""

    TEMPORARY = 75
    """It did not work this time and may work later: try again (``EX_TEMPFAIL``)."""

    PROTOCOL = 76
    """The other end of a connection said something that made no sense (``EX_PROTOCOL``)."""

    NO_PERMISSION = 77
    """The user is not allowed to do this (``EX_NOPERM``)."""

    CONFIG = 78
    """Something in configuration is wrong or missing (``EX_CONFIG``)."""

    TIMEOUT = 124
    """The time allowed ran out (what ``timeout`` gives)."""

    CANNOT_EXECUTE = 126
    """A command was found and could not be run (what a shell gives)."""

    NOT_FOUND = 127
    """A command was not found (what a shell gives)."""

    INTERRUPT = 130
    """The user stopped the program from the keyboard (128 plus ``SIGINT``)."""

    BROKEN_PIPE = 141
    """What read the output of the program stopped reading it (128 plus ``SIGPIPE``)."""

    TERMINATED = 143
    """The program was told to end (128 plus ``SIGTERM``)."""

    @staticmethod
    def signal(number: int) -> int:
        """The status of a program that the signal with this number ended (128 plus it)."""
        return 128 + number

    @staticmethod
    def of(returncode: int) -> int:
        """
        The status to pass on for a process the program ran, from its return code.

        `subprocess` gives a process that a signal ended the number of the signal below
        zero. That becomes what a shell would say (128 plus the number), and anything
        else is passed on as it is.
        """
        return 128 - returncode if returncode < 0 else returncode


class Failure(Exception):
    """
    End the program with a message and a status (default: `ExitStatus.FAILURE`).

    Raise it anywhere below `Application.run <cmdkit.app.Application.run>`. The message is
    reported as other errors are, and with no message nothing is said, which is how to
    pass on the status of another program that has already said why.
    """

    def __init__(self, message: str = '', status: int = ExitStatus.FAILURE) -> None:
        """Initialize with what to tell the user and the status to end with."""
        super().__init__(message)
        self.status = int(status)


def describe(exc: BaseException) -> str:
    """
    What an exception says, as the user is told it.

    An error from the operating system is put as programs usually put it, the file first
    (``notes.txt: No such file or directory``). Anything else is the text of the exception.
    """
    if isinstance(exc, OSError) and exc.strerror:
        return ': '.join(str(part) for part in (exc.filename, exc.strerror) if part)
    return str(exc)


def interrupted(exc: BaseException) -> int:
    """End quietly when the user stops the program from the keyboard."""
    return ExitStatus.INTERRUPT


def broken_pipe(exc: BaseException) -> int | None:
    """
    End quietly if whatever read standard output or standard error has stopped reading.

    That is not a failure of the program (``program | head`` is how it happens), so nothing
    is reported. A pipe that broke anywhere else is left to be handled as any other error.
    """
    broken = False
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except BrokenPipeError:
            broken = True
            # So that closing the stream when Python exits does not fail as well
            with contextlib.suppress(OSError, ValueError):
                os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())
        except (OSError, ValueError):
            pass
    return ExitStatus.BROKEN_PIPE if broken else None
