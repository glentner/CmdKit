# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for the types that parameters can have."""


# standard libs
import copy
import ipaddress
import pickle
import tomllib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import ClassVar, Final

# external libs
import pytest

# internal libs
from cmdkit.app import Application
from cmdkit.completion import zsh_text
from cmdkit.config import Configuration
from cmdkit.help import help_text, manual_text
from cmdkit.options import Options, option, setting
from cmdkit.types import (
    ByteSize,
    Cron,
    Date,
    DateTime,
    Directory,
    File,
    Host,
    Integer,
    IPv4,
    IPv6,
    JSONValue,
    KeyValue,
    NonNegative,
    Port,
    Positive,
    TimeDelta,
    coerce,
)

NOW: Final[datetime] = datetime(2026, 12, 6, 14, 30, 15)  # A Sunday


@pytest.fixture(autouse=True)
def fixed_now(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every time that is counted from now be counted from `NOW`."""
    monkeypatch.setattr(DateTime, 'now', classmethod(lambda cls, tz=None: cls(NOW)))


# Values
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(('text', 'value'), [
    ('null', None), ('None', None), ('true', True), ('FALSE', False), ('4', 4), ('-4', -4),
    ('4.5', 4.5), ('1e3', 1000.0), ('hello', 'hello'), ('  spaced  ', 'spaced'), ('', ''),
    ('[1, "a"]', [1, 'a']), ('{"x": {"y": null}}', {'x': {'y': None}}), ('"4"', '4'),
    ('[1, 2', '[1, 2'), ('{not json}', '{not json}'), ('2026-12-06', '2026-12-06'),
])
def test_coerce(text: str, value: JSONValue) -> None:
    assert coerce(text) == value
    assert type(coerce(text)) is type(value)


# Whole numbers
# ---------------------------------------------------------------------------------------


def test_integer_within_limits() -> None:

    class Percent(Integer, least=0, most=100):
        """A percentage."""

    class Small(Integer, most=9):
        """A number below ten."""

    assert Port('8080') == 8080 and isinstance(Port('8080'), int)
    assert (Positive('1'), NonNegative(0), Percent(100), Small(-5), Integer('-7')) == (
        1, 0, 100, -5, -7)
    assert Positive(3.0) == 3
    assert type(Port(80) + 1) is int
    for make, value, message in [
            (Port, 0, 'expected a whole number from 1 to 65535, not 0'),
            (Port, '65536', "expected a whole number from 1 to 65535, not '65536'"),
            (Positive, '0', "expected a whole number of at least 1, not '0'"),
            (NonNegative, -1, 'expected a whole number of at least 0, not -1'),
            (Small, 10, 'expected a whole number of at most 9, not 10'),
            (Integer, 'x', "expected a whole number, not 'x'"),
            (Positive, '1.5', "expected a whole number of at least 1, not '1.5'"),
            (Positive, 1.5, 'expected a whole number of at least 1, not 1.5'),
            (Positive, True, 'expected a whole number of at least 1, not True'),
            (Positive, None, 'expected a whole number of at least 1, not None')]:
        with pytest.raises(ValueError) as raised:
            make(value)
        assert str(raised.value) == message


def test_port_can_be_narrowed() -> None:

    class Unprivileged(Port, least=1024):
        """A port that anyone can listen on."""

    assert Unprivileged('8080') == 8080
    assert (Unprivileged.least, Unprivileged.most, Port.least) == (1024, 65_535, 1)
    with pytest.raises(ValueError, match=r'^expected a whole number from 1024 to 65535, not 80$'):
        Unprivileged(80)
    with pytest.raises(ValueError, match=r'from 1024 to 65535'):
        Unprivileged(70_000)


# Hosts and addresses
# ---------------------------------------------------------------------------------------


def test_ipv4() -> None:
    address = IPv4(' 192.168.1.20 ')
    assert isinstance(address, ipaddress.IPv4Address)
    assert address == ipaddress.IPv4Address('192.168.1.20')
    assert (str(address), repr(address)) == ('192.168.1.20', "IPv4('192.168.1.20')")
    assert address.is_private and not IPv4('8.8.8.8').is_private
    assert type(address + 1) is IPv4 and str(address + 1) == '192.168.1.21'
    assert IPv4(int(address)) == address == pickle.loads(pickle.dumps(address))
    assert IPv4(str(address)) == address


@pytest.mark.parametrize('value', ['', 'localhost', '192.168.1', '192.168.1.256', '192.168.01.1',
                                   '192.168.1.1/24', '::1', '1.2.3.4.5', None, 1.5, -1])
def test_not_an_ipv4(value: object) -> None:
    with pytest.raises(ValueError) as raised:
        IPv4(value)
    assert str(raised.value) == f'expected an address like 192.168.1.20, not {value!r}'


def test_ipv6() -> None:
    address = IPv6('2001:DB8::1')
    assert isinstance(address, ipaddress.IPv6Address)
    assert (str(address), repr(address)) == ('2001:db8::1', "IPv6('2001:db8::1')")
    assert IPv6('[::1]') == IPv6('::1') == ipaddress.IPv6Address('::1')
    assert IPv6('::1').is_loopback
    assert IPv6('fe80::1%eth0').scope_id == 'eth0'
    assert type(address + 1) is IPv6
    assert IPv6(str(address)) == address == pickle.loads(pickle.dumps(address))


@pytest.mark.parametrize('value', ['', 'localhost', '192.168.1.20', ':::1', '[::1', '2001:db8::g',
                                   '::1/64', None])
def test_not_an_ipv6(value: object) -> None:
    with pytest.raises(ValueError) as raised:
        IPv6(value)
    assert str(raised.value) == f'expected an address like 2001:db8::1, not {value!r}'


@pytest.mark.parametrize('text', ['localhost', 'node1', 'a', 'node1.example.org',
                                  'Some.Cluster.EDU', 'gilbreth-a001.rcac.purdue.edu',
                                  'example.org.', 'xn--bcher-kva.de', '3com.com',
                                  'a' * 63 + '.org'])
def test_host_that_is_a_name(text: str) -> None:
    host = Host(f' {text} ')
    assert host == text and isinstance(host, str)
    assert host.address is None
    assert Host(host) == host


@pytest.mark.parametrize(('text', 'address'), [
    ('192.183.132.120', IPv4('192.183.132.120')), ('127.0.0.1', IPv4('127.0.0.1')),
    ('::1', IPv6('::1')), ('[2001:db8::1]', IPv6('2001:db8::1')),
    ('2001:DB8:0:0::1', IPv6('2001:db8::1')),
])
def test_host_that_is_an_address(text: str, address: IPv4 | IPv6) -> None:
    host = Host(text)
    assert host.address == address and type(host.address) is type(address)
    assert host == str(address)


@pytest.mark.parametrize('value', ['', ' ', 'node_1', '-node.org', 'node-.org', 'a..b', '.org',
                                   'node 1', 'node1:8080', 'http://node1', '999.1.1.1', '1.2.3',
                                   '123', 'a' * 64 + '.org', 'a.' * 127 + 'toolong', 'bücher.de',
                                   '[node1]', None, 5])
def test_not_a_host(value: object) -> None:
    with pytest.raises(ValueError) as raised:
        Host(value)
    assert str(raised.value) == (f'expected the name or address of a host, like '
                                 f'node1.example.org or 192.168.1.20, not {value!r}')


# Sizes
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(('text', 'number', 'shown'), [
    ('0', 0, '0'), ('512', 512, '512'), ('512B', 512, '512'), ('1K', 1024, '1K'),
    ('1kb', 1024, '1K'), ('1KiB', 1024, '1K'), ('4G', 4 * 1024**3, '4G'),
    ('1.5G', 1536 * 1024**2, '1536M'), ('2 TB', 2 * 1024**4, '2T'), (' 3m ', 3 * 1024**2, '3M'),
    ('1024K', 1024**2, '1M'), ('1P', 1024**5, '1P'), ('1E', 1024**6, '1E'), ('1000', 1000, '1000'),
    ('0.5K', 512, '512'),
])
def test_byte_size(text: str, number: int, shown: str) -> None:
    size = ByteSize(text)
    assert size == number and isinstance(size, int)
    assert str(size) == f'{size}' == shown
    assert repr(size) == f'ByteSize({shown!r})'
    assert ByteSize(str(size)) == ByteSize(number) == size


@pytest.mark.parametrize('value', ['lots', '', '4X', 'G', '-1G', '1.G', '4IB', '1 2G', -1, True,
                                   None])
def test_not_a_byte_size(value: object) -> None:
    with pytest.raises(ValueError) as raised:
        ByteSize(value)
    assert str(raised.value) == f'expected a size like 512M or 4G, not {value!r}'


def test_byte_size_from_numbers() -> None:
    assert ByteSize(1536.9) == 1536
    assert ByteSize() == 0
    assert type(ByteSize('1K') * 2) is int


# Lengths of time
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(('text', 'seconds', 'shown'), [
    ('90', 90, '1m30s'), ('90s', 90, '1m30s'), ('15m', 900, '15m'), ('2h', 7200, '2h'),
    ('1d', 86_400, '1d'), ('1w', 604_800, '7d'), ('1h30m', 5400, '1h30m'),
    ('1h 30m', 5400, '1h30m'), ('1 hour, 30 minutes', 5400, '1h30m'), ('2 Days', 172_800, '2d'),
    ('1.5h', 5400, '1h30m'), ('250ms', 0.25, '0.25s'), ('1.5', 1.5, '1.5s'), ('0', 0, '0s'),
    ('01:30:00', 5400, '1h30m'), ('1-12:00:00', 129_600, '1d12h'), ('100:00:05', 360_005, '4d4h5s'),
    ('3 hrs 2 mins 1 sec', 10_921, '3h2m1s'), ('1d1s', 86_401, '1d1s'),
])
def test_time_delta(text: str, seconds: float, shown: str) -> None:
    length = TimeDelta(text)
    assert isinstance(length, timedelta)
    assert length.total_seconds() == seconds
    assert str(length) == shown
    assert repr(length) == f'TimeDelta({shown!r})'
    assert TimeDelta(str(length)) == length == timedelta(seconds=seconds)


@pytest.mark.parametrize('value', ['soon', '', '5 parsecs', 'h', '1h30', '1:30', '-5m', 'inf',
                                   'nan', '1e3', '10:61:00', -5, True, None])
def test_not_a_time_delta(value: object) -> None:
    with pytest.raises(ValueError) as raised:
        TimeDelta(value)
    assert str(raised.value) == (f'expected a length of time like 90s, 15m, 1h30m or 2d, '
                                 f'not {value!r}')


def test_time_delta_is_still_a_timedelta() -> None:
    length = TimeDelta('1h30m')
    assert TimeDelta(90) == timedelta(seconds=90)
    assert TimeDelta(timedelta(hours=2)) == TimeDelta(hours=2) == TimeDelta(0, 7200)
    assert TimeDelta() == timedelta(0)
    assert length * 2 == timedelta(hours=3)
    assert datetime(2026, 1, 1) + length == datetime(2026, 1, 1, 1, 30)
    assert pickle.loads(pickle.dumps(length)) == length
    assert type(copy.deepcopy(length)) is TimeDelta
    assert str(TimeDelta(days=-1)) == '-1 day, 0:00:00'


# Dates and times
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(('text', 'value'), [
    ('now', NOW), ('Today', datetime(2026, 12, 6)), ('yesterday', datetime(2026, 12, 5)),
    ('tomorrow', datetime(2026, 12, 7)), ('2 hours ago', datetime(2026, 12, 6, 12, 30, 15)),
    ('90m ago', datetime(2026, 12, 6, 13, 0, 15)), ('3d ago', datetime(2026, 12, 3, 14, 30, 15)),
    ('in 2 days', datetime(2026, 12, 8, 14, 30, 15)),
    ('  In  1h30m ', datetime(2026, 12, 6, 16, 0, 15)),
    ('10:30', datetime(2026, 12, 6, 10, 30)), ('9:05:07', datetime(2026, 12, 6, 9, 5, 7)),
    ('2026-12-01', datetime(2026, 12, 1)), ('2026-12-01 08:15', datetime(2026, 12, 1, 8, 15)),
    ('2026-12-01T08:15:30', datetime(2026, 12, 1, 8, 15, 30)),
    ('2026-12-01T08:15:30Z', datetime(2026, 12, 1, 8, 15, 30, tzinfo=UTC)),
])
def test_date_time(text: str, value: datetime) -> None:
    when = DateTime(text)
    assert type(when) is DateTime
    assert when == value
    assert when.tzinfo == value.tzinfo
    assert DateTime(str(when)) == when


@pytest.mark.parametrize('text', ['whenever', '', '25:00', '10:75', '2026-13-01', 'soon ago',
                                  'in a while', 'ago', '2 hours'])
def test_not_a_date_time(text: str) -> None:
    with pytest.raises(ValueError) as raised:
        DateTime(text)
    assert str(raised.value) == (f'expected a time like 2026-12-06 10:30, yesterday or '
                                 f'"2 hours ago", not {text!r}')


def test_date_time_is_still_a_datetime() -> None:
    when = DateTime('2026-12-01 08:15')
    assert DateTime(2026, 12, 1, 8, 15) == when == DateTime(datetime(2026, 12, 1, 8, 15))
    assert DateTime(date(2026, 12, 1)) == datetime(2026, 12, 1)
    assert type(when + timedelta(hours=1)) is DateTime
    assert type(when.replace(hour=9)) is DateTime
    assert when - DateTime('2026-12-01') == timedelta(hours=8, minutes=15)
    assert pickle.loads(pickle.dumps(when)) == when
    assert type(copy.deepcopy(when)) is DateTime
    assert DateTime.fromisoformat('2026-12-01T08:15') == when
    aware = DateTime('2026-12-01T08:15:00+02:00')
    assert aware.utcoffset() == timedelta(hours=2)
    assert pickle.loads(pickle.dumps(aware)) == aware


@pytest.mark.parametrize(('text', 'value'), [
    ('today', date(2026, 12, 6)), ('Yesterday', date(2026, 12, 5)), ('tomorrow', date(2026, 12, 7)),
    ('3 days ago', date(2026, 12, 3)), ('20h ago', date(2026, 12, 5)),
    ('in 1w', date(2026, 12, 13)),
    ('2026-12-01', date(2026, 12, 1)), (' 2027-01-31 ', date(2027, 1, 31)),
])
def test_date(text: str, value: date) -> None:
    day = Date(text)
    assert type(day) is Date
    assert day == value
    assert Date(str(day)) == day


@pytest.mark.parametrize('text', ['whenever', '', '2026-13-01', '2026-12-01 08:15', 'now',
                                  '10:30'])
def test_not_a_date(text: str) -> None:
    with pytest.raises(ValueError) as raised:
        Date(text)
    assert str(raised.value) == (f'expected a date like 2026-12-06, yesterday or '
                                 f'"3 days ago", not {text!r}')


def test_date_is_still_a_date() -> None:
    day = Date('2026-12-01')
    assert Date(2026, 12, 1) == day == Date(date(2026, 12, 1)) == Date(datetime(2026, 12, 1, 9))
    assert type(day + timedelta(days=1)) is Date
    assert type(day.replace(day=2)) is Date
    assert pickle.loads(pickle.dumps(day)) == day
    assert type(copy.copy(day)) is Date
    assert not isinstance(day, datetime)


# Pairs
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(('text', 'key', 'value', 'shown'), [
    ('name=value', 'name', 'value', 'name=value'), ('name:value', 'name', 'value', 'name=value'),
    ('cores:4', 'cores', 4, 'cores=4'), ('ok=true', 'ok', True, 'ok=true'),
    ('none:null', 'none', None, 'none'), ('urgent', 'urgent', None, 'urgent'),
    ('empty=', 'empty', '', 'empty='), (' padded : x ', 'padded', 'x', 'padded=x'),
    ('url=http://host:80', 'url', 'http://host:80', 'url=http://host:80'),
    ('time:10:30', 'time', '10:30', 'time=10:30'), ('a:b=c', 'a', 'b=c', 'a=b=c'),
    ('list=[1, 2]', 'list', [1, 2], 'list=[1, 2]'),
])
def test_key_value(text: str, key: str, value: JSONValue, shown: str) -> None:
    pair = KeyValue(text)
    assert (pair.key, pair.value) == tuple(pair) == (key, value)
    assert str(pair) == shown
    assert repr(pair) == f'KeyValue({shown!r})'
    assert dict([pair]) == {key: value}


def test_key_value_from_a_pair() -> None:
    assert KeyValue(('cores', 4)) == ('cores', 4)
    assert KeyValue(['name', 'value']).value == 'value'
    assert dict(map(KeyValue, ['a:1', 'b=two', 'c'])) == {'a': 1, 'b': 'two', 'c': None}


@pytest.mark.parametrize('value', ['', '=x', ' : ', (), ('a',), ('a', 1, 2), (1, 2), 5, None])
def test_not_a_key_value(value: object) -> None:
    with pytest.raises(ValueError) as raised:
        KeyValue(value)
    assert str(raised.value) == f'expected KEY=VALUE or KEY:VALUE, not {value!r}'


def test_key_value_divided_at_something_else() -> None:

    class Variable(KeyValue, sep='='):
        """An environment variable, as NAME=VALUE."""

    assert Variable('PATH=/bin:/usr/bin') == ('PATH', '/bin:/usr/bin')
    assert Variable('a:b') == ('a:b', None)
    assert str(Variable('N=4')) == 'N=4'
    with pytest.raises(ValueError, match=r'^expected KEY=VALUE, not \'=x\'$'):
        Variable('=x')
    assert KeyValue('a:b') == ('a', 'b')


# Schedules
# ---------------------------------------------------------------------------------------


def test_cron_fields() -> None:
    cron = Cron('*/15 9-17 1,15 jan-mar Mon-Fri')
    assert sorted(cron.minutes) == [0, 15, 30, 45]
    assert sorted(cron.hours) == list(range(9, 18))
    assert sorted(cron.days) == [1, 15]
    assert sorted(cron.months) == [1, 2, 3]
    assert sorted(cron.weekdays) == [1, 2, 3, 4, 5]
    assert str(cron) == '*/15 9-17 1,15 jan-mar mon-fri'
    assert repr(cron) == "Cron('*/15 9-17 1,15 jan-mar mon-fri')"
    assert sorted(Cron('5/20 0-23/6 * * 7').minutes) == [5, 25, 45]
    assert sorted(Cron('5/20 0-23/6 * * 7').hours) == [0, 6, 12, 18]
    assert sorted(Cron('0 0 * * 7').weekdays) == [0]
    assert sorted(Cron('0 0 * * 5-7').weekdays) == [0, 5, 6]
    assert sorted(Cron('0 0 * * sun,sat').weekdays) == [0, 6]
    assert Cron(' 0  0 * * * ') == Cron('0 0 * * *') != Cron('@daily')
    assert len({Cron('0 0 * * *'), Cron('0  0 * * *')}) == 1


@pytest.mark.parametrize(('text', 'same'), [
    ('@hourly', '0 * * * *'), ('@daily', '0 0 * * *'), ('@midnight', '0 0 * * *'),
    ('@weekly', '0 0 * * 0'), ('@monthly', '0 0 1 * *'), ('@yearly', '0 0 1 1 *'),
    ('@Annually', '0 0 1 1 *'),
])
def test_cron_names(text: str, same: str) -> None:
    start = datetime(2026, 12, 6, 14, 30)
    assert Cron(text).after(start) == Cron(same).after(start)
    assert str(Cron(text)) == text.lower()


@pytest.mark.parametrize(('text', 'start', 'following'), [
    ('* * * * *', '2026-12-06 14:30:15', '2026-12-06 14:31'),
    ('*/15 * * * *', '2026-12-06 14:30', '2026-12-06 14:45'),
    ('*/15 * * * *', '2026-12-06 14:45', '2026-12-06 15:00'),
    ('0 9 * * *', '2026-12-06 14:30', '2026-12-07 09:00'),
    ('30 14 * * *', '2026-12-06 14:29', '2026-12-06 14:30'),
    ('*/15 9-17 * * mon-fri', '2026-12-05 12:00', '2026-12-07 09:00'),
    ('0 0 1 * *', '2026-12-06 14:30', '2027-01-01 00:00'),
    ('0 0 31 * *', '2027-01-31 00:00', '2027-03-31 00:00'),
    ('0 0 29 2 *', '2026-12-06 14:30', '2028-02-29 00:00'),
    ('0 0 * * 5', '2026-12-06 14:30', '2026-12-11 00:00'),
    ('0 0 13 * 5', '2026-12-06 14:30', '2026-12-11 00:00'),
    ('0 0 13 * 5', '2026-12-11 00:00', '2026-12-13 00:00'),
    ('0 0 13 */2 fri', '2026-12-13 00:00', '2027-01-01 00:00'),
    ('59 23 31 12 *', '2026-12-31 23:59', '2027-12-31 23:59'),
])
def test_cron_after(text: str, start: str, following: str) -> None:
    cron = Cron(text)
    found = cron.after(datetime.fromisoformat(start))
    assert found == datetime.fromisoformat(following)
    assert cron.matches(found)
    assert not cron.matches(found - timedelta(minutes=1)) or text.startswith('* ')


def test_cron_after_now() -> None:
    assert Cron('* * * * *').after() > datetime.now()
    assert Cron('0 0 1 1 *').matches(datetime(2027, 1, 1))
    assert not Cron('0 0 1 1 *').matches(datetime(2027, 1, 1, 0, 1))


@pytest.mark.parametrize(('text', 'message'), [
    ('* * *', 'expected a schedule like "*/15 9-17 * * mon-fri" or @daily, not \'* * *\''),
    ('', 'expected a schedule like "*/15 9-17 * * mon-fri" or @daily, not \'\''),
    ('@sometimes', 'expected a schedule like "*/15 9-17 * * mon-fri" or @daily, '
                   'not \'@sometimes\''),
    ('60 * * * *', "'60' is not a minute in a schedule (from 0 to 59)"),
    ('* 24 * * *', "'24' is not a hour in a schedule (from 0 to 23)"),
    ('* * 0 * *', "'0' is not a day of the month in a schedule (from 1 to 31)"),
    ('* * * 13 *', "'13' is not a month in a schedule (from 1 to 12)"),
    ('* * * * 8', "'8' is not a day of the week in a schedule (from 0 to 6)"),
    ('* * * * fri-mon', "'fri-mon' is not a day of the week in a schedule (from 0 to 6)"),
    ('*/0 * * * *', "'*/0' is not a minute in a schedule (from 0 to 59)"),
    ('1,,2 * * * *', "'1,,2' is not a minute in a schedule (from 0 to 59)"),
    ('x * * * *', "'x' is not a minute in a schedule (from 0 to 59)"),
    ('0 0 31 2 *', "'0 0 31 2 *' is a schedule with no day that ever comes"),
    ('0 0 31 4,6 *', "'0 0 31 4,6 *' is a schedule with no day that ever comes"),
])
def test_not_a_cron(text: str, message: str) -> None:
    with pytest.raises(ValueError) as raised:
        Cron(text)
    assert str(raised.value) == message


# Paths
# ---------------------------------------------------------------------------------------


def test_file_and_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / 'data.txt').write_text('x')
    file, folder = File(tmp_path / 'data.txt'), Directory(str(tmp_path))
    assert isinstance(file, Path) and file == tmp_path / 'data.txt'
    assert file.read_text() == 'x'
    assert folder / 'data.txt' == file
    assert type(file.parent) is type(file.with_suffix('.csv')) is type(tmp_path)
    assert type(folder / 'missing') is type(tmp_path)
    assert File(tmp_path, 'data.txt') == file
    assert copy.copy(file) == file
    with pytest.raises(ValueError, match=r'^.*missing is not a file$'):
        File(tmp_path / 'missing')
    with pytest.raises(ValueError, match=r'is not a file$'):
        File(tmp_path)
    with pytest.raises(ValueError, match=r'data\.txt is not a directory$'):
        Directory(tmp_path / 'data.txt')
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    assert File('~/data.txt') == file
    assert Directory('~') == tmp_path


# In an application
# ---------------------------------------------------------------------------------------


class Limits(Options):
    """Limits."""

    @option('-m')
    def memory(self, size: ByteSize = ByteSize('1G')) -> ByteSize:
        """Memory to allow."""
        ...

    @option('-w')
    def wait(self, time: TimeDelta = TimeDelta('5m')) -> TimeDelta:
        """How long to wait."""
        ...

    @option
    def since(self, when: DateTime | None = None) -> DateTime | None:
        """Only what is later than this."""
        ...

    @option
    def day(self, when: Date | None = None) -> Date | None:
        """Only what happened on this day."""
        ...

    @option('-t')
    def tag(self, *tags: KeyValue) -> dict[str, JSONValue]:
        """Tag to apply, as KEY or KEY:VALUE."""
        return dict(tags)

    @option('-j')
    def jobs(self, num: Positive = Positive(1)) -> Positive:
        """Number of jobs."""
        ...

    @option
    def every(self, schedule: Cron | None = None) -> Cron | None:
        """When to run again."""
        ...

    @option
    def input(self, path: File | None = None) -> File | None:
        """Path to read from."""
        ...

    @setting
    def limits_port(self, num: Port = Port(8080)) -> Port:
        """Port to listen on."""
        ...

    @option('-H')
    def host(self, name: Host = Host('localhost')) -> Host:
        """Host to connect to."""
        ...

    @option
    def bind(self, address: IPv4 = IPv4('0.0.0.0')) -> IPv4:
        """Address to listen on."""
        ...


class Work(Application, Limits):
    """Do some work."""

    name = 'work'
    ran: ClassVar[list] = []

    def run(self) -> None:
        self.ran.append(self)


def work(*argv: str, environ: dict | None = None, **limits: object) -> Work:
    Work.ran.clear()
    configuration = Configuration({'work.toml': {'limits': limits}} if limits else {})
    assert Work.main(argv, environ=environ or {}, configuration=configuration) == 0
    return Work.ran[0]


def test_types_from_the_command_line(tmp_path: Path) -> None:
    (tmp_path / 'in.txt').write_text('')
    app = work('-m', '4G', '-w', '1h30m', '--since', 'yesterday', '--day', '3d ago', '-t', 'a:1',
               '-t', 'b=x', '-t', 'c', '-j4', '--every', '@daily',
               '--input', str(tmp_path / 'in.txt'))
    assert app.memory == 4 * 1024**3 and type(app.memory) is ByteSize
    assert app.wait == timedelta(minutes=90)
    assert app.since == datetime(2026, 12, 5)
    assert app.day == date(2026, 12, 3)
    assert app.tag == {'a': 1, 'b': 'x', 'c': None}
    assert app.jobs == 4
    assert app.every == Cron('@daily')
    assert app.input == tmp_path / 'in.txt'
    app = work()
    assert (app.memory, app.wait, app.since, app.tag, app.jobs, app.limits_port) == (
        1024**3, timedelta(minutes=5), None, {}, 1, 8080)
    app = work('-H', '192.183.132.120', '--bind', '10.0.0.1')
    assert app.host == '192.183.132.120' and app.host.address == IPv4('192.183.132.120')
    assert app.bind.is_private
    assert work('-H', 'some.cluster.edu').host.address is None
    assert work(host='node1', bind='127.0.0.1').bind.is_loopback


def test_types_from_the_environment() -> None:
    app = work(environ={'WORK_LIMITS_MEMORY': '512M', 'WORK_LIMITS_WAIT': '30',
                        'WORK_LIMITS_TAG': 'a:1', 'WORK_LIMITS_PORT': '9000'})
    assert (app.memory, app.wait, app.tag, app.limits_port) == (
        512 * 1024**2, timedelta(seconds=30), {'a': 1}, 9000)


def test_types_from_configuration() -> None:
    text = '''
        [limits]
        memory = 2048
        wait = 90
        since = 2026-12-01T08:15:00
        day = 2026-12-01
        jobs = 3
        every = "0 9 * * mon"
        port = 9000

        [limits.tag]
        cores = 4
        site = "north"
    '''
    app = work(**tomllib.loads(text)['limits'])
    assert (app.memory, type(app.memory)) == (2048, ByteSize)
    assert (app.wait, type(app.wait)) == (timedelta(seconds=90), TimeDelta)
    assert (app.since, type(app.since)) == (datetime(2026, 12, 1, 8, 15), DateTime)
    assert (app.day, type(app.day)) == (date(2026, 12, 1), Date)
    assert app.tag == {'cores': 4, 'site': 'north'}
    assert (app.jobs, app.limits_port) == (3, 9000)
    assert app.every == Cron('0 9 * * mon')
    assert work(memory='4G', wait='1h', tag=['a:1', 'b']).tag == {'a': 1, 'b': None}


@pytest.mark.parametrize(('argv', 'environ', 'limits', 'message'), [
    (['-m', 'lots'], {}, {}, "--memory: expected a size like 512M or 4G, not 'lots'"),
    (['-j', '0'], {}, {}, "--jobs: expected a whole number of at least 1, not '0'"),
    (['-t', '=x'], {}, {}, "--tag: expected KEY=VALUE or KEY:VALUE, not '=x'"),
    (['--every', '61 * * * *'], {}, {},
     "--every: '61' is not a minute in a schedule (from 0 to 59)"),
    (['--input', 'no/such'], {}, {}, f'--input: {Path("no/such")} is not a file'),
    (['-H', 'node_1'], {}, {}, "--host: expected the name or address of a host, like "
                               "node1.example.org or 192.168.1.20, not 'node_1'"),
    (['--bind', 'localhost'], {}, {},
     "--bind: expected an address like 192.168.1.20, not 'localhost'"),
    ([], {}, {'bind': '::1'}, "--bind: expected an address like 192.168.1.20, not '::1' "
                              "(from work.toml)"),
    ([], {'WORK_LIMITS_WAIT': 'soon'}, {},
     "--wait: expected a length of time like 90s, 15m, 1h30m or 2d, not 'soon' "
     "(from WORK_LIMITS_WAIT)"),
    ([], {}, {'memory': -1}, '--memory: expected a size like 512M or 4G, not -1 (from work.toml)'),
    ([], {}, {'memory': True},
     '--memory: expected a size like 512M or 4G, not True (from work.toml)'),
    ([], {}, {'port': 0},
     'limits.port: expected a whole number from 1 to 65535, not 0 (from work.toml)'),
    ([], {}, {'since': 5}, '--since: expected DateTime, not 5 (from work.toml)'),
    ([], {}, {'input': 5}, '--input: expected File, not 5 (from work.toml)'),
])
def test_message_is_the_one_the_type_gives(capsys: pytest.CaptureFixture, argv: list[str],
                                           environ: dict, limits: dict, message: str) -> None:
    configuration = Configuration({'work.toml': {'limits': limits}})
    assert Work.main(argv, environ=environ, configuration=configuration) == 2
    assert capsys.readouterr().err.strip() == f'work: error: {message}'


def test_defaults_are_shown_as_they_are_typed() -> None:
    app = Work(environ={}, configuration=Configuration({'work.toml': {'limits': {'wait': 90}}}))
    text = ' '.join(help_text(app, width=200).split())
    assert 'Memory to allow (default: 1G).' in text
    assert 'Host to connect to (default: localhost).' in text
    assert 'Address to listen on (default: 0.0.0.0).' in text
    assert 'How long to wait (default: 90, from work.toml).' in text
    assert 'Number of jobs (default: 1).' in text
    manual = ' '.join(manual_text(app, width=200).split())
    assert 'How long to wait. Default: 5m.' in manual
    assert 'Port to listen on. Default: 8080.' in manual


def test_paths_are_completed_as_files() -> None:
    assert "--input='[Path to read from]:PATH:_files'" in zsh_text(Work)
