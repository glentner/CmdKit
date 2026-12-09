"""A program that logs what it does, and says in its exit status what went wrong."""

import filecmp
import shutil
import sys
from pathlib import Path

from cmdkit import Application, argument, option
from cmdkit.ansi import style
from cmdkit.exit import ExitStatus, Failure
from cmdkit.logging import Logging, get_logger

log = get_logger('mirror')


class Mirror(Application, Logging):
    """Copy the files that have changed from one directory to another."""

    name = 'mirror'
    config_defaults = {'logging': {'level': 'info', 'style': 'brief'}}
    exceptions = {
        FileNotFoundError: ExitStatus.NO_INPUT,
        NotADirectoryError: ExitStatus.DATA,
        PermissionError: ExitStatus.NO_PERMISSION,
    }

    @argument
    def source(self, path: Path) -> Path:
        """Directory to copy from."""
        ...

    @argument
    def target(self, path: Path) -> Path:
        """Directory to copy to."""
        ...

    @option('-n')
    def dry_run(self, on: bool = False) -> bool:
        """Say what would be copied, and copy nothing."""
        ...

    def run(self) -> None:
        files = sorted(path for path in self.source.iterdir() if path.is_file())
        if not files:
            raise Failure(f'{self.source} has no files in it', ExitStatus.DATA)
        copied = 0
        for path in files:
            copy = self.target / path.name
            if copy.is_file() and filecmp.cmp(path, copy, shallow=False):
                log.debug('Unchanged %s', path.name)
                continue
            log.info('Copying %s', path.name, file=path.name, bytes=path.stat().st_size)
            if not self.dry_run:
                self.target.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, copy)
            copied += 1
        print(f'{style(copied, "bold", "green")} copied, {len(files) - copied} unchanged')


if __name__ == '__main__':
    sys.exit(Mirror.main())
