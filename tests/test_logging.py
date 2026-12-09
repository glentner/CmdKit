# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for logging: styles, files that have one writer and are started anew, and JSON."""


# standard libs
import bz2
import errno
import gzip
import io
import json
import logging
import lzma
import os
import re
import sys
from collections.abc import Iterator
from compression import zstd
from datetime import datetime, timedelta
from pathlib import Path
from typing import ClassVar, Final

# external libs
import pytest

# internal libs
from cmdkit.app import Application, ApplicationGroup
from cmdkit.config import Configuration
from cmdkit.exit import ExitStatus, Failure
from cmdkit.help import help_text
from cmdkit.logging import (
    LEVELS,
    STYLES,
    TRACE,
    Claim,
    Console,
    FileHandler,
    Formatter,
    JSONFormatter,
    Logger,
    Logging,
    Rotation,
    Sinks,
    StreamHandler,
    get_logger,
    hms,
    hostname,
    report,
)
from cmdkit.options import option

NONE: Final[Configuration] = Configuration()
HOST: Final[str] = hostname().partition('.')[0]
STAMP: Final[str] = r'\d{8}-\d{6}'

log = get_logger('tests.logging')


def record(message: str = 'hello', level: int = logging.INFO, name: str = 'app',
           **extra: object) -> logging.LogRecord:
    made = logging.LogRecord(name, level, __file__, 1, message, (), None)
    vars(made).update(extra)
    return made


@pytest.fixture(autouse=True)
def nothing_left_behind() -> Iterator[None]:
    """Every test starts and ends with no handlers of this module on the root logger."""
    root = logging.getLogger()
    before, level = list(root.handlers), root.level
    yield
    assert not any(Sinks.open.values())
    assert root.handlers == before
    assert root.level == level


# Loggers and levels
# ---------------------------------------------------------------------------------------


def test_logger_is_the_one_python_has() -> None:
    found = get_logger('tests.logging.same')
    assert isinstance(found, Logger)
    assert found is logging.getLogger('tests.logging.same')
    plain = logging.getLogger('tests.logging.before')
    assert get_logger('tests.logging.before') is plain and isinstance(plain, Logger)


def test_trace_is_below_debug() -> None:
    assert TRACE < logging.DEBUG and logging.getLevelName(TRACE) == 'TRACE'
    assert LEVELS['trace'] == TRACE and LEVELS['critical'] == logging.CRITICAL
    seen: list[logging.LogRecord] = []
    handler = logging.Handler(TRACE)
    handler.emit = seen.append  # type: ignore[method-assign]
    logger = get_logger('tests.logging.trace')
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    logger.trace('not this')
    logger.setLevel(TRACE)
    logger.trace('step %d', 1)
    logger.removeHandler(handler)
    assert [(found.levelname, found.getMessage()) for found in seen] == [('TRACE', 'step 1')]
    assert seen[0].funcName == 'test_trace_is_below_debug'  # Not the method that logged it


def collected(name: str) -> tuple[Logger, list[logging.LogRecord]]:
    """A logger that passes on everything, and the records it has been given."""
    seen: list[logging.LogRecord] = []
    handler = logging.Handler(TRACE)
    handler.emit = seen.append  # type: ignore[method-assign]
    logger = get_logger(name)
    logger.handlers = [handler]
    logger.setLevel(TRACE)
    logger.propagate = False
    return logger, seen


def test_values_are_given_by_name_with_a_message() -> None:
    logger, seen = collected('tests.logging.fields')
    logger.info('Task %s done', 'a1', task='a1', seconds=1.25, retried=False)
    logger.warning('Both ways', extra={'task': 'a2', 'old': True}, seconds=3)
    logger.info('Nothing with it')
    assert seen[0].getMessage() == 'Task a1 done'
    assert (seen[0].task, seen[0].seconds, seen[0].retried) == ('a1', 1.25, False)  # type: ignore[attr-defined]
    assert (seen[1].task, seen[1].old, seen[1].seconds) == ('a2', True, 3)  # type: ignore[attr-defined]
    assert not hasattr(seen[2], 'task')
    entry = json.loads(JSONFormatter().format(seen[0]))
    assert list(entry) == ['time', 'level', 'name', 'message', 'host', 'pid',
                           'task', 'seconds', 'retried']


def test_every_method_for_a_level_takes_values() -> None:
    logger, seen = collected('tests.logging.methods')
    for method in (logger.trace, logger.debug, logger.info, logger.warning, logger.error,
                   logger.critical):
        method('At %s', method.__name__, step=method.__name__)
    logger.log(25, 'At a level of its own', step='log')
    try:
        raise RuntimeError('broke')
    except RuntimeError:
        logger.exception('It failed', step='exception')
    assert [found.step for found in seen] == [  # type: ignore[attr-defined]
        'trace', 'debug', 'info', 'warning', 'error', 'critical', 'log', 'exception']
    assert seen[-1].exc_info is not None
    # Each is from here, and not from the logger
    assert {found.funcName for found in seen} == {'test_every_method_for_a_level_takes_values'}
    logger.info('From further up', stacklevel=2, step='above')
    assert seen[-1].funcName != 'test_every_method_for_a_level_takes_values'


