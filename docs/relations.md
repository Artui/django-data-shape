# Relations

A foreign key is declared with a `FanOut`: how many children each parent has, as
a distribution rather than a number.

```python
from django_data_shape import Constant, FanOut, Shape, Table, Zipf, build

shape = Shape(
    Table(Company, rows=50, name=Constant("acme")),
    Table(
        Order,
        rows=2_000_000,
        company=FanOut(Zipf(1.2), childless=0.35),
        status=Skew({"complete": 0.98, "pending": 0.02}),
    ),
)

build(shape)
```

## Why a distribution and not a number

Giving every parent ten children is the tidy thing to do and it is the one shape
in which the query planner is never wrong.

Postgres estimates a join from `n_distinct` — the *average* number of children
per parent. When the real fan-out is uniform, that average is the truth, so the
estimate cannot miss. Give the head a thousand children and the tail one, and the
same estimate is wrong in both directions at once. Measured on a two-million-row
table with a Zipf fan-out, a join over the busiest parents was estimated at 3,880
rows against an actual 251,178 — a 65-fold under-estimate that picks a nested loop
over 193,000 heap blocks.

That defect cannot be reproduced against a fixture with even fan-out. Declaring
the distribution is what makes it reproducible.

The weights are **numbers**, and they are normalised, so their scale does not
matter: `Zipf()` for a realistic heavy tail, `Uniform(1, 10)` for something
flatter, `Uniform(1, 10, places=0)` if you would rather say a count is a whole
number. `int`, `float`, `Decimal` and `Fraction` all work.

## The parents do not have to be ours

`FanOut` reads the parent table's **real keys**. It does not assume the
keys this package assigns when it builds a table itself.

That matters because the realistic project is a hybrid: fifty companies created
through the ORM or `model_bakery`, where the row count is small and the ORM is
the right tool, and two million orders from here. Their keys are whatever the
sequence handed out, and a fan-out assuming `1..50` would point every child at
nothing.

```python
# The parents already exist, made however you liked.
companies = [Company.objects.create(name=f"c{i}") for i in range(50)]

# Only the large table is declared.
build(Shape(Table(Order, rows=2_000_000, company=FanOut(Zipf()), status=Constant("x"))))
```

Reading the keys is also what makes referential integrity hold **by
construction**: every key written came out of the parent table, so there is
nothing to validate afterwards.

## Narrowing which parents

`parents=` spreads the table over the keys it names and no others:

```python
Table(Session, rows=50, company=FanOut(Constant(1), parents=[tenant.pk]), label=Constant("s"))
```

Real keys, read out of the parent table like any other fan-out — a key that
matches no row is refused by name rather than quietly taking a smaller share.

A UUID, integer or character key may be named in any spelling its primary key
reads: a UUID as the string it was loaded from JSON as is the same parent as the
`uuid.UUID`, because each named key goes through the field's own `to_python`
before it is sent or compared. Two spellings of one row in the same list are
refused as a repeat, a value the field cannot read as a key at all is refused
naming it, and so is anything an integer key would read as a row nobody named --
`1.5` would otherwise be truncated to row 1 and a `uuid.UUID` read as a 128-bit
number. On an integer key, name a row by the integer or its string.

**The order you name them in is part of the declaration.** Keys come back from
the database sorted by primary key, and the weights are assigned by position, so
they are put back into the order you wrote before anything is weighed. Without
that the partition followed the *values* of the keys: with the UUID primary keys
a factory row has, one declaration gave the first-named parent 5, 11 or 79 rows
across twelve builds. Two builds of one shape have to agree, which is the same
reason `UuidKeys` derives rather than draws. Reversing the list is therefore a
different declaration, and weights are still scattered across positions — so
nothing correlates a parent's key with its child count.
A **list of keys, never a queryset**: a declaration needs no connection, and
evaluating a queryset here would give it one. Build the list yourself, which is
the query you were going to run anyway.

`childless=` is then a share of the parents *named*. A parent outside the list
has no children because it is not in this declaration, which is a different
statement from one weighed at zero.

### It is planner-visible, and pinning everything to one tenant is a lie

