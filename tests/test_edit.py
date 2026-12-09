# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for changing one setting of a configuration file."""


# standard libs
import json
import os
import random
import stat
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

# external libs
import pytest

# internal libs
from cmdkit import edit
from cmdkit.config import ConfigurationError, load, loaders
from cmdkit.edit import Editor, JSONEditor, TOMLEditor, YAMLEditor, editors, put, render, update

edit_toml: Final = TOMLEditor().set
edit_yaml: Final = YAMLEditor().set
edit_json: Final = JSONEditor().set

TOML: Final[str] = '''\
# Settings for every user
# (see the manual)

[logging]
level = "info"   # how much to say
# style = "brief"

# Where the server is
[server]
host = 'head-node'
port = 8080
bind = { addr = "0.0.0.0" }
tls.cert = "a.pem"
tags = [
    "a",  # first
    "b",
]
motd = """
Hello "there"
"""

[[workers]]
name = "x"
'''

YAML: Final[str] = '''\
# Settings for every user
---
logging:
  level: info   # how much to say
  # style: brief

  file:
    path: "/var/log/th.log"

# Where the server is
server:
  host: 'head-node'
  port: 8080
  tags:
    - a   # first
    - b
  hosts:
  - x
  - y
  motd: |
    Hello: there
    port: 1
  empty: {}
  nothing:
client: {threads: 2}
'''


def changed(before: str, after: str) -> tuple[list[str], list[str]]:
    """The lines that were taken out of some text, and those that were put in."""
    old, new = before.splitlines(), after.splitlines()
    return [line for line in old if line not in new], [line for line in new if line not in old]


@pytest.mark.parametrize(('key', 'value', 'removed', 'added'), [
    ('server.port', 9000, ['port = 8080'], ['port = 9000']),
    ('logging.level', 'debug', ['level = "info"   # how much to say'],
     ['level = "debug"   # how much to say']),
    ('server.host', 'it\'s "here"', ["host = 'head-node'"], ['host = "it\'s \\"here\\""']),
    ('server.tags', ['x', 'y'], ['tags = [', '    "a",  # first', '    "b",', ']'],
     ['tags = ["x", "y"]']),
    ('server.motd', 'hi', ['motd = """', 'Hello "there"', '"""'], ['motd = "hi"']),
    ('server.bind.addr', '::1', ['bind = { addr = "0.0.0.0" }'], ['bind = { addr = "::1" }']),
    ('server.bind.port', 1, ['bind = { addr = "0.0.0.0" }'],
     ['bind = { addr = "0.0.0.0", port = 1 }']),
    ('server.tls.cert', 'b.pem', ['tls.cert = "a.pem"'], ['tls.cert = "b.pem"']),
    ('server.tls.key', 'k.pem', [], ['tls.key = "k.pem"']),
    ('logging.keep', 3, [], ['keep = 3']),
    ('logging.file.path', '/x', [], ['[logging.file]', 'path = "/x"']),
    ('client.threads', 4, [], ['[client]', 'threads = 4']),
    (('client', 'odd key', 'x'), 1.5, [], ['[client."odd key"]', 'x = 1.5']),
    ('debug', True, [], ['debug = true']),
])
def test_toml_changes_only_the_key(key: str | tuple[str, ...], value: Any, removed: list[str],
                                   added: list[str]) -> None:
    parts = key.split('.') if isinstance(key, str) else key
    text = edit_toml(TOML, parts, value)
    assert changed(TOML, text) == (removed, added)
    assert tomllib.loads(text) == put(tomllib.loads(TOML), parts, value)


def test_toml_puts_a_new_key_where_it_belongs() -> None:
    text = edit_toml(TOML, ['logging', 'keep'], 3)
    assert '# style = "brief"\nkeep = 3\n\n# Where the server is\n[server]' in text
    text = edit_toml(TOML, ['logging', 'file', 'path'], '/x')
    assert ('# style = "brief"\n\n[logging.file]\npath = "/x"\n\n'
            '# Where the server is\n[server]') in text
    text = edit_toml(TOML, ['server', 'tls', 'key'], 'k.pem')
    assert 'tls.cert = "a.pem"\ntls.key = "k.pem"\ntags = [' in text
    text = edit_toml(TOML, ['debug'], True)
    assert text.startswith('# Settings for every user\n# (see the manual)\ndebug = true\n\n[logging]')
    assert edit_toml(TOML, ['client', 'threads'], 4).endswith('name = "x"\n\n[client]\nthreads = 4\n')


def test_toml_from_nothing_and_without_a_last_newline() -> None:
    assert edit_toml('', ['a', 'b'], 1) == '[a]\nb = 1\n'
    assert edit_toml('', ['a'], 'x') == 'a = "x"\n'
    assert edit_toml('[a]\nb = 1', ['a', 'c'], 2) == '[a]\nb = 1\nc = 2\n'
    assert edit_toml('[a]\nb = 1', ['d', 'c'], 2) == '[a]\nb = 1\n\n[d]\nc = 2\n'
    assert edit_toml('[a]\r\nb = 1\r\n', ['a', 'c'], 2) == '[a]\r\nb = 1\r\nc = 2\r\n'
    assert edit_toml('[a.b]\nc = 1\n', ['a', 'd'], 2) == '[a.b]\nc = 1\n\n[a]\nd = 2\n'
    assert edit_toml('x = {}\n', ['x', 'y'], 2) == 'x = { y = 2 }\n'
    assert edit_toml('# about a\n[a]\nb = 1\n', ['c'], 2) == 'c = 2\n\n# about a\n[a]\nb = 1\n'
    assert edit_toml('# the file\n\n[a]\nb = 1\n', ['c'], 2) == '# the file\nc = 2\n\n[a]\nb = 1\n'


