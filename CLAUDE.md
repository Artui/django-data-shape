# django-data-shape

Builds a realistically shaped test database from a declaration over Django models: row counts,
value skew, foreign-key fan-out with a long tail, where related rows physically sit, and the
invariants that make the data possible. It loads with `COPY`, runs `ANALYZE`, and can keep the
result as a template database.

It depends on Django alone. psycopg 3 and pytest are extras, and only `fixtures/` imports pytest.
It is not a fixtures library: objects made with `model_bakery` can be the parents of a declared
table.

One claim decides the design questions: **if the query planner does not change its mind because
of this library, the library did nothing.** Row count is not shape; statistics and placement are.
Three things are easy to get backwards:

- **An even fan-out hides misestimates.** When every parent has ten children the average is the
  truth, so the planner is always right.
- **Children written parent by parent are perfectly clustered**, which no production table is, and
  every index scan looks cheap. That is why `placement` defaults to `arrival`.
- **Rows without statistics are worse than few rows.** `build()` owns the order: load, reset the
  sequence, `ANALYZE`.

## Commands

- What CI checks, except the version matrix, the lowest declared versions, the scan of the history
  for secrets and the version bump of a release branch:
  `make lint format-check test docs-build && uv run pre-commit run --all-files`
- `make test` needs a running PostgreSQL, found through `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`
  and `PGDATABASE`. Without one it fails to connect, on purpose. `make test-sqlite` runs the
  portable half, and its green says nothing about loading, statistics or templates.
- One test file: `uv run pytest tests/loading/test_build.py --no-cov`. Without `--no-cov` it fails
  the 100% coverage gate, which counts the whole package.
- Two runs on one server need different `PGDATABASE` values.

Style, layering, comment length and the like are checks, in `pyproject.toml` and
`.pre-commit-config.yaml`; their messages say what to do.

## Where code goes

- `declaration/` is what a user writes and what refuses it. `relations/`, `distributions/`,
  `derivations/`, `keys/` and `invariants/` are its vocabulary. `generation/` turns it into rows,
  `loading/` writes them, `databases/` keeps and clones the result, `scaling/` builds one shape at
  several sizes, `fixtures/` is the pytest surface. `backends/` refuses a connection. `types/`
  holds value types and protocols.
- A new subpackage is named for a concern, never `helpers/` or `core/`, and holds three modules or
  more. A new module at the package root is a structural decision: `tests/test_package_layout.py`
  and the import contract both refuse it.
- An exception lives beside the code that raises it, or, when several subpackages raise it, in the
  one whose failure it names. There is no `exceptions/`.
- A new public name is exported from the package root, whose `__init__.py` holds no logic, and has
  an entry in `docs/reference.md`. The fixtures are the exception: they are imported from
  `django_data_shape.fixtures`, so that importing the package does not need pytest.

## The rules the design rests on

- **A shape is generated in one pass, parent before child.** A value is computed when its row is
  emitted, from that row and its parent. Anything that needs a global solve cannot stream into
  `COPY`, and is out of scope.
- **A distribution is declared over a fixed row count, never as a multiplier.** Rows times fan-out
  would make the size of a table something nobody declared. A `Projection` is the exception: its
  size is what it copies, and `max_rows` bounds it.
- **This package assigns the primary keys, each a function of the row's index.** So two
  builds agree, and a tree computes its parent's key and has no cycle, because a parent's index is
  lower. The sequence has to be reset after a load, or the first `create()` in a test collides.
- **A fan-out reads its parents' keys**, once and before any row, because the parents may be rows
  this package did not build. Do not compute them instead.
- **Generating a row runs no query**, because a query per row is the cost `COPY` avoids. While rows
  are generated, code that queries the connection being built is refused.
- **Refuse, never approximate.** A declaration that cannot be satisfied raises `InvalidShape`, when
  it is declared if the declaration alone shows it, and the message names the field or constraint
  and the arithmetic.
- **Say what a backend cannot do.** Rows and cardinality work anywhere, with
  `require_statistics=False`. Statistics, plans and templates are PostgreSQL only: `build()` raises
  `UnsupportedBackend`, and the shape and template fixtures skip with the same message.
- **psycopg 2 is refused**: its `copy_expert` takes a file, so the rows would have to be
  materialised first.

## Traps

- A template is found by a digest of its shape, and a declaration says what it is through
  `canonical()`. A new parameter left out of it makes two different shapes share one template.
  `Derived` and `KeyFunction` have none on purpose: they hold a callable, so the digest refuses
  them.
- A `Distribution` keeps no state between calls: a value depends only on the row and its draw.

## Tests

- **The coverage gate runs on PostgreSQL**, because loading and statistics are the product. So
  cover a refusal by passing a connection with another vendor or version, never by running the
  suite on the backend it refuses.
- A test about a plan asserts the plan, never a duration.
- Templates belong to the server, not to a database, so `tests/conftest.py` adds `PGDATABASE` and
  the xdist worker's id to every template's key, and a database a test creates under a fixed name
  carries the id too: CI's Postgres and floor jobs run `-n 4`. A test that nothing was left behind asks for that shape's databases
  (`_left_by`); a list of the server's would include another run's.

## Releasing

- A merge to `main` publishes only when the version in `version.py` has no tag yet. A release is a
  PR from `release/X.Y.Z` that includes `make release-bump VERSION=X.Y.Z`.
- If a step fails, re-run the job, whichever step it was. Never push the tag by hand: it stands for
  a finished upload, so the re-run would never make one.
- PyPI trusts the workflow file `release.yml` and the environment `pypi` by name. Renaming either
  breaks the next release, and no check here fails first.