This is the argument against the obvious use. A column pinned to a single parent
has `n_distinct = 1`, and a planner that knows a tenant filter matches every row
will price it at nothing — so a tenant-scoped query looks free in the test
database and does not in production. That is the flattering, unreal shape this
library exists to remove, arrived at through the library.

Declare several tenants and make yours one of the heavy ones instead. The head
of the distribution is reachable through
[`fan_out_sizes`](#reading-the-fan-out-back), so a test can ask which parent got
the most rows rather than pinning to be sure:

```python
counts = fan_out_sizes(shape, Session, "company")
busiest, _ = counts.ranked()[0]
```

Pin when the shape of the tenant column is genuinely not what is under test —
a fixture for one screen, say — and know that you have given up any assertion
about how a tenant filter is planned.

## The childless tail

`childless=0.35` gives 35% of parents no children at all.

The share is a probability per parent, not a quota, so it converges rather than
holding exactly. Measured against a declared 30%: 15% at twenty parents, 27% at a
hundred, 30.2% from a thousand upward. **Asserting on the achieved share in a
small world is asserting on the seed** -- which matters for the scale harness,
where the small factors are deliberately tiny.

It is called out separately from the size distribution because it is the case
hand-written fixtures always omit, and the one that changes what a query returns:
a parent nobody references is the difference between an inner join and an outer
join giving the same answer and giving different ones.

## A ceiling on the tail

A whale is the point when the question is how a plan copes with skew. When the
question is whether a world looks like production, it is also a problem,
because production's tails are bounded by the business. One consumer declared
`FanOut(Zipf(1.2), childless=0.35)` over 2,000 projects and 2,800 rows, and one
project got 431 of them where production's maximum is 69.

`max_children=` caps the rows any one parent gets:

```python
Table(Task, rows=2_800, project=FanOut(Zipf(1.2), childless=0.35, max_children=69))
```

The cap applies to the partition, not to the distribution. Weights are
normalised, so a parent's count is a share of `rows` that every other weight
decides, and capping a weight would cap nothing. The rows a capped parent gives
up are re-spread over the uncapped parents by their weights, so the order of
the tail is unchanged and the head is flattened onto the cap. A childless parent
still gets none. When the parents with a weight cannot hold every row under the
cap, the declaration is refused with the arithmetic, rather than built over it.

The cap counts every row the partition places, including the ones `null=`
then leaves without a parent: those are drawn after the partition, so a parent
at the cap can end up with fewer non-null children, never more. And
`scaled_shape` multiplies rows but leaves the cap where it is, so a scaled shape
can declare more rows than its parents hold under it -- most readily with
`parents=`, whose named keys do not grow with the table -- and is then refused
at build with the same arithmetic.

**A cap flattens the head into the body, and the planner sees that.** A capped
fan-out is a different world from the uncapped one, chosen for calibrating
against production, not a free improvement on it. Often the better fix is the
exponent: choose `s` so the busiest parent is already where production's is.

The busiest parent's share of all the rows in the partition the build draws
(the one `fan_out_sizes` reads back), over twenty seeds. Each cell is the median, with the second-lowest and second-highest
in brackets. Multiply by `rows` for a count.

| `s` | 100 parents | 1,000 parents | 10,000 parents |
| --- | --- | --- | --- |
| 1.05 | 16.8% (8.9-43.8%) | 21.6% (7.5-55.4%) | 7.8% (3.4-42.2%) |
| 1.1 | 15.3% (8.3-40.6%) | 18.5% (6.4-48.6%) | 6.3% (2.8-35.1%) |
| 1.2 | 12.9% (7.3-34.9%) | 13.7% (4.9-36.8%) | 4.3% (2.0-23.5%) |
| 1.5 | 8.5% (5.3-23.5%) | 6.3% (2.5-15.6%) | 1.6% (0.8-7.1%) |
| 2.0 | 5.3% (3.7-13.3%) | 2.5% (1.2-5.2%) | 0.5% (0.3-1.6%) |
| 3.0 | 3.2% (2.5-6.3%) | 0.9% (0.5-1.5%) | 0.1% (0.1-0.3%) |

Read the brackets before the median. Each parent's weight is one draw from a
power law, so the busiest parent is whichever drew highest, and up to `s = 1.5`
the seed moves it by a factor of about five over a hundred parents, and up to
twelve over ten thousand. An exponent picked from this
table sets where the maximum usually lands. Only a cap sets where it cannot go.

## One-to-one

A `OneToOneField` is a fan-out whose partition never gives a parent two rows.
The direct spelling is a cap of one, which holds whatever the sizes weigh:

```python
# over a Table(User, rows=100): childless=0.3 leaves about seventy that can hold one
Table(Profile, rows=50, user=FanOut(Zipf(), childless=0.3, max_children=1), headline=Constant("hi"))
```

The skew then decides *which* parents have a row rather than how many rows a
parent has, and a declaration with more rows than the parents can hold one each
is refused with the arithmetic. The other spelling is a flat distribution over
at least as many parents as this table has rows:

```python
# over a Table(User, rows=50) or more
Table(Profile, rows=50, user=FanOut(Constant(1)), headline=Constant("hi"))
```

`Constant(1)` rather than `Uniform(1, 1)`, which is refused: an inclusive range
of one value is a range that says nothing, and a distribution asked for
variation it cannot supply is more likely a typo than an intention.

Without the cap, anything skewed is refused here, and the refusal is not
conservative. A skew exists to give some parent several children and a
one-to-one permits none, so `FanOut(Zipf())` on a unique column does not merely
usually fail -- measured at fifty rows over a hundred parents, it loaded **zero
times in twenty**. `childless=` asks for parents with no row at all, under the
cap; beside `Constant(1)` it is refused too, because a childless parent's rows
go to the others.

## Nullable keys

`null=0.25` leaves a quarter of the children with a `NULL` foreign key. Only
meaningful on a nullable column, and worth declaring because `null_frac` is
planner-visible — an optional foreign key that is never null is its own kind of
unrealistic.

It thins the partition uniformly *after* it is computed, so the size distribution
describes the pre-null spread.

## Reading the fan-out back

Declaring a skew is only half of it. The reason to declare one is to write an
assertion about the head or the tail, and that needs to know *which* parent is
the head — which, without help, means a `GROUP BY` over the child table before
the measurement has started.

`fan_out_sizes` answers it from the declaration instead:

```python
from django_data_shape import fan_out_sizes

counts = fan_out_sizes(shape, Order, "company")

whale, orders = counts.ranked()[0]  # the head
quiet = counts.ranked()[-5:]  # the tail
nobody = counts.childless()  # the parents with no children at all
assert counts[whale] == orders  # and it is an ordinary mapping
```

It costs one `SELECT` over the **parent** table. That is the asymmetry worth
having: fifty thousand parents against two million children, and an aggregate
would have to read the children. The sizes are drawn again, so a distribution that
queries the database [is refused here too](derivations.md#your-code-may-not-call-the-database).

This is what the partition representation is for. A fan-out is not "pick a
parent per child" but "parent `T` owns child rows `[start, end)`", and a
partition can be inverted where a draw cannot.

### It works on a cached build

`template_database` builds once and every later run *clones*, generating nothing
at all — so anything remembered from a build would simply not be there. Nothing
is remembered. The partition is a pure function of the declaration, the seed and
the parent's primary keys, so it is recomputed through the same code the build
runs. The clone holds the parents, the declaration holds the rest, and the
template cache keys on this package's version, so a database built by a release
that drew differently is never the one being read.

The one thing recomputation needs is that the parent table still holds the
parents the children were spread across. Where the parent is declared in the
same shape — which every cacheable shape built from empty is, since that
template starts as a freshly migrated database with no parent rows to draw on —
that is checked, and a mismatch raises `WorldChanged` rather than returning a
plausible partition of a world nobody built:

```text
Company holds 41 rows and this shape declares 40, so the fan-out for
Session.company would be spread over parents the children were never spread
across.
```

Where the parents came from the ORM instead, or from rows a template's migrated
`base` already held, there is nothing to check against and nothing is claimed:
the answer describes the parents that are there. Ask
before the test starts making more.

### The sizes are not ordered on the parent key

**"The whales are the low ids" is false**, and so is the reverse. A parent's size
is drawn from a stream keyed on its position in the parent table, so the large
groups are scattered through the key range rather than gathered at either end.
`ranked()` is a real reordering of the keys, not the keys read forwards or
backwards.

That is deliberate and it is not going to change. Ordering the sizes on the key
would put a correlation between a parent's id and its number of children into
the child table — and a correlated foreign key is planner-visible, so it would
be this package manufacturing exactly the flattering, unreal shape it exists to
remove. Whichever end you reach for, reach for it through `ranked()` or
`childless()` rather than through `id=1`.

### With a null share the counts are the partition

`null=` thins the partition per row *after* it is computed, so under one of those
the counts are the partition and the rows pointing at each parent are fewer —
uniformly in expectation, not exactly. `counts.null_share` is the share it was
thinned by, and it is `0.0` whenever these numbers are row counts. The ranking is
unaffected either way, which is what the head and the tail are read for.

## Many-to-many, and the second key of an edge table

Two fan-outs on one through table are refused, and the reason is the reason a
pairing exists: a fan-out is a partition computed from the row index alone, so
two of them partition the same rows without either seeing the other. Nothing
enumerates the pairs, and whether two rows collide is a matter of the seed.

`Paired` is the half that looks:

```python
Table(
    Membership,
    rows=50_000,
    company=FanOut(Zipf()),
    person=Paired("company", Zipf()),
    role=Constant("member"),
)
```

`company` partitions the rows as any fan-out does — that is the **declared**
degree distribution, and it is exact. Within each of its groups, `person` takes
that many **distinct** partners, so a duplicate pair is impossible by
construction rather than removed afterwards. The edge count is therefore exactly
`rows`: nothing is deduplicated, and the build never reports an achieved count
against a requested one.

### `parents=` — and why two edge tables need it

Two through tables over the same partner model choose independently, because
every mechanism here computes a column from the row index and nothing else. So
they overlap by construction, and any rule of the form *these two relationships
must not overlap* is unsatisfiable however the shape is written:

```python
# A reviewer must not be an author of what they review.
Table(Authorship, rows=900, submission=FanOut(Zipf()), person=Paired("submission", Zipf()))
Table(Assignment, rows=1100, submission=FanOut(Zipf()), reviewer=Paired("submission", Zipf()))
```

Declared as an [invariant](invariants.md), that rule correctly fires and rolls
the build back — with nothing you can change to satisfy it. The family is
larger than it looks: reviewer-is-not-author, approver-is-not-requester,
auditor-is-not-audited. It is every separation-of-duties constraint there is.

`parents=` narrows an edge to a subset of the partner table, so the two sides
can be made disjoint:

```python
board = list(Person.objects.filter(is_reviewer=True).values_list("id", flat=True))
authors = list(Person.objects.exclude(is_reviewer=True).values_list("id", flat=True))

Table(
    Authorship,
    rows=900,
    submission=FanOut(Zipf()),
    person=Paired("submission", Zipf(), parents=authors),
)
Table(
    Assignment,
    rows=1100,
    submission=FanOut(Zipf()),
    reviewer=Paired("submission", Zipf(), parents=board),
)
```

That is also how the domains themselves work: a venue keeps a reviewer board, an
organisation separates approvers from requesters. The declaration says what the
business already says.

It behaves exactly as [`FanOut(parents=)`](#narrowing-which-parents) does. Keys are
read through the database as a predicate rather than filtered afterwards, and a
named key matching no row is **refused** rather than quietly dropped — the
narrowing runs in the database, so a key that matches nothing is not an error
there: the edges that would have used it go to the other named partners, and
the world is built and quietly not the declared one.

Narrowing can make a declaration impossible that was fine over the whole
table, because what binds is the busiest group — see below.

### What binds is the busiest group, not the product

Every row of one group needs a different partner, so the constraint is
**`largest group ≤ partners`** — not `rows ≤ companies × people`, which is far
larger and would let impossible shapes through.

A heavy tail puts a large share of every edge on one group: `Zipf(1.2)` over
5,000 companies puts **21% of the edges on the top one**. So 50,000 edges over
20,000 people means one company needs 10,681 distinct people, and a declaration
that looks sparse against the product is still refused. It cannot be known until
the partition is resolved, so this is the one structural refusal that waits for
the build rather than firing at declaration time.

### The second side is derived, and approximate

Both marginals plus the edge count is over-determined — fixing all three is a
constraint satisfaction problem, and a CSP cannot stream into `COPY`. So the
edge count and one side's distribution are declared, and the other follows.

What follows *approximates* `weights` rather than reproducing it. Measured
against exact weighted sampling without replacement, over 200,000 edges:

| | exact sampling | what this builds |
| --- | --- | --- |
| busiest partner | 4,774 | 5,223 (1.09×) |
| 99th percentile | 37 | 48 |
| partners touched | 44,758 | 41,571 |

It concentrates somewhat more than exact sampling, consistently and boundedly.
The numbers are here rather than only in the code because a derived shape nobody
quotes is a shape nobody can check.

It is an approximation with **no tuning parameter**, which is the bar the
alternatives failed: choosing partners one at a time and rejecting duplicates
costs 245 probes per row on that world, and the usual fix — sampling the ones to
leave out when a group wants more than half — is ten times faster and *a
different sampling rule*, so a group one row over the halfway mark would get a
materially different membership from one row under. A cliff at an arbitrary size
that no declaration mentions is not something this package will build.

## Trees — a key to the table's own rows

An org unit's parent unit, a comment's reply-to, a category's parent category:
a foreign key to the model's own table. A `FanOut` cannot fill one, because it
reads its parent's keys out of a table that is still empty while this one loads.
A `Tree` reads nothing:

```python
from django_data_shape import Constant, Shape, Table, Tree, Zipf

Shape(
    Table(Category, rows=50_000, name=Constant("c"), parent=Tree(roots=0.05, sizes=Zipf())),
)
```

**Each row's parent is an earlier row, so the tree is acyclic by construction.**
This package owns the keys (see [Keys](keys.md)), so a parent's key is the key
the table's own strategy gives an earlier row index, and following parents
strictly descends until it reaches a root. Nothing is checked afterwards,
because nothing can go wrong.

`roots` is the share of rows with no parent, so the column has to be nullable.
The count is exact, `ceil(rows * roots)`, spread evenly through the table, and
the first row is always one of them because there is no earlier row for it to
point at. That is also why `roots=0` is refused rather than read as one root.

`sizes` weighs how many children each row gets, as it does on a `FanOut`, and
**the weight is keyed on the row's position rather than ordered by it**, so the
largest families sit wherever their draws fell. Each child takes as its parent
an earlier row that still has room, picked in proportion to the room it has
left.

**The figures below hold for the table and field each one names.** Draw streams
are keyed on the table and field name, so the same declaration on another column
is a different tree, and a range here describes a shape rather than a bound on
yours. The names are this package's own test models.

The obvious construction is to have each child pick an earlier row by weight.
It makes the first rows the whales simply because every later row could pick
them. Measured on 5,000 rows of `testapp_referred.referrer` with
`Tree(roots=0.05, sizes=Zipf())` over seeds 0 to 7, that construction puts 28%
to 48% of the children under the first tenth of the keys; a `Tree` puts 10% to
23% there, against a fair share of 10%. The spread is a single `Zipf` whale,
which can hold a fifth of the table.

What remains is the rule's own price. A row near the end has few rows after it
to be its children, so the last rows are leaves whatever they weigh. A child
that finds no earlier row with room left goes to an earlier row by weight
alone. Measured at 200,000 rows of `testapp_category.parent` with
`Tree(roots=0.05, sizes=Zipf())` over seeds 0 to 15:

- the first tenth of the keys holds 10% to 35% of the children, and in 15 of the
  16 seeds no more than 15%; the last tenth holds 2% to 10%;
- the Spearman correlation between a row's key and its number of children is
  -0.19 to -0.01;
- 0.5% to 17.8% of the children found no room and went by weight alone, with a
  median of 3.2%.

**`pg_stats.correlation` on the column comes out high, above 0.7.** (That is the
bound the test holds, on 5,000 rows of `testapp_referred.referrer` with `Zipf()`
at roots 0.05 and seed 1.)
Every parent is an earlier row, so the column can only climb as the table goes
on. That is also what a production tree looks like, because a row is inserted
after the row it hangs from. It is the honest value here, not the clustered
layout a fan-out's `placement="grouped"` manufactures, and a `Tree` has no
`placement` of its own for that reason.

**The sizes decide how far a family spreads and how deep the tree goes.** A
heavy row keeps room for a long time, so its children spread far through the
rows after it; a row with room for one child usually gives it to a row soon
after. Measured on `testapp_category.parent` with `roots=0.05`, each cell the
lowest and highest over seeds 0 to 15 (a root is at depth 0):

| `sizes` | rows | median rows from parent to child | deepest row | mean depth |
| --- | --- | --- | --- | --- |
| `Zipf()` | 20,000 | 93 to 1,872.5 | 22 to 72 | 8.9 to 30.3 |
| `Zipf()` | 200,000 | 77 to 14,150 | 31 to 95 | 9.3 to 22.8 |
| `Uniform(1, 3)` | 20,000 | 6 to 14 | 119 to 198 | 18.2 to 20.1 |
| `Uniform(1, 3)` | 200,000 | 13 to 35 | 160 to 224 | 18.4 to 19.4 |

A heavy tail is a different tree for every seed: one whale decides how far the
families spread, so the `Zipf()` rows span more than an order of magnitude where
`Uniform(1, 3)` barely moves. The name moves it too: the 20,000-row `Zipf()` row
is 64 to 2,255, 23 to 65 and 5.3 to 22.7 on `testapp_referred.referrer`, and 74
to 1,618, 24 to 65 and 4.9 to 32.2 on `testapp_folder.parent`.

Flat sizes give every row about one child, which is long chains. That is what
they declare, and a heavy tail is what most trees have.

**Sizes of one value give no row two children**, whatever the seed or the table's
name, and that is what fills a nullable unique self-key, however it is spelled:
`unique=True`, a `OneToOneField`, a `UniqueConstraint` on the column alone, or
`unique_together` on it alone. It is `FanOut(max_children=1)` for a key to the
table's own rows:

```python
# models.py
class Link(models.Model):
    previous = models.OneToOneField("self", null=True, on_delete=models.SET_NULL)


Shape(Table(Link, rows=50_000, previous=Tree(roots=0.05, sizes=Constant(1))))
```

Each root's NULL is its own group in the unique index, so the roots do not collide
either. Under `nulls_distinct=False` two roots do, so what is accepted there is one
root, with `roots` at most `1 / (rows + 1)`, and sizes of one value. `1 / rows` is two
roots at some row counts, 11 and 13 among them, because a share is read through its
decimal spelling and `repr(1 / 11)` is a hair above the fraction.
`shape_from_factory` writes the flat tree for a unique self-key where each NULL is its
own group, and names the one-root tree in a finding under `nulls_distinct=False`. A
uniqueness over that key together with a column it draws gets a finding where its NULLs
are one value as well, since the roots are one group and the flat tree keeps none of it.

A `Tree` has no `childless`, `null` or `max_children` either, and no depth of
its own. It needs no other table, so it adds
nothing to the load order. In `COPY`, every parent is written before its
children. On SQLite the rows are inserted in order, so every parent is already
in the table when its child arrives.

## Placement — where the children physically sit

`placement` decides the order children are written in, and it is not cosmetic.

| `placement` | `pg_stats.correlation` | What it is |
| --- | --- | --- |
| `arrival` *(default)* | below 0.3 | children interleaved, the way rows really arrive |
| `grouped` | above 0.9 | children contiguous per parent |

Same rows, same per-parent counts, different plan. On a clustered table Postgres
costs an index scan over the foreign key an order of magnitude cheaper, and picks
it where it would not otherwise.

The default is `arrival` because the obvious fixture loop —
`for c in companies: for _ in range(n): Order(company=c)` — produces the
*clustered* layout, which no production table has. A test database can be
unrealistic in the flattering direction, and that loop is.

## Load order

Tables load parents-first, whatever order they are declared in. Not because the
database insists — Django creates every PostgreSQL foreign key
`DEFERRABLE INITIALLY DEFERRED`, so the checks fire at commit and any order would
satisfy them — but because a fan-out reads the parent's keys, and a table with no
rows yet has none.

Two tables that fan out over each other are refused by name: one of them has to
load first, and a cycle means neither can. That refusal happens when the `Shape`
is constructed rather than when the build starts, because which table can be
filled first is decided by the declarations and needs no connection to answer.

## What is refused

- A relation declared with a **value distribution** rather than a `FanOut`. It
  would emit keys drawn from nothing, pointing at rows that may not exist.
- A `FanOut` on a column that is **not** a relation, which has nothing to fan out
  over.
- A `FanOut` whose `max_children=` cannot hold its rows: more rows than the cap
  times the parents with a weight. A childless parent holds none, so it does
  not count toward the ceiling.
- A `FanOut` whose sizes draw a **negative or non-finite** number, or finite
  numbers whose sum is too large for a float. A size weighs a parent's share of
  the rows; `childless=` is how a parent with none is asked for.
- A **self-referential** `FanOut`. It would read keys from a table still empty at
  load time. The refusal names the `Tree` that fills the column instead.
- A `Tree` on a key to **another** table, where its parents would be keys that
  table never had; on a column that **cannot be null**, since its first row is
  always a root; and on a **unique** column, which takes one child per parent,
  unless the tree gives no row two children. The refusal names the flat `Tree`.
- Anything read **across** a `Tree`, or decided per **family** of one. The
  parent is a row of the same table generated in the same pass, and a family is
  not a range of rows the way a fan-out's group is.
- A `Tree` under a **uniqueness** with nothing beside it but per-row draws, as
  in names unique among siblings: a drawn value cannot see its siblings, so two
  of them sharing one is a matter of the seed. A column that is `Distinct` in
  every row, such as `Sequential`, keeps the constraint, and so does a tree with
  sizes of one value, such as `Constant(1)`, which gives no row two children. A
  `Tree` alone under a `UniqueConstraint` is decided as a unique column is, and
  under `nulls_distinct=False` it also needs one root, since two roots then collide.
- A `Tree` under a uniqueness beside a **`FanOut` or a second `Tree`**. Each column
  is computed from the row index without seeing the other, so two rows sharing a
  combination is a matter of the seed. A `Distinct` column keeps the constraint,
  and so do a fan-out that gives no parent two rows (`max_children=1`) and a tree
  that gives no row two children, either from sizes of one value or because at
  most one row has a parent; a `Projection` with `columns=` and `sql=` fills a
  table whose rows have to be a particular set, and a tree left out loads NULL.
- A `Tree` in a **conditional** uniqueness, when a row can land inside the
  condition. `PerParent` is refused over a tree, so what keeps it is a column that
  stays outside the condition, a `Distinct` column in the constraint, a tree that
  gives no row two children, or a `Projection`. Beside a `FanOut`, `PerParent` over
  that fan-out is the remedy, and a fan-out that gives no parent two rows
  (`max_children=1`) keeps it on its own. A tree's exemption needs each root's NULL to
  be its own group, so under `nulls_distinct=False` it also needs one root, which is
  one NULL.
- A required relation **left undeclared**, which would fail the load on a
  not-null violation rather than at declaration time. The message names the
  column and the fan-out that fills it: forgetting one foreign key is the
  commonest mistake there is, so it is the first thing many readers ever see
  this package say.
- A model using **multi-table inheritance**. One of its rows is two rows, in two
  tables, sharing a key — and this package fills one table per declaration and
  assigns that table's keys itself, so it can write either half and has nothing
  to pair them with. Declaring the two separately does not help: the child's
  primary key is a foreign key to the parent, and a fan-out is a partition
  rather than the bijection that would need to be. `_meta.concrete_fields` spans
  both tables while `db_table` names one, so this used to be accepted and then
  raise a bare `KeyError` from inside the loader. A proxy model is not this case
  and is fine: it adds no column and no table, so a shape naming one is a shape
  about the table it proxies.
