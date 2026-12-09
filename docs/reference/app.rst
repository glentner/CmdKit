cmdkit.app
==========

.. automodule:: cmdkit.app
    :no-members:

.. autoclass:: cmdkit.app.Application
    :members: name, prefix, config_format, config_files, config_strict, config_checked, config_defaults, exceptions, main, run, check, configure, context, exit_stack, exit_status, report_error, parent, environ, configuration, given, rest, prog, lookup, variable, tree, parse

    Every application has two actions, ``--help`` (``-h``) and ``--manual``.

.. autoclass:: cmdkit.app.ApplicationGroup
    :members: commands, run

.. autofunction:: cmdkit.app.schema

.. autoclass:: cmdkit.app.Schema
    :members: optional, match, within, absent, near, above, plain
