Configuration files
===================

The top-level application reads the configuration files, once, and every command below it
uses what it read. This page is about the files: where they are, what format they are in,
and what happens when something is wrong with one. :doc:`configuration` is about how the
keys in them are named.

Where they are found
--------------------

With nothing said, a program reads three files if they are there. Where two set the same
key, the later one wins:

.. list-table::
    :header-rows: 1
    :widths: 12 30 30 28

    * - Site
      - Linux
      - macOS
      - Windows
    * - system
      - ``/etc/hs.toml``
      - ``/Library/Preferences/hs/config.toml``
      - ``%ProgramData%\hs\Config.toml``
    * - user
      - ``~/.hs/config.toml``
      - ``~/Library/Preferences/hs/config.toml``
      - ``%AppData%\hs\Config.toml``
    * - local
      - ``./.hs/config.toml``
      - ``./.hs/config.toml``
      - ``.\.hs\Config.toml``

Here ``hs`` is the ``name`` of the application. The local site is the directory ``.hs``
where the program is run, unless the environment names another with ``HS_SITE`` (the
``prefix``, then ``_SITE``). :doc:`context` has more about the three sites.

Three attributes of the top-level application change what is read:

``config_format``
    The extension of those three files. ``config_format = 'yaml'`` keeps the places and
    reads ``config.yaml``.

``config_files``
    The files to read in place of those three, in order, later ones winning. The ``hs``
    example reads one file beside the program:

    .. literalinclude:: ../../examples/hs.py
        :language: python
        :pyobject: HyperShell
        :end-before: commands

``config_strict``
    Whether a key that belongs to nothing is an error (see `Keys that belong to nothing`_).

A file that is not there is skipped without comment.

From somewhere else
-------------------

For anything else, override `configure <cmdkit.app.Application.configure>`. It
returns a `~cmdkit.config.Configuration`, which is layers of nested dictionaries,
each under a label that says where it is from:

.. code-block:: python

    def configure(self) -> Configuration:
        files = super().configure()      # The three files, as usual
        return Configuration({**files.layers, 'vault': read_vault()}, errors=files.errors)

The label is what messages and help call the source of a value:
``(default: 8080, from vault)``.

Formats
-------

A file is read by the loader for its extension, which is found in
`cmdkit.config.loaders`:

.. list-table::
    :header-rows: 1
    :widths: 25 75

    * - Extension
      - Read by
    * - ``.toml``
      - :mod:`tomllib`
    * - ``.json``
      - :mod:`json`
    * - ``.yaml``, ``.yml``
      - PyYAML, if it is installed (``pip install 'cmdkit[yaml]'``). If it is not, the
        error says so and how to install it.

A loader is a function that takes the path of a file and returns a dictionary
(`~cmdkit.config.Loader`). Add one for any other format:

.. code-block:: python

    import configparser
    from cmdkit import loaders

    def load_ini(path: str) -> dict[str, Any]:
        parser = configparser.ConfigParser()
        parser.read(path)
        return {name: dict(parser[name]) for name in parser.sections()}

    loaders['.ini'] = load_ini

With that, ``config_format = 'ini'`` reads ``config.ini`` at each site. Every value in such
a file is text, which is converted as text from the environment is.

A type checker reports a function that cannot be a loader where it is added. So does the
assignment itself when the program starts, for a function that does not take one argument
or an extension without its dot.

Values kept somewhere else
--------------------------

A file does not have to hold a value itself. For any key it can say where the value is, by
setting the key under another name:

.. literalinclude:: ../../examples/connect.toml
    :language: toml
    :caption: connect.toml

- ``<key>_env`` names an environment variable. This is for a variable with some other
  name: every key already has a variable of its own (``CONNECT_DATABASE_USER``), which
  comes before any file.
- ``<key>_eval`` is a shell command. Its output, without the space around it, is the value.
  The command runs when the program first reads the option, and not for ``--help``.

Either way the value is text, and it is converted and checked like text from the
environment. It is an error if the variable is not set or the command fails, and the
message names the file and the key.

The program knows nothing of this. It declares a user and a password, and reads them:

.. literalinclude:: ../../examples/connect.py
    :language: python
    :caption: connect.py
    :start-at: class Database

