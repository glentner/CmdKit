# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Types for parameters: the text that people type, as values that a program can use.

Annotate the parameter of an option with one of these and the text is converted, with a
message that says what was expected when it cannot be::

    @option('-m')
    def memory(self, size: ByteSize = ByteSize('1G')) -> ByteSize:
        \"\"\"Memory to allow.\"\"\"
        ...

    @option
    def since(self, when: DateTime | None = None) -> DateTime | None:
        \"\"\"Only tasks submitted after this time.\"\"\"
        ...

    @option('-t')
    def tag(self, *tags: KeyValue) -> dict[str, JSONValue]:
        \"\"\"Tag to apply, as KEY or KEY:VALUE.\"\"\"
        return dict(tags)

Each is a subclass of the type it stands for where there is one (`ByteSize` is an `int`,
`DateTime` is a `~datetime.datetime`, `File` is a `~pathlib.Path`, `Host` is a `str`), so
the value is used as that type. Each can be made from the text, and its `str` is text it
can be made from again, which is how a default is shown in help.
"""


# standard libs
import ipaddress
import json
import os
import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar, Self

# public interface
__all__ = ['ByteSize', 'Cron', 'Date', 'DateTime', 'Directory', 'File', 'Host', 'IPv4', 'IPv6',
           'Integer', 'JSONValue', 'KeyValue', 'NonNegative', 'Port', 'Positive', 'TimeDelta',
           'coerce']


type JSONValue = bool | int | float | str | list[JSONValue] | dict[str, JSONValue] | None
"""A value that `coerce` can give: anything that JSON can hold."""


def coerce(text: str) -> JSONValue:
    """
    The value that text most plainly stands for.

    ``null`` and ``none`` are None, ``true`` and ``false`` are booleans, a number is an
    `int` or a `float`, and text that is a JSON list, object or quoted string is read as
    JSON. Anything else is the text itself.
    """
    text = text.strip()
    if text.lower() in ('null', 'none'):
        return None
    if text.lower() in ('true', 'false'):
        return text.lower() == 'true'
    for number in (int, float):
        try:
            return number(text)
        except ValueError:
            pass
    if text[:1] in ('[', '{', '"'):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
    return text


class Integer(int):
    """
    A whole number within limits. Name the limits in a subclass::

        class Percent(Integer, least=0, most=100):
            \"\"\"A percentage.\"\"\"
    """

    least: ClassVar[int | None] = None
    most: ClassVar[int | None] = None

    def __init_subclass__(cls, least: int | None = None, most: int | None = None,
                          **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        cls.least = cls.least if least is None else least
        cls.most = cls.most if most is None else most

    def __new__(cls, value: str | float = 0) -> Self:
        """Make from text or a number."""
        try:
            number = int(value)
            whole = not isinstance(value, bool) and number == float(value)
        except (ValueError, TypeError, OverflowError):
            whole, number = False, 0
        low, high = cls.least, cls.most
        if not whole or number < (number if low is None else low) \
                or number > (number if high is None else high):
            raise ValueError(f'expected a whole number{cls.limits()}, not {value!r}')
        return super().__new__(cls, number)

    @classmethod
    def limits(cls) -> str:
        """The limits in words, to follow "a whole number"."""
        if cls.least is None:
            return '' if cls.most is None else f' of at most {cls.most}'
        if cls.most is None:
            return f' of at least {cls.least}'
        return f' from {cls.least} to {cls.most}'


class Positive(Integer, least=1):
    """A whole number that is at least 1."""


class NonNegative(Integer, least=0):
    """A whole number that is at least 0."""


class Port(Integer, least=1, most=65_535):
    """
    A port number, from 1 to 65535.

    Only the number is checked, not whether anything is listening on the port or could.
    Narrow the range in a subclass: ``class Unprivileged(Port, least=1024)``.
    """


class IPv4(ipaddress.IPv4Address):
    """An IPv4 address, such as ``192.168.1.20``."""

    def __init__(self, address: object) -> None:
        """Make from text, or as `~ipaddress.IPv4Address` is made."""
        try:
            super().__init__(address.strip() if isinstance(address, str) else address)
        except (ValueError, TypeError):
            raise ValueError(f'expected an address like 192.168.1.20, not {address!r}') from None


class IPv6(ipaddress.IPv6Address):
    """An IPv6 address, such as ``2001:db8::1``, with or without ``[`` and ``]`` around it."""

    def __init__(self, address: object) -> None:
        """Make from text, or as `~ipaddress.IPv6Address` is made."""
        try:
            text = address.strip() if isinstance(address, str) else address
            if isinstance(text, str) and text.startswith('[') and text.endswith(']'):
                text = text[1:-1]
            super().__init__(text)
        except (ValueError, TypeError):
            raise ValueError(f'expected an address like 2001:db8::1, not {address!r}') from None


class Host(str):
    """
    The name or the address of a machine: ``localhost``, ``node1.example.org``,
    ``192.168.1.20`` or ``2001:db8::1``.

    It is text, so it is used wherever the name of a host is wanted. `address` tells the
    two apart. A name must be one that DNS allows (letters, digits and ``-`` between
    dots), but nothing is looked up: whether the machine is there is not checked.
    """

    LABEL: ClassVar[re.Pattern[str]] = re.compile(r'(?!-)[A-Za-z0-9-]{1,63}(?<!-)')

    def __new__(cls, text: str) -> Self:
        """Make from the text of a name or an address."""
        name = text.strip() if isinstance(text, str) else ''
        address = cls.address_of(name)
        labels = name.removesuffix('.').split('.')
        named = len(name) <= 253 and not labels[-1].isdigit() and all(
            cls.LABEL.fullmatch(label) for label in labels)
        if address is None and not named:
            raise ValueError(f'expected the name or address of a host, like node1.example.org '
                             f'or 192.168.1.20, not {text!r}')
        return super().__new__(cls, name if address is None else str(address))

    @staticmethod
    def address_of(text: str) -> IPv4 | IPv6 | None:
        """The address that text is, if it is one."""
        for kind in (IPv4, IPv6):
            try:
                return kind(text)
            except ValueError:
                pass
        return None

    @property
    def address(self) -> IPv4 | IPv6 | None:
        """The address, if this is one and not a name."""
        return self.address_of(self)


class ByteSize(int):
    """
    A number of bytes, from text such as ``512``, ``512M``, ``4G``, ``1.5GB`` or ``2GiB``.

    The units are K, M, G, T, P and E, in any case and with or without ``B`` or ``iB``.
    Each is 1024 of the one before, whichever way it is written.
    """

    UNITS: ClassVar[str] = 'KMGTPE'
    FORM: ClassVar[re.Pattern[str]] = re.compile(r'(\d+(?:\.\d+)?)\s*(?:([KMGTPE])I?)?B?')

    def __new__(cls, value: str | float = 0) -> Self:
        """Make from text or from a number of bytes."""
        found = cls.FORM.fullmatch(value.strip().upper()) if isinstance(value, str) else None
        if found:
            scale = 1024 ** (cls.UNITS.index(found[2]) + 1 if found[2] else 0)
            return super().__new__(cls, int(float(found[1]) * scale))
        if isinstance(value, bool) or not isinstance(value, int | float) or value < 0:
            raise ValueError(f'expected a size like 512M or 4G, not {value!r}')
        return super().__new__(cls, int(value))

    def __str__(self) -> str:
        """The shortest text for exactly this size, such as ``4G`` or ``1536M``."""
        number, unit = int(self), ''
        for larger in self.UNITS:
            if number == 0 or number % 1024:
                break
            number, unit = number // 1024, larger
        return f'{number}{unit}'

    def __repr__(self) -> str:
        return f'{type(self).__name__}({str(self)!r})'


class TimeDelta(timedelta):
    """
    A length of time, from text such as ``90``, ``90s``, ``15m``, ``1h30m``, ``2 days`` or
    ``1-12:00:00``.

    A number alone is seconds. The units are ``w``, ``d``, ``h``, ``m``, ``s`` and ``ms``,
    or the words for them, and several can follow one another. ``HH:MM:SS`` is a clock
    time, with days before it as ``D-HH:MM:SS``.
    """

    SCALES: ClassVar[dict[str, float]] = {
        unit: scale
        for units, scale in ((('w', 'wk', 'wks', 'week', 'weeks'), 604_800),
                             (('d', 'day', 'days'), 86_400),
                             (('h', 'hr', 'hrs', 'hour', 'hours'), 3600),
                             (('m', 'min', 'mins', 'minute', 'minutes'), 60),
                             (('s', 'sec', 'secs', 'second', 'seconds'), 1),
                             (('ms', 'msec', 'millisecond', 'milliseconds'), 0.001))
        for unit in units}
    PART: ClassVar[re.Pattern[str]] = re.compile(r'\s*(\d+(?:\.\d+)?)\s*([a-z]+)\s*,?\s*')
    CLOCK: ClassVar[re.Pattern[str]] = re.compile(r'(?:(\d+)-)?(\d+):([0-5]\d):([0-5]\d)')

    def __new__(cls, *args: Any, **kwargs: Any) -> Self:
        """Make from text, from a number of seconds, or as `~datetime.timedelta` is made."""
        if len(args) != 1 or kwargs:
            return super().__new__(cls, *args, **kwargs)
        value = args[0]
        if isinstance(value, timedelta):
            return super().__new__(cls, value.days, value.seconds, value.microseconds)
        seconds = cls.seconds_in(value) if isinstance(value, str) else value
        if isinstance(seconds, bool) or not isinstance(seconds, int | float) or seconds < 0:
            raise ValueError(f'expected a length of time like 90s, 15m, 1h30m or 2d, '
                             f'not {value!r}')
        return super().__new__(cls, seconds=seconds)

    @classmethod
    def seconds_in(cls, text: str) -> float | None:
        """The number of seconds that text stands for, or None if it is not understood."""
        text = text.strip().lower()
        if re.fullmatch(r'\d+(\.\d+)?', text):
            return float(text)
        if clock := cls.CLOCK.fullmatch(text):
            days, hours, minutes, seconds = (int(part or 0) for part in clock.groups())
            return ((days * 24 + hours) * 60 + minutes) * 60 + seconds
        total, position = 0.0, 0
        while text and position < len(text):
            part = cls.PART.match(text, position)
            if not part or part[2] not in cls.SCALES:
                return None
            total += float(part[1]) * cls.SCALES[part[2]]
            position = part.end()
        return total if text else None

    def __str__(self) -> str:
        """Short text for this length of time, such as ``1h30m``."""
        if self.days < 0:
            return super().__str__()
        minutes, seconds = divmod(self.seconds, 60)
        hours, minutes = divmod(minutes, 60)
        parts = [f'{number}{unit}' for number, unit in ((self.days, 'd'), (hours, 'h'),
                                                        (minutes, 'm')) if number]
        if seconds or self.microseconds or not parts:
            parts.append(f'{seconds + self.microseconds / 1_000_000:g}s')
        return ''.join(parts)

    def __repr__(self) -> str:
        return f'{type(self).__name__}({str(self)!r})'


class DateTime(datetime):
    """
    A date and time, from text such as ``2026-12-06 10:30``, ``10:30``, ``yesterday`` or
    ``2 hours ago``.

    These are understood, in any case:

    - a date and time as ISO 8601 writes it, or a date alone (the start of that day);
    - a time alone (``10:30``), which is that time today;
    - ``now``, ``today``, ``yesterday`` and ``tomorrow`` (the last three at the start of
      the day);
    - a length of time that `TimeDelta` understands, then ``ago`` (``90m ago``), or after
      ``in`` (``in 2 days``).

    Times are local, with no time zone, unless the text names one.
    """

    def __new__(cls, value: Any, *args: Any, **kwargs: Any) -> Self:
        """Make from text, from a date or time, or as `~datetime.datetime` is made."""
        if isinstance(value, str):
            value = cls.parse(value)
        if isinstance(value, datetime):
            return super().__new__(cls, value.year, value.month, value.day, value.hour,
                                   value.minute, value.second, value.microsecond,
                                   value.tzinfo, fold=value.fold)
        if isinstance(value, date):
            return super().__new__(cls, value.year, value.month, value.day)
        return super().__new__(cls, value, *args, **kwargs)

    @classmethod
    def parse(cls, text: str) -> datetime:
        """The time that text stands for, counting from ``cls.now()``."""
        words = ' '.join(text.lower().split())
        midnight = cls.now().replace(hour=0, minute=0, second=0, microsecond=0)
        days = {'today': 0, 'yesterday': -1, 'tomorrow': 1}
        try:
            if words == 'now':
                return cls.now()
            if words in days:
                return midnight + timedelta(days=days[words])
            if words.endswith(' ago'):
                return cls.now() - TimeDelta(words.removesuffix(' ago'))
            if words.startswith('in '):
                return cls.now() + TimeDelta(words.removeprefix('in '))
            if re.fullmatch(r'\d{1,2}:\d{2}(:\d{2})?', words):
                hour, minute, *second = map(int, words.split(':'))
                return midnight.replace(hour=hour, minute=minute, second=sum(second))
            return datetime.fromisoformat(text.strip())
        except ValueError:
            raise ValueError(f'expected a time like 2026-12-06 10:30, yesterday or '
                             f'"2 hours ago", not {text!r}') from None


class Date(date):
    """
    A date, from text such as ``2026-12-06``, ``yesterday`` or ``3 days ago``.

    These are understood, in any case: a date as ISO 8601 writes it, ``today``,
    ``yesterday`` and ``tomorrow``, and a length of time that `TimeDelta` understands,
    then ``ago`` or after ``in``. The last two count from today.
    """

    def __new__(cls, value: Any, *args: Any, **kwargs: Any) -> Self:
        """Make from text, from a date or time, or as `~datetime.date` is made."""
        if isinstance(value, str):
            value = cls.parse(value)
        if isinstance(value, date):
            return super().__new__(cls, value.year, value.month, value.day)
        return super().__new__(cls, value, *args, **kwargs)

    @classmethod
    def parse(cls, text: str) -> date:
        """The date that text stands for."""
        words = ' '.join(text.lower().split())
        try:
            if words in ('today', 'yesterday', 'tomorrow') or words.endswith(' ago') \
                    or words.startswith('in '):
                return DateTime.parse(words).date()
            return date.fromisoformat(words)
        except ValueError:
            raise ValueError(f'expected a date like 2026-12-06, yesterday or "3 days ago", '
                             f'not {text!r}') from None


class KeyValue(tuple[str, JSONValue]):
    """
    A key and its value, from text such as ``name=value`` or ``name:value``.

    The text is divided at the first ``=`` or ``:``, and the value is read by `coerce`
    (``cores:4`` has the number 4). A key alone has the value None. It is a tuple of the
    two, so several make a dictionary: ``dict(pairs)``.

    To divide the text at something else, name it in a subclass::

        class Variable(KeyValue, sep='='):
            \"\"\"An environment variable, as NAME=VALUE.\"\"\"
    """

    separators: ClassVar[str] = '=:'

    def __init_subclass__(cls, sep: str | None = None, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        cls.separators = cls.separators if sep is None else sep

    def __new__(cls, value: str | Sequence[Any]) -> Self:
        """Make from text, or from a key and a value."""
        if isinstance(value, str):
            cut = min((at for at in map(value.find, cls.separators) if at >= 0), default=-1)
            key = (value if cut < 0 else value[:cut]).strip()
            pair = (key, None if cut < 0 else coerce(value[cut + 1:]))
        else:
            pair = tuple(value) if isinstance(value, Sequence) else ()
        if len(pair) != 2 or not isinstance(pair[0], str) or not pair[0]:
            forms = ' or '.join(f'KEY{separator}VALUE' for separator in cls.separators)
            raise ValueError(f'expected {forms}, not {value!r}')
        return super().__new__(cls, pair)

    @property
    def key(self) -> str:
        """The key."""
        return self[0]

    @property
    def value(self) -> JSONValue:
        """The value."""
        return self[1]

    def __str__(self) -> str:
        """Text that makes this pair again."""
        if self.value is None:
            return self.key
        shown = self.value if isinstance(self.value, str) else json.dumps(self.value)
        return f'{self.key}{self.separators[0]}{shown}'

    def __repr__(self) -> str:
        return f'{type(self).__name__}({str(self)!r})'


class Cron:
    """
    A schedule as cron writes it: minute, hour, day of the month, month, day of the week.

    Each of the five is ``*``, a number, a range (``1-5``), a list (``0,30``), or any of
    those with a step (``*/15``, ``9-17/2``). Months and days of the week can be named
    (``jan``, ``mon``), and Sunday is 0 or 7. ``@hourly``, ``@daily``, ``@weekly``,
    ``@monthly`` and ``@yearly`` are also understood.

    As in cron, when both the day of the month and the day of the week are limited, a day
    that meets either one is included.
    """

    FIELDS: ClassVar[tuple[tuple[str, int, int, tuple[str, ...]], ...]] = (
        ('minute', 0, 59, ()),
        ('hour', 0, 23, ()),
        ('day of the month', 1, 31, ()),
        ('month', 1, 12, ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep',
                          'oct', 'nov', 'dec')),
        ('day of the week', 0, 6, ('sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat')),
    )
    NAMED: ClassVar[dict[str, str]] = {
        '@yearly': '0 0 1 1 *', '@annually': '0 0 1 1 *', '@monthly': '0 0 1 * *',
        '@weekly': '0 0 * * 0', '@daily': '0 0 * * *', '@midnight': '0 0 * * *',
        '@hourly': '0 * * * *',
    }
    LONGEST: ClassVar[tuple[int, ...]] = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

    def __init__(self, text: str) -> None:
        """Make from the text of a schedule."""
        self.text = ' '.join(str(text).lower().split())
        parts = self.NAMED.get(self.text, self.text).split()
        if len(parts) != 5:
            raise ValueError(f'expected a schedule like "*/15 9-17 * * mon-fri" or @daily, '
                             f'not {text!r}')
        fields = [self.field(part, *spec) for part, spec in zip(parts, self.FIELDS, strict=True)]
        self.minutes, self.hours, self.days, self.months, self.weekdays = fields
        self.any_day, self.any_weekday = parts[2].startswith('*'), parts[4].startswith('*')
        possible = any(day <= self.LONGEST[month - 1] for month in self.months
                       for day in self.days)
        if self.any_weekday and not possible:
            raise ValueError(f'{text!r} is a schedule with no day that ever comes')

    @staticmethod
    def field(text: str, name: str, low: int, high: int, names: tuple[str, ...]) -> frozenset[int]:
        """The numbers that one of the five parts of a schedule allows."""
        weekday = name == 'day of the week'

        def number(word: str) -> int:
            found = names.index(word) + low if word in names else int(word)
            if not low <= found <= high + weekday:  # Sunday can be 7
                raise ValueError
            return found

        allowed: set[int] = set()
        try:
            for item in text.split(','):
                span, slash, step = item.partition('/')
                first, dash, last = span.partition('-')
                if span == '*':
                    start, stop = low, high
                else:
                    start = number(first)
                    stop = number(last) if dash else high if slash else start
                every = int(step) if slash else 1
                if every < 1 or stop < start:
                    raise ValueError
                allowed.update(found % 7 if weekday else found
                               for found in range(start, stop + 1, every))
        except ValueError:
            raise ValueError(f'{text!r} is not a {name} in a schedule (from {low} to {high})') from None
        return frozenset(allowed)

    def __str__(self) -> str:
        return self.text

    def __repr__(self) -> str:
        return f'{type(self).__name__}({self.text!r})'

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Cron) and self.text == other.text

    def __hash__(self) -> int:
        return hash(self.text)

    def matches(self, when: datetime) -> bool:
        """Whether the schedule includes the minute of a time."""
        return (when.minute in self.minutes and when.hour in self.hours
                and when.month in self.months and self.includes_day(when))

    def includes_day(self, when: date) -> bool:
        """Whether the schedule includes a day, whatever the month."""
        by_day, by_weekday = when.day in self.days, when.isoweekday() % 7 in self.weekdays
        if self.any_day or self.any_weekday:
            return by_day and by_weekday
        return by_day or by_weekday

    def after(self, when: datetime | None = None) -> datetime:
        """The first time on the schedule that is later than a time (default: now)."""
        when = datetime.now() if when is None else when
        when = when.replace(second=0, microsecond=0) + timedelta(minutes=1)
        last = when.year + 28  # Every pairing of a date and a day of the week comes by then
        while when.year <= last:
            if when.month not in self.months:
                when = (when.replace(day=1, hour=0, minute=0) + timedelta(days=32)).replace(day=1)
            elif not self.includes_day(when):
                when = when.replace(hour=0, minute=0) + timedelta(days=1)
            elif when.hour not in self.hours:
                when = when.replace(minute=0) + timedelta(hours=1)
            elif when.minute not in self.minutes:
                when += timedelta(minutes=1)
            else:
                return when
        raise ValueError(f'{self.text!r} is a schedule with no time that ever comes')


class File(Path):
    """A path to a file that is there. ``~`` is the home directory."""

    kind: ClassVar[str] = 'file'

    def __init__(self, *args: str | os.PathLike[str]) -> None:
        """Make as a path is made, and check that it is there."""
        joined = os.path.join(*(os.fspath(arg) for arg in args)) if args else ''
        super().__init__(os.path.expanduser(joined))
        if not self.found():
            raise ValueError(f'{self} is not a {self.kind}')

    def found(self) -> bool:
        """Whether the path is to what it should be."""
        return self.is_file()

    def with_segments(self, *pathsegments: str | os.PathLike[str]) -> Path:
        """Paths made from this one (its parent, say) are plain paths, which are not checked."""
        return Path(*pathsegments)


class Directory(File):
    """A path to a directory that is there. ``~`` is the home directory."""

    kind: ClassVar[str] = 'directory'

    def found(self) -> bool:
        return self.is_dir()

