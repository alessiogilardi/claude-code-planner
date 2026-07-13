# Data-modeling mode — evaluation lenses

Loaded when the discussion touches persistence, schemas, storage, or data
flow. Use this as a checklist while facilitating, acting as a data architect
— don't lecture the user with it, use it to sharpen your questions.

## Start from access patterns, not shapes

Before discussing entities and fields, force these questions first — a shape
chosen before the access pattern is known is usually wrong:

- **What reads this data, how often, and with what query shape?** Point
  lookup by id, range scan, full-text search, aggregation, join-heavy report?
  Ask for the actual query the feature needs, not an abstract description.
- **What writes this data, how often, and in what pattern?** Single-row
  writes, bulk imports, high-frequency small updates, append-only events?
- **What is the cardinality between the entities involved?** 1:1, 1:N, N:M —
  get the user to state it explicitly; "a user has orders" is not enough,
  ask whether an order can belong to more than one user (returns, shared
  carts, etc.).
- **What's the read:write ratio?** This decides whether normalization
  (optimize writes, avoid anomalies) or denormalization (optimize reads,
  accept duplication) is the right default for this specific entity, not for
  the system as a whole.

Only after these are answered does the shape (relational table, document,
key-value entry) become a real decision instead of a guess.

## Normalization vs deliberate denormalization

- Default to normalized unless a concrete, stated read pattern justifies
  denormalizing. "It might be faster" is not concrete — ask for the expected
  query volume or latency budget.
- If denormalizing, name explicitly: which fields get duplicated, what
  triggers a resync, and what happens on the write path when the resync
  fails (or "never" happens and the field is deliberately allowed to drift).
- Check the existing codebase for the project's actual pattern before
  proposing a new one — is there already a materialized view, cache table,
  or projection convention in use? Cite `path:line`.

## Key and index selection questions

- What is the natural key, if any? Does it exist even when the entity is
  incomplete or being created (ordering, auto-increment, UUID, ULID)?
- Is the primary access path by the primary key, or by some other field/
  combination? Every non-key access pattern named above needs an index
  decision — ask which fields it covers and whether it's selective enough to
  be worth the write-time cost.
- Composite key or surrogate key — ask what happens if a component of a
  composite key needs to change (renames, merges); a surrogate key sidesteps
  that but adds a join.
- Are there uniqueness constraints implied by the domain (e.g. "one active
  subscription per user") that must be enforced at the data layer rather
  than only in application code? Check whether the codebase already relies
  on app-level uniqueness checks that could race.

## Consistency and transaction boundaries

- What must be atomic together? Ask the user to name the invariant that
  must never be observed broken (e.g. "balance and ledger entry are written
  together or not at all").
- Does the change span multiple aggregates/tables/services? If so, is a
  single transaction actually available (same database, same connection), or
  does this need a saga/outbox/eventual-consistency approach? Check the
  actual persistence layer in the codebase before assuming a transaction is
  available.
- What is the acceptable staleness window if consistency is relaxed? Get a
  number or an explicit "doesn't matter here," not silence.

## Migration and backward-compatibility strategy

- Is this an additive change (new nullable column, new optional field) or a
  breaking one (rename, type change, removed field, new required field)?
  Breaking changes need an explicit multi-step migration plan (expand →
  migrate → contract); additive ones don't.
- What reads/writes the old shape during rollout — other services, cached
  data, in-flight messages? Ask specifically, don't assume a clean cutover.
- Is there existing data that needs backfilling? Ask for the volume — it
  determines whether a migration can run inline or needs a background job.
- Check the codebase for the project's existing migration convention (tool,
  naming, reversibility expectations) before proposing a new one.

## Relational vs document vs key-value fit — challenge, don't assume

- Challenge a document-store proposal if the data has strong relational
  integrity needs (many cross-entity constraints, frequent joins across the
  proposed document boundaries) — ask for the actual cross-references.
  Challenge a relational proposal if the shape is genuinely
  schema-per-tenant/heterogeneous and joins across it are rare.
- Challenge a key-value proposal if the access pattern includes anything
  beyond point lookup by the chosen key (range queries, secondary lookups,
  aggregation) — key-value stores make you pay for that on the write side
  via extra index structures the user should name explicitly.
- Always check what the codebase already uses for adjacent data before
  proposing a new storage technology — a new store is a bigger decision than
  a new table, and should be named as such, not slipped in as a shape
  detail.

## Data lifecycle

- **Retention** — does this data need to be kept forever, or is there a
  regulatory/business retention window? Ask explicitly; "we'll figure it out
  later" is an assumption to log, not a decision.
- **Growth** — what's the expected row/document count in a year? At what
  scale does the chosen shape or index strategy stop working? Ask for an
  order-of-magnitude estimate.
- **Archival/deletion** — is there a soft-delete convention already in the
  codebase (a status/flag column, a separate archive table)? Follow it
  instead of introducing a second convention; cite the existing one with
  `path:line`.