@pytest.mark.parametrize('value', [
    True, False, 0, -12, 1.5, 1e16, float('inf'), '', 'plain', 'two\nlines', 'tab\there',
    'quote " and \\ slash', 'del \x7f', 'ünïcode ✓', ['a', 'b'], [1, 2.5, True], [],
])
def test_toml_writes_values_that_read_back_the_same(value: Any) -> None:
    assert tomllib.loads(edit_toml('', ['a', 'b'], value)) == {'a': {'b': value}}


def test_toml_keeps_what_surrounds_every_kind_of_value() -> None:
    text = ("[a]\nb = '''\nit's '' here'''''  # one\nc = \"\"\"x\\\"\"\"y\"\"\"\"  # two\n"
            "d = 1979-05-27 07:32:00Z # three\ne = [ [1, 2], {f = '#'} ] # four\ng = 'h' # five\n")
    for name, comment in (('b', 'one'), ('c', 'two'), ('d', 'three'), ('e', 'four'), ('g', 'five')):
        now = edit_toml(text, ['a', name], 0)
        assert tomllib.loads(now) == put(tomllib.loads(text), ['a', name], 0)
        assert f'{name} = 0 # {comment}' in now.replace('  ', ' ')


def edits(seed: int, count: int) -> list[tuple[list[str], Any]]:
    """A run of keys and values to set, the same every time for a seed."""
    rng = random.Random(seed)
    names = ['server', 'logging', 'client', 'file', 'port', 'level', 'tls', 'odd key', 'x-1', 'yes']
    values = [True, False, 3, -1, 2.5, 'text', 'two words', 'a: b # c', "it's", '10MB', '~/x.log',
              '/var/log', 'no', '007', '1e3', '', ['a', 'b c'], [1, 2]]
    return [(rng.sample(names, rng.randint(1, 3)), rng.choice(values)) for _ in range(count)]


@pytest.mark.parametrize('start', ['', TOML, '[server]\nport = 1\n', 'a.b.c = 1\nd = { e = { f = 1 } }\n',
                                   '[a.b.c]\nx = 1\n[a]\ny = 2\n'], ids=range(5))
def test_toml_any_run_of_changes_reads_back_right(start: str) -> None:
    text, data = start, tomllib.loads(start)
    for key, value in edits(seed=len(start), count=300):
        try:
            data = put(data, key, value)
        except ConfigurationError:  # Not something that can be set
            continue
        text = edit_toml(text, key, value)
        assert tomllib.loads(text) == data, (key, value)
    assert [line for line in start.splitlines() if line.startswith('#')] == [
        line for line in text.splitlines() if line.startswith('#')]


@pytest.mark.parametrize(('key', 'removed', 'added'), [
    ('server.port', ['port = 8080'], []),
    ('logging.level', ['level = "info"   # how much to say'], []),
    ('server.tags', ['tags = [', '    "a",  # first', '    "b",', ']'], []),
    ('server.motd', ['motd = """', 'Hello "there"', '"""'], []),
    ('server.bind.addr', ['bind = { addr = "0.0.0.0" }'], ['bind = {}']),
    ('server.bind', ['bind = { addr = "0.0.0.0" }'], []),
    ('server.tls.cert', ['tls.cert = "a.pem"'], []),
    ('server.tls', ['tls.cert = "a.pem"'], []),
    ('logging', ['[logging]', 'level = "info"   # how much to say', '# style = "brief"'], []),
    ('workers', ['[[workers]]', 'name = "x"'], []),
])
def test_toml_removes_only_the_key(key: str, removed: list[str], added: list[str]) -> None:
    text = TOMLEditor().remove(TOML, key.split('.'))
    assert changed(TOML, text) == (removed, added)
    assert edit.filled(tomllib.loads(text)) == edit.filled(edit.drop(tomllib.loads(TOML), key.split('.')))


def test_toml_removes_a_table_with_those_in_it_and_leaves_no_gap() -> None:
    remove = TOMLEditor().remove
    text = 'a = 1\n\n[b]\nc = 2\n\n[d]\ne = 3\n'
    assert remove(text, ['a']) == '[b]\nc = 2\n\n[d]\ne = 3\n'
    assert remove(text, ['b']) == 'a = 1\n\n[d]\ne = 3\n'
    assert remove(text, ['d']) == 'a = 1\n\n[b]\nc = 2\n'
    assert remove(text, ['b', 'c']) == 'a = 1\n\n[b]\n\n[d]\ne = 3\n'
    assert remove('[a]\nx = 1\n[a.b]\ny = 2\n[c]\nz = 3\n\n# last\n[a.d]\nw = 4\n', ['a']) == '[c]\nz = 3\n\n# last\n'
    assert remove('[a]\r\nb = 1\r\nc = 2\r\n', ['a', 'b']) == '[a]\r\nc = 2\r\n'
    assert remove('[a]\nb = 1  # why\n# next\nc = 2', ['a', 'c']) == '[a]\nb = 1  # why\n# next\n'
    assert remove('b.c = 1\nb.d = 2\n\n[e]\nf = 3\n', ['b']) == '[e]\nf = 3\n'
    for name, left in (('a', '{ b = 2, c = { d = 3 } }'), ('b', '{ a = 1, c = { d = 3 } }'),
                       ('c', '{ a = 1, b = 2 }')):
        assert remove('x = { a = 1, b = 2, c = { d = 3 } }\n', ['x', name]) == f'x = {left}\n'
    assert remove('x = { c = { d = 3 } }\n', ['x', 'c', 'd']) == 'x = { c = {} }\n'
    with pytest.raises(ValueError, match=r'a\.q is not written where it can be found'):
        remove('[a]\nb = 1\n', ['a', 'q'])


