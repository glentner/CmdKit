# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Usage, help and manual text for an application, written from its options."""


# standard libs
import os
import pydoc
import re
import shlex
import shutil
import subprocess
import sys
import textwrap
from typing import Final

# internal libs
from cmdkit.ansi import Ansi
from cmdkit.app import DEFAULTS, Application, ApplicationGroup
from cmdkit.config import ConfigurationError
from cmdkit.options import ArgumentError, Option, Section, split_doc

# public interface
__all__ = ['help_text', 'manual_text', 'page', 'usage_text']


THEME: Final[dict[str, Ansi]] = {
    'heading': Ansi.BOLD, 'flag': Ansi.CYAN, 'value': Ansi.YELLOW, 'command': Ansi.GREEN,
}
"""The `~cmdkit.ansi.Ansi` code for each kind of text."""

MARKUP: Final[re.Pattern[str]] = re.compile(r'(?P<flag>(?<![\w-])--?[A-Za-z0-9][A-Za-z0-9-]*)'
                                            r'|(?P<value>\b[A-Z][A-Z0-9_]*\b|<\w+>)')


def paint(text: str, kind: str, color: bool) -> str:
    """Color text as one of the kinds in `THEME`."""
    return f'{THEME[kind]}{text}{Ansi.RESET}' if color and text else text


def highlight(text: str, color: bool) -> str:
    """Color the flags and placeholders in a line of usage."""
    return MARKUP.sub(lambda found: paint(found[0], found.lastgroup or 'flag', color), text)


def terminal_width() -> int:
    """Width to wrap text to: that of the terminal, up to 100 columns."""
    return min(shutil.get_terminal_size((80, 24)).columns, 100)


def usage_text(cls: type[Application], prog: str, *, width: int | None = None,
               color: bool = False) -> str:
    """Everything that can be given, in the order written, wrapped under the program name."""
    width = width or terminal_width()

    def form(opt: Option, bare: bool = False) -> str:
        text = opt.flags[0] if opt.switch else f'{opt.flags[0]} {opt.metavar}'
        if bare or opt.required:
            return text
        return f'[{text}]...' if opt.repeat else f'[{text}]'

    def among(opt: Option) -> list[Option]:
        return [other for other in listed
                if other is opt or other in opt.excludes or opt in other.excludes]

    listed = [opt for opt in cls.options() if opt.flags and opt.owner is not Application]
    grouped = {other for opt in listed for other in opt.excludes}
    tokens = ['[-h]']
    for opt in listed:
        several = among(opt)
        if len(several) > 2 and all(among(other) == several for other in several):
            if opt is several[0]:  # Any one of them, and none of the others
                tokens.append(f'[{" | ".join(form(other, bare=True) for other in several)}]')
        elif opt.excludes:
            alone = len(opt.excludes) == 1
            others = ' '.join(form(other, bare=alone) for other in opt.excludes)
            tokens.append(f'[{form(opt, bare=True)} | {others}]')
        elif opt not in grouped:
            tokens.append(form(opt))
    for opt in cls.arguments():
        name = f'{opt.metavar}...' if opt.repeat else opt.metavar
        tokens.append(name if opt.required else f'[{name}]')
    if issubclass(cls, ApplicationGroup):
        tokens += ['<command>', '[<args>...]']
    lines = [f'  {prog}']
    used = len(lines[0])
    for token in tokens:
        if used + 1 + len(token) > width and used > len(prog) + 2:
            lines.append(' ' * (len(prog) + 2))
            used = len(lines[-1])
        lines[-1] += f' {highlight(token, color)}'
        used += 1 + len(token)
    return '\n'.join([paint('Usage:', 'heading', color), *lines])


def default_note(app: Application, opt: Option) -> str:
    """Text saying what an option is when not given, and where that comes from."""
    if opt.role != 'option' or opt.switch or 'default:' in opt.summary:
        return ''
    try:
        key = opt.key or ''
        located = app.configuration.locate(key) if key else None
        if located and located[1] != key and app.variable(key) not in app.environ:
            return f' (default: from {located[1]} in {located[0]})'  # Not worked out for help
        value, source = app.lookup(opt)
    except (ArgumentError, ConfigurationError):
        return ''
    if value is None or value == ():
        return ''
    if source in (None, DEFAULTS):
        return f' (default: {value})'
    return f' (default: {value}, from {source})'


def help_text(app: Application, *, width: int | None = None, color: bool = False) -> str:
    """Usage, description, and a line for each argument, command and option."""
    cls = type(app)
    width = width or terminal_width()
    fresh = cls(parent=app.parent, environ=app.environ, configuration=app.configuration)
    summary, details = split_doc(cls.__doc__)
    parts = [usage_text(cls, app.prog, width=width, color=color), '', f'  {summary}']
    if details:
        parts += ['', textwrap.indent(details, '  ')]

    def flags_of(opt: Option) -> str:
        has_short = not opt.flags[0].startswith('--')
        return ', '.join(opt.flags) if has_short else f'    {", ".join(opt.flags)}'

    options = [opt for opt in cls.options() if opt.flags]
    wide = max(len(flags_of(opt)) for opt in options)
    args = max(len(opt.metavar) for opt in options)

    def row(left: str, shown: str, text: str) -> str:
        indent = ' ' * (len(left) + 4)
        lines = textwrap.wrap(text, max(width - len(indent), 30)) or ['']
        return '\n'.join([f'  {shown}  {lines[0]}', *(indent + line for line in lines[1:])])

    def named(name: str, kind: str, text: str) -> str:
        left = name.ljust(wide + 2 + args)
        return row(left, paint(left, kind, color), text)

    if cls.arguments():
        parts += ['', paint('Arguments:', 'heading', color)]
        parts += [named(opt.metavar, 'value', opt.summary) for opt in cls.arguments()]
    if issubclass(cls, ApplicationGroup):
        parts += ['', paint('Commands:', 'heading', color)]
        parts += [named(command.name, 'command', split_doc(command.__doc__)[0])
                  for command in cls.commands]
    for title, section in cls.sections().items():
        parts += ['', paint(f'{title}:', 'heading', color)]
        for opt in section:
            flags, metavar = flags_of(opt).ljust(wide), opt.metavar.ljust(args)
            shown = f'{paint(flags, "flag", color)}  {paint(metavar, "value", color)}'
            text = f'{opt.summary.rstrip(".")}{default_note(fresh, opt)}.'
            parts.append(row(f'{flags}  {metavar}', shown, text))
    return '\n'.join(parts)


