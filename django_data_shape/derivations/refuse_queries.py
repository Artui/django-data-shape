from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Any

from django_data_shape.derivations.derivation_queried_database import DerivationQueriedDatabase

# Enough of the statement to recognise which query ran, and not so much that a
# generated ``IN`` list with ten thousand parameters becomes the error message.
_SQL_SHOWN = 200


def refuse_queries(
    connection: Any, drawing: str, callers: str, *, per: str = "row"
) -> AbstractContextManager[None]:
    """Refuse any query on ``connection`` inside the block, blaming the code ``callers`` names."""
    return connection.execute_wrapper(_Refuse(drawing, callers, per))


class _Refuse:
    """Django's execute-wrapper contract, with the state it needs to explain itself.

    A class rather than a closure, since one left behind by an exception is far easier to read."""

    def __init__(self, drawing: str, callers: str, per: str) -> None:
        self._drawing = drawing
        self._callers = callers
        self._per = per

    def __call__(self, execute: Any, sql: str, params: Any, many: bool, context: Any) -> Any:
        raise DerivationQueriedDatabase(
            f"{self._drawing} ran a database query, and generation may not: "
            "this package may call your code, but your code may not call the database. A query "
            f"per {self._per} is the cost COPY exists to avoid, and a hook that may query is a "
            "hook that turns this into a slow fixtures library with extra vocabulary. The "
            f"statement was {sql[:_SQL_SHOWN]!r}. {self._callers} Read what you need before the "
            "build and close over it."
        )

    def __repr__(self) -> str:
        return f"_Refuse({self._drawing!r})"
