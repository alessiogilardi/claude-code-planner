---
name: write-plan
description: >
  Use when the user wants to write the implementation plan, extract a plan
  from spec NNNN, plan the implementation of a feature, turn a spec into an
  executable task breakdown, or generate the next phase of an existing plan.
  Extracts a detailed, traceable implementation plan from a spec that is in
  status ready (or in-progress, for later phases and regenerations) — the
  spec is the sole source of truth for behavior and structure; the plan is a
  derived, disposable artifact that adds only bounded, recorded
  implementation-level design (naming, signatures, task decomposition).
  Refuses extraction if the spec is in any other status or has blocking open
  questions, naming exactly what blocks it.
  Produces or regenerates a plan at plans/NNNN-<slug>-plan.md in the target
  repository. Does not discuss requirements or scope tradeoffs — that belongs
  in the spec, not here.
---

# Write Plan

Extract an implementation plan from a `ready` (or `in-progress`) spec. The
spec is the sole source of truth for **what** must happen and for every
structural choice
(module boundaries, dependencies, data model). But a spec deliberately stops
at observable behavior — bridging from there to executable tasks requires
implementation-level design, and pretending otherwise only hides those
decisions. This skill owns that design, within the hard limits below, and
records every decision it makes. Anything beyond those limits is a spec gap:
the fix is amending the spec — never improvising, inferring, or "filling the
gap sensibly" inside the plan.

## Design authority — what this skill may and may not decide

**The discriminating test:** if two reasonable resolutions of a decision
would pass a *different* set of acceptance tests, it is behavior — spec
territory, stop and report. If they would pass the *same* tests, it is plan
territory: decide it, and record it as a `PD-n` entry in the plan's
**Design Decisions** section.

**The plan MAY decide**, provided each decision is (a) consistent with every
FR acceptance criterion and AD, (b) anchored in a verified repo convention
or an explicit spec statement, and (c) recorded as a `PD-n` entry:

- Names and placement of new classes, functions, files, and tests —
  following conventions verified in the research pass.
- Exact signatures and types, where the spec constrains behavior but not
  shape.
- Decomposition into commit-sized tasks, their ordering and dependencies.
- Choice of insertion points among existing call sites.

**The plan MUST NOT decide** — each of these is a spec defect; stop and
report it, do not plan around it:

- Anything that changes, adds, or weakens observable behavior or an
  acceptance criterion.
- Module boundaries, dependency direction, or any structural choice that has
  no backing AD.
- Adding, removing, or upgrading an external dependency.
- Data-model or schema shape (entities, fields, constraints, migrations).
- The answer to an Open Question, even a non-blocking one — deferring it is
  fine, resolving it is not.

An unrecorded plan-level decision is a defect of the same severity as an
ambiguous task description: it makes the plan lie about where its content
came from.

## 1. Entry gate

Locate the referenced spec (by id or slug) in `specs/`. Refuse extraction,
naming exactly which condition fails, unless **all** hold:

- The spec file exists.
- Its **Status** is `ready` or `in-progress` (not `draft`, `implemented`, or
  `superseded`). `ready` means first extraction; `in-progress` means a later
  phase, or a regeneration while implementation is underway.
- It has **zero blocking** open questions (`- [ ] **blocking**` entries in
  `Open Questions`).

Non-blocking open questions do not block extraction, but every one of them
must be copied into the plan's **Risks** section — they are not resolved,
just deferred.

If refusing, list precisely: the failing condition, and — if it's open
questions — which ones, quoted, are blocking.

## 2. Scope selection

One spec may yield several plans (phased extraction). Ask the user which
FR-ids this plan covers; default to all FRs in the spec if the user doesn't
narrow it. Record the choice in the plan's **Scope** field. Any FR excluded
from scope must appear in the **Traceability** table as `unplanned`, with a
one-line reason (e.g. "deferred to next plan").

## 3. Research pass — read-only, before writing anything

Before drafting a single task, verify against the current repository every
file path, symbol, class, function signature, and API the plan is about to
reference. A plan pointing at a function that no longer exists is exactly
how an implementer commits errors it can't recover from on its own.

- Re-verify the spec's **Feasibility Evidence** from its anchors, don't just
  trust it: `git diff <anchor-hash>..HEAD -- <path>` per reference. An
  unchanged file carries forward without re-reading; a changed file gets
  re-verified for real.