.. literalinclude:: ../transcripts/connect.txt
    :language: console
    :start-at: $ python connect.py

In the help text, the default of ``--user`` is described and not shown, because working
it out could mean running a command.

Three rules keep this predictable when several files are read:

- **One file decides.** The last file that sets a key, under any of its three names, is
  the only one used for that key. A user file with ``password_eval`` replaces a system
  file's ``password``, and the reverse. Nothing is combined across files.
- **One name in a file.** A file that sets a key under two names is an error
  (``database.password and database.password_eval are both set - keep one``).
- **No key can look like another's.** A program cannot have both a ``task.python`` and a
  ``task.python_env``: defining them raises `TypeError`.

Keys that belong to nothing
---------------------------

Before a command runs, every key in the files is checked against the options and settings
of the whole program. A key that belongs to none of them is an error that names the file:

.. code-block:: console

    $ hs client
    hs client: error: hs.toml: nothing is called server.prot (did you mean server.port?)

To ignore keys that belong to nothing, set ``config_strict = False`` on the top-level
application.

A key with nothing for a value sets nothing, and is not an error. A YAML file has one for
a section in which every setting has been made a comment.

When a file is wrong
--------------------

Nothing that is wrong with a file stops the program from starting. A file with bad syntax,
no permission to read it, or no loader for its extension is left out, and what was wrong
is reported just before a command runs:

.. code-block:: console

    $ hs client
    hs client: error: ~/.hs/config.toml: Expected ']' at the end of a table declaration (at line 1, column 8)

So these always work, whatever is in the files:

- ``--help``, ``--manual`` and every other action, at any level. The defaults that help
  shows come from the files that could be read.
- A command that sets ``config_checked = False``. This is for the commands that repair
  or inspect the files, as in the ``todo`` example:

  .. literalinclude:: ../../examples/todo.py
      :language: python
      :start-at: class ConfigCheck
      :end-before: class Todo

  .. literalinclude:: ../transcripts/todo-config.txt
      :language: console
      :start-at: $ mkdir .todo

  Set it on a group and every command below has it, unless the command sets it back.
  What was wrong with each file is in ``self.configuration.errors``.

A local file that is not yours
------------------------------

The local file is found wherever the program is run, and a file can do a lot: it can name
another server, or a command to run with ``_eval``. In a directory that other people can
write to, someone else may have put it there. So the local file is read only if no one
else could have written it:

- it belongs to you or to root;
- not everyone can write to it;
- its group cannot write to it, unless the group is your own (one with your name, as on
  systems that give each user a group).

A file that fails is treated as any other file that is wrong: help still works, and a
command stops and says why.

.. code-block:: console

    $ hs client
    hs client: error: /scratch/shared/.hs/config.toml: not read, because it belongs to alice (to read it anyway, set HS_SITE=/scratch/shared/.hs)

Naming the local site in the environment is how you say you trust it. A site named that
way is read whatever it is, so a team can share one on purpose. Naming any other
directory is how to run without the file.

This covers a file someone else left where you happen to be working. It does not cover a
file you own because you cloned or unpacked it: that file is yours and it is read. Only
the local file is checked, the system and user files are not, and nothing is checked on
Windows. A program that sets ``config_files`` itself can call
`~cmdkit.config.distrust` on any path it finds the same way.

Working with a configuration
----------------------------

``self.configuration`` is the `~cmdkit.config.Configuration` that was read. Most programs
never touch it, because options and settings are how values are read. It is there for
commands that are about the configuration itself (and the one that most programs want is
written already: see :doc:`config-command`):

.. code-block:: python

    config = Configuration({'/etc/hs.toml': {'server': {'host': 'a', 'port': 1}},
                            '~/.hs/config.toml': {'server': {'port': 2}}})
    config.find('server.port')      # (2, '~/.hs/config.toml')
    config.find('server.host')      # ('a', '/etc/hs.toml')
    config.find('server.tls')       # None
    config.merged()                 # {'server': {'host': 'a', 'port': 2}}

The layers are never merged to find a value. Each lookup asks the layers in turn, the
last one first, so the answer always comes from one layer and that layer is known.
`~cmdkit.config.Configuration.merged` makes one dictionary of them all, for showing or
saving.
