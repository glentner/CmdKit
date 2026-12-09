cmdkit.types
============

.. automodule:: cmdkit.types
    :no-members:

Sizes and numbers
-----------------

.. autoclass:: cmdkit.types.ByteSize

.. autoclass:: cmdkit.types.Integer

.. autoclass:: cmdkit.types.Positive

.. autoclass:: cmdkit.types.NonNegative

.. autoclass:: cmdkit.types.Port

Times
-----

.. autoclass:: cmdkit.types.TimeDelta
    :members: seconds_in

.. autoclass:: cmdkit.types.DateTime
    :members: parse

.. autoclass:: cmdkit.types.Date
    :members: parse

.. autoclass:: cmdkit.types.Cron
    :members: matches, after, includes_day

Pairs and values
----------------

.. autoclass:: cmdkit.types.KeyValue
    :members: key, value

.. autofunction:: cmdkit.types.coerce

Hosts and addresses
-------------------

.. autoclass:: cmdkit.types.Host
    :members: address, address_of

.. autoclass:: cmdkit.types.IPv4

.. autoclass:: cmdkit.types.IPv6

Paths
-----

.. autoclass:: cmdkit.types.File

.. autoclass:: cmdkit.types.Directory
