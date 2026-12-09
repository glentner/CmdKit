cmdkit.logging
==============

.. automodule:: cmdkit.logging
    :no-members:

Groups of options
-----------------

.. autoclass:: cmdkit.logging.Logging

.. autoclass:: cmdkit.logging.Console

.. autoclass:: cmdkit.logging.LogFile

.. autoclass:: cmdkit.logging.LogJSON

Loggers and levels
------------------

.. autofunction:: cmdkit.logging.get_logger

.. autoclass:: cmdkit.logging.Logger
    :members: trace

.. autodata:: cmdkit.logging.TRACE

.. autodata:: cmdkit.logging.LEVELS
    :no-value:

Handlers
--------

.. autoclass:: cmdkit.logging.StreamHandler

.. autoclass:: cmdkit.logging.FileHandler
    :members: path, emit, is_due, start_new, closed, tidy, close

.. autoclass:: cmdkit.logging.Rotation
    :members: size, schedule

.. autoclass:: cmdkit.logging.Claim
    :members: path, release

Formatters
----------

.. autoclass:: cmdkit.logging.Formatter

.. autoclass:: cmdkit.logging.JSONFormatter

.. autodata:: cmdkit.logging.STYLES
    :no-value:

What ends the program
---------------------

.. autofunction:: cmdkit.logging.report
