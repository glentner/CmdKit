User-named sections
===================

Most configuration is a fixed set of keys, and a group of options is all it takes to
declare them (see :doc:`configuration`). Some is not: the machines a program can reach,
the servers it talks to, the accounts it knows. There the user makes up the names, and
each name has the same few settings under it:

.. literalinclude:: ../../examples/fleet.toml
    :language: toml
    :caption: fleet.toml

A setting whose parameter is ``**entries`` is a section like that. The annotation of the
parameter says what is under each name, in one of three ways.

.. list-table::
    :header-rows: 1
    :widths: 34 66

    * - Parameter
      - What each name has
    * - ``**remotes: Remote``
      - Settings of its own, declared by a `~cmdkit.options.Section`.
    * - ``**names: str``
      - One value, of any type that a value can have.
    * - ``**anything: Any``
      - Whatever the file has. Nothing is checked.

It reads as the other kinds of parameter do: ``value`` is one, ``*values`` is several,
and ``**entries`` is several that have names. A `~cmdkit.options.Section` can also be
the type of a plain parameter, for one section under a name that is fixed (see
`Fixed-name sections`_).

.. literalinclude:: ../../examples/fleet.py
    :language: python
    :caption: fleet.py
    :pyobject: Machines

The value is a dictionary of the entries by name, and the body of the method checks it
and returns what the program should see, as for any setting. Here ``alias`` refuses a
name that is not a machine.

Only a setting can take ``**entries``, since there is no way to write a section on a
command line.

Entries with settings
---------------------

A `~cmdkit.options.Section` is declared like a group of options, with a method for each
setting. It has only settings, and none of them can yield:

.. literalinclude:: ../../examples/fleet.py
    :language: python
    :pyobject: Remote

Each entry is one of these, and its settings are read from it as attributes:

.. literalinclude:: ../../examples/fleet.py
    :language: python
    :pyobject: ListApp

.. literalinclude:: ../transcripts/fleet.txt
    :language: console

Everything a setting can be, a setting of an entry can be: required, a choice, given
several times, and a section of entries in its turn, as ``env`` is above. A setting of an
entry is found in the same places and in the same order as any other:

- in the environment, where ``remote.north.port`` is ``FLEET_REMOTE_NORTH_PORT``;
- or else in the configuration files, the last file that sets it winning, so that one
  file can add a setting to an entry that another file made. There it can also be given
  as ``port_env`` or ``port_eval`` (see :doc:`files`);
- or else it is the default in the method.

An entry itself is made only by a configuration file. The environment can change a
setting of one that is there, and cannot add one.

The name of an entry is the user's to choose, with one limit: it cannot have a dot in it,
because a dotted key could not then say which entry was meant. A file that has such a
name is an error that says so. Any other character is fine, and in the name of the
environment variable each one that a variable cannot have becomes ``_``: a setting of
``[remote.my-box]`` is ``FLEET_REMOTE_MY_BOX_PORT``.

All of the entries are worked out when the setting that holds them is, which is before
the program runs. So a value of the wrong type, a required setting that is missing, and a
value that the body of a method refuses are all found then, and each is reported under
its full key. A key in an entry that is not one of its settings is an error like any
other key that belongs to nothing, unless the program sets ``config_strict = False``:

.. literalinclude:: ../transcripts/fleet-errors.txt
    :language: console

``vars(remote)`` is the settings of an entry as a dictionary, for handing all of them to
something else.

Nested entries
--------------

A setting of a `~cmdkit.options.Section` can take ``**entries`` too, and what it takes
can be another `~cmdkit.options.Section`. So entries can hold entries, to any depth:

.. code-block:: python

    class Disk(Section):
        """A disk."""

        @setting
        def size(self, size: ByteSize) -> ByteSize:
            """How big it is."""
            ...


    class Host(Section):
        """A machine."""

        @setting
        def disk(self, **disks: Disk) -> dict[str, Disk]:
            """Its disks, each under a name of its own."""
            return disks


    class Hosts(Options, section=''):
        """The machines."""

        @setting
        def host(self, **hosts: Host) -> dict[str, Host]:
            """Each machine, under a name of its own."""
            return hosts