def test_a_name_every_message_has_cannot_be_given() -> None:
    logger, seen = collected('tests.logging.taken')
    for name in ('name', 'process', 'module', 'args', 'message', 'level', 'host', 'pid',
                 'time'):
        with pytest.raises(TypeError, match=f"'{name}' cannot be given with a message"):
            logger.info('No', **{name: 1})
    with pytest.raises(TypeError):  # Python says so itself: it is what the message is called
        logger.info('No', **{'msg': 1})
    assert seen == []
    logger.setLevel(logging.ERROR)
    logger.info('Not looked at when the message is not wanted', name=1)


def test_another_kind_of_logger_is_not_replaced() -> None:

    class Other(logging.Logger):
        pass

    logging.Logger.manager.loggerDict['tests.logging.other'] = Other('tests.logging.other')
    try:
        with pytest.raises(TypeError, match='is a Other, which something else set up'):
            get_logger('tests.logging.other')
    finally:
        del logging.Logger.manager.loggerDict['tests.logging.other']


# Styles
# ---------------------------------------------------------------------------------------


def test_default_style() -> None:
    assert Formatter().format(record()) == '    INFO [app] hello'
    assert Formatter('brief').format(record(level=logging.ERROR)) == 'ERROR hello'


def test_color_is_for_the_level() -> None:
    colored = Formatter(color=True)
    assert colored.format(record(level=logging.WARNING)) == (
        '\x1b[1m\x1b[33m WARNING\x1b[0m \x1b[2m[app]\x1b[0m hello')
    assert '\x1b[35mCRITICAL' in colored.format(record(level=logging.CRITICAL))
    assert '\x1b[36m   TRACE' in colored.format(record(level=TRACE))
    assert '\x1b[32mLevel 25' in colored.format(record(level=25))  # As the level below it


def test_styles_with_the_time_and_the_host() -> None:
    made = record()
    when = datetime.fromtimestamp(made.created)
    stamp = f'{when:%Y-%m-%d %H:%M:%S}.{int(made.msecs):03d}'
    assert Formatter('system').format(made) == (
        f'{stamp} {HOST} {os.getpid()}     INFO [app] hello')
    assert Formatter('detailed').format(made) == f'{stamp} {HOST}     INFO [app] hello'


def test_a_format_of_your_own() -> None:
    made = record(level=logging.ERROR)
    made.relativeCreated = 93_784_250.0
    assert Formatter('%(levelname)s: %(message)s').format(made) == 'ERROR: hello'
    assert Formatter('%(elapsed).1f %(elapsed_hms)s').format(made) == '93784.2 01-02:03:04.250'
    assert Formatter('%(hostname)s %(hostname_short)s').format(made) == f'{hostname()} {HOST}'
    assert Formatter('%(elapsed_ms)d %(relative_name)s').format(made) == '93784250 app'
    named = record(name='th.server.tasks')
    assert Formatter('%(relative_name)s').format(named) == 'server.tasks'
    first, second = (Formatter('%(app_id)s').format(made) for _ in range(2))
    assert first == second and re.fullmatch(r'[0-9a-f-]{36}', first)
    wanted = '%(ansi_red)s%(ansi_underline)s%(message)s%(ansi_reset)s'
    assert Formatter(wanted).format(made) == 'hello'
    assert Formatter(wanted, color=True).format(made) == '\x1b[31m\x1b[4mhello\x1b[0m'


def test_elapsed_time() -> None:
    assert hms(0) == '00-00:00:00.000'
    assert hms(59.9994) == '00-00:00:59.999'
    assert hms(3 * 86400 + 4 * 3600 + 5 * 60 + 6.5) == '03-04:05:06.500'


def test_a_style_that_is_not_one() -> None:
    with pytest.raises(ValueError, match="no style is called 'fancy': there are default, brief"):
        Formatter('fancy')
    with pytest.raises(ValueError, match='a message has nothing called nope to show'):
        Formatter('%(nope)s %(message)s')
    with pytest.raises(ValueError, match='is not a format like'):
        Formatter('%(message)d')


def test_a_style_can_be_added() -> None:
    STYLES['shout'] = '%(levelname)s!!! %(message)s'
    try:
        assert Formatter('shout').format(record()) == 'INFO!!! hello'
    finally:
        del STYLES['shout']


def test_an_exception_follows_the_message() -> None:
    try:
        raise RuntimeError('broke')
    except RuntimeError:
        made = record('It failed')
        made.exc_info = sys.exc_info()
    lines = Formatter().format(made).splitlines()
    assert lines[0] == '    INFO [app] It failed'
    assert lines[1] == 'Traceback (most recent call last):' and lines[-1] == 'RuntimeError: broke'


