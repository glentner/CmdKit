Where files are kept
====================

A program that keeps anything between runs has to decide where: a database, a cache, its
logs, its configuration. Each platform has its own convention, and a well-behaved program
follows it. The `~cmdkit.context.Context` of an application knows the places.

Three sites
-----------

A program has three sites. Each has a directory for data (``lib``), a directory for logs
(``log``) and a configuration file (``config``):

.. list-table::
    :header-rows: 1
    :widths: 14 14 36 36

    * - Platform
      - Site
      - ``lib`` and ``log``
      - ``config``
    * - Linux
      - system
      - ``/var/lib/myapp``, ``/var/log/myapp``
      - ``/etc/myapp.toml``
    * - Linux
      - user
      - ``~/.myapp/lib``, ``~/.myapp/log``
      - ``~/.myapp/config.toml``
    * - macOS
      - system
      - ``/Library/MyApp``, ``/Library/Logs/MyApp``
      - ``/Library/Preferences/MyApp/config.toml``
    * - macOS
      - user
      - ``~/Library/MyApp``, ``~/Library/Logs/MyApp``
      - ``~/Library/Preferences/MyApp/config.toml``
    * - Windows
      - system
      - ``%ProgramData%\MyApp\Library``, ``%ProgramData%\MyApp\Logs``
      - ``%ProgramData%\MyApp\Config.toml``
    * - Windows
      - user
      - ``%AppData%\MyApp\Library``, ``%AppData%\MyApp\Logs``
      - ``%AppData%\MyApp\Config.toml``

The third site is local: the directory ``.myapp`` where the program is run, with ``lib``,
``log`` and ``config.toml`` inside it (``Library`` and ``Logs`` on macOS and Windows).
The environment can name another directory for it with ``MYAPP_SITE``.

The name is used as given on macOS and Windows, and in lowercase elsewhere.

Using it
--------

Every application has a ``context``. Commands share that of the top-level application.

.. code-block:: python

    def run(self) -> None:
        site = self.context.default      # The site to write to
        site.create()                    # Make its lib and log directories
        database = site.lib / 'main.db'
        log = site.log / 'server.log'

.. list-table::
    :header-rows: 1
    :widths: 32 68

    * - Attribute
      - What it is
    * - ``context.system``, ``context.user``, ``context.local``
      - The three sites, each a `~cmdkit.context.Site` with ``lib``, ``log`` and
        ``config``.
    * - ``context.default``
      - The site to write to: the local site if the environment names one, the system
        site for root or an administrator, and the user site otherwise.
    * - ``context.default_site``
      - Which of the three that is, as a word.
    * - ``context.config_files``
      - The three configuration files, in the order they are read.
    * - ``context.variable``
      - The environment variable that names the local site.

Nothing is created or read to make a context. Directories are made when
`~cmdkit.context.Site.create` is called, so a program that only reads never leaves an
empty directory behind.

A site for one project
----------------------

Naming the local site in the environment moves everything at once: the configuration that
is read last, and the place where data and logs are written.

.. code-block:: console

    $ export TODO_SITE=~/projects/thesis/.todo
    $ todo add 'Write chapter 3'        # on Linux: ~/projects/thesis/.todo/lib/todo.db

That is how one program can keep separate data for separate projects, and how a test can
give a program a site of its own.

Another name
------------

The paths carry the ``name`` of the application, which is what the user types. When the
directories should have another name than the command, override ``context`` on the
top-level application:

.. code-block:: python

    from functools import cached_property
    from cmdkit import ApplicationGroup, Context

    class HyperShell(ApplicationGroup):
        """Process shell commands over a distributed, asynchronous queue."""

        name = 'hs'
        prefix = 'HYPERSHELL'

        @cached_property
        def context(self) -> Context:
            return Context.detect('HyperShell', environ=self.environ)

That gives ``~/.hypershell/config.toml`` on Linux,
``~/Library/Preferences/HyperShell/config.toml`` on macOS, and ``HYPERSHELL_SITE`` for the
local site.

Without an application
----------------------

`Context.detect <cmdkit.context.Context.detect>` needs only a name, so a library or a
script can use it alone. Everything it would otherwise find out can be passed in, which
is how to ask about another platform or to test:

.. code-block:: python

    from pathlib import Path
    from cmdkit import Context

    context = Context.detect('MyApp', platform='linux', home=Path('/home/ada'),
                             cwd=Path('/work'), environ={}, admin=False)
    context.user.config        # /home/ada/.myapp/config.toml
    context.local.lib          # /work/.myapp/lib
    context.default_site       # 'user'
