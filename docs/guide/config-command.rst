The config command
==================

A program with configuration files needs a way for its users to look at them and change
them. `~cmdkit.commands.ConfigCommand` is that command, written already. List it among the
commands of a program and the program has ``config get``, ``config set``, ``config which``
and ``config edit``:

.. literalinclude:: ../../examples/th.py
    :language: python
    :start-at: class TaskHeron
    :end-before: @action('-v')

Nothing else is needed. The command works on the configuration of the top-level
application above it: the files that one reads and their format, every option and setting
in the program, the names of its environment variables, and its defaults. A program that
changes any of those, by setting `~cmdkit.app.Application.config_format` or by overriding
`~cmdkit.app.Application.context`, changes them for the command too.

.. literalinclude:: ../transcripts/th-config.txt
    :language: console

Reading values
--------------

``config get`` shows what the program would use. For each setting that is the value from
the environment, or else from the configuration files, or else the default: the same
order as when the program runs (see :doc:`configuration`).

- With a setting named, the value is printed alone, so that a script can use it. A setting
  that takes several values has one on each line.
- With a section named, or nothing, the settings are printed as a configuration file
  would have them written, in the format of the program's own files.

``--system``, ``--user`` and ``--local`` show only what the file at that site sets, and
``--default`` only the defaults.

A file can give a setting as the name of an environment variable or as a command (see
:doc:`files`). Those are shown as they are written, and the variable is not read nor the
command run, unless ``--expand`` is given:

.. literalinclude:: ../transcripts/th-config-expand.txt
    :language: console

``config which`` shows where one setting gets its value, and what the default is if the
value is not that. With no setting named, it lists the files that the program reads, in
the order they are read.

Setting values
--------------

``config set`` changes one setting in one file. Everything else in the file stays as it
is written: the comments, the order, the blank lines, and how each other value is spelled.
A setting that is already there is changed where it is. One that is not is added at the
end of its section, and a section that is not there is added after the last one beside it.

The value is checked first, as it would be on the command line: it is converted to the
type of the option and passed through the body of the method. So the file cannot be given
something that the program would refuse when it next runs:

.. literalinclude:: ../transcripts/th-config-errors.txt
    :language: console

A number is written as a number and a switch as ``true`` or ``false``. Anything else is
written as text, as the user typed it, so a size stays ``"10MB"``. Give more than one
value to a setting that takes several:

.. code-block:: console

    $ th config set client.tag gpu large

The file that is changed is the one the program writes to: the user's, unless the user
is an administrator or has named a local site (see :doc:`context`). ``--system``,
``--user`` and ``--local`` choose another. A program that sets
`~cmdkit.app.Application.config_files` has no sites, and for it the file is the last one
listed, which is the one that wins. A file that is not there is created, with the
directory it is in.

If something else will be used in place of what was just set, such as a variable in the
environment or a file that is read later, ``config set`` says so.

Comments
--------

``--comment`` writes a note after the setting, as a comment on the same line:

.. code-block:: console

    $ th config set server.port 7000 --comment 'Until the firewall is changed'

The note takes the place of a comment that is already on the line, and ``--comment ''``
takes that comment away. Without a value the setting stays as it is and only the note is
written, and then the key can be a section, for a note after the line that names it:

.. code-block:: console

    $ th config set server.port --comment 'Until the firewall is changed'
    $ th config set server --comment 'Ask the administrators before changing these'

Removing and commenting out
---------------------------

``config set`` takes a setting out of a file in one of two ways. Neither takes a value,
and for both the key can be a whole section:

``--remove``
    The setting is deleted, and a section with everything in it.

``--comment-out``
    The setting is made a comment. The file keeps what it was set to, and the program no
    longer uses it. Every line of the setting is given a ``#`` where the first one is
    indented to, so a value on several lines, or a section with all that is in it,
    becomes a block of comments that reads as it did before.

.. literalinclude:: ../transcripts/th-config-remove.txt
    :language: console

A comment on the same line as the setting goes with it. Comments on the lines above it
stay, because nothing says what they are about. A section goes with what is between its
first line and its last setting, and with the comments that follow directly.

The setting has to be in the file. If it is not, nothing is changed and the status is 1.
If the program still has a value for it from somewhere else, such as a file for every
user, ``config set`` says where that is from.

A setting that has been made a comment is no longer a setting, so ``config set`` does not
look for it there: setting it again adds a line, and leaves the comment. To put it back
as it was, take the ``#`` off with ``config edit``.

JSON has no comments. In a JSON file ``--remove`` works, and ``--comment`` and
``--comment-out`` are refused.

``config edit`` opens the file in the editor that ``VISUAL`` or ``EDITOR`` names. When the
editor is closed the file is checked, as the program checks it before it runs, and the
status is 78 if there is something wrong with it.

All four run even if a configuration file cannot be used, because they are how the file is
put right. ``config get`` then warns about the file and shows the rest.

The edit module
---------------

`cmdkit.edit` changes the files, and a program can use it directly:

.. code-block:: python

    from cmdkit.edit import comment_out, remove, update

    update(self.context.user.config, 'server.port', 8080, comment='Set by the installer')
    comment_out(self.context.user.config, 'server.tls')
    remove(self.context.user.config, 'logging.file')

TOML and YAML are changed in place by an editor for each, which finds where the key is
written, or where it belongs, and changes only that. Neither needs a package that is not
already there: TOML is read by the standard library, and a program that reads YAML has
PyYAML. JSON has no comments or layout to keep, so a JSON file is written again whole,
with the indentation it had.

The editors read only as much of each format as they need to find their way. What makes
that safe is that nothing they do is taken on trust. `~cmdkit.edit.update` works out what
the file should hold once the key is set, reads the new text with the real loader for the
format, and replaces the file only if the two are the same. It replaces it in one step, so
the file is never half written. A file written in a way that an editor cannot follow (a
YAML file that uses anchors, say) is left exactly as it was, and the user is told that it
has to be edited by hand.

The same is done when a key is removed or made a comment: the new text has to hold what
the file held before, less that key. A note has to leave what the file holds as it was.

A program with a format of its own gives `cmdkit.edit` an editor for it, as it gives
`cmdkit.config` a loader. An editor is a class made from `~cmdkit.edit.Editor`. Its
``set`` takes the text of the file, the key as its parts and the value, and returns the
new text. ``remove``, ``comment_out`` and ``comment`` can be written in the same way, and
whichever of them is left out is refused for the user of the program:

.. code-block:: python

    from cmdkit.config import loaders
    from cmdkit.edit import Editor, editors

    class INIEditor(Editor):
        """Changes to an INI file."""

        def set(self, text: str, key: Sequence[str], value: Any) -> str:
            ...

    loaders['.ini'] = load_ini
    editors['.ini'] = INIEditor()

Customizing the commands
------------------------

Each of the four is an application of its own. To leave some out, or to add one, make a
class from `~cmdkit.commands.ConfigCommand` and list those that are wanted:

.. code-block:: python

    from cmdkit.commands import ConfigCommand, ConfigGet, ConfigWhich

    class Config(ConfigCommand):
        """Show configuration."""

        commands = (ConfigGet, ConfigWhich)

The docstring of each class is what its help shows, as for any application, so a class
made from one of them can say something else.