# JSON
# ---------------------------------------------------------------------------------------


def test_json_line() -> None:
    made = record('Task %s done')
    made.args = ('a1',)
    entry = json.loads(JSONFormatter().format(made))
    assert list(entry) == ['time', 'level', 'name', 'message', 'host', 'pid']
    assert entry['level'] == 'INFO' and entry['name'] == 'app'
    assert entry['message'] == 'Task a1 done'
    assert entry['host'] == HOST and entry['pid'] == os.getpid()
    when = datetime.fromisoformat(entry['time'])
    assert when.utcoffset() is not None
    assert abs(when.timestamp() - made.created) < 0.001


def test_json_has_what_was_given_with_the_message() -> None:
    made = record(task='a1', seconds=1.25, tags=['x', 'y'], where=Path('/tmp/a'))
    vars(made)['level'] = 'mine'
    entry = json.loads(JSONFormatter().format(made))
    assert entry['task'] == 'a1' and entry['seconds'] == 1.25 and entry['tags'] == ['x', 'y']
    assert entry['where'] == str(Path('/tmp/a'))  # What JSON cannot hold is written as text
    assert entry['level'] == 'INFO'  # What every line has is not replaced


def test_json_is_one_line_whatever_the_message() -> None:
    try:
        raise RuntimeError('broke')
    except RuntimeError:
        made = record('two\nlines “quoted”')
        made.exc_info = sys.exc_info()
    line = JSONFormatter().format(made)
    assert '\n' not in line and '“quoted”' in line
    entry = json.loads(line)
    assert entry['message'] == 'two\nlines “quoted”'
    assert entry['exception'].splitlines()[-1] == 'RuntimeError: broke'


def test_json_is_not_changed_by_a_formatter_before_it() -> None:
    made = record()
    Formatter(color=True).format(made)
    assert list(json.loads(JSONFormatter().format(made))) == [
        'time', 'level', 'name', 'message', 'host', 'pid']


# The terminal
# ---------------------------------------------------------------------------------------


def test_stream_handler() -> None:
    stream = io.StringIO()
    handler = StreamHandler(stream, style='brief')
    handler.handle(record(level=logging.WARNING))
    assert stream.getvalue() == 'WARNING hello\n'
    assert handler.level == logging.WARNING
    assert StreamHandler(level=TRACE).stream is sys.stderr


def test_stream_handler_colors_for_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ('NO_COLOR', 'FORCE_COLOR', 'TERM'):
        monkeypatch.delenv(name, raising=False)
    # Windows asks the console itself, and the terminal here is not a console
    monkeypatch.setattr('cmdkit.ansi.understands', lambda stream: True)

    class Terminal(io.StringIO):
        def isatty(self) -> bool:
            return True

    stream = Terminal()
    StreamHandler(stream, style='brief').handle(record())
    assert stream.getvalue() == '\x1b[1m\x1b[32mINFO\x1b[0m hello\n'
    stream = Terminal()
    StreamHandler(stream, style='brief', color=False).handle(record())
    assert stream.getvalue() == 'INFO hello\n'


# When to start a new file
# ---------------------------------------------------------------------------------------


def test_rotation_is_a_size_or_a_schedule() -> None:
    by_size = Rotation('512MB')
    assert by_size.size == 512 * 1000 ** 2 or by_size.size == 512 * 1024 ** 2
    assert by_size.schedule is None and str(by_size) == '512MB'
    by_time = Rotation('@daily')
    assert by_time.size is None and by_time.schedule is not None
    assert by_time.schedule.after(datetime(2026, 3, 1, 12)) == datetime(2026, 3, 2)
    assert Rotation(' 0 1  * * 0 ').schedule is not None and str(Rotation(' 0 1  * * 0 ')) == (
        '0 1 * * 0')
    assert Rotation(4096).size == 4096  # A number in a configuration file is a size
    assert Rotation('1KB') == Rotation('1KB') != Rotation('2KB')
    assert repr(by_time) == "Rotation('@daily')"


def test_rotation_that_is_neither() -> None:
    with pytest.raises(ValueError, match="expected a size like 512MB or a schedule like @daily"):
        Rotation('sometimes')
    with pytest.raises(ValueError, match='no size at all'):
        Rotation('0')


# One writer for a file
# ---------------------------------------------------------------------------------------


def test_first_claim_gets_the_file(tmp_path: Path) -> None:
    claim = Claim(tmp_path / 'logs' / 'app.log')  # The directory is made
    try:
        assert claim.path == tmp_path / 'logs' / 'app.log'
        owner = json.loads((tmp_path / 'logs' / 'app.log.lock').read_text())
        assert owner['pid'] == os.getpid() and owner['host'] == hostname()
        assert datetime.fromisoformat(owner['since']).utcoffset() is not None
    finally:
        claim.release()
    assert not (tmp_path / 'logs' / 'app.log.lock').exists()  # Nothing is left beside it
    claim.release()  # Giving it up twice is not an error