.. code-block:: toml

    [host.north.disk.root]
    size = "500G"

    [host.north.disk.scratch]
    size = "4T"

``self.host['north'].disk['scratch'].size`` is the size of that disk. Every level is as
the first one is: the key in the schema is ``host.*.disk.*.size``, the variable for this
disk is ``<PREFIX>_HOST_NORTH_DISK_SCRATCH_SIZE``, and a disk with no size is an error
that names ``host.north.disk.scratch.size``.

Fixed-name sections
-------------------

Not every section inside an entry has names that the user makes up. A setting whose
parameter is annotated with a `~cmdkit.options.Section`, with no ``**``, is one section
under the name of the setting:

.. code-block:: python

    class Login(Section):
        """How to log in."""

        @setting
        def user(self, name: str) -> str:
            """Who to log in as."""
            ...

        @setting
        def method(self, kind: Literal['key', 'password'] = 'key') -> str:
            """How to prove it."""
            ...


    class Host(Section):
        """A machine."""

        @setting
        def login(self, login: Login | None = None) -> Login | None:
            """How to log in, where that is needed."""
            return login

.. code-block:: toml

    [host.north.login]
    user = "ana"

``self.host['north'].login.user`` is ``'ana'``. The settings of the section are settings
like any others: ``host.*.login.user`` in the schema, ``<PREFIX>_HOST_NORTH_LOGIN_USER``
in the environment, and a key in ``[host.north.login]`` that is not one of them is an
error.

The parameter says what happens where no file has the section:

.. list-table::
    :header-rows: 1
    :widths: 34 66

    * - Parameter
      - Where no file has the section
    * - ``login: Login``
      - It is made all the same, from the environment and the defaults of its settings.
        A required setting that is then missing is an error.
    * - ``login: Login | None = None``
      - The value is None, whatever the environment has.

A section has no other default than None, because its defaults are those of its
settings. It works the same on a group of options, where ``[gateway.login]`` is a
setting of the group ``Gateway`` that is annotated with ``Login``.

Single-value entries
--------------------

With any other type, each name has one value of that type, converted as the value of an
option is: ``**names: str``, ``**limits: int``, ``**quota: ByteSize``. A value of the
wrong type is an error that names the entry.

These entries are read from the configuration files only, and the last file that names
an entry wins.

Arbitrary content
-----------------

``**anything: Any`` takes the section as the files have it, to any depth, and checks
nothing in it. This is the way out for configuration that the program does not itself
define: the settings of plugins, or a table that is handed on whole to another library.
Where several files have the section, they are merged as `cmdkit.config.merge` does it.

What is in such a section is the program's to check. The body of the method is the place
for that, and a `ValueError` raised there is reported as it is for any setting.

Placement
---------

The key of the setting is the section. A group with ``section=''`` has its settings at
the top of the file, which is how ``remote`` above is ``[remote.north]`` and not inside
some other section. In a group that is a section, the entries are inside it:

.. code-block:: python

    class Agent(Options):
        """Agent options."""

        @setting
        def servers(self, **servers: Server) -> dict[str, Server]:
            """Each server, under a name of its own."""
            return servers

.. code-block:: toml

    [agent.servers.search]
    command = "search-server"

A group with ``section=''`` can have ordinary options and settings too. Those are keys at
the top of the file, before its first section.

The config command
------------------

`~cmdkit.commands.ConfigCommand` knows the entries (see :doc:`config-command`).
``config set`` converts and checks a setting of an entry as the program would, makes the
entry if it is not there, and can take out a whole entry or make it a comment:

.. literalinclude:: ../transcripts/fleet-config.txt
    :language: console

In the schema of the program (`~cmdkit.app.schema`), a setting of an entry has a key
with ``*`` where the name goes, such as ``remote.*.port``. The manual page of a command
lists it as ``remote.NAME.port``.

Testing
-------

A section can be made from a dictionary, with no program and no file, which is the way
to test what its methods do:

.. code-block:: python

    def test_port_is_checked() -> None:
        assert Remote({'address': 'localhost'}).port == 22
        with pytest.raises(ArgumentError, match='0 is not a port number'):
            Remote({'address': 'localhost', 'port': 0})
