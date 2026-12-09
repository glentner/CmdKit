# SPDX-FileCopyrightText: 2022 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
Check that the documentation shows what the example programs really print.

Each ``docs/transcripts/*.txt`` is a transcript: lines that start with ``$`` are commands
and the lines after each are its output. The commands are run in a copy of ``examples/``
that is in a home directory of its own, so nothing they write is kept and nothing of the
user's is read. To rewrite the transcripts after a change, run the tests with
``UPDATE_TRANSCRIPTS=1``.
"""


# standard libs
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

# external libs
import pytest

ROOT: Final[Path] = Path(__file__).parent.parent
EXAMPLES: Final[Path] = ROOT / 'examples'
TRANSCRIPTS: Final[Path] = ROOT / 'docs' / 'transcripts'

pytestmark = pytest.mark.skipif(sys.platform == 'win32', reason='the commands are for sh')


def output_of(command: str, home: Path) -> list[str]:
    """Run a command from a transcript in the copy of the examples and return its output."""
    environ = {'PATH': os.environ['PATH'], 'HOME': str(home), 'COLUMNS': '80', 'NO_COLOR': '1'}
    command = command.replace('python ', f'{shlex.quote(sys.executable)} ', 1)
    done = subprocess.run(command, shell=True, cwd=home / 'examples', env=environ, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    return done.stdout.splitlines()


def replay(transcript: str, home: Path) -> str:
    """The transcript with the output of every command replaced by what it prints now."""
    shutil.copytree(EXAMPLES, home / 'examples', ignore=shutil.ignore_patterns('__pycache__'))
    lines = []
    for line in transcript.splitlines():
        if line.startswith('$ '):
            lines += [*([''] if lines else []), line, *output_of(line[2:], home)]
    return '\n'.join(lines) + '\n'


@pytest.mark.parametrize('path', sorted(TRANSCRIPTS.glob('*.txt')), ids=lambda path: path.name)
def test_transcript(path: Path, tmp_path: Path) -> None:
    now = replay(path.read_text(), tmp_path)
    if os.environ.get('UPDATE_TRANSCRIPTS'):
        path.write_text(now)
    assert now == path.read_text()