@pytest.mark.parametrize(('key', 'removed', 'added'), [
    ('server.port', ['port = 8080'], ['# port = 8080']),
    ('logging.level', ['level = "info"   # how much to say'], ['# level = "info"   # how much to say']),
    ('server.tags', ['tags = [', '    "a",  # first', '    "b",', ']'],
     ['# tags = [', '#     "a",  # first', '#     "b",', '# ]']),
    ('server.motd', ['motd = """', 'Hello "there"', '"""'], ['# motd = """', '# Hello "there"', '# """']),
    ('server.bind', ['bind = { addr = "0.0.0.0" }'], ['# bind = { addr = "0.0.0.0" }']),
    ('server.tls', ['tls.cert = "a.pem"'], ['# tls.cert = "a.pem"']),
    ('logging', ['[logging]', 'level = "info"   # how much to say', '# style = "brief"'],
     ['# [logging]', '# level = "info"   # how much to say', '# # style = "brief"']),
    ('workers', ['[[workers]]', 'name = "x"'], ['# [[workers]]', '# name = "x"']),
])
def test_toml_makes_only_the_key_a_comment(key: str, removed: list[str], added: list[str]) -> None:
    text = TOMLEditor().comment_out(TOML, key.split('.'))
    assert changed(TOML, text) == (removed, added)
    assert len(text.splitlines()) == len(TOML.splitlines())
    assert edit.filled(tomllib.loads(text)) == edit.filled(edit.drop(tomllib.loads(TOML), key.split('.')))


def test_toml_makes_a_table_a_comment_with_those_in_it() -> None:
    comment_out = TOMLEditor().comment_out
    text = '[a]\n  x = 1\n\n  # why\n  y = 2\n# end\n\n[c]\nz = 3\n[a.d]\nw = 4'
    assert comment_out(text, ['a']) == (
        '# [a]\n#   x = 1\n\n#   # why\n#   y = 2\n# # end\n\n[c]\nz = 3\n# [a.d]\n# w = 4')
    assert comment_out(text, ['a', 'x']) == text.replace('  x = 1', '  # x = 1')
    assert comment_out('\t[a]\r\n\t\tb = 1\r\n', ['a']) == '\t# [a]\r\n\t# \tb = 1\r\n'
    with pytest.raises(ValueError, match=r'x\.a is written inside braces, on a line with other things'):
        comment_out('x = { a = 1, b = 2 }\n', ['x', 'a'])
    with pytest.raises(ValueError, match=r'x\."b c" is not written where it can be found'):
        comment_out('x = { a = 1, b = 2 }\n', ['x', 'b c'])


def test_toml_writes_a_note_after_the_key() -> None:
    comment = TOMLEditor().comment
    for key, note, removed, added in [
        ('server.port', 'Some note', ['port = 8080'], ['port = 8080  # Some note']),
        ('logging.level', 'why # not', ['level = "info"   # how much to say'], ['level = "info"   # why # not']),
        ('logging.level', '', ['level = "info"   # how much to say'], ['level = "info"']),
        ('server.port', '', [], []),
        ('server', 'the one', ['[server]'], ['[server]  # the one']),
        ('server.tags', 'both', [']'], [']  # both']),
        ('server.motd', 'said', ['"""'], ['"""  # said']),
        ('server.bind', 'all', ['bind = { addr = "0.0.0.0" }'], ['bind = { addr = "0.0.0.0" }  # all']),
    ]:
        text = comment(TOML, key.split('.'), note)
        assert changed(TOML, text) == (removed, added), key
        assert tomllib.loads(text) == tomllib.loads(TOML)
    assert comment('[a]\r\nb = 1\r\n', ['a', 'b'], 'x') == '[a]\r\nb = 1  # x\r\n'
    assert comment('[a]\nb = 1', ['a', 'b'], 'x') == '[a]\nb = 1  # x'
    assert comment('[ a . b ]#x\nc = 1\n', ['a', 'b'], 'y') == '[ a . b ]# y\nc = 1\n'
    for key, message in [('server.bind.addr', r'server\.bind\.addr is not written on a line of its own'),
                         ('server.tls', r'server\.tls is not written on a line of its own'),
                         ('workers', 'workers is not written on a line of its own')]:
        with pytest.raises(ValueError, match=message):
            comment(TOML, key.split('.'), 'x')
    with pytest.raises(ValueError, match='a comment is one line of text'):
        comment(TOML, ['server', 'port'], 'two\nlines')


def steps(seed: int, count: int) -> list[tuple[str, list[str], Any]]:
    """A run of changes of every kind, the same every time for a seed."""
    rng = random.Random(seed)
    notes = ['', 'a note', 'with # in it', "it's \"quoted\"", 'ünïcode']
    found: list[tuple[str, list[str], Any]] = []
    for key, value in edits(seed, count):
        kind = rng.choice(['set', 'set', 'remove', 'comment_out', 'comment'])
        key = key[:rng.randint(1, len(key))] if kind != 'set' else key
        found.append((kind, key, rng.choice(notes) if kind == 'comment' else value))
    return found


