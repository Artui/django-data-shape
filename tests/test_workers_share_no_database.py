from __future__ import annotations

import os

import pytest
from django.conf import settings
from django.db import connection

from django_data_shape.databases import template_database as template_database_module

_WORKER = os.environ.get("PYTEST_XDIST_WORKER", "")


@pytest.mark.skipif(
    not _WORKER or connection.vendor != "postgresql",
    reason="only xdist workers on one PostgreSQL server can collide",
)
@pytest.mark.django_db(databases=["default", "templated"])
def test_every_database_name_of_a_worker_carries_its_id() -> None:
    names = [
        connection.settings_dict["NAME"],
        settings.DATABASES["templated"]["NAME"],
        settings.DATABASES["unrequested"]["NAME"],
        template_database_module._context()[-1],
    ]

    assert [name for name in names if not name.endswith(_WORKER)] == []
