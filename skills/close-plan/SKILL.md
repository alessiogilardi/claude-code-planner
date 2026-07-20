---
name: close-plan
description: >
  Use when the user wants to close out a plan, verify the Definition of Done,
  check whether an implementation is complete, record implementation
  learnings, or mark a spec as implemented. Mechanically verifies a plan's
  Definition of Done against the repository — runs the per-task tests, the
  full suite, and the file-discipline checks — and reports the result item
  by item without embellishing failures. Proposes the spec status flip to
  implemented (never on its own initiative) and appends a changelog entry
  with deviations and learnings to the spec. Knows nothing about how the
  plan was implemented — only the plan, the spec, and the repository state.
---

# Close Plan

Close the loop on an executed plan: verify the Definition of Done
mechanically, feed what the implementation learned back into the spec, and
propose the final status flip. This skill judges outcomes, not methods — it
neither knows nor cares which implementer produced the code.

Read `templates/changelog-entry.md` (relative to this skill's directory)
now; it is the exact shape of the entry this skill appends to the spec.

## 1. Entry gate

Artifact directories default to `specs/` and `plans/`; if the target repo's
CLAUDE.md claude-planner block declares different paths in its config line,
use those instead.

Locate the plan (named by the user, or the most recently modified file in
`plans/`) and its source spec from the plan's **Source spec** header field.
Refuse, naming exactly which condition fails, unless all hold:

- The plan file exists and its source spec exists.
- The spec's **Status** is `in-progress`. If it is still `ready`, the
  extraction-time flip was skipped — point that out and ask the user to
  flip it first. If it is already `implemented`, there is nothing to close.

## 2. Mechanical DoD verification

Work through the plan item by item; never take the implementer's word for
anything you can check yourself:

- **Per task**: run the failing-test spec's test (`path::name`) — it must
  exist and pass. `refactor` tasks: run their characterization tests.
  `infra` tasks: run their verification command.
- **Full suite**: run the project's test command, per the target project's
  own instructions.
- **File discipline**: where a baseline is identifiable (the user names a
  base commit or branch, or the plan's extraction date pins one), get the
  touched files via `git diff --name-only <base>..HEAD` and sort each into
  one of three buckets — a binary pass/fail is too blunt to be practical:
  1. **In a per-task Files list** → pass.
  2. **Standard ancillary allowlist** → auto-accepted, reported as INFO:
     package `__init__.py` re-export files, lockfiles (`uv.lock`,
     `package-lock.json`, `poetry.lock`, …), `conftest.py`, and
     formatting-only churn produced by the project's own pre-commit tooling.
  3. **Anything else** → requires the user's confirmation before closing; if
     accepted, record it as a deviation in the changelog entry's
     "Deviations from plan" field. Red only if the user rejects it.
  If no baseline is identifiable, record this item as *not mechanically
  verified* — do not silently pass it.
- **Remaining DoD checklist items** (lint, type checks, project-standard
  commands): run each one that has a runnable command; items that cannot be
  run are reported as *requires user confirmation*, never assumed green.

## 3. Report — honestly

Present the DoD verdict item by item: passed (with the command run), failed
(with the actual output), or not mechanically verifiable (with why). A red
item is reported red — never softened, never "mostly done". If anything is
red, stop here: the plan is not closable, and what remains is
implementation work, not closing work.

## 4. Close

Only when every DoD item is green or explicitly accepted by the user:

1. Append an entry to the spec's `## Changelog` (create the section after
   Sign-off if absent), filling `templates/changelog-entry.md` exactly:
   date, plan file, DoD result, deviations from the plan (reported by the
   implementation or detected by you), and learnings worth carrying into
   future discussions and amendments. Deviations and learnings are the
   pipeline's feedback channel — an explicit "none" is itself a finding;
   never leave the field out.
2. Propose the status flip `in-progress → implemented`. The decision is the
   user's alone: write the new status only on their explicit confirmation —
   you are the pen, not the authority — and record who confirmed and when
   in the changelog entry.
3. Once the user has confirmed the flip, **propose** deleting the now-executed
   plan file and its source discussion log — the spec is the only permanent
   artifact; both are ephemeral once the spec they fed is `implemented`.
   Deletion happens only on the user's separate, explicit confirmation, never
   automatically. Note the cleanup in the conversation itself, not in the
   spec's Changelog entry.

All artifact content is written in English regardless of the conversation
language. This is the last stage of the pipeline — there is no downstream
hint to give.