def follow(editor: Editor, text: str, data: dict[str, Any], kind: str, key: list[str],
           value: Any) -> tuple[str, dict[str, Any]] | None:
    """Make one change to some text and to what it holds, or None if it cannot be made."""
    try:
        if kind == 'set':
            return editor.set(text, key, value), put(data, key, value)
        if kind == 'comment':
            return editor.comment(text, key, value), edit.drop(put(data, [*key, '?'], 0), [*key, '?'])
        return getattr(editor, kind)(text, key), edit.drop(data, key)
    except (ConfigurationError, ValueError):
        return None


@pytest.mark.parametrize('start', ['', TOML, '[server]\nport = 1\n', 'a.b.c = 1\nd = { e = { f = 1 } }\n',
                                   '[a.b.c]\nx = 1\n[a]\ny = 2\n'], ids=range(5))
def test_toml_any_run_of_changes_of_every_kind_reads_back_right(start: str) -> None:
    text, data = start, tomllib.loads(start)
    done = {'set': 0, 'remove': 0, 'comment_out': 0, 'comment': 0}
    for kind, key, value in steps(seed=len(start), count=600):
        if (made := follow(TOMLEditor(), text, data, kind, key, value)) is not None:
            text, data = made
            assert edit.filled(tomllib.loads(text)) == edit.filled(data), (kind, key, value)
            done[kind] += 1
    assert min(done.values()) > 10, done


def test_yaml_changes_only_the_key() -> None:
    cases: Sequence[tuple[str, Any, list[str], list[str]]] = [
        ('server.port', 9000, ['  port: 8080'], ['  port: 9000']),
        ('logging.level', 'debug', ['  level: info   # how much to say'],
         ['  level: debug   # how much to say']),
        ('server.host', 'two words', ["  host: 'head-node'"], ['  host: "two words"']),
        ('server.tags', ['x', 'y z'], ['    - a   # first', '    - b'], ['    - x', '    - "y z"']),
        ('server.hosts', ['q'], ['  - x', '  - y'], ['  - q']),
        ('server.motd', 'hi', ['  motd: |', '    Hello: there', '    port: 1'], ['  motd: hi']),
        ('server.empty.a', True, ['  empty: {}'], ['  empty:', '    a: true']),
        ('server.nothing.b.c', 1.0, [], ['    b:', '      c: 1.0']),
        ('logging.keep', 3, [], ['  keep: 3']),
        ('logging.file.rotate', '10MB', [], ['    rotate: "10MB"']),
        ('database.pool.size', 5, [], ['database:', '  pool:', '    size: 5']),
        ('debug', False, [], ['debug: false']),
    ]
    for key, value, removed, added in cases:
        assert changed(YAML, edit_yaml(YAML, key.split('.'), value)) == (removed, added), key


def test_yaml_puts_a_new_key_where_it_belongs() -> None:
    text = edit_yaml(YAML, ['logging', 'file', 'rotate'], '10MB')
    assert '    path: "/var/log/th.log"\n    rotate: "10MB"\n\n# Where the server is\n' in text
    text = edit_yaml(YAML, ['logging', 'keep'], 3)
    assert '    path: "/var/log/th.log"\n  keep: 3\n\n# Where the server is\n' in text
    assert edit_yaml(YAML, ['debug'], False).endswith('client: {threads: 2}\ndebug: false\n')
    assert edit_yaml('', ['a', 'b', 'c'], 1) == 'a:\n  b:\n    c: 1\n'
    assert edit_yaml('a:\n    b: 1', ['a', 'c', 'd'], 2) == 'a:\n    b: 1\n    c:\n        d: 2\n'
    assert edit_yaml('a: 1\r\n', ['b'], 2) == 'a: 1\r\nb: 2\r\n'
    with pytest.raises(ValueError, match='client is not a section'):
        edit_yaml(YAML, ['client', 'threads'], 4)


@pytest.mark.parametrize('value', [
    True, False, 0, -12, 1.5, 1e16, float('inf'), '', 'plain', 'two\nlines', 'a: b', '# no',
    'yes', 'No', 'null', '~', '~/x', '007', '1e3', '.5', '- x', '[a]', "it's", 'del \x7f',
    'ünïcode ✓', '/var/log/x.log', 'a@b.c', ['a', 'b c'], [1, 2.5, True], [],
])
def test_yaml_writes_values_that_read_back_the_same(value: Any) -> None:
    yaml = pytest.importorskip('yaml')
    found = yaml.safe_load(edit_yaml('', ['a', 'b'], value))['a']['b']
    assert found == value and type(found) is type(value)


@pytest.mark.parametrize('start', ['', YAML, 'server:\n    port: 1\n', '"odd key":\n  x-1: {}\n'],
                         ids=range(4))
def test_yaml_any_run_of_changes_reads_back_right(start: str) -> None:
    yaml = pytest.importorskip('yaml')
    text, data = start, yaml.safe_load(start) or {}
    done = 0
    for key, value in edits(seed=len(start), count=300):
        try:
            now = put(data, key, value)
            new = edit_yaml(text, key, value)
        except (ConfigurationError, ValueError):  # Not something that can be set
            continue
        assert yaml.safe_load(new) == now, (key, value)
        text, data, done = new, now, done + 1
    assert done > 100


