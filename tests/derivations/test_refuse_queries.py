from __future__ import annotations

from contextlib import contextmanager
from typing import Any

import pytest

from django_data_shape import DerivationQueriedDatabase
from django_data_shape.derivations.refuse_queries import refuse_queries


class _Connection:
    """Django's execute_wrapper contract, and nothing else."""

    def __init__(self) -> None:
        self.wrappers: list[Any] = []

    @contextmanager
    def execute_wrapper(self, wrapper: Any) -> Any:
        self.wrappers.append(wrapper)
        try:
            yield
        finally:
            self.wrappers.pop()


def _wrapper(connection: _Connection) -> Any:
    return connection.wrappers[-1]


def test_a_query_inside_the_block_is_refused() -> None:
    connection = _Connection()

    with (
        refuse_queries(connection, "Generating rows for Ticket", "It derives total."),
        pytest.raises(DerivationQueriedDatabase) as raised,
    ):
        _wrapper(connection)(lambda *_: None, "SELECT 1", (), False, {})

    message = str(raised.value)
    assert message.startswith("Generating rows for Ticket ran a database query")
    assert "It derives total." in message
    assert "SELECT 1" in message


def test_the_guard_is_lifted_when_the_block_ends() -> None:
    connection = _Connection()

    with refuse_queries(connection, "Generating rows for Ticket", ""):
        pass

    # A guard that outlived its block would refuse this package's own portable insert.
    assert connection.wrappers == []


def test_a_long_statement_is_truncated_rather_than_pasted_whole() -> None:
    connection = _Connection()
    sql = "SELECT " + ", ".join(str(n) for n in range(5000))

    with (
        refuse_queries(connection, "Generating rows for Ticket", "It derives total."),
        pytest.raises(DerivationQueriedDatabase) as raised,
    ):
        _wrapper(connection)(lambda *_: None, sql, (), False, {})

    # A generated IN list with ten thousand parameters must not become the error message.
    assert len(str(raised.value)) < 1000


def test_the_wrapper_says_what_was_being_drawn() -> None:
    connection = _Connection()

    with refuse_queries(connection, "Generating rows for Ticket", "It derives total."):
        # A wrapper left by an exception is far easier to read naming what was drawn.
        assert repr(_wrapper(connection)) == "_Refuse('Generating rows for Ticket')"
