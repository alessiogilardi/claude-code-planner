# Spec 0001: Sample Feature

| | |
|---|---|
| **Id** | 0001 |
| **Status** | ready |
| **Date** | 2026-01-10 |
| **Discussion log** | none — compiled directly from conversation |
| **Supersedes / superseded by** | — |

## Problem & Motivation

Users need a reliable way to do the sample thing, which is currently
impossible without manual workarounds.

## Functional Requirements

### FR-1: Do the sample thing

The system performs the sample thing on request.

**Acceptance criteria:**
- Given a valid input, when the user requests the thing, then the outcome is produced

## Non-Goals

- Handling the unrelated legacy format — out of scope for this change

## Architectural Decisions

### AD-1: Use the existing dispatcher module

- **Rationale:** it already exists and is verified to work for similar cases
- **Rejected alternatives:** writing a new dispatcher — unnecessary duplication

## Constraints

- Must not add a new external dependency

## Feasibility Evidence

- **AD-1** — supported by: `hooks/validate_artifact.py:1` — the module exists and is a working dispatcher (verified 2026-02-01 @ abc1234)

## Open Questions

- [ ] **non-blocking** — should the legacy format be supported later? — owner: user

## Sign-off

- **Scope approved by user:** Alice, 2026-02-02
- **Feasibility asserted:** by write-spec on 2026-02-02, based on Feasibility Evidence above
