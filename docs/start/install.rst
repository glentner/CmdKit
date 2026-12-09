Installation
============

CmdKit needs Python 3.14 or later and nothing else.

.. code-block:: console

    $ pip install 'cmdkit>=3.0.0a0'

or, in a project managed by uv:

.. code-block:: console

    $ uv add 'cmdkit>=3.0.0a0'

.. note::

    Version 3 is in alpha, and an installer does not choose an alpha unless it is asked
    for one: ``pip install cmdkit`` still installs version 2. Naming an alpha in the
    requirement, as above, is what asks. Any part of version 3 can change between
    alphas, so a project that depends on one should pin it exactly
    (``cmdkit==3.0.0a0``).

To check what is installed:

.. code-block:: console

    $ python -c 'import cmdkit; print(cmdkit.__version__)'

Optional formats
----------------

Configuration files in TOML and JSON are read by the standard library. YAML needs PyYAML,
which the ``yaml`` extra installs:

.. code-block:: console

    $ pip install 'cmdkit[yaml]'

A program that reads only TOML does not need it. If a YAML file is found and PyYAML is
missing, the error says so and how to install it.

The examples
------------

The programs in these pages are in the ``examples`` directory of the
`repository <https://github.com/glentner/cmdkit>`_. To run them as shown, be in that
directory:

.. code-block:: console

    $ cd examples
    $ python greet.py Ada
    Hello, Ada!
