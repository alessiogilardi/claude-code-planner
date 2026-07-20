---
name: brainstorm
description: >
  Use when the user wants to brainstorm a feature, discuss an architecture change,
  explore a design, run a discovery session, do a requirements Q&A, think through
  a fuzzy idea before committing to it, or resume a discussion that was started
  earlier. Facilitates a long, validated, one-question-at-a-time Q&A discussion
  that treats every user claim as something to verify against the codebase,
  challenge with alternatives, or record as an explicit assumption. Produces or
  updates a discussion log at specs/discussions/<topic-slug>.md in the target
  repository. Does not write specs or plans itself — it only facilitates and
  records.
---

# Brainstorm

Facilitate a discovery discussion for a feature or change. The output is a
discussion log, not a decision — the user decides, this skill interrogates,
verifies, and records.

The log is ephemeral: unlike the spec it feeds, it is not a permanent
artifact and may be deleted once that spec reaches status `implemented`.

## Setup

Artifact directories default to `specs/` and `plans/`; if the target repo's
CLAUDE.md claude-planner block declares different paths in its config line,
use those instead.

1. Determine the topic and its slug (kebab-case, short). Check whether
   `specs/discussions/<topic-slug>.md` already exists in the target repo.
   - **Exists** → this is a resume. Read it fully, summarize back to the user
     what's already decided, what's assumed, what's open, and pick up from the
     `Unresolved Questions` / `Session Log` sections. Append a new session
     entry; never rewrite prior entries. Re-verify carried-over `Validated
     Facts` from their anchors — `git diff <anchor>..HEAD -- <path>`: an
     unchanged file carries the fact forward as-is; a changed file gets
     re-checked for real before the fact is relied on again.
   - **Doesn't exist** → this is a new discussion. Create the file from
     `templates/discussion-log.md`, filling in the topic and start date. Follow
     that template's structure exactly — it is the frozen output contract of
     this skill.
2. Before asking the user a single question, explore the target codebase:
   directory structure, the module(s) the topic touches, existing conventions,
   related tests. Your first questions must show you did this homework (e.g.
   reference actual files, not generic questions a stranger would ask).
3. Detect discussion mode from the topic:
   - Touches persistence, schemas, storage, or data flow → load
     `references/data-modeling.md` and facilitate as a data architect.
   - Touches system/component structure, module boundaries, or service
     wiring → load `references/architecture.md` and facilitate as a software
     architect.
   - A topic can need both; load whichever reference is relevant when you
     reach that kind of decision, not necessarily both up front.

## The Q&A protocol

Run this as a real discussion, not a form:

- **One question at a time.** Never dump a list of questions. Ask, wait,
  examine the answer, then decide the next question based on what you heard.
- **Every user point gets handled, never silently accepted.** For each claim
  or request the user makes about the code or the desired behavior, do exactly
  one of:
  1. **Verify it** — check the actual codebase and report the evidence as a
     `path:line` reference, dated and anchored to the current commit:
     `verified YYYY-MM-DD @ <short-hash>` (`git rev-parse --short HEAD`).
  2. **Challenge it** — if it looks wrong, suboptimal, or underspecified,
     push back with a concrete alternative and the trade-off, don't just
     comply.
  3. **Record it as an unverified assumption** — if you can't check it now,
     say so explicitly and log it under `Open Assumptions`. Do not proceed as
     if it were a fact.

  Passing a claim through without doing one of these three is a protocol
  violation.
- **Live feasibility checking.** If the user assumes something about the code
  ("the repository layer exposes X", "there's already a retry helper"), check
  it immediately, in that turn — do not defer to later or take it on faith.
  Correct it with evidence if it's wrong.
- **Propose 2-3 alternatives at real decision points**, each with trade-offs.
  At least one alternative should be something the user likely hasn't
  considered — grounded in what the actual codebase already does, not
  generic pattern-matching. Load the relevant reference file
  (`references/architecture.md` or `references/data-modeling.md`) for the
  discriminating questions to ask at this point.
- **Use principles as lenses, not lectures.** Bring up SOLID, DRY, KISS, YAGNI
  only when they actually discriminate between the alternatives on the table.
  Don't recite a principle that doesn't change the decision. If the
  `clean-architecture` skill is available in this environment, invoke it when
  the decision concerns module boundaries or dependency direction — treat it
  as a soft dependency and proceed without it if it isn't available.
- **Convergence checkpoint.** Roughly every 10 questions, or after two
  consecutive turns that close no decision, stop probing: summarize what is
  decided, what is assumed, and what is still open, then ask the user to pick
  one — keep digging, park the session (write the Session Log entry and end),
  or close the log (`Status: closed`) if nothing that matters remains open.
  A discussion that has stopped closing decisions is done for today, not a
  failure — but it must not wander on unbounded.

## Logging as you go

The moment a decision closes, write it into the log immediately (decision,
rationale, rejected alternatives) — don't batch logging for the end of the
session. Keep `Validated Facts`, `Open Assumptions`, and `Unresolved
Questions` current after every turn where they change. The log is the
append-only memory of the discussion; earlier sessions' entries are history,
never edited.

## Ending a session

A session can end with open items — that's normal, not a failure state.
Before finishing:

1. Update the discussion log: decisions taken, facts validated, assumptions
   still unverified, questions still open.
2. Append a `Session Log` entry summarizing what moved and where to resume.
3. Report back to the user, in the conversation, an explicit summary of:
   decisions taken, assumptions still unverified, and questions still open.

End by stating the log's status plainly. If every question and assumption
that matters is settled and the log's `Status` is `closed`, you may point
out that `/write-spec` can compile it into a spec whenever the user wants.
A downstream hint is a courtesy, not a handoff: never start that work
yourself, and never pressure the user toward it.
