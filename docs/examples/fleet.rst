fleet
=====

Configuration in which the user makes up the names: a section with an entry for each
machine, one with a value for each name, and one that takes anything. See
:doc:`../guide/sections`.

What to look for:

- ``Remote`` is a `~cmdkit.options.Section`: the settings that each machine has.
- ``Machines.remote`` takes ``**remotes: Remote``, so ``[remote.north]`` and
  ``[remote.south]`` are each a ``Remote``, and ``self.remote`` is a dictionary of them.
- ``Machines`` has ``section=''``, which puts its settings at the top of the file.
- ``alias`` has one value for each name and checks them against the machines.
- ``plugin`` takes ``Any``, and is handed whatever the file has.

.. literalinclude:: ../../examples/fleet.py
    :language: python
    :caption: examples/fleet.py

.. literalinclude:: ../../examples/fleet.toml
    :language: toml
    :caption: examples/fleet.toml

.. literalinclude:: ../transcripts/fleet.txt
    :language: console

Changing the entries
--------------------

.. literalinclude:: ../transcripts/fleet-config.txt
    :language: console

What is wrong is said in full
-----------------------------

.. literalinclude:: ../transcripts/fleet-errors.txt
    :language: console
