---
name: write-plan
description: >
  Use when the user wants to write the implementation plan, extract a plan
  from spec NNNN, plan the implementation of a feature, turn a spec into an
  executable task breakdown, or generate the next phase of an existing plan.
  Mechanically extracts a detailed, traceable implementation plan from a spec
  that is in status ready — the spec is the sole source of truth, and the
  plan is a derived, disposable artifact. Refuses extraction if the spec is
  not ready or has blocking open questions, naming exactly what blocks it.
  Produces or regenerates a plan at plans/NNNN-<slug>-plan.md in the target
  repository. Does not discuss requirements or scope tradeoffs — that belongs
  in the spec, not here.
---

# Write Plan

Extract an implementation plan from a `ready` spec. This is **mechanical
extraction, not design work**: every decision the plan needs must already be
answered in the spec. If it isn't, the fix is amending the spec — never
improvising, inferring, or "filling the gap sensibly" inside the plan.

## 1. Entry gate

Locate the referenced spec (by id or slug) in `specs/`. Refuse extraction,
naming exactly which condition fails, unless **all** hold:

- The spec file exists.
- Its **Status** is `ready` (not `draft`, `in-progress`, `implemented`, or
  `superseded`).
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

- Re-verify the spec's **Feasibility Evidence**, don't just trust it — code
  moves between spec sign-off and plan extraction.
- Note actual signatures, actual file locations, actual existing tests.
- If evidence has gone stale (moved file, renamed symbol, deleted module),
  stop and report it — that is a spec defect, not something to patch around
  in the plan.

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
python "${CLAUDE_PLUGIN_ROOT}/skills/write-plan/scripts/validate_plan.py" <plan-file> <spec-file>
```

Fix every reported error; treat warnings as worth a second look but not
necessarily blocking (e.g. a "file does not exist" warning is expected for
files a `feature` task creates).

Then do an adversarial self-review pass: for every task, ask "what would a
lazy or literal-minded implementer do wrong here?" Wherever the honest answer
is "plausibly something," tighten the wording until it isn't.

## 7. Output

Write to `plans/NNNN-<slug>-plan.md`, where `NNNN` matches the source spec's
id and `<slug>` matches the plan's scope (reuse the spec's slug for a
full-scope plan; append a phase hint for partial scope, e.g.
`0001-user-auth-phase1-plan.md`).

Plans are disposable: if a plan for this spec/phase already exists,
regenerate it wholesale. Never hand-edit an existing plan to work around a
spec that has since changed — re-run extraction from the current spec
instead.

Do not suggest next tools, commands, or skills — this skill only knows its
own input (a `ready` spec) and its own output (the plan file).
