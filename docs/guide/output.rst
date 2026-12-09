Help, the manual and completion
===============================

All three are written from the same declarations, so they cannot disagree with the parser
or with each other.

Where the text comes from
-------------------------

.. list-table::
    :header-rows: 1
    :widths: 35 65

    * - Docstring
      - Used for
    * - Application, first paragraph
      - The summary: under the usage line, in a group's list of commands, and in
        completion.
    * - Application, the rest
      - The description: in help and in the manual.
    * - Group, first line
      - The title of its section of options.
    * - Method, first paragraph
      - The help text of the option: in help, the manual, and completion.
    * - Method, the rest
      - More about the option: in the manual only.

Usage and help
--------------

.. literalinclude:: ../transcripts/hs-help.txt
    :language: console

- **Usage** lists options in the order they are defined, the application's own before
  those of its groups, wrapped under the program name. Square brackets mean optional,
  ``...`` means it may be repeated, and ``|`` separates options that exclude each other.
- **Help** has a section for arguments, one for commands, one titled "Options" for the
  application's own options, and one for each group.
- **The default** is added to the help text of each option. To word it yourself, put
  ``(default: ...)`` in the docstring and nothing is added.
- **The width** is that of the terminal, up to 100 columns.

The manual
----------

``--manual`` shows everything the docstrings say, laid out like a manual page:

.. literalinclude:: ../transcripts/hs-manual.txt
    :language: console

On a terminal the page is shown a screen at a time, by the program named in
``MANPAGER`` or ``PAGER``, or else ``less``, or else the pager built into Python. When
the output is not a terminal (a pipe or a file) the page is written as plain text:

.. code-block:: console

    $ hs client --manual > hs-client.txt

Paragraphs are wrapped to the width of the terminal. Lists and indented lines are left as
written, so an example in a docstring keeps its shape.

Color
-----

Help and the manual are colored on a terminal. Set ``NO_COLOR`` to turn that off, or
``FORCE_COLOR`` to color output that is not going to a terminal. The colors are in
`cmdkit.help.THEME`.

The same is there for what the program itself prints. Each helper in `cmdkit.ansi`
returns the text with the codes around it when color is in use, and the text alone when
it is not, so the program writes one line and never asks:

.. code-block:: python

    from cmdkit.ansi import bold, green, red, style

    print(green('ok'), 'all 12 tests pass')
    print(style('3 failed', 'bold', 'red'))
    print(red('error:', color=sys.stderr), message, file=sys.stderr)

There is a helper for each of ``bold``, ``faint``, ``italic`` and ``underline``, and for
each of the eight colors. `~cmdkit.ansi.style` takes any number of styles by name, which
is also how to reach the bright colors (``'bright-red'``).

Color is in use when the text is going to a terminal. `~cmdkit.ansi.use_color` decides:
never if ``NO_COLOR`` is set, always if ``FORCE_COLOR`` is, and otherwise only for a
terminal that is not ``dumb``. The helpers ask about standard output. For text that is
going somewhere else, pass ``color=`` the stream, or true or false:

.. code-block:: python

    color = use_color(sys.stderr)
    for name, state in services:
        print(bold(name, color=color), yellow(state, color=color), file=sys.stderr)

`~cmdkit.ansi.Ansi` has the codes themselves, for a format string, and
`~cmdkit.ansi.strip` takes them out of text again. Nothing here needs installing: it is
what `cmdkit.help` and `cmdkit.logging` use.

Completion
----------

`~cmdkit.completion.completion_text` writes the completion script for a program
and every command below it. To let users ask for it, give the outermost application an
action:

.. code-block:: python

    @action
    def completions(self, shell: Literal['bash', 'zsh']) -> None:
        """Print the completion script for a shell and exit."""
        print(completion_text(type(self), shell), end='')

.. literalinclude:: ../transcripts/hs-completion.txt
    :language: console

The script completes command names, flags, the choices of a `typing.Literal`, and files
for a `pathlib.Path`. In zsh each flag shows its help text, and options that exclude each
other are not offered together.

Because the script is written by the program, it always matches the version installed.
There are two ways to use that:

.. code-block:: console

    $ hs --completions zsh > share/zsh/site-functions/_hs     # when building a package
    $ hs --completions bash > share/bash_completion.d/hs

.. code-block:: console

    $ source <(hs --completions zsh)       # in ~/.zshrc, after compinit
    $ eval "$(hs --completions bash)"      # in ~/.bashrc

The bash script needs nothing but bash itself, version 3.2 or later.
