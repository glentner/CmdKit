# SPDX-FileCopyrightText: 2026 CmdKit Developers
# SPDX-License-Identifier: Apache-2.0

"""Shell completion scripts for an application and every command below it."""


# standard libs
import re
from pathlib import Path

# internal libs
from cmdkit.app import Application, ApplicationGroup
from cmdkit.options import Option, split_doc

# public interface
__all__ = ['bash_text', 'completion_text', 'zsh_text']


def completion_text(cls: type[Application], shell: str) -> str:
    """The completion script for a shell (``bash`` or ``zsh``)."""
    writers = {'bash': bash_text, 'zsh': zsh_text}
    if shell not in writers:
        raise ValueError(f'expected one of {", ".join(writers)}, not {shell!r}')
    return writers[shell](cls)


def function_name(prog: str) -> str:
    """Name of the shell function that completes a command (``th task`` is ``_th_task``)."""
    return '_' + re.sub(r'\W', '_', prog)


def takes_path(opt: Option) -> bool:
    """Whether the value of an option is a file or directory."""
    return isinstance(opt.type, type) and issubclass(opt.type, Path)


def command_names(cls: type[Application]) -> list[str]:
    """Names of the commands directly below an application."""
    return [command.name for command in getattr(cls, 'commands', ())]


def bash_text(cls: type[Application]) -> str:
    """
    Completion script for bash (3.2 or later).

    The script walks the words already typed to find the command they have reached,
    then offers that command's flags, its commands, or the values of the flag before.
    """
    name = function_name(cls.name)
    specs = []
    values = []
    for prog, command in cls.tree():
        flagged = [opt for opt in command.options() if opt.flags]
        arguments = command.arguments()
        words = ' '.join(str(choice) for opt in arguments for choice in opt.choices)
        specs.append(f'''\
        '{prog}')
            commands='{' '.join(command_names(command))}'
            options='{' '.join(flag for opt in flagged for flag in opt.flags)}'
            valued='{' '.join(flag for opt in flagged if not opt.switch for flag in opt.flags)}'
            arguments='{words}'
            files={int(any(map(takes_path, arguments)))}
            ;;''')
        for opt in flagged:
            patterns = '|'.join(f"'{prog} {flag}'" for flag in opt.flags)
            if opt.choices:
                words = ' '.join(map(str, opt.choices))
                values.append(f'''\
        {patterns})
            COMPREPLY=( $(compgen -W '{words}' -- "$cur") )
            ;;''')
            elif takes_path(opt):
                values.append(f'''\
        {patterns})
            {name}_files
            ;;''')
    return f'''\
# bash completion for {cls.name}

{name}_spec() {{
    case "$1" in
{chr(10).join(specs)}
    esac
}}

{name}_files() {{
    local IFS=$'\\n'
    compopt -o filenames 2>/dev/null
    COMPREPLY=( "${{COMPREPLY[@]}}" $(compgen -f -- "$cur") )
}}

{name}_value() {{
    case "$1 $2" in
{chr(10).join(values)}
    esac
}}

{name}() {{
    local cur="${{COMP_WORDS[COMP_CWORD]}}"
    local path='{cls.name}' commands options valued arguments files
    local i=1 word
    COMPREPLY=()
    {name}_spec "$path"
    while [[ $i -lt $COMP_CWORD ]]; do
        word="${{COMP_WORDS[$i]}}"
        if [[ " $valued " == *" $word "* ]]; then
            i=$((i + 1))
            [[ "${{COMP_WORDS[$i]}}" == '=' ]] && i=$((i + 1))
            if [[ $i -ge $COMP_CWORD ]]; then
                [[ "$cur" == '=' ]] && cur=''
                {name}_value "$path" "$word"
                return
            fi
        elif [[ " $commands " == *" $word "* ]]; then
            path="$path $word"
            {name}_spec "$path"
        fi
        i=$((i + 1))
    done
    if [[ "$cur" == -* ]]; then
        COMPREPLY=( $(compgen -W "$options" -- "$cur") )
    elif [[ -n "$commands" ]]; then
        COMPREPLY=( $(compgen -W "$commands" -- "$cur") )
    else
        COMPREPLY=( $(compgen -W "$arguments" -- "$cur") )
        [[ $files -eq 1 ]] && {name}_files
    fi
}}

complete -F {name} {cls.name}
'''