def test_later_claims_get_numbered_files(tmp_path: Path) -> None:
    claims = [Claim(tmp_path / 'app.log') for _ in range(3)]
    try:
        assert [claim.path.name for claim in claims] == ['app.log', 'app-2.log', 'app-3.log']
        claims[1].release()
        again = Claim(tmp_path / 'app.log')
        claims.append(again)
        assert again.path.name == 'app-2.log'  # The first one that is free
    finally:
        for claim in claims:
            claim.release()
    assert sorted(path.name for path in tmp_path.iterdir()) == []


def test_claim_with_every_number_taken(tmp_path: Path) -> None:
    claims = [Claim(tmp_path / 'app.jsonl', limit=2) for _ in range(3)]
    try:
        assert [claim.path.name for claim in claims] == [
            'app.jsonl', 'app-2.jsonl', f'app-pid{os.getpid()}.jsonl']
    finally:
        for claim in claims:
            claim.release()


@pytest.mark.skipif(sys.platform == 'win32', reason='another way of locking on Windows')
def test_where_nothing_can_be_locked_the_path_is_used(tmp_path: Path,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    import fcntl

    def unsupported(descriptor: int, operation: int) -> None:
        raise OSError(errno.ENOLCK, 'No locks available')

    monkeypatch.setattr(fcntl, 'flock', unsupported)
    first, second = Claim(tmp_path / 'app.log'), Claim(tmp_path / 'app.log')
    assert first.path == second.path == tmp_path / 'app.log'
    assert list(tmp_path.iterdir()) == []
    first.release()
    second.release()


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='no fork on this platform')
def test_forked_process_cannot_give_up_the_file_of_the_first(tmp_path: Path) -> None:
    claim = Claim(tmp_path / 'app.log')
    try:
        child = os.fork()
        if child == 0:
            claim.release()
            os._exit(0)
        os.waitpid(child, 0)
        assert (tmp_path / 'app.log.lock').exists()
        other = Claim(tmp_path / 'app.log')
        assert other.path.name == 'app-2.log'
        other.release()
    finally:
        claim.release()


# Files
# ---------------------------------------------------------------------------------------


def names(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.iterdir())


def test_file_handler_adds_lines(tmp_path: Path) -> None:
    for message in ('one', 'two'):
        handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('brief'))
        assert handler.path == tmp_path / 'app.log'
        handler.handle(record(message))
        assert names(tmp_path) == ['app.log', 'app.log.lock']
        handler.close()
        handler.close()  # Twice is not an error
        handler.handle(record('after it is closed'))
    assert (tmp_path / 'app.log').read_text() == 'INFO one\nINFO two\n'
    assert names(tmp_path) == ['app.log']


def test_file_handler_is_in_the_system_style_unless_told(tmp_path: Path) -> None:
    handler = FileHandler(tmp_path / 'app.log')
    handler.handle(record())
    handler.close()
    assert re.fullmatch(rf'\d{{4}}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{{3}} {re.escape(HOST)} '
                        rf'{os.getpid()}     INFO \[app\] hello\n',
                        (tmp_path / 'app.log').read_text())


def test_file_handler_level(tmp_path: Path) -> None:
    handler = FileHandler(tmp_path / 'app.log', level=logging.WARNING,
                          formatter=Formatter('brief'))
    logger = get_logger('tests.logging.level')
    logger.addHandler(handler)
    logger.setLevel(TRACE)
    logger.info('not this')
    logger.error('this')
    logger.removeHandler(handler)
    handler.close()
    assert (tmp_path / 'app.log').read_text() == 'ERROR this\n'


def test_second_writer_gets_a_file_of_its_own(tmp_path: Path) -> None:
    first = FileHandler(tmp_path / 'app.log', formatter=Formatter('brief'))
    second = FileHandler(tmp_path / 'app.log', formatter=Formatter('brief'))
    first.handle(record('first'))
    second.handle(record('second'))
    assert second.path == tmp_path / 'app-2.log'
    first.close()
    second.close()
    assert (tmp_path / 'app.log').read_text() == 'INFO first\n'
    assert (tmp_path / 'app-2.log').read_text() == 'INFO second\n'


def test_new_file_at_a_size(tmp_path: Path) -> None:
    handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('%(message)s'),
                          rotate=Rotation('100B'))
    for number in range(10):
        handler.handle(record(f'{number:039d}'))  # Forty bytes a line
    handler.close()
    found = names(tmp_path)
    assert len(found) == 5 and found[0] == 'app.log'
    assert all(re.fullmatch(rf'app\.log\.{STAMP}(_\d)?', name) for name in found[1:])
    assert all((tmp_path / name).stat().st_size == 80 for name in found)
    lines = [line for name in [*found[1:], 'app.log']
             for line in (tmp_path / name).read_text().splitlines()]
    assert lines == [f'{number:039d}' for number in range(10)]  # In order, none lost


