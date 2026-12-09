cmdkit.options
==============

.. automodule:: cmdkit.options
    :no-members:

Decorators
----------

.. autodata:: cmdkit.options.option
    :no-value:

.. autodata:: cmdkit.options.argument
    :no-value:

.. autodata:: cmdkit.options.action
    :no-value:

.. autodata:: cmdkit.options.setting
    :no-value:

Classes
-------

.. autoclass:: cmdkit.options.Options
    :members: options, arguments, sections, is_program

.. autoclass:: cmdkit.options.Section
    :members: settings

.. autoclass:: cmdkit.options.Option
    :members: label, key, convert, resolve, entries, section, act

.. autoexception:: cmdkit.options.ArgumentError

Functions
---------

.. autofunction:: cmdkit.options.split_doc

.. autofunction:: cmdkit.options.reserve
