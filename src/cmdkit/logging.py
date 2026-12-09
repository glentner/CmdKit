# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Logging for a program: on the terminal in color, and in files, as text or as JSON.

Mix `Logging` into an application and its messages go where the user says, with nothing to
set up::

    from cmdkit import Application
    from cmdkit.logging import Logging, get_logger

    log = get_logger(__name__)

    class Server(Application, Logging):
        \"\"\"Serve tasks to clients.\"\"\"

        name = 'server'

        def run(self) -> None:
            log.info('Listening')

That gives the program ``--log-level``, ``--log-file`` and ``--log-json``, and a
``logging`` section in its configuration files:

.. code-block:: toml

    [logging]
    level = "info"
    style = "detailed"

    [logging.file]
    path = "{log}/{name}-{host}.log"
    rotate = "@daily"
    compress = "gzip"
    keep = 30

    [logging.json]
    path = "{log}/{name}-{host}.jsonl"
    rotate = "512MB"

The parts can be used without the group: `StreamHandler`, `FileHandler`, `Formatter` and
`JSONFormatter` are handlers and formatters for the `logging` module of Python, which this
module adds to and does not replace. Any logger works with them, and `get_logger` gives
one that also has `Logger.trace` and keeps what is given by name with a message
(``log.info('Task done', task=7, seconds=1.25)``).

A file has one writer. A second program that is given the same path while the first is
running writes to a file of its own, with a number in the name (see `Claim`), so two
programs never start a new file under each other.
"""


# standard libs
import contextlib
import errno
import functools
import importlib
import itertools
import json
import logging
import os
import queue
import re
import shutil
import socket
import sys
import threading
import uuid
from collections.abc import Callable, Generator, Iterator, Mapping
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Final, Literal, TextIO, cast

# internal libs
from cmdkit.ansi import Ansi, use_color
from cmdkit.options import Options, option, setting
from cmdkit.types import ByteSize, Cron, NonNegative

# public interface
__all__ = ['LEVELS', 'STYLES', 'TRACE', 'Claim', 'Console', 'FileHandler', 'Formatter',
           'JSONFormatter', 'LogFile', 'LogJSON', 'Logger', 'Logging', 'Rotation',
           'StreamHandler', 'get_logger']


TRACE: Final[int] = 5
"""A level below ``DEBUG``, for what is only worth seeing when following every step."""

logging.addLevelName(TRACE, 'TRACE')

type Level = Literal['trace', 'debug', 'info', 'warning', 'error', 'critical']

LEVELS: Final[dict[str, int]] = {
    'trace': TRACE, 'debug': logging.DEBUG, 'info': logging.INFO, 'warning': logging.WARNING,
    'error': logging.ERROR, 'critical': logging.CRITICAL,
}
"""The number of each level, by the name it has in configuration."""

COLORS: Final[tuple[tuple[int, Ansi], ...]] = (
    (logging.CRITICAL, Ansi.MAGENTA), (logging.ERROR, Ansi.RED), (logging.WARNING, Ansi.YELLOW),
    (logging.INFO, Ansi.GREEN), (logging.DEBUG, Ansi.BLUE), (TRACE, Ansi.CYAN),
)

STYLES: Final[dict[str, str]] = {
    'default': ('%(ansi_bold)s%(ansi_level)s%(levelname)8s%(ansi_reset)s '
                '%(ansi_faint)s[%(name)s]%(ansi_reset)s %(message)s'),
    'brief': '%(ansi_bold)s%(ansi_level)s%(levelname)s%(ansi_reset)s %(message)s',
    'detailed': ('%(ansi_faint)s%(asctime)s.%(msecs)03d %(hostname_short)s%(ansi_reset)s '
                 '%(ansi_bold)s%(ansi_level)s%(levelname)8s%(ansi_reset)s '
                 '%(ansi_faint)s[%(name)s]%(ansi_reset)s %(message)s'),
    'system': ('%(asctime)s.%(msecs)03d %(hostname_short)s %(process)d %(levelname)8s '
               '[%(name)s] %(message)s'),
}
"""
The format of each named style. Add one with ``STYLES['name'] = '...'``.

