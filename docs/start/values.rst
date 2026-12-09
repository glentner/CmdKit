Values that mean something
==========================

Most of the work in a command-line program is turning what was typed into something the
program can use, and saying what was wrong when it cannot. Here that work is in the
annotation of the parameter and the body of the method.

``logscan`` reads log files and shows the lines that pass a filter. Each line of a log is
a time, a level and a message:

.. literalinclude:: ../../examples/app.log
    :language: text
    :caption: app.log

This is the program. Read the options first: the rest is ordinary Python.

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :caption: logscan.py

.. literalinclude:: ../transcripts/logscan-help.txt
    :language: console

.. literalinclude:: ../transcripts/logscan.txt
    :language: console
    :end-before: $ python logscan.py app.log --since

A type does the reading
-----------------------

The annotation of a parameter is called with the text the user typed. The types in
`cmdkit.types` read the things command lines are full of:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: Filter.since
    :dedent: 4

`~cmdkit.types.DateTime` reads a date, a time, or words about now, and the program gets a
`~datetime.datetime` that it compares with the time of each message. There is no body
because there is nothing left to do.

.. literalinclude:: ../transcripts/logscan.txt
    :language: console
    :start-at: $ python logscan.py app.log --since
    :end-before: $ python logscan.py app.log -l debug

``--until yesterday`` means the start of yesterday, counted from when the program runs.
The same option reads ``09:00``, ``'2 hours ago'`` and ``'in 3 days'``.

.. list-table::
    :header-rows: 1
    :widths: 22 30 48

    * - Option
      - Annotation
      - So the user can type
    * - ``--since``, ``--until``
      - `~cmdkit.types.DateTime`
      - ``2026-11-30``, ``'2026-11-30 09:30'``, ``09:00``, ``yesterday``,
        ``'2 hours ago'``
    * - ``--max-size``
      - `~cmdkit.types.ByteSize`
      - ``512K``, ``10M``, ``1.5G``; the value is a number of bytes
    * - ``--limit``
      - `~cmdkit.types.Positive`
      - A whole number of at least 1
    * - ``--where``
      - `~cmdkit.types.KeyValue`
      - ``host=node7``; the value is a pair
    * - ``FILES``
      - `~cmdkit.types.File`
      - A path to a file that is there
    * - ``--level``
      - ``Literal[...]``
      - One of the words listed

Each of these is a subclass of the type it stands for, so ``self.max_size`` is an `int`
and ``self.files`` are `~pathlib.Path` objects. :doc:`../guide/types` has all of them.

A body does the rest
--------------------

The parameter is what the user types and the return value is what the program sees. They
do not have to be the same thing:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: Filter.level
    :dedent: 4

The user types a word, the ``Literal`` allows only those four, and ``self.level`` is a
number that can be compared.

A body can also read another option. ``self.since`` is worked out when it is first read,
so ``until`` can check itself against it:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: Filter.until
    :dedent: 4

An option given more than once
------------------------------

A ``*`` parameter makes an option that can be given several times. The values arrive
together, and here the body makes a dictionary of the pairs:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: Filter.where
    :dedent: 4

.. literalinclude:: ../transcripts/logscan.txt
    :language: console
    :start-at: $ python logscan.py app.log -l debug
    :end-before: $ python logscan.py app.log -n 2

`~cmdkit.types.KeyValue` reads the value too: ``status=137`` is the number 137, which is
why it equals the number that ``Message.read`` found in the log with the same type.

An option that opens a file
---------------------------

``--output`` does not return a path for ``run`` to open. Its body yields the open file:

.. literalinclude:: ../../examples/logscan.py
    :language: python
    :pyobject: LogScan.output
    :dedent: 4

``self.output`` is the file. It is opened only after every other option has been found to
be right, and it is closed when ``run`` is done, because the rest of the body runs then.
:doc:`../guide/resources` explains why this is better than opening the file in the body
and returning it.

.. literalinclude:: ../transcripts/logscan.txt
    :language: console
    :start-at: $ python logscan.py app.log -n 2

What the user is told
---------------------

Every one of these types says what it expected. None of the messages below is written in
``logscan.py``, except the two that are in its bodies:

.. literalinclude:: ../transcripts/logscan-errors.txt
    :language: console

Next, :doc:`settings` sets the filter in a file, without changing the program.
