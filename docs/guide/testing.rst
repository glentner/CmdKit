Testing a program
=================

A program written this way is easy to test, because nothing about it needs a process, a
terminal, a home directory or the real environment. Everything it would find for itself
can be handed to it.

The program under test on this page:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: class Server
    :end-before: NOTHING:

Run it as a user would
----------------------

`main <cmdkit.app.Application.main>` takes the command line as a list, and returns the
exit status in place of exiting. Two more arguments keep the test from depending on the
machine it runs on:

``environ``
    The environment to look in. Pass a dictionary, or the variables of whoever runs the
    tests can change the result.

``configuration``
    The configuration to use. Pass one, or the program reads the real files of whoever
    runs the tests.

A small helper passes both:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: NOTHING:
    :end-before: def test_runs

Then a test reads like a transcript. What the program prints is captured in the usual way
(here with the ``capsys`` fixture of pytest), and mistakes are reported on standard error
with status 2:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: def test_runs
    :end-before: def test_reads_the_environment

Environment and configuration
-----------------------------

The environment is a dictionary and a configuration is layers of dictionaries, each under
a label, so neither needs a file:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: def test_reads_the_environment
    :end-before: def test_reads_a_file

To test with a real file, which also tests that the file can be read, make the
configuration from it:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: def test_reads_a_file
    :end-before: def test_one_option

One option at a time
--------------------

An application can be made directly, from the text of each option by name. Reading an
attribute works that option out, and a bad value raises
`~cmdkit.options.ArgumentError`:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: def test_one_option
    :end-before: def test_closes_what_it_opened

This is the way to test the body of one method with many values, for which
``pytest.mark.parametrize`` is a good fit.

Options that open something
---------------------------

An application made directly is not closed for you. Its
`~cmdkit.app.Application.exit_stack` is a context manager, and leaving it does what
``main`` does after ``run``:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: def test_closes_what_it_opened
    :end-before: def test_help

Help
----

The help text depends on the width of the terminal and on whether color is in use. Fix
both, and test for a line and not for the whole text:

.. literalinclude:: ../../tests/test_guide.py
    :language: python
    :start-at: def test_help

`~cmdkit.help.help_text` and `~cmdkit.help.usage_text` return the text for an application
with the width and color given, for a test that needs neither the environment nor
``capsys``.

Commands
--------

A command of a group is tested through the group, as the user would run it
(``Todo.main(['add', 'Write the guide'], ...)``), or alone. A command run alone has no
group above it, so ``self.parent`` is `None` and it reads configuration for itself, which
the ``configuration`` argument still replaces.

Where the program keeps things
------------------------------

A program that writes under ``self.context.default`` writes to the home directory of
whoever runs the tests. Name the local site in the environment given to the program, and
everything goes there:

.. code-block:: python

    def test_add(tmp_path: Path) -> None:
        environ = {'TODO_SITE': str(tmp_path)}
        assert Todo.main(['add', 'Write the guide'], environ=environ,
                         configuration=Configuration()) == 0
        assert (tmp_path / 'lib' / 'todo.db').is_file()     # 'Library' on macOS

Examples in documentation
-------------------------

The output shown in these pages is tested too. Each block of commands is a file of
commands and their output, and a test runs every command and compares. The test that does
it is ``tests/test_examples.py`` in the repository, and it is about forty lines. Setting
``UPDATE_TRANSCRIPTS=1`` rewrites the files, so the documentation is brought up to date by
running the tests.