A format is written as for `logging.Formatter`, with ``%(name)s`` where something about
the message goes. Besides what `logging.LogRecord` has there are:

- ``hostname`` and ``hostname_short``: the name of the machine, in full and up to the
  first dot;
- ``relative_name``: the name of the logger after its first part (``server`` for
  ``th.server``);
- ``elapsed``: seconds since the program started, ``elapsed_ms``, the same in whole
  milliseconds, and ``elapsed_hms``, the same as ``dd-hh:mm:ss.sss``;
- ``app_id``: an identifier that this run of the program has and no other does;
- ``ansi_level``: the color for the level of the message, and ``ansi_reset``,
  ``ansi_bold``, ``ansi_faint``, ``ansi_red`` and so on for every `~cmdkit.ansi.Ansi`
  code. These are empty when color is not in use, as in a file.
"""

DATES: Final[str] = '%Y-%m-%d %H:%M:%S'

COMPRESSORS: Final[dict[str, tuple[str, str]]] = {
    'gzip': ('gzip', '.gz'),
    'bzip2': ('bz2', '.bz2'),
    'xz': ('lzma', '.xz'),
    'zstd': ('compression.zstd', '.zst'),
}
"""The module that compresses in each way, and what it puts after the name of a file."""


RECORD: Final[frozenset[str]] = frozenset({*vars(logging.makeLogRecord({})), 'message', 'asctime', 'taskName'})
"""The names of what every `logging.LogRecord` has."""

LINE: Final[tuple[str, ...]] = ('time', 'level', 'name', 'message', 'host', 'pid')
"""The names of what every line of JSON has, in the order they are written."""


class Logger(logging.Logger):
    """
    A logger that takes values to keep with a message, and has `trace`.

    Anything given by name with a message is kept with it::

        log.info('Task done', task=task.id, seconds=1.25, retried=False)

    That is the same as giving ``extra={'task': task.id, ...}`` to any logger, with less
    to type, and `JSONFormatter` writes each value under its name. ``exc_info``,
    ``stack_info``, ``stacklevel`` and ``extra`` mean what they always have. A name that
    every message already has (``name``, ``process``, ``module``, ``level``, ``host``,
    ...) cannot be given: that is a `TypeError`, and not a value that is quietly lost.
    """

    TAKEN: ClassVar[frozenset[str]] = RECORD | frozenset(LINE)

    if TYPE_CHECKING:
        # Declared so that a type checker allows any name to be given with a message
        def debug(self, msg: object, *args: object, **fields: Any) -> None: ...
        def info(self, msg: object, *args: object, **fields: Any) -> None: ...
        def warning(self, msg: object, *args: object, **fields: Any) -> None: ...
        def error(self, msg: object, *args: object, **fields: Any) -> None: ...
        def critical(self, msg: object, *args: object, **fields: Any) -> None: ...
        def exception(self, msg: object, *args: object, **fields: Any) -> None: ...
        def log(self, level: int, msg: object, *args: object, **fields: Any) -> None: ...

    def trace(self, msg: object, *args: object, **fields: Any) -> None:
        """Log a message at the `TRACE` level."""
        if self.isEnabledFor(TRACE):
            fields['stacklevel'] = fields.get('stacklevel', 1) + 1  # Not this method
            self._log(TRACE, msg, args, **fields)

    # The first three are always given by position, and so cannot be taken for values
    def _log(self, level: int, msg: object, args: Any, /,  # pyright: ignore[reportIncompatibleMethodOverride]
             exc_info: Any = None, extra: Mapping[str, object] | None = None, stack_info: bool = False,
             stacklevel: int = 1, **fields: object) -> None:
        """Log a message (what every method for a level calls), with what was given by name."""
        if fields:
            for name in sorted(self.TAKEN.intersection(fields)):
                raise TypeError(f'{name!r} cannot be given with a message, because every '
                                f'message has one already: call it something else')
            extra = {**(extra or {}), **fields}
        super()._log(level, msg, args, exc_info, extra, stack_info, stacklevel + 1)


def get_logger(name: str) -> Logger:
    """
    The logger with a name (as `logging.getLogger`), as a `Logger`.

    It is the same logger that `logging.getLogger` gives for the name, wherever it is
    asked for, with `Logger.trace` added and with values given by name kept with a message.
    """
    found = logging.getLogger(name)
    if type(found) is logging.Logger:
        found.__class__ = Logger
    if not isinstance(found, Logger):
        raise TypeError(f'the logger called {name!r} is a {type(found).__name__}, which '
                        f'something else set up: use logging.getLogger and log(TRACE, ...)')
    return found


@functools.cache
def hostname() -> str:
    """The name of this machine."""
    return socket.gethostname()


@functools.cache
def app_id() -> str:
    """An identifier for this run of the program."""
    return str(uuid.uuid4())


def hms(seconds: float) -> str:
    """A number of seconds as days, hours, minutes and seconds: ``dd-hh:mm:ss.sss``."""
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(int(minutes), 60)
    days, hours = divmod(hours, 24)
    return f'{days:02d}-{hours:02d}:{minutes:02d}:{seconds:06.3f}'


class Formatter(logging.Formatter):
    """
    Lay out a message in a style: one of those in `STYLES`, or a format of your own.

    With ``color`` the level and the parts around it are colored (see `STYLES` for what
    a format can show).
    """

    def __init__(self, style: str = 'default', *, color: bool = False) -> None:
        """Initialize with the name of a style, or a format."""
        if style not in STYLES and '%(' not in style:
            raise ValueError(f'no style is called {style!r}: there are {", ".join(STYLES)}, '
                             f'or give a format like "%(levelname)s %(message)s"')
        super().__init__(STYLES.get(style, style), DATES)
        self.color = color
        self.codes = {f'ansi_{code.name.lower()}': str(code) if color else '' for code in Ansi}
        try:
            self.format(logging.LogRecord('name', logging.INFO, '', 0, '', (), None))
        except KeyError as exc:
            raise ValueError(f'a message has nothing called {exc.args[0]} to show') from None
        except (TypeError, ValueError):
            raise ValueError(f'{style!r} is not a format like "%(levelname)s %(message)s"') from None

    def formatMessage(self, record: logging.LogRecord) -> str:
        """Lay out the record, with what this module adds to it."""
        elapsed = record.relativeCreated / 1000
        level = next((code for least, code in COLORS if record.levelno >= least), '')
        return (self._fmt or '') % {
            **vars(record), **self.codes, 'ansi_level': str(level) if self.color else '',
            'hostname': hostname(), 'hostname_short': hostname().partition('.')[0],
            'relative_name': record.name.partition('.')[2] or record.name,
            'elapsed': elapsed, 'elapsed_ms': int(elapsed * 1000), 'elapsed_hms': hms(elapsed),
            'app_id': app_id(),
        }


class JSONFormatter(logging.Formatter):
    """
    Lay out a message as one line of JSON, for a file that programs read.

    Each line is an object with ``time`` (ISO 8601, with the offset from UTC), ``level``,
    ``name``, ``message``, ``host`` and ``pid``. Whatever is given by name with the
    message is added under that name, so that it can be asked for later::

        log.info('Task done', task=task.id, seconds=1.25)

    That is with a `Logger`. With any other logger the values are given as ``extra``, and
    one whose name is one of the six above is left out.

    An exception that is logged is under ``exception``, as the text Python shows for it.
    Values that JSON cannot hold are written as their text.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Lay out the record."""
        when = datetime.fromtimestamp(record.created).astimezone()
        entry: dict[str, Any] = {
            'time': when.isoformat(timespec='milliseconds'), 'level': record.levelname,
            'name': record.name, 'message': record.getMessage(),
            'host': hostname().partition('.')[0], 'pid': record.process,
        }
        for key, value in vars(record).items():
            if key not in RECORD and key not in entry:
                entry[key] = value
        if record.exc_info and not record.exc_text:
            record.exc_text = self.formatException(record.exc_info)
        if record.exc_text:
            entry['exception'] = record.exc_text
        if record.stack_info:
            entry['stack'] = self.formatStack(record.stack_info)
        return json.dumps(entry, default=str, ensure_ascii=False)


class StreamHandler(logging.StreamHandler):
    """
    Show messages on a stream (default: standard error), colored if it is a terminal.

    ``color`` is whether to color them, in place of asking `~cmdkit.ansi.use_color`.
    """

    def __init__(self, stream: TextIO | None = None, *, level: int = logging.WARNING,
                 style: str = 'default', color: bool | None = None) -> None:
        """Initialize with the least severe level to show and the style to show it in."""
        stream = sys.stderr if stream is None else stream
        super().__init__(stream)
        self.setLevel(level)
        self.setFormatter(Formatter(style, color=use_color(stream) if color is None else color))


class Rotation:
    """
    When to close a log file and start another: at a size, or on a schedule.

    A size is written as a `~cmdkit.types.ByteSize` (``512MB``) and a schedule as a
    `~cmdkit.types.Cron` (``@daily``, or ``0 1 * * 0`` for one o'clock every Sunday
    morning). One of `size` and `schedule` is set and the other is None.
    """

    size: ByteSize | None
    """The size to close a file at, if this is a size."""

    schedule: Cron | None
    """The times to close a file at, if this is a schedule."""

    def __init__(self, text: str | int) -> None:
        """Make from the text of a size or of a schedule."""
        self.text = ' '.join(str(text).split())
        self.size = None
        self.schedule = None
        try:
            self.size = ByteSize(text)
        except ValueError:
            try:
                self.schedule = Cron(self.text)
            except ValueError:
                raise ValueError(f'expected a size like 512MB or a schedule like @daily or '
                                 f'"0 1 * * 0", not {text!r}') from None
        if self.size is not None and self.size < 1:
            raise ValueError('a file cannot be closed at no size at all')

    def __str__(self) -> str:
        return self.text

    def __repr__(self) -> str:
        return f'{type(self).__name__}({self.text!r})'

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Rotation) and self.text == other.text

    def __hash__(self) -> int:
        return hash(self.text)


class Claim:
    """
    The sole use of a log file, by this process, for as long as the process holds it.

    A file that two programs write to cannot be closed and started again by either of
    them safely. So each file has a second, small file beside it (``server.log.lock``)
    that its writer keeps locked. A program that finds the lock taken tries
    ``server-2.log``, then ``server-3.log``, as far as ``limit``, and `path` is the file
    it may write. The lock is the operating system's and goes when the process does,
    however it ends, so nothing is left to clear up after a crash.

    Where files cannot be locked (some network file systems) the path is used as it is.
    A lock is also only sure to be seen by programs on the same machine, so put the name
    of the host in the path of a file that programs on several machines write to.
    """

    BUSY: ClassVar[frozenset[int]] = frozenset({errno.EACCES, errno.EAGAIN, errno.EDEADLK})
    BEYOND: ClassVar[int] = 1 << 30

    path: Path
    """The file that this process may write: the one asked for, or one with a number."""

    def __init__(self, path: str | os.PathLike[str], limit: int = 100) -> None:
        """Take the file, or the first of its numbered names that no one else holds."""
        wanted = Path(path).expanduser().absolute()
        wanted.parent.mkdir(parents=True, exist_ok=True)
        self.pid = os.getpid()
        self.sidecar: Path | None = None
        self.descriptor: int | None = None
        self.path = wanted.with_name(f'{wanted.stem}-pid{self.pid}{wanted.suffix}')
        numbered = (wanted.with_name(f'{wanted.stem}-{number}{wanted.suffix}')
                    for number in range(2, limit + 1))
        for candidate in itertools.chain([wanted], numbered):
            held = self.take(candidate.with_name(f'{candidate.name}.lock'))
            if held is not False:  # Ours, or there are no locks here to take
                self.path = wanted if held is None else candidate
                break

    def take(self, sidecar: Path) -> bool | None:
        """Lock the file beside a log file: whether it is ours, or None if nothing can be locked."""
        while True:
            descriptor = os.open(sidecar, os.O_RDWR | os.O_CREAT, 0o644)
            try:
                if sys.platform == 'win32':  # A lock there stops reading, so it is past what is written
                    import msvcrt
                    os.lseek(descriptor, self.BEYOND, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                    os.lseek(descriptor, 0, os.SEEK_SET)
                else:
                    import fcntl
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                os.close(descriptor)
                if exc.errno in self.BUSY:
                    return False
                with contextlib.suppress(OSError):
                    sidecar.unlink()
                return None
            try:  # Whoever held it before may have removed it since it was opened here
                current = sys.platform == 'win32' or os.path.samestat(os.fstat(descriptor), os.stat(sidecar))
            except FileNotFoundError:
                current = False
            if current:
                owner = {'pid': self.pid, 'host': hostname(),
                         'since': datetime.now().astimezone().isoformat(timespec='seconds')}
                os.ftruncate(descriptor, 0)
                os.write(descriptor, f'{json.dumps(owner)}\n'.encode())
                self.sidecar, self.descriptor = sidecar, descriptor
                return True
            os.close(descriptor)

    def release(self) -> None:
        """Give the file up (which a process forked from the one that took it cannot do)."""
        descriptor, self.descriptor = self.descriptor, None
        if descriptor is None or self.sidecar is None:
            return
        ours = os.getpid() == self.pid
        if ours and sys.platform != 'win32':  # Removed while locked, so no one takes a dead name
            with contextlib.suppress(OSError):
                self.sidecar.unlink()
        os.close(descriptor)
        if ours and sys.platform == 'win32':
            with contextlib.suppress(OSError):
                self.sidecar.unlink()


class FileHandler(logging.Handler):
    """
    Write messages to a file that only this process writes (see `Claim`).

    With a `Rotation` the file is closed at a size or on a schedule and another started.
    The closed file has the time it was closed at after its name
    (``server.log.20260301-000000``), so closed files sort by name in the order they were
    written. They are then tidied in the background: with ``keep``, only that many of the
    latest are kept, and with ``compress`` (``gzip``, ``bzip2``, ``xz`` or ``zstd``) those
    are compressed. Tidying that is cut short is finished the next time the file is opened.

    `path` is the file that is written, which has a number in its name if another
    program held the one asked for. The default formatter is ``Formatter('system')``; use
    `JSONFormatter` for a file of JSON lines.
    """

    path: Path
    """The file that is written (see `Claim.path`)."""

    def __init__(self, path: str | os.PathLike[str], *, level: int = logging.NOTSET,
                 formatter: logging.Formatter | None = None, rotate: Rotation | None = None,
                 compress: str | None = None, keep: int = 0) -> None:
        """Take the file and open it to add to."""
        super().__init__(level)
        if compress is not None and compress not in COMPRESSORS:
            raise ValueError(f'expected one of {", ".join(COMPRESSORS)}, not {compress!r}')
        self.setFormatter(formatter or Formatter('system'))
        self.wanted = Path(path)
        self.rotate, self.compress, self.keep = rotate, compress, keep
        self.stream: Any = None
        self.worker: threading.Thread | None = None
        self.open()

    def open(self) -> None:
        """Take the file, open it, and see to what was left from before."""
        self.claim = Claim(self.wanted)
        self.path = self.claim.path
        self.pid = os.getpid()
        self.pattern = re.compile(rf'{re.escape(self.path.name)}\.(\d{{8}}-\d{{6}})(?:_(\d+))?'
                                  rf'(\.gz|\.bz2|\.xz|\.zst)?(\.partial)?')
        try:
            self.stream = self.path.open('ab')
        except OSError:
            self.claim.release()
            raise
        self.size = os.fstat(self.stream.fileno()).st_size
        self.due: datetime | None = None
        if self.rotate is not None and self.rotate.schedule is not None:
            since = datetime.fromtimestamp(self.path.stat().st_mtime) if self.size else None
            self.due = self.rotate.schedule.after(since)
        self.pending: queue.SimpleQueue[bool] = queue.SimpleQueue()
        self.worker = None
        if self.compress or self.keep:
            self.worker = threading.Thread(target=self.work, name=f'tidy {self.path.name}', daemon=True)
            self.worker.start()
            self.pending.put(True)

    def emit(self, record: logging.LogRecord) -> None:
        """Write a record, in a new file if it is time for one."""
        try:
            data = f'{self.format(record)}\n'.encode('utf-8', 'backslashreplace')
            if self.stream is None:
                return
            if os.getpid() != self.pid:  # Forked: the file belongs to the other process
                self.stream.close()
                self.claim.release()
                self.open()
            if self.is_due(record.created, len(data)):
                self.start_new()
            self.stream.write(data)
            self.stream.flush()
            self.size += len(data)
        except Exception:
            self.handleError(record)

    def is_due(self, created: float, length: int) -> bool:
        """Whether a record of this length, made at this time, belongs in a new file."""
        if self.rotate is None:
            return False
        if self.rotate.size is not None:
            return self.size > 0 and self.size + length > self.rotate.size
        return self.due is not None and created >= self.due.timestamp()

    def start_new(self) -> Path:
        """Close the file under a name with the time in it and start another (returns it)."""
        self.acquire()
        try:
            now = datetime.now()
            stamp = min(self.due, now) if self.due is not None else now
            marked = f'{stamp:%Y%m%d-%H%M%S}'
            found = (self.pattern.fullmatch(path.name) for path in self.path.parent.iterdir())
            taken = [int(match[2] or 0) for match in found if match and match[1] == marked]
            again = f'_{max(taken) + 1}' if taken else ''  # Closed twice in the one second
            closed = self.path.with_name(f'{self.path.name}.{marked}{again}')
            self.stream.close()
            os.rename(self.path, closed)
            self.stream = self.path.open('ab')
            self.size = 0
            if self.rotate is not None and self.rotate.schedule is not None:
                self.due = self.rotate.schedule.after(now)
            if self.worker is not None:
                self.pending.put(True)
            return closed
        finally:
            self.release()

    def closed(self) -> list[Path]:
        """The files closed earlier, oldest first. One left half compressed is removed."""
        found = []
        for path in self.path.parent.iterdir():
            if (match := self.pattern.fullmatch(path.name)) is None:
                continue
            if match[4]:
                path.unlink(missing_ok=True)
            else:
                found.append((match[1], int(match[2] or 0), path))
        return [path for _, _, path in sorted(found)]

    def tidy(self) -> None:
        """
        Remove the closed files beyond those to keep, and compress the rest.

        This is done in the background whenever a file is closed. It can be stopped at any
        point and done again: a file is compressed under another name and takes its own
        only when it is whole.
        """
        closed = self.closed()
        if self.keep:
            for path in closed[:-self.keep]:
                path.unlink(missing_ok=True)
            closed = closed[-self.keep:]
        if self.compress is None:
            return
        module, ending = COMPRESSORS[self.compress]
        opener = importlib.import_module(module).open
        for path in closed:
            if path.suffix in {ending for _, ending in COMPRESSORS.values()}:
                continue
            target = path.with_name(f'{path.name}{ending}')
            partial = target.with_name(f'{target.name}.partial')
            with open(path, 'rb') as source, opener(partial, 'wb') as packed:
                shutil.copyfileobj(source, packed)
            os.replace(partial, target)
            path.unlink()

    def work(self) -> None:
        """Tidy each time a file is closed, until the handler is."""
        while self.pending.get():
            try:
                self.tidy()
            except Exception as exc:
                if logging.raiseExceptions:
                    print(f'cmdkit.logging: {self.path}: could not tidy closed files: {exc}', file=sys.stderr)

    def close(self) -> None:
        """Close the file and give it up, once the closed files are tidied."""
        self.acquire()
        try:
            stream, self.stream = self.stream, None
            if stream is not None:
                stream.close()
                self.claim.release()
        finally:
            self.release()
        worker, self.worker = self.worker, None
        if worker is not None and os.getpid() == self.pid:
            self.pending.put(False)
            worker.join()
        super().close()


class Sinks:
    """Where the messages of the program go: a handler of each kind on the root logger."""

    open: ClassVar[dict[str, list[tuple[Any, logging.Handler]]]] = {}
    before: ClassVar[int | None] = None

    @classmethod
    def listen(cls) -> None:
        """Have the root logger pass on all that the least demanding handler wants."""
        root = logging.getLogger()
        levels = [stack[-1][1].level for stack in cls.open.values() if stack]
        if levels:
            cls.before = root.level if cls.before is None else cls.before
            root.setLevel(min(levels))
        elif cls.before is not None:
            root.setLevel(cls.before)
            cls.before = None

    @classmethod
    @contextlib.contextmanager
    def sink[H: logging.Handler](cls, kind: str, settings: Any,
                                 make: Callable[[], H]) -> Iterator[H]:
        """
        Send messages to a handler for as long as this is entered.

        There is one handler of a kind at a time. A command takes over from the group it
        belongs to, which gets its own back afterward, and if both ask for the same thing
        then the one that is there is used.
        """
        root = logging.getLogger()
        stack = cls.open.setdefault(kind, [])
        if stack and stack[-1][0] == settings:
            yield cast('H', stack[-1][1])
            return
        handler = make()
        if stack:
            root.removeHandler(stack[-1][1])
        stack.append((settings, handler))
        root.addHandler(handler)
        cls.listen()
        try:
            yield handler
        finally:
            root.removeHandler(handler)
            stack.pop()
            handler.close()
            if stack:
                root.addHandler(stack[-1][1])
            cls.listen()


def report(prog: str, message: str) -> bool:
    """
    Log what ended the program, as a critical message, if the program is logging.

    Returns whether the user has now seen it: false if nothing here shows messages on
    the terminal (`~cmdkit.app.Application.report_error` then writes the line itself).
    """
    if not any(Sinks.open.values()):
        return False
    logging.getLogger(prog.replace(' ', '.')).critical(message)
    return bool(Sinks.open.get('console'))


def place(app: Options, text: str) -> Path:
    """The path of a log file, from how it is written in configuration."""
    fields = {'log': str(app.context.default.log), 'name': app.prog.replace(' ', '-'),
              'host': hostname().partition('.')[0], 'pid': os.getpid()}
    try:
        return Path(text.format_map(fields)).expanduser().absolute()
    except KeyError as exc:
        known = ', '.join(f'{{{name}}}' for name in fields)
        raise ValueError(f'{{{exc.args[0]}}} is not something a path can have: there '
                         f'are {known}') from None
    except (IndexError, ValueError):
        raise ValueError(f'{text!r} has a {{ or }} that is not around a name') from None


class Console(Options, section='logging'):
    """
    Logging.

    Options for a program that shows its messages on standard error.

    ``--log-level`` (``logging.level`` in configuration) is the least severe message to
    show: ``trace``, ``debug``, ``info``, ``warning`` (the default), ``error`` or
    ``critical``. ``logging.style`` is how messages look: a name in `STYLES`, or a format.

    The handler is put on the root logger just before the program runs and is taken off
    when it is done. ``self.logging_level`` is the number of the level.
    """

    @option('--log-level')
    def logging_level(self, level: Level = 'warning') -> Generator[int]:
        """Least severe message to show."""
        number, style = LEVELS[level], self.logging_style
        with Sinks.sink('console', (number, style),
                        lambda: StreamHandler(level=number, style=style)):
            yield number

    @setting
    def logging_style(self, name: str = 'default') -> str:
        """
        How messages look: default, brief, detailed, system, or a format.

        A format is written as for the logging module of Python, such as
        ``%(asctime)s %(levelname)s %(message)s``.
        """
        Formatter(name)
        return name


class LogFile(Options, section='logging.file'):
    """
    Logging.

    Options for a program that can write its messages to a file (see `FileHandler`).

    ``--log-file`` (``logging.file.path`` in configuration) is the file, and there is no
    file unless it is given. In it ``{log}`` is the directory the program keeps logs in,
    ``{name}`` is the name of the program, ``{host}`` is the name of the machine and
    ``{pid}`` is the number of the process. Beside ``path`` in configuration:

    - ``level`` is the least severe message to write (default: ``debug``);
    - ``style`` is how messages look (default: ``system``);
    - ``rotate`` is when to close the file and start another, as a `Rotation`;
    - ``compress`` is how to compress closed files: ``gzip``, ``bzip2``, ``xz`` or ``zstd``;
    - ``keep`` is how many closed files to keep (default: all of them).

    ``self.file_path`` is the path that is written, or None. It is not the path that was
    asked for if another program was writing to that one (see `Claim`).
    """

    @option('--log-file')
    def file_path(self, path: str | None = None) -> Generator[Path | None]:
        """
        Also write messages to this file.

        The path can have ``{log}`` for the directory the program keeps logs in,
        ``{name}`` for the name of the program, ``{host}`` for the name of the machine and
        ``{pid}`` for the number of the process. If another program is writing to the
        file, a file with a number after the name is written in its place.
        """
        if path is None:
            yield None
            return
        target = place(self, path)
        level, style, rotate = LEVELS[self.file_level], self.file_style, self.file_rotate
        compress, keep = self.file_compress, self.file_keep

        def make() -> FileHandler:
            return FileHandler(target, level=level, formatter=Formatter(style), rotate=rotate,
                               compress=compress, keep=keep)

        settings = (target, level, style, rotate, compress, keep)
        with Sinks.sink('file', settings, make) as handler:
            yield handler.path

    @setting
    def file_level(self, level: Level = 'debug') -> Level:
        """Least severe message to write to the file."""
        ...

    @setting
    def file_style(self, name: str = 'system') -> str:
        """How messages look in the file: a style or a format, as for the terminal."""
        Formatter(name)
        return name

    @setting
    def file_rotate(self, when: Rotation | None = None) -> Rotation | None:
        """
        When to close the file and start another: a size, or a schedule.

        A size is written like ``512MB``. A schedule is written as for cron: ``@hourly``,
        ``@daily``, ``@weekly``, ``@monthly``, or five fields such as ``0 1 * * 0``. The
        closed file has the time it was closed at after its name.
        """
        ...

    @setting
    def file_compress(self, how: Literal['gzip', 'bzip2', 'xz', 'zstd'] | None = None) -> str | None:
        """Compress the files that are closed."""
        ...

    @setting
    def file_keep(self, count: NonNegative = NonNegative(0)) -> int:
        """How many closed files to keep (0 for all of them)."""
        ...


class LogJSON(Options, section='logging.json'):
    """
    Logging.

    Options for a program that can write its messages to a file as lines of JSON (see
    `JSONFormatter`).

    ``--log-json`` (``logging.json.path`` in configuration) is the file, written as for
    `LogFile`, and ``level``, ``rotate``, ``compress`` and ``keep`` are beside it in
    configuration as they are there. ``self.json_path`` is the path that is written.
    """

    @option('--log-json')
    def json_path(self, path: str | None = None) -> Generator[Path | None]:
        """
        Also write messages to this file, each as a line of JSON.

        The path is written as for ``--log-file``. Each line has the time, the level, the
        name of the logger, the message, the host and the process, and whatever else the
        program gave with the message.
        """
        if path is None:
            yield None
            return
        target = place(self, path)
        level, rotate = LEVELS[self.json_level], self.json_rotate
        compress, keep = self.json_compress, self.json_keep

        def make() -> FileHandler:
            return FileHandler(target, level=level, formatter=JSONFormatter(), rotate=rotate,
                               compress=compress, keep=keep)

        with Sinks.sink('json', (target, level, rotate, compress, keep), make) as handler:
            yield handler.path

    @setting
    def json_level(self, level: Level = 'debug') -> Level:
        """Least severe message to write to the file of JSON."""
        ...

    @setting
    def json_rotate(self, when: Rotation | None = None) -> Rotation | None:
        """When to close the file of JSON and start another: a size, or a schedule."""
        ...

    @setting
    def json_compress(self, how: Literal['gzip', 'bzip2', 'xz', 'zstd'] | None = None) -> str | None:
        """Compress the files of JSON that are closed."""
        ...

    @setting
    def json_keep(self, count: NonNegative = NonNegative(0)) -> int:
        """How many closed files of JSON to keep (0 for all of them)."""
        ...


class Logging(Console, LogFile, LogJSON):
    """
    Logging.

    Everything in `Console`, `LogFile` and `LogJSON`: messages on the terminal, in a file
    and in a file of JSON, each with a level of its own.

    What ends the program is logged as well (see
    `Application.report_error <cmdkit.app.Application.report_error>`).
    """