def test_one_long_line_is_not_a_file_of_nothing(tmp_path: Path) -> None:
    handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('%(message)s'),
                          rotate=Rotation('10B'))
    handler.handle(record('x' * 50))
    handler.close()
    assert names(tmp_path) == ['app.log']


def test_size_counts_what_was_there(tmp_path: Path) -> None:
    (tmp_path / 'app.log').write_text('x' * 90 + '\n')
    handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('%(message)s'),
                          rotate=Rotation('100B'))
    handler.handle(record('y' * 20))
    handler.close()
    assert len(names(tmp_path)) == 2
    assert (tmp_path / 'app.log').read_text() == 'y' * 20 + '\n'


def test_new_file_on_a_schedule(tmp_path: Path) -> None:
    handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('%(message)s'),
                          rotate=Rotation('@hourly'))
    now = datetime.now()
    assert handler.due is not None and now < handler.due <= now + timedelta(hours=1)
    assert handler.due.minute == 0
    handler.handle(record('before'))
    assert names(tmp_path) == ['app.log', 'app.log.lock']
    handler.due = datetime(2026, 3, 1, 9, 0)  # As if that time has now come
    handler.handle(record('after'))
    assert handler.due > now  # The next one, not all those that were missed
    handler.close()
    assert names(tmp_path) == ['app.log', 'app.log.20260301-090000']
    assert (tmp_path / 'app.log.20260301-090000').read_text() == 'before\n'
    assert (tmp_path / 'app.log').read_text() == 'after\n'


def test_schedule_counts_from_when_the_file_was_last_written(tmp_path: Path) -> None:
    (tmp_path / 'app.log').write_text('from before\n')
    then = datetime(2026, 3, 1, 15, 30)
    os.utime(tmp_path / 'app.log', (then.timestamp(), then.timestamp()))
    handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('%(message)s'),
                          rotate=Rotation('@daily'))
    assert handler.due == datetime(2026, 3, 2)
    handler.handle(record('today'))
    handler.close()
    assert (tmp_path / 'app.log.20260302-000000').read_text() == 'from before\n'
    assert (tmp_path / 'app.log').read_text() == 'today\n'


def test_new_file_when_asked(tmp_path: Path) -> None:
    handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('%(message)s'))
    handler.handle(record('one'))
    closed = handler.start_new()
    again = handler.start_new()  # In the same second, and with nothing in it
    handler.handle(record('two'))
    handler.close()
    assert re.fullmatch(rf'app\.log\.{STAMP}', closed.name) and closed.read_text() == 'one\n'
    assert again.name == f'{closed.name}_1' and again.read_text() == ''
    assert (tmp_path / 'app.log').read_text() == 'two\n'


def write_and_close(directory: Path, count: int, **settings: object) -> list[str]:
    """Log lines of forty bytes to a file that is closed every eighty, and say what is there."""
    handler = FileHandler(directory / 'app.log', formatter=Formatter('%(message)s'),
                          rotate=Rotation('100B'), **settings)  # type: ignore[arg-type]
    for number in range(count):
        handler.handle(record(f'{number:039d}'))
    handler.close()  # Waits for the closed files to be tidied
    return names(directory)


def test_only_some_closed_files_are_kept(tmp_path: Path) -> None:
    found = write_and_close(tmp_path, 12, keep=2)
    assert len(found) == 3 and found[0] == 'app.log'
    kept = [line for name in [*found[1:], 'app.log']
            for line in (tmp_path / name).read_text().splitlines()]
    assert kept == [f'{number:039d}' for number in range(6, 12)]  # The latest


@pytest.mark.parametrize(('how', 'ending', 'opener'), [
    ('gzip', '.gz', gzip.open), ('bzip2', '.bz2', bz2.open), ('xz', '.xz', lzma.open),
    ('zstd', '.zst', zstd.open)])
def test_closed_files_are_compressed(tmp_path: Path, how: str, ending: str, opener) -> None:
    found = write_and_close(tmp_path, 6, compress=how)
    assert len(found) == 3 and found[0] == 'app.log'
    assert all(re.fullmatch(rf'app\.log\.{STAMP}(_\d)?{re.escape(ending)}', name)
               for name in found[1:])
    lines = []
    for name in found[1:]:
        with opener(tmp_path / name, 'rt') as stream:
            lines += stream.read().splitlines()
    assert lines == [f'{number:039d}' for number in range(4)]
    assert (tmp_path / 'app.log').read_text().splitlines() == [
        f'{number:039d}' for number in range(4, 6)]


def test_compressing_and_keeping(tmp_path: Path) -> None:
    found = write_and_close(tmp_path, 12, compress='gzip', keep=3)
    assert len(found) == 4 and all(name.endswith('.gz') for name in found[1:])


