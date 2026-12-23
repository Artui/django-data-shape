# django-data-shape

[![CI](https://github.com/Artui/django-data-shape/workflows/tests/badge.svg)](https://github.com/Artui/django-data-shape/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/django-data-shape.svg)](https://pypi.org/project/django-data-shape/)
[![Python versions](https://img.shields.io/pypi/pyversions/django-data-shape.svg)](https://pypi.org/project/django-data-shape/)
[![Django versions](https://img.shields.io/pypi/djversions/django-data-shape.svg)](https://pypi.org/project/django-data-shape/)
[![Docs](https://img.shields.io/badge/docs-artui.github.io-blue.svg)](https://artui.github.io/django-data-shape/)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/Artui/django-data-shape/gh-pages/coverage.json)](https://github.com/Artui/django-data-shape/actions/workflows/tests.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License](https://img.shields.io/pypi/l/django-data-shape.svg)](LICENSE)

Fill a Postgres test database with millions of realistic rows from your Django models.

A plan over ten rows is a lie. So is one over a million evenly spread rows: uniform fan-out makes
the planner always right, and generating children parent by parent clusters them perfectly, which
flatters every index scan.

You declare the shape instead: how many rows, how skewed a column is, how children spread over
their parents with a long tail, and where related rows physically sit. The rows are loaded by
`COPY` and `ANALYZE`d, so the query planner has production-like statistics to work from.

## Install

```bash
pip install 'django-data-shape[postgres]'
```

The quotes are not decoration: zsh globs the brackets and reports
`no matches found` without them.

## Use

```python
import datetime

from django_data_shape import Sequential, Shape, Skew, Table, Uniform, build

from myapp.models import Order

shape = Shape(
    Table(
        Order,
        rows=1_000_000,
        status=Skew({"complete": 0.98, "pending": 0.015, "cancelled": 0.005}),
        total=Uniform(0, 500, places=2),
        created_at=Sequential(
            datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc),
            datetime.timedelta(seconds=3),
        ),
    ),
    seed=1234,
)

build(shape)
```

`build()` generates the rows, loads them with `COPY`, moves the identity sequence
past the keys it assigned, and runs `ANALYZE` so the planner can see the shape.
It raises on any backend that is not PostgreSQL rather than degrading quietly --
unless you say `require_statistics=False`, which asks for rows and cardinality
instead of a database the planner can reason about, and is what the growth
harness below is built on.

## Relations

```python
from django_data_shape import Constant, FanOut, Shape, Table, Zipf, build

build(
    Shape(
        Table(Company, rows=50, name=Constant("acme")),
        Table(
            Order,
            rows=2_000_000,
            # A distribution, not a number: giving every parent ten children is
            # the one shape in which the planner is never wrong, because its
            # n_distinct average is then the truth.
            company=FanOut(Zipf(1.2), childless=0.35),
            status=Constant("complete"),
        ),
    )
)
```

The parents can be rows this package built or rows your own code did -- their
real keys are read, not assumed, so the ORM can own the small tables while this
owns the large ones.

## Derivations

A distribution says what a column looks like **across** rows. A derivation says
what one column is **given** the others -- and the four faces are one mechanism,
differing only in where the inputs are read from.

```python
from django_data_shape import After, Aligned, Derived, FanOut, Given, Table, Zipf

Table(
    Ticket,
    rows=2_000_000,
    account=FanOut(Zipf(1.2)),
    # the parent row: this ticket's own account, read across the fan-out
    opened_at=After("account.signed_up_at", within=timedelta(days=365)),
    severity=Given("account.plan", {"free": mostly_low, "enterprise": mostly_high}),
    # a shared rank: the big tickets are big in both columns at once
    quantity=Aligned("size", Uniform(1, 100, places=0)),
    unit_price=Aligned("size", Uniform(1, 500, places=2)),
    # this row
    total=Derived("quantity", "unit_price", compute=operator.mul),
)
```

`Derived` is the mechanism and takes `scope=` directly, so a correlation nobody
shipped a face for is still declarable. Column order is the `COPY` column list
and says nothing about dependencies, so derivations get a computation order of
their own and a cycle among them is refused by name.

**This package may call your code, and your code may not call the database.**
Generation runs under a wrapper on the connection being built, so a query raises
rather than quietly costing a round trip per row. The sizes of a `FanOut` and the
weights of a `Paired` are drawn under the same wrapper. A per-row creation hook is the
thing this package replaces, and a hook whose body may query is a hook whose body
will.

## Projections

Some tables are copied rather than distributed. An `Event` is created from a
`Template`, and its `EventSession` rows mirror that template's `TemplateSession`
rows -- so the child count is *determined*, and correlated with the template.

```python
Shape(
    Table(Template, rows=500, name=Constant("t")),
    Table(TemplateSession, rows=4_000, template=FanOut(Zipf()), title=Constant("s")),
    Table(Event, rows=200_000, template=FanOut(Zipf()), name=Constant("e")),
    Projection(EventSession, per=Event, copying=TemplateSession),
)
```

One `INSERT ... SELECT`, derived from the model graph, with raw SQL as the escape
hatch. There is no `rows=`: the count comes from the join, and comes back in the
`BuildResult`. It is what a creation service collapses into at scale -- one event
from a template is a service call, a million is one statement -- and it
reproduces a correlation a `FanOut` on the child would destroy.

## Invariants

A company has many projects, at most one of which may be `ACTIVE`. With 50,000
companies and 2,000,000 projects that is **exactly 50,000 active rows -- 2.5%**,
derived from the fan-out rather than chosen. Declare `Skew({"ACTIVE": 0.1, ...})`
beside the fan-out and you have asked for 200,000 of them in a schema that
permits 50,000.

```python
Shape(
    Table(Company, rows=50_000, name=Constant("acme")),
    Table(
        Project,
        rows=2_000_000,
        company=FanOut(Zipf(1.2)),
        created_at=Sequential(start, timedelta(minutes=1)),
        status=PerParent("company", last="ACTIVE", rest="COMPLETE"),
    ),
    invariants=[
        Invariant("no company has two active projects", sql=ONE_ACTIVE_PER_COMPANY),
    ],
)
```

Three nets. `PerParent` **generates it right** -- the last row of each group is
the special one, computed from the fan-out partition in O(1) so rows still stream
into `COPY` interleaved. Declared `invariants` **check it** as SQL after the
load, failing and rolling back the build, which is the only net that covers rules
the database does not state. And the schema itself refuses, because the rows go
into the real migrated tables.

Because that last message is a unique index failing at row 700,000, the
arithmetic is also done statically off `Model._meta.constraints` when the shape
is declared:

```
one_active_project_per_company permits at most 50000 rows with status='ACTIVE',
one per (company); Project.status is filled by Skew({'ACTIVE': 0.1, ...}), which
asks for 200000 of them.
```

A constraint must be satisfiable by construction within one group, or it is
declared as an invariant and checked, not generated. Scheduling is NP-hard and is
refused.

## Statistics, and building once

`ANALYZE` runs at the end of every build, because rows the planner cannot see are
worse than no rows. How much of a column it records is decided by that column's
**statistics target**, so a declaration wider than the target is one PostgreSQL
would build and then not see -- and this refuses rather than producing it:

```python
Shape(
    Table(
        Event,
        rows=2_000_000,
        kind=Skew(weights),  # 150 event types
        statistics={"kind": 300},  # the planner keeps 100 unless asked
    )
)
```

The target is declared, never inferred: it is a property of the column rather
than of the distribution, and a package choosing one for you would be deciding
how the planner sees your data on evidence your declaration does not contain.
What the distributions are read for is the refusal.

Building that database costs about seventeen seconds. Copying it costs about two
hundred milliseconds, statistics included:

```python
from django_data_shape import clone_database, template_database

template = template_database(shape)  # builds the first time, finds it after
clone_database(template, "test_myapp", replace=True)
```

The template is named after a content hash of the declaration, the schema, the
relevant settings and this package's version, so a stale one is never asked for.
A project with a long migration history can start templates from a database it
already keeps migrated, `template_database(shape, base="myproject_base")`, rather
than replaying every migration into an empty one. Apps with migrations are
migrated forward in the copy, which always ends at the checkout's schema; the
tables `migrate` builds for apps without them are rebuilt from the models, so the
base's rows in those do not carry over; and everything else the base holds, its
other rows and its unmanaged tables among them, is carried as it is. Only a
history no forward migration can fix, such as a base ahead of the migrations on
disk, is refused.
A shape holding a `Derived` or a `KeyFunction` is refused rather than hashed --
there is no honest digest of a callable, and every way of guessing one agrees
while the data has changed. A world your own code finishes after the build -- a
replay that fills running totals -- is cached too:
`derive_template(template, step, key="replay-3")` runs the step once over a copy
of the template, analyzes the whole database afterwards and keeps the result as
a template of its own, under a name keyed on the parent and the key you change
when the step does. See
[Statistics and reuse](https://artui.github.io/django-data-shape/statistics/).

## From pytest

```python
# conftest.py
from django_data_shape import Constant, Shape, Table
from django_data_shape.fixtures import scale_fixture, shape_fixture

orders = shape_fixture(Shape(Table(Order, rows=100_000, status=Constant("complete"))))
world = scale_fixture(Shape(Table(Order, rows=100, status=Constant("complete"))))
```

`orders` is one world built once for the whole session, composed with
pytest-django rather than replacing it. `template_fixture` is the other way in:
it makes the test database a clone of a template, a derived one included, for
the whole session. `world` is the **scale protocol**: make
the world be at factor F, then let the caller run its block, which is what a
query count asserted to be `O(1)` rather than `O(N)` needs.

```python
def test_the_dashboard_does_not_grow(world, django_assert_num_queries):
    for factor in (1, 10):
        with world(factor):
            with django_assert_num_queries(3):
                dashboard()
```

A factor varies the declaration rather than subsetting one larger build, and
`pip install 'django-data-shape[pytest]'` is what these two need. **The growth
harness works on any backend Django supports**, because a query count is an ORM
property and means the same everywhere; the session world **skips with a stated
reason** where a shaped database cannot exist, because a plan over it is the
thing it exists to make honest.

## What it expects, and what it refuses

A declaration that cannot describe a database raises before a row is generated,
naming the field. In particular:

- **PostgreSQL and psycopg 3.** Rows stream into `COPY FROM STDIN`, which
  psycopg 2 cannot do without materialising them first. Both are refused by name
  rather than degraded around. PostgreSQL is required for the statistics half
  only: `build(shape, require_statistics=False)` loads rows on any backend and
  claims nothing about a plan. psycopg 2 is refused either way, because the
  vendor picks the route and not the caller.
- **A key type it can assign.** Integer keys count from one and UUID keys are
  derived from the seed; anything else is refused rather than guessed, and
  `keys=KeyFunction(...)` declares one.
- **Empty tables.** Every build assigns the same keys, so `build()` checks first and
  raises rather than colliding partway through.
- **A callable model default** such as `default=uuid4` must be declared as a
  distribution: `uuid4` varies per row and `dict` does not, and nothing on the
  field distinguishes them.
- **A derivation that queries the database.** The generation pass is guarded, so
  the rule is a refusal rather than advice. Read what you need before the build
  and close over it.
- **One table per declaration.** A model using multi-table inheritance puts one
  logical row in two tables sharing a key, and this package owns each table's
  keys, so it can write either half and has nothing to pair them with. It is
  refused by name. Abstract bases and proxies are ordinary single-table models
  and are fine.
- **A uniqueness it can keep.** A multi-column `UniqueConstraint` over two
  fan-outs -- the through table of a many-to-many -- fits comfortably and still
  cannot be built: two partitions of the same rows are computed without either
  seeing the other, so a collision is a matter of the seed. It is refused at
  declaration time, pointing at the `Projection` with your own `sql=` that
  builds a deduplicated edge table today.

## Status

Early. Single tables, the model graph, the pytest surface, the derivation
mechanism, projections, statistics targets, template-database reuse and business
invariants. Many-to-many edges come next.

Full documentation: <https://artui.github.io/django-data-shape/>

## License

MIT
