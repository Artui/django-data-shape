# API reference

::: django_data_shape.declaration.shape.Shape

::: django_data_shape.declaration.table.Table

::: django_data_shape.relations.fan_out.FanOut

::: django_data_shape.relations.paired.Paired

::: django_data_shape.relations.tree.Tree

::: django_data_shape.relations.fan_out_sizes.fan_out_sizes

::: django_data_shape.types.children_per_parent.ChildrenPerParent

::: django_data_shape.declaration.projection.Projection

::: django_data_shape.loading.build.build

::: django_data_shape.types.build_result.BuildResult

::: django_data_shape.types.table_result.TableResult

## Invariants

::: django_data_shape.derivations.per_parent.PerParent

::: django_data_shape.invariants.invariant.Invariant

::: django_data_shape.invariants.check_invariants.check_invariants

::: django_data_shape.declaration.check_constraints.check_constraints

## Statistics and reuse

::: django_data_shape.loading.apply_statistics_targets.apply_statistics_targets

::: django_data_shape.databases.shape_digest.shape_digest

::: django_data_shape.types.canonical.Canonical

::: django_data_shape.databases.template_database.template_database

::: django_data_shape.databases.derive_template.derive_template

::: django_data_shape.databases.clone_database.clone_database

::: django_data_shape.databases.drop_database.drop_database

::: django_data_shape.backends.require_clone_strategy.require_clone_strategy

## The pytest surface

::: django_data_shape.fixtures.shape_fixture.shape_fixture

::: django_data_shape.fixtures.template_fixture.template_fixture

::: django_data_shape.fixtures.scale_fixture.scale_fixture

::: django_data_shape.fixtures.skip_unless_postgres.skip_unless_postgres

::: django_data_shape.scaling.scale_protocol.ScaleProtocol

::: django_data_shape.scaling.scaled_world.scaled_world

::: django_data_shape.scaling.scaled_shape.scaled_shape

::: django_data_shape.declaration.shape_from_factory.shape_from_factory

## Derivations

::: django_data_shape.derivations.derivation.Derivation

::: django_data_shape.derivations.scope.Scope

::: django_data_shape.derivations.derived.Derived

::: django_data_shape.derivations.after.After

::: django_data_shape.derivations.given.Given

::: django_data_shape.derivations.aligned.Aligned

::: django_data_shape.derivations.product.Product

::: django_data_shape.derivations.offset.Offset

::: django_data_shape.derivations.copied.Copied

## Keys

::: django_data_shape.keys.key_strategy.KeyStrategy

::: django_data_shape.keys.sequential_keys.SequentialKeys

::: django_data_shape.keys.uuid_keys.UuidKeys

::: django_data_shape.keys.md5_keys.Md5Keys

::: django_data_shape.keys.key_function.KeyFunction

::: django_data_shape.keys.sql_keys.SqlKeys

::: django_data_shape.declaration.sql_value.SqlValue

::: django_data_shape.keys.disjoint.Disjoint

## Distributions

::: django_data_shape.distributions.distribution.Distribution

::: django_data_shape.distributions.bounded.Bounded

::: django_data_shape.distributions.categorical.Categorical

::: django_data_shape.distributions.ascending.Ascending

::: django_data_shape.distributions.distinct.Distinct

::: django_data_shape.distributions.skew.Skew

::: django_data_shape.distributions.uniform.Uniform

::: django_data_shape.distributions.sequential.Sequential

::: django_data_shape.distributions.zipf.Zipf

::: django_data_shape.distributions.constant.Constant

## Errors

::: django_data_shape.declaration.invalid_shape.InvalidShape

::: django_data_shape.backends.unsupported_backend.UnsupportedBackend

::: django_data_shape.derivations.derivation_queried_database.DerivationQueriedDatabase

::: django_data_shape.loading.shape_not_empty.ShapeNotEmpty

::: django_data_shape.scaling.shape_referenced.ShapeReferenced

::: django_data_shape.databases.unhashable_shape.UnhashableShape

::: django_data_shape.databases.unusable_base.UnusableBase

::: django_data_shape.databases.step_failed.StepFailed

::: django_data_shape.invariants.invariant_violated.InvariantViolated

::: django_data_shape.relations.world_changed.WorldChanged
