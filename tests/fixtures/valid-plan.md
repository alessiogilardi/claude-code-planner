# Plan: Sample Feature

| | |
|---|---|
| **Source spec** | tests/fixtures/valid-spec.md |
| **Spec status/date at extraction** | ready, 2026-01-10 |
| **Scope** | full spec: FR-1 |

## Context

The dispatcher module already exists; this plan wires the sample thing
through it. See `hooks/validate_artifact.py`.

## Non-Goals

- Handling the unrelated legacy format — out of scope for this change

## Design Decisions

### PD-1: Name the new entry point `run_sample_thing`

- **Constrained by:** FR-1
- **Alternatives:** `execute_sample` — rejected, less consistent with existing naming

## Tasks

### T-1: Implement the sample thing

- **Implements:** FR-1
- **Type:** feature
- **Depends on:** none
- **Files:**
  - `sample/module.py` — create
  - `tests/test_sample.py` — create

**Change description:**

Add a function `run_sample_thing(input: str) -> str` in `sample/module.py`
that validates `input` is non-empty and returns the produced outcome.

**Failing test spec:**

- **Test:** `tests/test_sample.py::test_run_sample_thing_produces_outcome`
- **Arrange:** a valid input string
- **Act:** call `run_sample_thing(input)`
- **Assert:** the returned value is the expected outcome
- **Why it fails now:** `run_sample_thing` does not exist yet

**Out of scope for this task:** supporting the legacy format

## Risks

- None identified — single, well-scoped task

## Definition of Done

- [ ] All acceptance criteria of FR-1 verified by passing tests
- [ ] Every task's test spec implemented and green; full test suite passes
- [ ] No files touched outside the per-task Files lists (standard ancillary files excepted — see close-plan)
- [ ] Type hints on all new/modified signatures; docstrings in English (Google style)
- [ ] Lint and type-check commands pass
- [ ] Plan followed without ambiguity — any deviation was reported, not improvised

## Traceability

| FR | Tasks | Status |
|---|---|---|
| FR-1 | T-1 | planned |
