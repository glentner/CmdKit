.. _resources:

Options that open something
===========================

Some options are not values but things: an open file, a connection to a database, a lock,
a temporary directory. Such a thing has to be closed, and it should not be opened at all
if the command line turns out to be wrong.

The trouble with returning it
-----------------------------

A body should not open a file and return it:

.. code-block:: python

    @option('-o')
    def output(self, path: Path = Path('-')) -> TextIO:
        """Path to write to (default: <stdout>)."""
        return sys.stdout if path == Path('-') else open(path, 'w')    # Do not do this

Every option is worked out before ``run``. If ``--output`` is worked out and then another
option is found to be wrong, the program stops with an error, and the file has already
been emptied. And nothing closes it.

A body that yields
------------------

A body that yields does this properly. What it yields is the value, and the rest of the
body runs when the program is done:

.. literalinclude:: ../../examples/number.py
    :language: python
    :caption: number.py

``self.output`` is the open file, and the return annotation says so:
``Generator[TextIO]`` is a body that yields a `~typing.TextIO`. Such a body is entered
like the body of a function under `contextlib.contextmanager`, and three things follow:

- **It is opened last.** `check <cmdkit.app.Application.check>` works out every other
  option first, then these in the order written. A command line that is wrong opens
  nothing.
- **It is closed for you.** When ``run`` returns or raises,
  `main <cmdkit.app.Application.main>` resumes each body after its ``yield``, the last
  one opened first. Here that leaves the ``with`` block, which closes the file.
- **It can still reject the value.** Raise `ValueError` before the ``yield``.

.. literalinclude:: ../transcripts/number.txt
    :language: console

The fifth command would have emptied ``notes.txt``, but ``-w 0`` is wrong, so the file
was never opened and the last command still finds it whole.

Success and failure
-------------------

If ``run`` raises, the exception arrives at the ``yield``, as it does in a function under
`contextlib.contextmanager`. So:

- a ``with`` block or a ``finally`` clause around the ``yield`` runs either way;
- statements after the ``yield`` run only when ``run`` succeeded.

That difference is useful. This option of the ``todo`` example commits what the command
did only if the command succeeded, and closes the connection either way:

.. literalinclude:: ../../examples/todo.py
    :language: python
    :pyobject: Store.database
    :dedent: 4

.. literalinclude:: ../transcripts/todo.txt
    :language: console
    :start-at: $ python todo.py done 3 9
    :end-before: $ python todo.py done 3

Task 3 was changed before task 9 was found to be missing. The command failed, so the
change was not committed.

The exit stack
--------------

Every application has an `~cmdkit.app.Application.exit_stack`, which is a
`contextlib.ExitStack` that ``main`` closes after ``run``. A body that yields is entered
on it. Anything else that needs undoing can be put there too:

.. code-block:: python

    def run(self) -> None:
        scratch = self.exit_stack.enter_context(tempfile.TemporaryDirectory())
        self.exit_stack.callback(print, 'done')

This is what a ``with`` block around the whole of ``run`` would do, without the nesting.

Things to know
--------------

- **An option of a group of commands stays open while its command runs.** The group's
  stack is closed after the command's.
- **A rule in** ``check`` **that should stop anything from opening goes before**
  ``super().check()``, because that call is what opens them (see :doc:`validation`).
- **An action cannot yield**, and an option whose body yields must be annotated as
  returning ``Generator[...]``. Both are checked when the class is defined.
- **An application made without** ``main`` **is not closed for you.** In a test, use
  ``with app.exit_stack:`` or call ``app.exit_stack.close()`` (see :doc:`testing`).
- **Help does not open anything.** ``--help`` is an action, and actions run before any
  option is worked out.
