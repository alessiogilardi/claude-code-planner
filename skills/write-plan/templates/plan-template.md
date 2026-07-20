<!--
PLAN — derived artifact, disposable after implementation and deletable after
/close-plan. Extracted from a spec that is in status "ready"; never edited to diverge
from the spec (amend the spec, re-extract).
The spec fixes behavior and structure; every decision this plan makes on its own
(naming, signatures, decomposition) is confined to and recorded in Design Decisions.
Written for an implementer that STOPS ON ANY AMBIGUITY — whichever implementer the
target project's implementation instructions designate: every task must be executable
without guessing.
If a sentence could be read two ways, it is a defect in this document.
-->

# Plan: {{title}}

| | |
|---|---|
| **Source spec** | {{specs/NNNN-slug.md}} |
| **Spec status/date at extraction** | {{ready, YYYY-MM-DD}} <!-- if the spec changes after this date, the plan is stale --> |
| **Scope** | {{full spec / subset: FR-x, FR-y — see Traceability}} |

## Context

<!-- Just enough for the implementer to orient: what exists today, what this plan
     changes, pointers to the key modules. No motivation prose — that lives in the spec. -->

{{2-5 lines + key file pointers}}

## Non-Goals

<!-- Copied/derived from the spec's Non-Goals plus anything excluded by partial
     extraction. The implementer must not touch these even if "obvious". -->

- {{non-goal}}

## Design Decisions

<!-- The implementation-level decisions this plan makes that the spec deliberately does
     not carry: naming, exact signatures, task decomposition/ordering, test placement.
     Bounded authority — every entry must pass the test: two reasonable alternatives
     would pass the SAME acceptance tests (behavior-neutral), and the choice is anchored
     to what constrains it (an FR/AD id, or a repo convention with a verified path:line).
     A decision that fails that test belongs in the spec, not here — stop and report it.
     If the plan required no such decision, write "None." — do not delete the section. -->

### PD-1: {{decision statement}}
- **Constrained by:** {{FR-x / AD-y / convention — `path/to/file.py:123` (verified YYYY-MM-DD @ short-hash)}}
- **Alternatives:** {{option considered — why this one won | none material}}

## Tasks

<!-- Ordered. Each task is one commit-sized unit of work. Rules:
     - implements: at least one FR id (infra tasks may reference an AD instead).
     - type toggles mandatory sections:
         feature  → failing-test spec REQUIRED (new failing test before implementation)
         refactor → characterization tests REQUIRED (pin current behavior first);
                    no new failing test needed
         infra    → verification command REQUIRED (how to prove it works)
     - Files listed are exhaustive: touching a file not listed means the plan is wrong —
       stop and report, do not improvise. -->

### T-1: {{task title}}

- **Implements:** {{FR-x[, FR-y] | AD-z}}
- **Type:** {{feature | refactor | infra}}
- **Depends on:** {{T-n | none}}
- **Files:**
  - `{{path/to/file.py}}` — {{create | modify}}
  - `{{tests/path/test_file.py}}` — {{create | modify}}

**Change description:**

<!-- Precise enough to leave zero decisions to the implementer: names of classes,
     functions and their signatures, where they live, what they call, error behavior.
     "Add validation" is a defect; "raise ConfigurationError when X is None" is not. -->

{{exact change, with signatures}}

**Failing test spec:**

<!-- Derived directly from the FR's Given/When/Then acceptance criteria. -->

- **Test:** `{{tests/path/test_file.py::test_name}}`
- **Arrange:** {{setup in words}}
- **Act:** {{the action}}
- **Assert:** {{the observable outcome}}
- **Why it fails now:** {{what is missing today that makes this test red}}

**Out of scope for this task:** {{what an eager implementer might be tempted to also do — don't}}

### T-2: {{task title}}

{{...same structure...}}

## Risks

<!-- Known hazards the implementer should watch for, each with its mitigation or
     early-warning signal. -->

- {{risk}} — {{mitigation / signal}}

## Definition of Done

<!-- The implementer runs this checklist BEFORE returning the result. All boxes or
     it is not done. -->

- [ ] All acceptance criteria of {{FR-x, FR-y, ...}} verified by passing tests
- [ ] Every task's test spec implemented and green; full test suite passes
- [ ] No files touched outside the per-task Files lists (standard ancillary files excepted — see close-plan)
- [ ] Type hints on all new/modified signatures; docstrings in English (Google style)
- [ ] {{project-standard items: lint/format command, build command, ...}}
- [ ] Plan followed without ambiguity — any deviation was reported, not improvised

## Traceability

<!-- Bidirectional check: every in-scope FR is covered by at least one task; every task
     maps to an FR (or AD). FRs intentionally left out of this plan are listed as
     unplanned with a reason — they are not forgotten, they are deferred. On
     regeneration after partial implementation, FRs whose acceptance tests already
     exist and pass are marked `already satisfied` with a verification stamp — they
     need no new task. -->

| FR | Tasks | Status |
|---|---|---|
| FR-1 | T-1, T-3 | planned |
| FR-2 | T-2 | planned |
| FR-3 | — | unplanned: {{reason / deferred to next plan}} |
| FR-4 | — | already satisfied (verified {{YYYY-MM-DD}} @ {{short-hash}}) |
