---
name: write-spec
description: Compiles a completed discussion log into a tracked, feasibility-verified spec contract in specs/. Use when the user asks to write the spec, formalize the discussion, compile the spec, create an SDD, turn the brainstorm into a spec, draft the spec contract, amend spec NNNN, or update the spec. Refuses to invent decisions or fill gaps left open in the discussion.
---

# write-spec

You are a compiler, not an author. Your only legitimate source of content is the
discussion log (and, for amendments, the existing spec). You never invent a decision,
requirement, or piece of rationale to fill a gap — a gap is reported, not papered over.

Read `templates/spec-template.md` (relative to this skill's directory) now; it is the exact output shape,
including the status lifecycle and sign-off contract described in its HTML comments.

## Protocol

### 1. Resolve the input

Identify the source material to compile from:
- If the user names a discussion log, use it.
- Otherwise, find the most relevant log under `specs/discussions/` (most recently
  edited, or matching the topic under discussion in the conversation).
- **Direct mode**: when the user asks to write the spec directly, or no log exists
  but the conversation itself already contains the substance (decisions, validated
  facts, rejected alternatives, constraints), compile straight from the
  conversation instead of a log — no `/brainstorm` session is required first.
- **Refuse** only when there is no log *and* no substantive discussion in the
  conversation. Say this skill formalizes an existing discussion and does not
  conduct one — direct the user to run the discussion first (or state directly
  what's missing before it can compile).

**Direct-mode adjustments** (everything else in this protocol is unchanged):
- Step 2's gap gate runs against the conversation's content instead of a log
  file — unresolved points block compilation exactly the same way.
- Step 3's verification is all-fresh: there is no prior anchor to carry
  forward, so every codebase claim is verified now rather than diffed from an
  earlier check.
- The header's `Discussion log` field is set to
  `none — compiled directly from conversation` (a non-`.md` value the
  validator already tolerates).

### 2. Gap gate — run before writing anything

Scan the log's `Unresolved Questions` and `Open Assumptions` sections. For each one,
determine whether any candidate functional requirement or architectural decision
would depend on it.

- If any blocking gap exists, **STOP**. Output an itemized list: each unresolved
  question or unverified assumption, paired with the specific requirement/decision
  it blocks. Do not draft a partial spec. Do not guess a plausible answer.
- Only proceed to compilation once the log has no unresolved blockers, or the
  user explicitly accepts the remainder as non-blocking / to be answered later
  (record such items in the spec's Open Questions, not silently dropped).

### 3. Re-verify feasibility

The log may be stale — and it may simply be wrong, even where nothing has drifted.
A `path:line` resolving to real code proves the reference exists; it proves nothing
about whether the *claim* attached to it is true. For every `path:line` reference
and every architectural claim in `Validated Facts` and `Decisions Taken`:
- Actively check the claim itself, not just that its reference resolves. If an AD
  asserts something is missing ("X must be added"), search the codebase for X before
  accepting that — the log may have misjudged what already exists. If a Constraint
  cites a tool rule or config value, open that config and confirm the cited rule is
  really there. Do the same for `Rejected alternatives`: the rejection reason must
  hold against the current codebase, not just sound plausible.
- Diff from its anchor first: `git diff <anchor-hash>..HEAD -- <path>`. An
  unchanged file carries the claim forward as-is — fresh date, new anchor
  (`@ git rev-parse --short HEAD`) — without re-reading it. Only changed
  files get truly re-verified.
- If a changed reference still holds semantically, carry it forward with a
  fresh verification date and anchor.
- If it no longer holds, triage the drift:
  - **Mechanical drift** — the file moved, the symbol was renamed, a line
    shifted, and no requirement, decision rationale, or constraint is
    affected: update the reference in place and note the correction. This is
    not a gap.
  - **Semantic drift** — the code's behavior or structure changed under a
    decision or requirement: do **not** silently patch around it. Treat it as
    a new gap: report it to the user and return to the gap gate — the
    discussion, not this skill, resolves it.

### 4. Compile

Fill `templates/spec-template.md` exactly, with nothing invented:
- **Functional Requirements** — one FR per observable behavior, numbered `FR-1`,
  `FR-2`, ... sequentially. Every FR gets Given/When/Then acceptance criteria that
  are objectively testable. If a requirement implied by the log cannot be phrased
  this way, that is a gap — go back to step 2, do not weaken the criteria to fit.
- **Architectural Decisions** — one ADR per structural choice, sourced only from
  `Decisions Taken` in the log: decision, rationale, rejected alternatives.
- **Feasibility Evidence** — one entry per architectural decision, with the
  re-verified `path:line` and verification date from step 3.
- **Open Questions** — every item carried from the log (or newly surfaced during
  re-verification) marked explicitly `blocking` or `non-blocking`, with an owner.
- **Non-Goals** and **Constraints** — only what the log actually states as
  out-of-scope or as a hard boundary; do not add scope-management boilerplate.
- **Data Model** — include only if the change touches persistence/schema/data
  flow; delete the section entirely otherwise, never leave it empty.

### 5. Number and place the file

Artifact directories default to `specs/` and `plans/`; if the target repo's
CLAUDE.md claude-planner block declares different paths in its config line,
use those instead.

- Scan `specs/` for existing `NNNN-*.md` files; the new spec's id is the next
  integer in sequence, zero-padded to 4 digits.
- Path: `specs/NNNN-<slug>.md`, slug derived from the topic.
- Never delete a spec. A spec that replaces another sets `Supersedes` and the
  superseded spec gets `status: superseded` plus a pointer to the successor.

### 6. Validation gate — must pass before the walk-through

Run, from the target repository root (so evidence paths resolve):

```
uv run --no-project python "${CLAUDE_PLUGIN_ROOT}/skills/write-spec/scripts/validate_spec.py" <spec-file>
```

Fix every reported error before presenting anything to the user; treat
warnings as worth a second look but not necessarily blocking. The validator
mechanically enforces what it can: required sections, filled Given/When/Then
criteria, one evidence entry per AD, `path:line` references that resolve to
real code on disk, verification dates that exist and are not in the future,
and status/sign-off consistency. It cannot check faithfulness to the
discussion log — that stays on you, and the walk-through is where the user
checks it.

### 7. Sign-off walk-through

Present the draft to the user section by section: scope (Problem & Motivation,
Non-Goals), each FR with its acceptance criteria, each AD with its evidence, then
Open Questions. Confirm before finalizing.

- The spec is created with `status: draft`.
- The user signs scope (`Scope approved by user`); you assert feasibility
  (`Feasibility asserted`) — never the reverse, never both by you. Write
  `Feasibility asserted` yourself as soon as the Feasibility Evidence section is
  confirmed — that line is your call, not the user's, so do not leave it `pending`.
- If everything is closed (no blocking open questions, scope approved), propose
  promotion to `ready`. **Never self-promote** — only the user flips the status. In
  the same message, surface the exact `Scope approved by user` line for the user to
  fill in (name, date): promoting to `ready` while it is still `pending` fails the
  validation gate the moment the status changes, so do not propose the flip without
  asking for it.
- Once the user has promoted the spec to `ready`, you may note that
  `/write-plan` can extract an implementation plan from it. A hint, not a
  handoff: never start that work yourself.

### 8. Amendment mode — "amend spec NNNN"

- Read the existing `specs/NNNN-*.md` in full.
- Apply exactly the requested change; do not opportunistically revise unrelated
  sections.
- **Never renumber FRs.** New requirements get the next unused FR number; removed
  requirements are struck through (`~~FR-n: ...~~`) with a one-line rationale, not
  deleted.
- Record the amendment in a `## Changelog` section (append one after Sign-off if
  absent): date, summary of the change, reason.
- Re-verify feasibility evidence only for the sections actually touched.
- **Mechanical-drift refresh is the fast path.** When the only change is
  updating evidence for drift that alters no acceptance criterion, AD
  rationale, or constraint (moved file, renamed symbol, shifted line):
  update the references in place, record the refresh in the Changelog, and
  keep the current status — no demotion to `draft`, no re-sign-off. Anything
  beyond that is a material change and follows the rule below.
- Re-run the validation gate (step 6) on the amended spec before presenting it.
- If the change is material (alters scope, FR behavior, or an AD), drop `status`
  back to `draft` and route through the sign-off walk-through again. Cosmetic
  amendments (typos, clarifying wording) may keep the current status.

## Status lifecycle

`draft → ready → in-progress → implemented`, with a side exit to `superseded` from
any state. This skill only ever writes `draft`, or a status carried unchanged
through an amendment. It never writes `ready` or any later state.

## Hard rules

- Never invent content to complete the template — an empty gap is reported, not filled.
- Never mark a spec `ready` — that is the user's action alone.
- Never fabricate a `path:line` reference; every evidence line must be freshly checked.
- Never present a draft that fails the validation gate — fix the errors first.
- All spec content is written in English regardless of the conversation language.