def test_what_was_cut_short_is_finished_next_time(tmp_path: Path) -> None:
    (tmp_path / 'app.log.20260301-000000').write_text('whole\n')
    (tmp_path / 'app.log.20260301-000000.gz.partial').write_bytes(b'half of it')
    (tmp_path / 'app.log.20260201-000000.xz').write_bytes(b'')  # Compressed some other way
    (tmp_path / 'app-2.log.20260301-000000').write_text('of another writer\n')
    (tmp_path / 'app.log.txt').write_text('not one of these\n')
    handler = FileHandler(tmp_path / 'app.log', compress='gzip')
    handler.close()
    assert names(tmp_path) == [
        'app-2.log.20260301-000000', 'app.log', 'app.log.20260201-000000.xz',
        'app.log.20260301-000000.gz', 'app.log.txt']
    with gzip.open(tmp_path / 'app.log.20260301-000000.gz', 'rt') as stream:
        assert stream.read() == 'whole\n'


def test_how_to_compress_must_be_known(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="expected one of gzip, bzip2, xz, zstd, not 'zip'"):
        FileHandler(tmp_path / 'app.log', compress='zip')
    assert names(tmp_path) == []


def test_file_that_cannot_be_opened(tmp_path: Path) -> None:
    (tmp_path / 'app.log').mkdir()
    with pytest.raises(OSError):
        FileHandler(tmp_path / 'app.log')
    assert names(tmp_path) == ['app.log']  # And it is not held


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='no fork on this platform')
def test_forked_process_writes_a_file_of_its_own(tmp_path: Path) -> None:
    handler = FileHandler(tmp_path / 'app.log', formatter=Formatter('%(message)s'))
    handler.handle(record('before'))
    child = os.fork()
    if child == 0:
        try:
            handler.handle(record('child'))
            handler.close()
        finally:
            os._exit(0)
    os.waitpid(child, 0)
    handler.handle(record('after'))
    handler.close()
    assert (tmp_path / 'app.log').read_text() == 'before\nafter\n'
    assert (tmp_path / 'app-2.log').read_text() == 'child\n'
    assert names(tmp_path) == ['app-2.log', 'app.log']


# One handler of each kind
# ---------------------------------------------------------------------------------------


def test_sink_is_on_the_root_logger_while_entered() -> None:
    root = logging.getLogger()
    before = root.level
    handler = logging.Handler(logging.DEBUG)
    with Sinks.sink('console', 'a', lambda: handler) as found:
        assert found is handler and handler in root.handlers
        assert root.level == logging.DEBUG
    assert handler not in root.handlers and root.level == before


def test_command_takes_over_from_its_group() -> None:
    root = logging.getLogger()
    outer, inner, other = (logging.Handler(level) for level in (30, 10, 20))
    with Sinks.sink('console', 'a', lambda: outer), Sinks.sink('file', 'f', lambda: other):
        assert root.level == 20
        with Sinks.sink('console', 'b', lambda: inner):
            assert inner in root.handlers and outer not in root.handlers
            assert other in root.handlers and root.level == 10
        assert outer in root.handlers and inner not in root.handlers
        assert root.level == 20


def test_asking_for_what_is_there_gives_it() -> None:
    made: list[logging.Handler] = []

    def make() -> logging.Handler:
        made.append(logging.Handler())
        return made[-1]

    with Sinks.sink('console', ('warning', 'default'), make) as outer:
        with Sinks.sink('console', ('warning', 'default'), make) as inner:
            assert inner is outer and len(made) == 1
        assert outer in logging.getLogger().handlers  # Still there for the one that made it


def test_nothing_is_reported_when_nothing_is_logging(capsys: pytest.CaptureFixture) -> None:
    assert report('prog', 'it failed') is False
    assert capsys.readouterr() == ('', '')


# In a program
# ---------------------------------------------------------------------------------------


class Work(Application, Logging):
    """Do some work and say how it went."""

    name = 'work'
    seen: ClassVar[dict[str, object]] = {}

    @option
    def fail(self, how: str = '') -> str:
        """How to fail."""
        ...

    def run(self) -> None:
        self.seen.update(level=self.logging_level, file=self.file_path, json=self.json_path)
        log.trace('Looking')
        log.debug('Found %d', 3)
        log.info('Working', items=3)
        log.warning('Slow')
        if self.fail == 'refused':
            raise ConnectionRefusedError('nothing is listening')
        if self.fail == 'failure':
            raise Failure('no token', ExitStatus.NO_PERMISSION)


def work(*argv: str, environ: dict[str, str] | None = None,
         **sections: dict[str, object]) -> int:
    Work.seen.clear()
    configuration = Configuration({'work.toml': sections} if sections else {})
    return Work.main(argv, environ=environ or {}, configuration=configuration)


def test_program_shows_warnings_unless_told(capsys: pytest.CaptureFixture) -> None:
    assert work() == 0
    assert capsys.readouterr().err == ' WARNING [tests.logging] Slow\n'
    assert Work.seen == {'level': logging.WARNING, 'file': None, 'json': None}


