<!--
SPEC — the contract. Durable, git-tracked, never deleted (superseded instead).
The user signs scope; the compiling skill asserts feasibility with codebase evidence.
Downstream plans are extracted from this document and reference FR ids: every
requirement must be individually testable and traceable.
Status lifecycle: draft → ready → in-progress → implemented → superseded.
Every status beyond draft is written by the user alone — skills only propose:
draft → ready at sign-off; ready → in-progress when the first plan is extracted;
in-progress → implemented once the Definition of Done is verified.
-->

# Spec {{NNNN}}: {{title}}

| | |
|---|---|
| **Id** | {{NNNN}} |
| **Status** | {{draft / ready / in-progress / implemented / superseded}} |
| **Date** | {{YYYY-MM-DD}} <!-- last substantive edit --> |
| **Discussion log** | {{specs/discussions/topic-slug.md}} |
| **Supersedes / superseded by** | {{spec id / —}} |

## Problem & Motivation

<!-- What hurts today and why it is worth solving now. Written for a reader with no
     context on the discussion. 1-3 paragraphs, no solution language here. -->

{{problem statement}}

## Functional Requirements

<!-- The heart of the contract. One FR per observable behavior. Each FR must be
     testable: if you cannot phrase acceptance criteria as Given/When/Then, the
     requirement is not ready to be in a spec. Number sequentially; never renumber —
     plans reference these ids. -->

### FR-1: {{requirement title}}

{{one-sentence statement of the required behavior}}

**Acceptance criteria:**
- Given {{precondition}}, when {{action}}, then {{observable outcome}}
- Given {{...}}, when {{...}}, then {{...}}

### FR-2: {{requirement title}}

{{...}}

**Acceptance criteria:**
- Given {{...}}, when {{...}}, then {{...}}

## Non-Goals

<!-- Explicitly out of scope. Every item here is a decision, not an omission —
     it prevents scope creep during planning and implementation. -->

- {{non-goal — why it is excluded}}

## Architectural Decisions

<!-- ADR-style. One entry per structural choice the implementation must honor.
     Each decision must be backed by an entry in Feasibility Evidence below. -->

### AD-1: {{decision statement}}
- **Rationale:** {{why}}
- **Rejected alternatives:** {{option — why rejected}}

## Data Model

<!-- OPTIONAL — include only when the change touches persistence, schemas, or data
     flow. Entities, fields, relationships, constraints, migration notes. Delete the
     section entirely if not applicable; do not leave it empty. -->

{{entities / schema / migration strategy}}

## Constraints

<!-- Hard boundaries the implementation must respect: performance budgets, backward
     compatibility, dependencies that must not be added, project conventions. -->

- {{constraint}}

## Feasibility Evidence

<!-- What makes this spec a contract rather than a wish list. Each architectural
     decision is annotated with verified codebase evidence supporting it. The anchor
     (short hash of HEAD at check time) makes re-verification cheap: diff from the
     anchor; an unchanged file carries forward, a changed one is re-read.
     Drift triage: MECHANICAL drift (moved file, renamed symbol, shifted line — no
     acceptance criterion, AD rationale, or constraint affected) is refreshed in place
     and recorded in the Changelog, status unchanged. SEMANTIC drift invalidates the
     sign-off and re-enters the gap gate. -->

- **AD-1** — supported by: `{{path/to/file.py:123}}` — {{what the code shows}} (verified {{YYYY-MM-DD}} @ {{short-hash}})

## Open Questions

<!-- Anything unresolved. BLOCKING questions prevent promotion to ready and prevent
     plan extraction. Non-blocking ones may be resolved during implementation. -->

- [ ] **{{blocking | non-blocking}}** — {{question}} — owner: {{user | investigation}}

## Sign-off

<!-- The contract seal. The user signs scope (the WHAT is agreed); the compiling skill
     asserts feasibility (the HOW is grounded in verified codebase evidence).
     Both lines must be filled before status may become ready — and only the user
     flips the status. -->

- **Scope approved by user:** {{name, YYYY-MM-DD | pending}}
- **Feasibility asserted:** {{by write-spec on YYYY-MM-DD, based on Feasibility Evidence above | pending}}