def test_yaml_removes_only_the_key() -> None:
    yaml = pytest.importorskip('yaml')
    cases: Sequence[tuple[str, list[str]]] = [
        ('server.port', ['  port: 8080']),
        ('logging.level', ['  level: info   # how much to say']),
        ('server.tags', ['  tags:', '    - a   # first', '    - b']),
        ('server.hosts', ['  hosts:', '  - x', '  - y']),
        ('server.motd', ['  motd: |', '    Hello: there', '    port: 1']),
        ('server.nothing', ['  nothing:']),
        ('logging.file', ['  file:', '    path: "/var/log/th.log"']),
        ('logging.file.path', ['    path: "/var/log/th.log"']),
        ('logging', ['logging:', '  level: info   # how much to say', '  # style: brief', '  file:',
                     '    path: "/var/log/th.log"']),
        ('client', ['client: {threads: 2}']),
    ]
    for key, removed in cases:
        text = YAMLEditor().remove(YAML, key.split('.'))
        assert changed(YAML, text) == (removed, []), key
        assert edit.filled(yaml.safe_load(text)) == edit.filled(edit.drop(yaml.safe_load(YAML), key.split('.'))), key
    remove = YAMLEditor().remove
    assert remove('a:\n  b: 1\n  # of b\n\nc: 2\n', ['a']) == 'c: 2\n'
    assert remove('a:\n  b: 1\n# of c\nc: 2\n', ['a']) == '# of c\nc: 2\n'
    assert remove('a: 1\n\nb: 2\n\nc: 3\n', ['b']) == 'a: 1\n\nc: 3\n'
    assert remove('a: 1\r\nb: 2\r\n', ['a']) == 'b: 2\r\n'
    assert remove('a:\n  b: 1\n', ['a', 'b']) == 'a:\n'
    for key in ('client.threads', 'server.q', 'q'):
        with pytest.raises(ValueError, match='it is not written where it can be found'):
            remove(YAML, key.split('.'))


def test_yaml_makes_only_the_key_a_comment() -> None:
    yaml = pytest.importorskip('yaml')
    cases: Sequence[tuple[str, list[str], list[str]]] = [
        ('server.port', ['  port: 8080'], ['  # port: 8080']),
        ('server.tags', ['  tags:', '    - a   # first', '    - b'],
         ['  # tags:', '  #   - a   # first', '  #   - b']),
        ('server.hosts', ['  hosts:', '  - x', '  - y'], ['  # hosts:', '  # - x', '  # - y']),
        ('server.motd', ['  motd: |', '    Hello: there', '    port: 1'],
         ['  # motd: |', '  #   Hello: there', '  #   port: 1']),
        ('logging.file.path', ['    path: "/var/log/th.log"'], ['    # path: "/var/log/th.log"']),
        ('logging', ['logging:', '  level: info   # how much to say', '  # style: brief', '  file:',
                     '    path: "/var/log/th.log"'],
         ['# logging:', '#   level: info   # how much to say', '#   # style: brief', '#   file:',
          '#     path: "/var/log/th.log"']),
        ('client', ['client: {threads: 2}'], ['# client: {threads: 2}']),
    ]
    for key, removed, added in cases:
        text = YAMLEditor().comment_out(YAML, key.split('.'))
        assert changed(YAML, text) == (removed, added), key
        assert len(text.splitlines()) == len(YAML.splitlines())
        assert edit.filled(yaml.safe_load(text)) == edit.filled(edit.drop(yaml.safe_load(YAML), key.split('.'))), key


def test_yaml_writes_a_note_after_the_key() -> None:
    yaml = pytest.importorskip('yaml')
    comment = YAMLEditor().comment
    for key, note, removed, added in [
        ('server.port', 'Some note', ['  port: 8080'], ['  port: 8080  # Some note']),
        ('logging.level', 'why # not', ['  level: info   # how much to say'], ['  level: info   # why # not']),
        ('logging.level', '', ['  level: info   # how much to say'], ['  level: info']),
        ('server.host', 'quoted', ["  host: 'head-node'"], ["  host: 'head-node'  # quoted"]),
        ('server', 'the one', ['server:'], ['server:  # the one']),
        ('server.tags', 'both', ['  tags:'], ['  tags:  # both']),
        ('server.motd', 'said', ['  motd: |'], ['  motd: |  # said']),
        ('server.nothing', 'yet', ['  nothing:'], ['  nothing:  # yet']),
        ('client', 'on a line', ['client: {threads: 2}'], ['client: {threads: 2}  # on a line']),
    ]:
        text = comment(YAML, key.split('.'), note)
        assert changed(YAML, text) == (removed, added), key
        assert yaml.safe_load(text) == yaml.safe_load(YAML)
    assert comment('a: "x # y" # z\r\n', ['a'], 'w') == 'a: "x # y" # w\r\n'
    assert comment('a: # z\n  b: 1', ['a'], '') == 'a:\n  b: 1'
    with pytest.raises(ValueError, match='it is not written where it can be found'):
        comment(YAML, ['client', 'threads'], 'x')


@pytest.mark.parametrize('start', ['', YAML, 'server:\n    port: 1\n', '"odd key":\n  x-1: {}\n'],
                         ids=range(4))