def test_level_from_everywhere(capsys: pytest.CaptureFixture) -> None:
    assert work('--log-level', 'trace') == 0
    assert capsys.readouterr().err.splitlines() == [
        '   TRACE [tests.logging] Looking', '   DEBUG [tests.logging] Found 3',
        '    INFO [tests.logging] Working', ' WARNING [tests.logging] Slow']
    assert work(logging={'level': 'info', 'style': 'brief'}) == 0
    assert capsys.readouterr().err == 'INFO Working\nWARNING Slow\n'
    assert work(environ={'WORK_LOGGING_LEVEL': 'error'}, logging={'level': 'info'}) == 0
    assert capsys.readouterr().err == ''
    assert work('--log-level', 'info', logging={'style': '%(levelname).1s %(message)s'}) == 0
    assert capsys.readouterr().err == 'I Working\nW Slow\n'


def test_help_lists_the_group(capsys: pytest.CaptureFixture) -> None:
    text = help_text(Work(environ={}, configuration=NONE), width=100)
    assert 'Logging:\n' in text
    assert '--log-level  LEVEL  Least severe message to show (default: warning).' in text
    assert '--log-file   PATH   Also write messages to this file.' in text
    assert '--log-json   PATH   Also write messages to this file, each as a line of JSON.' in text
    assert work('--help') == 0  # Nothing is set up for an action
    assert logging.getLogger().handlers == [
        handler for handler in logging.getLogger().handlers
        if not isinstance(handler, StreamHandler | FileHandler)]


def test_what_cannot_be_used_is_a_usage_error(capsys: pytest.CaptureFixture) -> None:
    assert work('--log-level', 'loud') == ExitStatus.USAGE
    assert capsys.readouterr().err == (
        "work: error: --log-level: expected one of trace, debug, info, warning, error, "
        "critical, not 'loud'\n")
    assert work(logging={'style': 'fancy'}) == ExitStatus.USAGE
    assert capsys.readouterr().err.startswith(
        "work: error: logging.style: no style is called 'fancy'")
    assert work(logging={'file': {'path': 'x.log', 'rotate': 'sometimes'}}) == ExitStatus.USAGE
    assert capsys.readouterr().err.startswith(
        'work: error: logging.file.rotate: expected a size like 512MB or a schedule')
    assert work(logging={'json': {'path': 'x.jsonl', 'compress': 'zip'}}) == ExitStatus.USAGE
    assert capsys.readouterr().err.startswith(
        'work: error: logging.json.compress: expected one of gzip, bzip2, xz, zstd')
    assert work(logging={'file': {'keep': -1}}) == ExitStatus.USAGE
    assert 'logging.file.keep' in capsys.readouterr().err
    assert work('--log-file', '{where}/x.log') == ExitStatus.USAGE
    assert capsys.readouterr().err == (
        'work: error: --log-file: {where} is not something a path can have: there are '
        '{log}, {name}, {host}, {pid}\n')
    assert work('--log-file', 'x{.log') == ExitStatus.USAGE
    assert 'has a { or } that is not around a name' in capsys.readouterr().err
    assert work(logging={'colour': True}) == ExitStatus.CONFIG