def zsh_quote(text: str, also: str = '') -> str:
    """Escape text for use inside single quotes in a zsh completion specification."""
    text = re.sub(f'[\\\\{re.escape(also)}]', r'\\\g<0>', text)
    return text.replace("'", "'\\''")


def summary_of(cls: type[Application]) -> str:
    """The first paragraph of the docstring of a command, without its full stop."""
    return split_doc(cls.__doc__)[0].rstrip('.')


def zsh_action(opt: Option) -> str:
    """What zsh should offer as the value of an option or argument."""
    if opt.choices:
        return f'({" ".join(map(str, opt.choices))})'
    return '_files' if takes_path(opt) else ' '


def zsh_spec(opt: Option, excluded_by: list[Option]) -> str:
    """The `_arguments` specification for one option, argument or action."""
    if opt.role == 'argument':
        position = '*' if opt.repeat else '' if opt.required else ':'
        return f"'{position}:{opt.metavar}:{zsh_action(opt)}'"
    message = zsh_quote(opt.summary.rstrip('.'), '[]:')
    value = '' if opt.switch else f':{opt.metavar}:{zsh_action(opt)}'
    names = [flag if opt.switch else f'{flag}=' if flag.startswith('--') else f'{flag}+'
             for flag in opt.flags]
    if opt.role == 'action':
        avoid = "'(- *)'"
    elif opt.repeat:
        avoid = "'*'"
    else:
        others = [flag for other in (opt, *opt.excludes, *excluded_by) for flag in other.flags]
        avoid = f"'({' '.join(others)})'"
    spelled = names[0] if len(names) == 1 else '{' + ','.join(names) + '}'
    return f"{avoid}{spelled}'[{message}]{value}'"


def zsh_text(cls: type[Application]) -> str:
    """
    Completion script for zsh.

    Save it as ``_<name>`` in a directory on ``$fpath``, or load it with ``source``.
    """
    root = function_name(cls.name)
    functions = []
    for prog, command in cls.tree():
        specs = []
        for opt in command.options():
            if opt.role != 'setting':
                excluded_by = [other for other in command.options() if opt in other.excludes]
                specs.append(zsh_spec(opt, excluded_by))
        if not issubclass(command, ApplicationGroup):
            body = ' \\\n        '.join(['_arguments -s -S', *specs])
            functions.append(f'{function_name(prog)}() {{\n    {body}\n}}')
            continue
        specs += ["'1: :->command'", "'*:: :->args'"]
        body = ' \\\n        '.join(['_arguments -s -S -C', *specs])
        described = '\n'.join(
            f"                '{zsh_quote(sub.name, ':')}:{zsh_quote(summary_of(sub))}'"
            for sub in command.commands)
        cases = '\n'.join(
            f'                {sub.name}) {function_name(f"{prog} {sub.name}")} ;;'
            for sub in command.commands)
        functions.append(f'''\
{function_name(prog)}() {{
    local curcontext="$curcontext" state line
    typeset -A opt_args
    {body}
    case $state in
        command)
            local -a subcommands
            subcommands=(
{described}
            )
            _describe -t commands command subcommands
            ;;
        args)
            case $words[1] in
{cases}
            esac
            ;;
    esac
}}''')
    return f'''\
#compdef {cls.name}
# zsh completion for {cls.name}

{chr(10).join(function + chr(10) for function in functions)}
if [[ "$funcstack[1]" == "{root}" ]]; then
    {root} "$@"
else
    compdef {root} {cls.name}
fi
'''