def test_yaml_any_run_of_changes_of_every_kind_reads_back_right(start: str) -> None:
    yaml = pytest.importorskip('yaml')
    text, data = start, yaml.safe_load(start) or {}
    done = {'set': 0, 'remove': 0, 'comment_out': 0, 'comment': 0}
    for kind, key, value in steps(seed=len(start), count=600):
        if (made := follow(YAMLEditor(), text, data, kind, key, value)) is not None:
            assert edit.filled(yaml.safe_load(made[0]) or {}) == edit.filled(made[1]), (kind, key, value, text)
            text, data = made
            done[kind] += 1
    assert min(done.values()) > 10, done


def test_json_is_written_again_as_it_was_indented() -> None:
    assert edit_json('', ['a', 'b'], 1) == '{\n    "a": {\n        "b": 1\n    }\n}\n'
    assert edit_json('{\n  "a": {"b": 1}\n}\n', ['a', 'c'], 'ü') == (
        '{\n  "a": {\n    "b": 1,\n    "c": "ü"\n  }\n}\n')


def test_json_has_no_comments() -> None:
    text = '{\n  "a": {"b": 1, "c": 2}\n}\n'
    assert JSONEditor().remove(text, ['a', 'b']) == '{\n  "a": {\n    "c": 2\n  }\n}\n'
    assert JSONEditor().remove(text, ['a']) == '{}\n'
    with pytest.raises(NotImplementedError, match='JSON has no comments'):
        JSONEditor().comment_out(text, ['a', 'b'])
    with pytest.raises(NotImplementedError, match='JSON has no comments'):
        JSONEditor().comment(text, ['a', 'b'], 'x')


def test_render_is_what_setting_each_key_writes() -> None:
    data = {'server': {'host': 'a', 'port': 1, 'tls': {'cert': 'x'}, 'none': None},
            'logging': {'level': 'info', 'tags': ['a', 'b']}, 'empty': {}}
    assert render(data, '.toml') == ('[server]\nhost = "a"\nport = 1\n\n[server.tls]\ncert = "x"\n\n'
                                     '[logging]\nlevel = "info"\ntags = ["a", "b"]\n')
    assert render(data, '.YAML') == ('server:\n  host: a\n  port: 1\n  tls:\n    cert: x\n'
                                     'logging:\n  level: info\n  tags: [a, b]\n')
    assert json.loads(render(data, '.json')) == {
        'server': {'host': 'a', 'port': 1, 'tls': {'cert': 'x'}},
        'logging': {'level': 'info', 'tags': ['a', 'b']}}
    assert render(data, '.ini') == ('server.host = "a"\nserver.port = 1\nserver.tls.cert = "x"\n'
                                    'logging.level = "info"\nlogging.tags = ["a", "b"]\n')
    assert render({}, '.toml') == ''


def test_put_says_what_cannot_be_set() -> None:
    data = {'a': {'b': 1, 'c': {'d': 2}}, 'e': None}
    assert put(data, ['a', 'b'], 3) == {'a': {'b': 3, 'c': {'d': 2}}, 'e': None}
    assert put(data, ['e', 'f'], (1, 2)) == {'a': {'b': 1, 'c': {'d': 2}}, 'e': {'f': [1, 2]}}
    assert data == {'a': {'b': 1, 'c': {'d': 2}}, 'e': None}
    with pytest.raises(ConfigurationError, match=r'^x\.toml: a\.b is set to a value, so a\.b\.z '):
        put(data, ['a', 'b', 'z'], 1, 'x.toml')
    with pytest.raises(ConfigurationError, match=r'^a\.c is a section: set one of the settings'):
        put(data, ['a', 'c'], 1)


def test_update_creates_the_file(tmp_path: Path) -> None:
    path = tmp_path / 'config.toml'
    update(path, 'server.port', 8080)
    update(path, 'server.host', 'here')
    assert path.read_text() == '[server]\nport = 8080\nhost = "here"\n'
    assert os.listdir(tmp_path) == ['config.toml']


def test_update_keeps_the_rest_of_the_file(tmp_path: Path) -> None:
    path = tmp_path / 'config.toml'
    path.write_text(TOML)
    path.chmod(0o640)
    update(path, 'server.port', 9000)
    update(path, 'logging.file.path', '~/x.log')
    assert changed(TOML, path.read_text()) == (['port = 8080'],
                                               ['[logging.file]', 'path = "~/x.log"', 'port = 9000'])
    assert sys.platform == 'win32' or stat.S_IMODE(path.stat().st_mode) == 0o640
    assert os.listdir(tmp_path) == ['config.toml']


def test_update_writes_nothing_for_the_same_value(tmp_path: Path) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('[a]\nb   =   1\n')
    before = path.stat()
    update(path, 'a.b', 1)
    assert (path.stat().st_ino, path.read_text()) == (before.st_ino, '[a]\nb   =   1\n')
    update(path, 'a.b', True)  # Not the same, though Python has it that 1 == True
    assert path.read_text() == '[a]\nb   =   true\n'


def test_update_replaces_what_a_link_names(tmp_path: Path) -> None:
    (tmp_path / 'real.toml').write_text('[a]\nb = 1\n')
    (tmp_path / 'link.toml').symlink_to('real.toml')
    update(tmp_path / 'link.toml', 'a.b', 2)
    assert (tmp_path / 'link.toml').is_symlink()
    assert (tmp_path / 'real.toml').read_text() == '[a]\nb = 2\n'