def test_file_and_json(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    text, lines = tmp_path / 'work.log', tmp_path / 'work.jsonl'
    assert work('--log-file', str(text), '--log-json', str(lines)) == 0
    assert capsys.readouterr().err == ' WARNING [tests.logging] Slow\n'
    assert Work.seen['file'] == text and Work.seen['json'] == lines
    assert [line.split(maxsplit=4)[4] for line in text.read_text().splitlines()] == [
        'DEBUG [tests.logging] Found 3', 'INFO [tests.logging] Working',
        'WARNING [tests.logging] Slow']
    entries = [json.loads(line) for line in lines.read_text().splitlines()]
    assert [(entry['level'], entry['message']) for entry in entries] == [
        ('DEBUG', 'Found 3'), ('INFO', 'Working'), ('WARNING', 'Slow')]
    assert entries[1]['items'] == 3 and 'items' not in entries[0]
    assert names(tmp_path) == ['work.jsonl', 'work.log']  # Given up when the program is done


def test_settings_of_the_files(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert work(logging={
        'level': 'critical',
        'file': {'path': str(tmp_path / 'work.log'), 'level': 'trace',
                 'style': '%(levelname)s %(message)s', 'rotate': '20B', 'keep': 1},
        'json': {'path': str(tmp_path / 'work.jsonl'), 'level': 'warning', 'rotate': '@daily',
                 'compress': 'gzip'},
    }) == 0
    assert capsys.readouterr().err == ''
    found = names(tmp_path)
    assert len(found) == 3 and found[0] == 'work.jsonl' and found[1] == 'work.log'
    assert re.fullmatch(rf'work\.log\.{STAMP}(_\d)?', found[2])
    assert (tmp_path / found[2]).read_text() == 'INFO Working\n'
    assert (tmp_path / 'work.log').read_text() == 'WARNING Slow\n'
    assert [json.loads(line)['message']
            for line in (tmp_path / 'work.jsonl').read_text().splitlines()] == ['Slow']


def test_path_is_written_with_names_in_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                          capsys: pytest.CaptureFixture) -> None:
    monkeypatch.chdir(tmp_path)
    environ = {'WORK_SITE': str(tmp_path / 'site')}
    assert work('--log-file', '{log}/{name}-{host}.log', '--log-json', 'here-{pid}.jsonl',
                environ=environ) == 0
    site = Work(environ=environ, configuration=NONE).context.default
    assert Work.seen['file'] == site.log / f'work-{HOST}.log'
    assert Work.seen['json'] == tmp_path / f'here-{os.getpid()}.jsonl'
    assert (site.log / f'work-{HOST}.log').is_file()


def test_what_ends_the_program_is_logged(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    text = tmp_path / 'work.log'
    style = {'style': '%(levelname)s %(name)s %(message)s'}
    assert work('--fail', 'failure', '--log-file', str(text), logging={'file': style}
                ) == ExitStatus.NO_PERMISSION
    assert capsys.readouterr().err.splitlines() == [
        ' WARNING [tests.logging] Slow', 'CRITICAL [work] no token']
    assert text.read_text().splitlines()[-1] == 'CRITICAL work no token'
    with pytest.raises(ConnectionRefusedError):  # Not something the program has a status for
        work('--fail', 'refused', '--log-file', str(text))
    assert 'nothing is listening' not in text.read_text()
    capsys.readouterr()


def test_a_wrong_command_line_is_not_logged(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:

    class Picky(Work):
        """Do some work, if the command line is right."""

        def check(self) -> None:
            super().check()
            raise self.error

        error: ClassVar[Exception]

    from cmdkit.options import ArgumentError
    Picky.error = ArgumentError('--fail cannot be used on a Monday')
    text = tmp_path / 'work.log'
    assert Picky.main(['--log-file', str(text)], environ={}, configuration=NONE) == 2
    assert capsys.readouterr().err == 'work: error: --fail cannot be used on a Monday\n'
    assert text.read_text() == ''


def test_only_a_file_still_tells_the_user(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:

    class Quiet(Application, Logging.__mro__[2]):  # The file alone
        """Fail with a log file and nothing shown."""

        name = 'quiet'

        def run(self) -> None:
            raise Failure('it did not work')

    text = tmp_path / 'quiet.log'
    assert Quiet.main(['--log-file', str(text)], environ={}, configuration=NONE) == 1
    assert capsys.readouterr().err == 'quiet: error: it did not work\n'
    assert text.read_text().endswith('CRITICAL [quiet] it did not work\n')


def test_console_alone() -> None:

    class Small(Application, Console):
        """Log to the terminal only."""

        name = 'small'

        def run(self) -> None:
            pass

    assert [opt.name for opt in Small.options() if opt.owner is Console] == [
        'logging_level', 'logging_style']
    assert Small.main([], environ={}, configuration=NONE) == 0


def test_group_and_command_do_not_both_show_a_message(tmp_path: Path,
                                                      capsys: pytest.CaptureFixture) -> None:

    class Tools(ApplicationGroup, Logging):
        """Tools that log."""

        name = 'tools'
        commands = (Work,)

    def tools(*argv: str) -> int:
        return Tools.main(argv, environ={}, configuration=NONE)

    text = tmp_path / 'tools.log'
    assert tools('--log-file', str(text), 'work') == 0
    assert capsys.readouterr().err == ' WARNING [tests.logging] Slow\n'
    assert len(text.read_text().splitlines()) == 3  # The file of the group is still written
    assert tools('--log-level', 'error', 'work', '--log-level', 'info') == 0
    assert capsys.readouterr().err.splitlines() == [  # The command has the last word
        '    INFO [tests.logging] Working', ' WARNING [tests.logging] Slow']
    assert tools('work', '--log-file', str(text), '--fail', 'failure') == 77
    assert capsys.readouterr().err.splitlines()[-1] == 'CRITICAL [tools.work] no token'


def test_program_defaults_for_logging(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                      capsys: pytest.CaptureFixture) -> None:
    monkeypatch.chdir(tmp_path)

    class Chatty(Work):
        """Do some work and say more about it."""

        config_defaults = {'logging': {'level': 'info', 'style': 'brief',
                                       'file': {'path': 'chatty-{host}.log'}}}

    assert Chatty.main([], environ={}, configuration=NONE) == 0
    assert capsys.readouterr().err == 'INFO Working\nWARNING Slow\n'
    assert Work.seen['file'] == tmp_path / f'chatty-{HOST}.log'
    assert Chatty.main(['--log-level', 'error'], environ={}, configuration=NONE) == 0
    assert capsys.readouterr().err == ''
