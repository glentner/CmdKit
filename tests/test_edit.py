# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Tests for changing one setting of a configuration file."""


# standard libs
import json
import os
import random
import stat
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

# external libs
import pytest

# internal libs
from cmdkit.config import ConfigurationError, load, loaders
from cmdkit.edit import edit_json, edit_toml, edit_yaml, editors, put, render, update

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
    path: "/var/log/hs.log"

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
    assert '    path: "/var/log/hs.log"\n    rotate: "10MB"\n\n# Where the server is\n' in text
    text = edit_yaml(YAML, ['logging', 'keep'], 3)
    assert '    path: "/var/log/hs.log"\n  keep: 3\n\n# Where the server is\n' in text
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


def test_json_is_written_again_as_it_was_indented() -> None:
    assert edit_json('', ['a', 'b'], 1) == '{\n    "a": {\n        "b": 1\n    }\n}\n'
    assert edit_json('{\n  "a": {"b": 1}\n}\n', ['a', 'c'], 'ü') == (
        '{\n  "a": {\n    "b": 1,\n    "c": "ü"\n  }\n}\n')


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
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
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

    def careless(text: str, key: Sequence[str], value: Any) -> str:
        return text.replace('c = 2', f'{key[-1]} = {value}')

    monkeypatch.setitem(editors, '.toml', careless)
    with pytest.raises(ConfigurationError, match=r'config\.toml: a\.d cannot be set here without '
                                                 r'changing something else: the file has to be'):
        update(path, 'a.d', 5)

    def broken(text: str, key: Sequence[str], value: Any) -> str:
        return f'{text}[a\n'

    monkeypatch.setitem(editors, '.toml', broken)
    with pytest.raises(ConfigurationError, match='cannot be set here without changing'):
        update(path, 'a.d', 5)

    def lost(text: str, key: Sequence[str], value: Any) -> str:
        raise ValueError('no key at 3')

    monkeypatch.setitem(editors, '.toml', lost)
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

    def edit_flat(text: str, key: Sequence[str], value: Any) -> str:
        lines = [line for line in text.splitlines() if not line.startswith(f'{key[-1]}=')]
        return '\n'.join([*lines, f'{key[-1]}={value}']) + '\n'

    monkeypatch.setitem(loaders, '.flat', load_flat)
    monkeypatch.setitem(editors, '.flat', edit_flat)
    update(tmp_path / 'x.flat', 'main.a', '1')
    update(tmp_path / 'x.flat', 'main.b', '2')
    update(tmp_path / 'x.flat', 'main.a', '3')
    assert (tmp_path / 'x.flat').read_text() == 'b=2\na=3\n'
    with pytest.raises(TypeError, match=r"kept under a file extension like \.toml, not 'flat'"):
        editors['flat'] = edit_flat