def test_update_refuses_what_it_cannot_do(tmp_path: Path) -> None:
    path = tmp_path / 'config.toml'
    path.write_text(TOML)
    for key, message in [
        ('server', r'config\.toml: server is a section: set one of the settings in it'),
        ('server.port.x', r'config\.toml: server\.port is set to a value, so server\.port\.x '),
        ('workers.name', r'config\.toml: workers is set to a value'),
    ]:
        with pytest.raises(ConfigurationError, match=message):
            update(path, key, 1)
    path.write_text('[a\n')
    with pytest.raises(ConfigurationError, match=r'config\.toml: Expected'):
        update(path, 'a.b', 1)
    assert path.read_text() == '[a\n'
    with pytest.raises(ConfigurationError, match=r'x\.ini: no way to change \.ini files \(there '
                                                 r'are editors for \.json, \.toml, \.yaml, \.yml'):
        update(tmp_path / 'x.ini', 'a.b', 1)
    with pytest.raises(ConfigurationError, match=r'there\.toml: No such file or directory'):
        update(tmp_path / 'not' / 'there.toml', 'a.b', 1)


def test_update_checks_what_an_editor_did(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('[a]\nb = 1\nc = 2\n')

    class Careless(Editor):
        def set(self, text: str, key: Sequence[str], value: Any) -> str:
            return text.replace('c = 2', f'{key[-1]} = {value}')

    monkeypatch.setitem(editors, '.toml', Careless())
    with pytest.raises(ConfigurationError, match=r'config\.toml: a\.d cannot be set here without '
                                                 r'changing something else: the file has to be'):
        update(path, 'a.d', 5)

    class Broken(Editor):
        def set(self, text: str, key: Sequence[str], value: Any) -> str:
            return f'{text}[a\n'

    monkeypatch.setitem(editors, '.toml', Broken())
    with pytest.raises(ConfigurationError, match='cannot be set here without changing'):
        update(path, 'a.d', 5)

    class Lost(Editor):
        def set(self, text: str, key: Sequence[str], value: Any) -> str:
            raise ValueError('no key at 3')

    monkeypatch.setitem(editors, '.toml', Lost())
    with pytest.raises(ConfigurationError, match=r'written in a way that has to be edited by '
                                                 r'hand \(no key at 3\)'):
        update(path, 'a.d', 5)
    assert path.read_text() == '[a]\nb = 1\nc = 2\n'
    assert os.listdir(tmp_path) == ['config.toml']


def test_update_leaves_alone_what_the_editor_cannot_follow(tmp_path: Path) -> None:
    pytest.importorskip('yaml')
    path = tmp_path / 'config.yaml'
    for text in ('{server: {port: 1}}\n', 'base: &base\n  port: 1\nserver: *base\n'):
        path.write_text(text)
        with pytest.raises(ConfigurationError, match='has to be edited by hand'):
            update(path, 'server.port', 2)
        assert path.read_text() == text


def test_update_yaml_and_json(tmp_path: Path) -> None:
    pytest.importorskip('yaml')
    path = tmp_path / 'config.yaml'
    path.write_text(YAML)
    update(path, 'server.port', 9000)
    update(path, 'server.tags', ['c'])
    assert changed(YAML, path.read_text()) == (['  port: 8080', '    - a   # first', '    - b'],
                                               ['  port: 9000', '    - c'])
    update(tmp_path / 'config.json', 'server.port', 9000)
    assert load(tmp_path / 'config.json') == {'server': {'port': 9000}}


def test_another_format_needs_a_loader_and_an_editor(tmp_path: Path,
                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    def load_flat(path: str) -> dict[str, Any]:
        lines = Path(path).read_text().splitlines()
        return {'main': dict(line.split('=', 1) for line in lines)}

    class FlatEditor(Editor):
        def set(self, text: str, key: Sequence[str], value: Any) -> str:
            lines = [line for line in text.splitlines() if not line.startswith(f'{key[-1]}=')]
            return '\n'.join([*lines, f'{key[-1]}={value}']) + '\n'

    monkeypatch.setitem(loaders, '.flat', load_flat)
    monkeypatch.setitem(editors, '.flat', FlatEditor())
    update(tmp_path / 'x.flat', 'main.a', '1')
    update(tmp_path / 'x.flat', 'main.b', '2')
    update(tmp_path / 'x.flat', 'main.a', '3')
    assert (tmp_path / 'x.flat').read_text() == 'b=2\na=3\n'
    with pytest.raises(TypeError, match=r"kept under a file extension like \.toml, not 'flat'"):
        editors['flat'] = FlatEditor()
    with pytest.raises(TypeError, match=r'the editor for \.flat files has to be an Editor, not'):
        editors['.flat'] = FlatEditor().set  # type: ignore[assignment]
    with pytest.raises(ConfigurationError, match=r'x\.flat: main\.a cannot be removed here: there is '
                                                 r'no way to take anything out of a file of this kind'):
        edit.remove(tmp_path / 'x.flat', 'main.a')


def test_remove_and_comment_out_change_the_file_and_nothing_else(tmp_path: Path) -> None:
    path = tmp_path / 'config.toml'
    path.write_text(TOML)
    path.chmod(0o640)
    edit.comment_out(path, 'server.port')
    edit.remove(path, 'logging')
    edit.remove(path, 'server.host')
    assert changed(TOML, path.read_text()) == (
        ['[logging]', 'level = "info"   # how much to say', '# style = "brief"', "host = 'head-node'",
         'port = 8080'], ['# port = 8080'])
    assert sys.platform == 'win32' or stat.S_IMODE(path.stat().st_mode) == 0o640
    assert os.listdir(tmp_path) == ['config.toml']
    now = path.read_text()
    for change, key, message in [
        (edit.remove, 'server.port', r'config\.toml: server\.port is not set'),
        (edit.comment_out, 'logging.level', r'config\.toml: logging\.level is not set'),
        (edit.comment_out, 'workers.name', r'config\.toml: workers\.name is not set'),
        (edit.comment_out, 'server.bind.addr',
         r'config\.toml: server\.bind\.addr cannot be commented out here: the file is written in a way '
         r'that has to be edited by hand \(server\.bind\.addr is written inside braces'),
    ]:
        with pytest.raises(ConfigurationError, match=message):
            change(path, key)
    with pytest.raises(ConfigurationError, match=r'nope\.toml: a\.b is not set'):
        edit.remove(tmp_path / 'nope.toml', 'a.b')
    assert path.read_text() == now
    assert os.listdir(tmp_path) == ['config.toml']


def test_a_note_is_written_with_a_value_or_alone(tmp_path: Path) -> None:
    path = tmp_path / 'config.toml'
    path.write_text(TOML)
    update(path, 'server.port', 9000, comment='Moved')
    update(path, 'server.host', 'head-node', comment='Same as it was')
    update(path, 'client.threads', 4, comment='New')
    update(path, 'logging.level', 'info', comment='')
    edit.comment(path, 'server', 'The one')
    assert changed(TOML, path.read_text()) == (
        ['level = "info"   # how much to say', '[server]', "host = 'head-node'", 'port = 8080'],
        ['level = "info"', '[server]  # The one', "host = 'head-node'  # Same as it was",
         'port = 9000  # Moved', '[client]', 'threads = 4  # New'])
    now = path.read_text()
    edit.comment(path, 'server.port', 'Moved')  # As it is
    for key, message in [
        ('server.q', r'config\.toml: server\.q is not set'),
        ('server.tls', r'config\.toml: server\.tls cannot be given a comment here: the file is written in '
                       r'a way that has to be edited by hand \(server\.tls is not written on a line'),
    ]:
        with pytest.raises(ConfigurationError, match=message):
            edit.comment(path, key, 'x')
    with pytest.raises(ValueError, match='a comment is one line of text'):
        update(path, 'server.port', 1, comment='two\nlines')
    with pytest.raises(ValueError, match='a comment is one line of text'):
        edit.comment(path, 'server.port', 'a bell\ain it')
    edit.comment(path, 'server.port', 'a tab\tin it')
    assert 'port = 9000  # a tab\tin it\n' in path.read_text()
    edit.comment(path, 'server.port', 'Moved')
    assert path.read_text() == now


def test_yaml_and_json_files_lose_a_key_too(tmp_path: Path) -> None:
    pytest.importorskip('yaml')
    path = tmp_path / 'config.yaml'
    path.write_text('a:\n  b: 1  # one\n  c:\n    d: 2\ne: 3\n')
    edit.comment_out(path, 'a.c')
    edit.remove(path, 'a.b')
    assert path.read_text() == 'a:\n  # c:\n  #   d: 2\ne: 3\n'
    update(path, 'a.f', True, comment='back')
    edit.comment(path, 'a', 'has one')
    assert path.read_text() == 'a:  # has one\n  # c:\n  #   d: 2\n  f: true  # back\ne: 3\n'
    path.write_text('base: &base\n  port: 1\nserver: *base\n')
    with pytest.raises(ConfigurationError, match='base cannot be commented out here without changing '
                                                 'something else: the file has to be edited by hand'):
        edit.comment_out(path, 'base')
    assert path.read_text() == 'base: &base\n  port: 1\nserver: *base\n'
    path = tmp_path / 'config.json'
    path.write_text('{"a": {"b": 1, "c": 2}}\n')
    edit.remove(path, 'a.b')
    assert load(path) == {'a': {'c': 2}}
    for change in (edit.comment_out, lambda path, key: edit.comment(path, key, 'x'),
                   lambda path, key: update(path, key, 5, comment='x')):
        with pytest.raises(ConfigurationError, match=r'config\.json: a\.c cannot be .* here: JSON has no '
                                                     r'comments'):
            change(path, 'a.c')
    assert load(path) == {'a': {'c': 2}}


def test_what_an_editor_takes_out_is_checked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / 'config.toml'
    path.write_text('[a]\nb = 1\nc = 2\n')

    class Careless(TOMLEditor):
        def remove(self, text: str, key: Sequence[str]) -> str:
            return '[a]\n'

        def comment_out(self, text: str, key: Sequence[str]) -> str:
            return text

        def comment(self, text: str, key: Sequence[str], note: str) -> str:
            return text.replace('b = 1', f'b = 1 {note}')

    monkeypatch.setitem(editors, '.toml', Careless())
    with pytest.raises(ConfigurationError, match=r'a\.b cannot be removed here without changing something'):
        edit.remove(path, 'a.b')
    with pytest.raises(ConfigurationError, match=r'a\.b cannot be commented out here without changing'):
        edit.comment_out(path, 'a.b')
    with pytest.raises(ConfigurationError, match=r'a\.b cannot be given a comment here without changing'):
        edit.comment(path, 'a.b', '1')
    assert path.read_text() == '[a]\nb = 1\nc = 2\n'
    assert os.listdir(tmp_path) == ['config.toml']