- Note actual signatures, actual file locations, actual existing tests.
- **Reconcile on regeneration.** If a plan for this spec/phase already
  exists, check each candidate task's failing-test spec against the repo
  before re-emitting it: when the test already exists and passes, that work
  is done — record its FR in **Traceability** as
  `already satisfied (verified YYYY-MM-DD @ <short-hash>)` instead of
  planning it again. Only the remaining work becomes tasks.
- If evidence has drifted, triage before stopping:
  - **Mechanical drift** (moved file, renamed symbol, shifted line — no
    acceptance criterion, AD rationale, or constraint affected): report it so
    the spec's references get refreshed in place — a Changelog-only
    amendment, no status change — then continue extraction against the
    refreshed spec.
  - **Semantic drift** (behavior or structure changed under a decision or
    requirement): stop and report — that is a spec defect the discussion
    must resolve, not something to patch around in the plan.

## 4. Extraction

Fill `templates/plan-template.md` exactly — do not add, drop, or reorder its
sections. Per task:

- `id` (`T-1`, `T-2`, ...), **Implements** (one or more `FR-x`, or an `AD-z`
  for infra-only tasks), **Type** (`feature | refactor | infra`), exhaustive
  **Files** touched (creating vs. modifying), **Depends on**.
- **Change description** precise enough that the implementer never makes a
  design decision: exact class/function names, signatures, call sites, error
  behavior. "Add validation" is a defect; "raise `ConfigurationError` when
  `x` is `None`" is not.
- **Failing-test spec** derived directly from the FR's Given/When/Then
  acceptance criteria: test path::name, arrange/act/assert in words, and
  what's missing today that makes it fail. `refactor` tasks use
  characterization tests to pin current behavior instead of a new failing
  test; `infra` tasks need a verification command instead.
- **Out of scope for this task** — name the adjacent thing an eager
  implementer would be tempted to also touch, and forbid it.

Wherever the spec constrains behavior but not shape — a name, a signature, a
decomposition or ordering choice — decide it under the design authority
above and record it in **Design Decisions**: one `PD-n` entry per decision,
with what constrains it (`FR-x`/`AD-y`, or a repo convention with a
`path:line` verified in the research pass). If the plan genuinely required
no such decision, write `None.` — never delete the section.

Write for an implementer that **stops on any ambiguity** rather than
guessing. If a sentence in your own draft could be read two ways, that's a
defect — fix it before moving on, don't leave it for the validator to catch.

## 5. Definition of Done

Mostly generated, not authored: one checklist item per acceptance criterion
of every covered FR, plus the project-standard items already stubbed in the
template (tests pass, lint/type checks, no files touched outside the
per-task lists).

## 6. Validation gate — must pass before declaring done

Run:

```
uv run --no-project python "${CLAUDE_PLUGIN_ROOT}/skills/write-plan/scripts/validate_plan.py" <plan-file> <spec-file>
```

Fix every reported error; treat warnings as worth a second look but not
necessarily blocking (e.g. a "file does not exist" warning is expected for
files a `feature` task creates).

Then do an adversarial self-review pass: for every task, ask "what would a
lazy or literal-minded implementer do wrong here?" Wherever the honest answer
is "plausibly something," tighten the wording until it isn't.

## 7. Output

Artifact directories default to `specs/` and `plans/`; if the target repo's
CLAUDE.md claude-planner block declares different paths in its config line,
use those instead.

Write to `plans/NNNN-<slug>-plan.md`, where `NNNN` matches the source spec's
id and `<slug>` matches the plan's scope (reuse the spec's slug for a
full-scope plan; append a phase hint for partial scope, e.g.
`0001-user-auth-phase1-plan.md`).

Plans are disposable: if a plan for this spec/phase already exists,
regenerate it wholesale (reconciling already-satisfied FRs — see the
research pass). Never hand-edit an existing plan to work around a spec that
has since changed — re-run extraction from the current spec instead.

If this is the first plan extracted from this spec (its status is still
`ready`), suggest the user flip the spec to `in-progress` — never write it
yourself.

Once the plan passes the validation gate, you may note that it is ready to
be implemented following the target project's implementation instructions —
the target repository decides the method; never name a specific tool, agent,
or pipeline. A hint, not a handoff: never start the implementation yourself.
