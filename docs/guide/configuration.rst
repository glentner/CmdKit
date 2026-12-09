Groups, settings and the environment
====================================

Options that several programs share go in a group: a subclass of
`~cmdkit.options.Options` that is mixed into each application.

.. literalinclude:: ../../examples/th.py
    :language: python
    :pyobject: Server

.. code-block:: python

    class ClientApp(Application, Server, TLS, Logging):
        ...

A group does two things. Its docstring titles a section of the help text, and it is a
section of configuration: an option defined on a group can be set in a configuration file
and in the environment as well as on the command line.

So the groups are the schema of the configuration file. There is no separate dictionary of
defaults to keep in step with the options: the default, the type and the check of a value
are in its method, and they apply wherever the value comes from.

The examples on this page are from ``th.py``, the start of a made-up program called
TaskHeron that runs tasks from a queue:

.. literalinclude:: ../../examples/th.py
    :language: python
    :caption: th.py
    :start-at: class TLS
    :end-before: class SubmitApp

Sections and keys
-----------------

The section is the name of the class in lowercase, and the key is the name of the method:

.. list-table::
    :header-rows: 1
    :widths: 30 25 25 20

    * - Method
      - Configuration key
      - Environment variable
      - Flag
    * - ``Server.host``
      - ``server.host``
      - ``TH_SERVER_HOST``
      - ``--host``
    * - ``TLS.tls_cert``
      - ``server.tls.cert``
      - ``TH_SERVER_TLS_CERT``
      - ``--tls-cert``
    * - ``TLS.tls_enabled``
      - ``server.tls.enabled``
      - ``TH_SERVER_TLS_ENABLED``
      - ``--no-tls``
    * - ``Logging.logging_file``
      - ``logging.file``
      - ``TH_LOGGING_FILE``
      - (none: a setting)

- **A deeper section** comes from nesting one group class inside another
  (``Outer.Inner`` is ``outer.inner``), or from naming it in the class statement:
  ``class TLS(Options, section='server.tls')``.
- **The section is not repeated in the key.** Attributes of an application share one
  namespace, so a method often carries its group's name (``tls_cert``, ``task_timeout``).
  That leading name is dropped from the key: ``TLS.tls_cert`` is ``server.tls.cert``, not
  ``server.tls.tls_cert``.
- **Options defined on the application itself are command-line only.** So are arguments
  and actions. To make an option configurable, define it on a group.

The manual page of each command ends with this table for its own options.

The environment
---------------

The environment variable of a key is the key in capitals with underscores, after a
prefix:

- The prefix is the ``name`` of the top-level application in capitals: ``th`` gives
  ``TH_``. Characters that cannot be in the name of a variable become underscores.
- Set ``prefix`` on the application to choose another: ``prefix = 'TASKHERON'`` gives
  ``TASKHERON_SERVER_PORT``.
- Every command uses the prefix of the application above it, unless it sets its own.
- ``prefix = ''`` gives variables with no prefix (``SERVER_PORT``).

Text from the environment is converted like text from the command line. For a switch,
``1``, ``true``, ``yes`` and ``on`` are true and ``0``, ``false``, ``no`` and ``off`` are
false, in any case.

Settings
--------

Much of a configuration file has no place on the command line. `~cmdkit.options.setting`
marks a method of a group that is read like an option but has no flag:

.. literalinclude:: ../../examples/th.py
    :language: python
    :pyobject: Logging

``self.logging_file`` comes from ``logging.file`` in a configuration file, else
``TH_LOGGING_FILE``, else the default. Everything else about the method is as for an
option: the annotation converts, the body checks, and a parameter with no default makes
the setting required. A setting is left out of the usage and help text, and is described
at the end of the manual page.

A setting is the place for a secret, which should never be typed on a command line where
other users of the machine can see it. :doc:`files` shows a password that a file keeps
behind a command.

Order
-----

A value is taken from the first of these that has one:

#. the command line;
#. the environment;
#. the configuration files, the last one read first (local, then user, then system);
#. the program's own defaults (see below);
#. the default in the method.

.. literalinclude:: ../../examples/th.toml
    :language: toml
    :caption: th.toml

.. literalinclude:: ../transcripts/th-sources.txt
    :language: console

The last command shows why every value passes through the body of its method: a bad port
is caught wherever it came from, and the message says where that was.

Values from a configuration file are used as they are when they already have the right
type, so a number may be written as a number. Text in a file is converted as text from
the command line is.

What help shows
---------------

The help text shows the default that is in effect, and where it came from if that is not
the method. With the ``th.toml`` above:

.. literalinclude:: ../transcripts/th-help.txt
    :language: console
    :start-at: Server options:
    :end-before: TLS options:

The manual page always shows the default in the method.

The program's own defaults
--------------------------

A group can be shared by programs that want different defaults from it. A program says
what its own are in `~cmdkit.app.Application.config_defaults`, written as a configuration
file would be once it is read:

.. code-block:: python

    class Server(Application, Logging):
        """Serve tasks to clients."""

        name = 'server'
        config_defaults = {'logging': {'level': 'info'}}

These are used when the command line, the environment and the files say nothing, in
place of the default in the method. Help shows them as the defaults. They are converted
and checked like values from a file, and a key that belongs to nothing is reported in the
same way, as coming from "the program's defaults". Those of the top-level application
are used for every command.

Using the program in a group
----------------------------

A group is only ever used as part of an application, so the body of its methods can use
what every application has: ``self.context``, ``self.environ``, ``self.exit_stack``,
``self.parent`` and ``self.prog``. The ``todo`` example uses ``self.context`` to find
where to keep its database when no path is given:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Store

A group can also have ordinary methods and properties that use its options, as ``Filter``
in the ``logscan`` example has ``passes``.

Names that the user makes up
----------------------------

A group declares a fixed set of keys. For a section in which the user chooses the names,
such as ``[remote.north]`` and ``[remote.south]``, give a setting a ``**entries``
parameter. Each entry can have settings of its own, or be one value, or be anything at
all: see :doc:`sections`.

Reading the schema
------------------

`~cmdkit.app.schema` gives every key of a program and the option or setting behind it,
across all of its commands. It is what the configuration files are checked against, and
it is the place to start for a command that lists or documents the settings:

.. code-block:: python

    for key, opt in schema(TaskHeron).items():
        print(f'{key:<24} {opt.summary}')

.. code-block:: text

    server.host              Hostname for server.
    server.port              Port number for server.
    server.tls.cert          Path to TLS certificate file (default: <auto>).
    server.tls.enabled       Disable TLS for queue interface (not recommended).
    logging.file             Path to a file that messages are added to (default: <stderr>).
