from __future__ import annotations

import pytest
from django.db import connections

from django_data_shape import (
    Constant,
    DerivationQueriedDatabase,
    FanOut,
    Paired,
    Shape,
    Table,
    Uniform,
    build,
    fan_out_sizes,
)
from tests.testapp.models import Company, Membership, Order, Person, Session

pytestmark = pytest.mark.django_db(databases=["default", "not_postgres"])


class _Queries:
    """A distribution that asks the database for every value it draws."""

    def __init__(self, alias: str) -> None:
        self._alias = alias

    def value(self, row: int, draw: float) -> object:
        with connections[self._alias].cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone()[0]

    def __repr__(self) -> str:
        raise AssertionError("a repr may query, so no refusal may ask for one")


def _sessions(sizes: object) -> Table:
    return Table(Session, rows=20, company=FanOut(sizes), label=Constant("s"))


def _memberships(weights: object) -> Table:
    return Table(
        Membership,
        rows=6,
        company=FanOut(Constant(1)),
        person=Paired("company", weights),
        role=Constant("r"),
    )


def _made(alias: str) -> None:
    for index in range(3):
        Company.objects.using(alias).create(name=f"c{index}")
        Person.objects.using(alias).create(name=f"p{index}")


@pytest.fixture(params=["default", "not_postgres"])
def alias(request: pytest.FixtureRequest) -> str:
    _made(request.param)
    return request.param


def test_fan_out_sizes_that_query_are_refused(alias: str) -> None:
    with pytest.raises(DerivationQueriedDatabase) as raised:
        build(Shape(_sessions(_Queries(alias))), using=alias, require_statistics=False)

    message = str(raised.value)
    assert message.startswith("Drawing the fan-out sizes of testapp_session.company ran")
    assert "A query per parent" in message
    assert "'SELECT 1'. The sizes come from the _Queries its FanOut declares." in message


def test_paired_weights_that_query_are_refused(alias: str) -> None:
    with pytest.raises(DerivationQueriedDatabase) as raised:
        build(Shape(_memberships(_Queries(alias))), using=alias, require_statistics=False)

    message = str(raised.value)
    assert message.startswith("Drawing the pairing weights of testapp_membership.person ran")
    assert "A query per partner" in message
    assert "'SELECT 1'. The weights come from the _Queries its Paired declares." in message


def test_keys_the_package_did_not_build_are_still_read(alias: str) -> None:
    shape = Shape(_sessions(Uniform(1, 3)), _memberships(Uniform(1, 3)))

    build(shape, using=alias, require_statistics=False)

    companies = set(Company.objects.using(alias).values_list("pk", flat=True))
    people = set(Person.objects.using(alias).values_list("pk", flat=True))
    assert set(Session.objects.using(alias).values_list("company", flat=True)) <= companies
    assert set(Membership.objects.using(alias).values_list("person", flat=True)) <= people
    assert Session.objects.using(alias).count() == 20


def test_a_report_of_the_sizes_refuses_them_the_same_way(alias: str) -> None:
    shape = Shape(_sessions(_Queries(alias)))

    with pytest.raises(DerivationQueriedDatabase, match="fan-out sizes of testapp_session.company"):
        fan_out_sizes(shape, Session, "company", using=alias)


def test_a_moved_world_does_not_reword_the_refusal(alias: str) -> None:
    # Three companies exist and forty are declared, which is what a changed world looks like.
    shape = Shape(Table(Company, rows=40, name=Constant("c")), _sessions(_Queries(alias)))

    with pytest.raises(DerivationQueriedDatabase, match="fan-out sizes of testapp_session.company"):
        fan_out_sizes(shape, Session, "company", using=alias)


def test_a_table_without_derivations_says_so(alias: str) -> None:
    table = Table(
        Order,
        rows=2,
        status=_Queries(alias),
        total=Constant(1),
        created_at=Constant("2020-01-01T00:00:00Z"),
    )

    with pytest.raises(DerivationQueriedDatabase, match="declared on this table are: none;"):
        build(Shape(table), using=alias, require_statistics=False)