def flow(text: str, indent: int, width: int) -> str:
    """Wrap paragraphs to the width, leaving lists and indented lines as written."""
    margin = ' ' * indent
    blocks = []
    for block in text.split('\n\n'):
        if any(line.startswith((' ', '\t', '-', '*')) for line in block.splitlines()):
            blocks.append(textwrap.indent(block, margin))
        else:
            blocks.append(textwrap.fill(' '.join(block.split()), width,
                                        initial_indent=margin, subsequent_indent=margin))
    return '\n\n'.join(blocks)


def manual_text(app: Application, *, width: int | None = None, color: bool = False) -> str:
    """The manual page: everything in the help text, plus all that the docstrings say."""
    cls = type(app)
    width = width or terminal_width()
    summary, details = split_doc(cls.__doc__)
    usage = usage_text(cls, app.prog, width=width - 5, color=color).split('\n', 1)[1]
    parts = []

    def heading(title: str, body: str) -> None:
        parts.append(f'{paint(title, "heading", color)}\n{body}')

    def entry(head: str, *paragraphs: str) -> str:
        body = '\n\n'.join(flow(text, 14, width) for text in paragraphs if text)
        return f'       {head}\n{body}'

    def facts(opt: Option) -> str:
        found = []
        if opt.choices:
            found.append(f'One of: {", ".join(map(str, opt.choices))}.')
        if opt.repeat:
            found.append('May be given more than once.')
        if opt.required:
            found.append('Required.')
        elif opt.default not in (None, (), {}) and not opt.switch and 'default:' not in opt.summary:
            default = str(opt.default).lower() if opt.type is bool else opt.default
            found.append(f'Default: {default}.')
        return ' '.join(found)

    heading('NAME', flow(f'{app.prog} - {summary.rstrip(".")}', 7, width))
    heading('SYNOPSIS', textwrap.indent(textwrap.dedent(usage), ' ' * 7))
    if details:
        heading('DESCRIPTION', flow(details, 7, width))
    if cls.arguments():
        heading('ARGUMENTS', '\n\n'.join(
            entry(paint(opt.metavar, 'value', color), opt.summary, opt.details, facts(opt))
            for opt in cls.arguments()))
    if issubclass(cls, ApplicationGroup):
        heading('COMMANDS', '\n\n'.join(
            entry(paint(command.name, 'command', color), split_doc(command.__doc__)[0])
            for command in cls.commands))
    for title, section in cls.sections().items():
        entries = '\n\n'.join(
            entry(highlight(f'{", ".join(opt.flags)} {opt.metavar}'.rstrip(), color),
                  opt.summary, opt.details, facts(opt))
            for opt in section)
        if title == 'Options':
            heading('OPTIONS', entries)
        else:
            parts.append(f'   {paint(title, "heading", color)}\n{entries}')
    keys: list[tuple[str, Option]] = []

    def add(key: str, opt: Option) -> None:  # An entry of a section is under a name of its own
        key = f'{key}.NAME' if opt.table else key
        keys.append((key, opt))
        for inner in opt.type.settings() if isinstance(opt.type, type) and issubclass(opt.type, Section) else ():
            add(f'{key}.{inner.name}', inner)

    for opt in cls.options():
        if opt.key:
            add(opt.key, opt)
    keyed = [(key, '' if opt.table or opt.nested else app.variable(key), ', '.join(opt.flags[-1:]))
             for key, opt in keys]
    if keyed:
        wide = max(len(key) for key, _, _ in keyed)
        names = max(len(variable) for _, variable, _ in keyed)
        table = '\n'.join(f'       {key:<{wide}}  {variable:<{names}}  {flag}'.rstrip()
                          for key, variable, flag in keyed)
        intro = ('These can also be set in a configuration file, or in the environment. '
                 'The command line comes first, then the environment, then configuration.')
        body = f'{flow(intro, 7, width)}\n\n{table}'
        settings = [(key, opt) for key, opt in keys if opt.role == 'setting']
        if settings:
            body += '\n\n' + flow('Settings that have no flag:', 7, width) + '\n\n'
            body += '\n\n'.join(entry(key, opt.summary, opt.details, facts(opt))
                                 for key, opt in settings)
        heading('CONFIGURATION', body)
    return '\n\n'.join(parts) + '\n'


def page(text: str) -> None:
    """Show text a screen at a time on a terminal, otherwise write it to standard output."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        sys.stdout.write(text)
        return
    command = os.environ.get('MANPAGER') or os.environ.get('PAGER') or 'less'
    environ = {**os.environ, 'LESS': f'-R {os.environ.get("LESS", "")}'.strip()}
    try:
        subprocess.run(shlex.split(command), input=text, text=True, env=environ, check=False)
    except OSError:
        pydoc.ttypager(text)  # No pager program: fall back on the one in Python
    except KeyboardInterrupt:
        pass
