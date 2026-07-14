# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

`feature-planner` — a Claude Code **plugin** (see `.claude-plugin/plugin.json`) implementing a Spec-Driven Development pipeline. There is no application code, build system, or dependency manifest; the deliverables are the skill definitions, their templates, and their Python scripts.

Pipeline: `/brainstorm` → discussion log → `/write-spec` → spec → `/write-plan` → plan → (implementation, per the target project's own instructions) → `/close-plan` → verified DoD + spec `implemented`. The artifacts (`specs/`, `specs/discussions/`, `plans/`) are created in the **target repository** where the plugin runs, not in this repo.

`/bootstrap` is a standalone, idempotent setup skill outside that pipeline: it writes a marked pipeline-summary section into the target repository's own `CLAUDE.md` (via a deterministic script, not a hand-edit) so the SDD workflow is documented where humans and future Claude sessions will see it. It has no input artifact and gives no downstream hint.

## Commands

Run the validators and the bootstrap script (the only executable code here), from the target repository root so evidence/file paths resolve:

```
python skills/write-spec/scripts/validate_spec.py <spec.md>
python skills/write-plan/scripts/validate_plan.py <plan.md> <spec.md>
python skills/bootstrap/scripts/bootstrap.py [target_claude_md]
```

Exit code 0 unless an ERROR-level issue is found; WARNING/INFO never fail it. There is no test suite, linter, or build step.

Commits use gitmoji prefixes (e.g. `✨`, `🎉`) — follow the existing history.

## Architecture and invariants

**Skills are coupled only through artifact contracts, with honest downstream hints.** Stages exchange nothing but the artifacts — the templates are the contracts. At session end a skill MAY name the next pipeline step as a courtesy hint (`brainstorm` → `/write-spec` once the log is `closed`; `write-spec` → `/write-plan` once the user promotes the spec to `ready`; `write-plan` → the target project's implementation instructions; `close-plan` is the last stage and hints nothing), but it never starts that work itself. Upstream independence is absolute: no skill trusts its input artifact — each gate-checks it on its own merits. References to implementation tooling stay generic: never name a specific implementer tool, agent, or pipeline — the target repository's own instructions decide the method.

**Templates are frozen output contracts.** `skills/*/templates/*.md` define the exact shape each skill produces; SKILL.md files instruct filling them "exactly". Their HTML comments carry the normative rules (lifecycle, sign-off semantics) and are stripped by the validator — they are guidance for the producing skill, not output content.

**The validators are coupled to the templates.** `validate_plan.py` parses the plan/spec by regex against the template structure: section names (`Tasks`, `Design Decisions`, `Definition of Done`, `Traceability`, `Open Questions`), `### T-n:` / `### PD-n:` / `### FR-n:` / `### AD-n:` headings, bullet labels (`**Implements:**`, `**Type:**`, `**Files:**`, `**Constrained by:**`), `{{...}}` placeholders, and the `| **Status** |` header-table row. `validate_spec.py` parses the spec the same way: all spec-template section names, `### FR-n:` / `### AD-n:` headings (including `~~struck~~` variants), bullet labels (`**Rationale:**`, `**Rejected alternatives:**`, the sign-off lines), the evidence-line format (backtick `path:line` + `verified YYYY-MM-DD @ <short-hash>`), and the header-table rows (`Status`, `Discussion log`). Evidence paths are checked against the filesystem and anchors are diffed via git for staleness, so it runs from the target repo root. Any change to `plan-template.md` or `spec-template.md` section names or field markers must be mirrored in the validator's parsers (and vice versa).

**The auto-validation hook is a third validator consumer.** `hooks/hooks.json` registers a `PostToolUse` hook (matcher `Write|Edit|MultiEdit`, referenced from `plugin.json` via `"hooks": "./hooks/hooks.json"`) that runs `hooks/validate_artifact.py` after every edit. The dispatcher is a thin router: on `specs/NNNN-*.md` (excluding `specs/discussions/*`) it runs `validate_spec.py`; on `plans/*-plan.md` it reads the plan's `| **Source spec** |` header, resolves the spec, and runs `validate_plan.py` — both with the target repo root as cwd — surfacing any ERROR report back to Claude via `hookSpecificOutput.additionalContext`. It closes the gap where amendment-mode or manual/out-of-band edits bypass the skills' step-6 gate. Two invariants are load-bearing: it is **fail-open** (any internal error exits 0 with no output, so a dispatcher bug never blocks an edit in any repo) and **non-blocking** (PostToolUse cannot undo the write; it only injects context, never a block decision). The dispatcher is coupled to the validators' file locations, their argv contract (`<spec>` / `<plan> <spec>`), their exit-code semantics (0 = no ERROR, 1 = ERROR), and the plan template's `Source spec` field name — any change to those must be mirrored in `validate_artifact.py`.

**Behavioral rules the skills enforce** (keep intact when editing):
- No stage trusts its input: each skill gate-checks the previous artifact and refuses with a precise gap list instead of filling holes (`write-spec` step 2 gap gate; `write-plan` step 1 entry gate).
- The spec is the source of truth; plans are disposable and regenerated wholesale, never hand-patched. On regeneration after partial implementation, FRs whose acceptance tests already exist and pass are marked `already satisfied` in Traceability instead of re-planned. FRs are never renumbered; removed FRs are struck through, specs are superseded, never deleted.
- `write-plan` holds bounded design authority: it decides behavior-neutral implementation shape (naming, signatures, task decomposition) and records each such choice as a `PD-n` entry in the plan's `Design Decisions` section, anchored by `**Constrained by:**`. Anything that alters observable behavior, structure, dependencies, or the data model is a spec defect, never a plan decision. The discriminating test lives in `skills/write-plan/SKILL.md`.
- Every spec status beyond `draft` is decided by the user alone; skills only propose the transition (`draft → ready` at sign-off, `ready → in-progress` at first plan extraction, `in-progress → implemented` at verified DoD) and may write the new value only on the user's explicit confirmation. The user signs scope, the skill asserts feasibility — never both by the skill.
- Every codebase claim is verified (`path:line` + `verified YYYY-MM-DD @ <short-hash>` git anchor), challenged, or logged as an explicit assumption. Re-verification at each stage diffs from the anchor (`git diff <anchor>..HEAD -- <path>`): unchanged files carry forward, changed files are re-verified for real — never carried forward on trust.
- Drift triage: **mechanical** drift (moved file, renamed symbol, shifted line — no acceptance criterion, AD rationale, or constraint affected) is refreshed in place via a Changelog entry with no status demotion; **semantic** drift re-enters the gap gate / amendment loop.
- All artifact content is written in English regardless of conversation language.

## Layout

```
.claude-plugin/plugin.json      # plugin manifest (references hooks/hooks.json)
hooks/hooks.json                # PostToolUse hook registration (Write|Edit|MultiEdit)
hooks/validate_artifact.py      # dispatcher: auto-runs the spec/plan validator on written artifacts
skills/<name>/SKILL.md          # skill protocol (frontmatter description = trigger conditions)
skills/<name>/templates/        # frozen output contract for that skill
skills/brainstorm/references/   # facilitation lenses (architecture.md, data-modeling.md), loaded per decision type
skills/write-spec/scripts/      # validate_spec.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md)
skills/write-plan/scripts/      # validate_plan.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md)
skills/bootstrap/scripts/       # bootstrap.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md)
skills/bootstrap/templates/     # claude-md-section.md — the exact block bootstrap.py writes, markers included
```
