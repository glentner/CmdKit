cmdkit.config
=============

.. automodule:: cmdkit.config
    :no-members:

Loaders
-------

.. autoclass:: cmdkit.config.Loader
    :special-members: __call__

.. autodata:: cmdkit.config.loaders
    :no-value:

.. autoclass:: cmdkit.config.Loaders

.. autofunction:: cmdkit.config.load

.. autofunction:: cmdkit.config.distrust

Layers
------

.. autoclass:: cmdkit.config.Configuration
    :members: layers, errors, from_files, find, locate, merged, unknown, check

.. autofunction:: cmdkit.config.merge

.. autoexception:: cmdkit.config.ConfigurationError
