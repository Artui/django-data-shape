from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from django_data_shape.databases import template_database as template_database_module


@pytest.fixture(autouse=True, scope="session")
def templates_of_this_run_alone() -> Iterator[None]:
    """Templates are server-wide, so salt every key: no two runs or xdist workers share one."""
    salt = os.environ.get("PGDATABASE", "django_data_shape") + os.environ.get(
        "PYTEST_XDIST_WORKER", ""
    )
    real = template_database_module._context

    def salted() -> tuple[str, ...]:
        return (*real(), salt)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(template_database_module, "_context", salted)
        yield
