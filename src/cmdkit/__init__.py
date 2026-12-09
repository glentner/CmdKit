# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""
A toolkit for command-line programs in which an option is a method.

A program is a class (`Application`), its options are methods marked `option`,
`argument`, `action` or `setting`, and groups of options (`Options`) are the schema of its
configuration files::

    import sys
    from cmdkit import Application, argument, option

    class Greet(Application):
        \"\"\"Greet someone by name.\"\"\"

        name = 'greet'

        @argument
        def who(self, name: str = 'world') -> str:
            \"\"\"Who to greet.\"\"\"
            ...

        @option('-n')
        def count(self, num: int = 1) -> int:
            \"\"\"Number of times to greet.\"\"\"
            if num < 1:
                raise ValueError('must be at least 1')
            return num

        def run(self) -> None:
            for _ in range(self.count):
                print(f'Hello, {self.who}!')

    if __name__ == '__main__':
        sys.exit(Greet.main())

Types for values that are made from text (sizes, times, hosts, paths) are in
`cmdkit.types`, logging is in `cmdkit.logging`, and color is in `cmdkit.ansi`. A command
for the users of a program to look at its configuration and change it is in
`cmdkit.commands`.
"""


# standard libs
from importlib.metadata import version as get_version

# internal libs
from cmdkit.app import Application, ApplicationGroup
from cmdkit.config import Configuration, ConfigurationError, loaders
from cmdkit.context import Context, Site
from cmdkit.exit import ExitStatus, Failure
from cmdkit.options import (
    ArgumentError,
    Option,
    Options,
    Section,
    action,
    argument,
    option,
    setting,
)

# public interface
__all__ = [
    'Application',
    'ApplicationGroup',
    'ArgumentError',
    'Configuration',
    'ConfigurationError',
    'Context',
    'ExitStatus',
    'Failure',
    'Option',
    'Options',
    'Section',
    'Site',
    'action',
    'argument',
    'loaders',
    'option',
    'setting',
]

# package metadata
__version__ = get_version('cmdkit')
