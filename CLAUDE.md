# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

`feature-planner` — a Claude Code **plugin** (see `.claude-plugin/plugin.json`) implementing a Spec-Driven Development pipeline. There is no application code, build system, or dependency manifest; the deliverables are the skill definitions, their templates, and one Python validator script.

Pipeline: `/brainstorm` → discussion log → `/write-spec` → spec → `/write-plan` → plan. The artifacts (`specs/`, `specs/discussions/`, `plans/`) are created in the **target repository** where the plugin runs, not in this repo.

## Commands

Run the validators (the only executable code here), from the target repository root so evidence/file paths resolve:

```
python skills/write-spec/scripts/validate_spec.py <spec.md>
python skills/write-plan/scripts/validate_plan.py <plan.md> <spec.md>
```

Exit code 0 unless an ERROR-level issue is found; WARNING/INFO never fail it. There is no test suite, linter, or build step.

Commits use gitmoji prefixes (e.g. `✨`, `🎉`) — follow the existing history.

## Architecture and invariants

**Skills are deliberately decoupled.** Each skill knows only its own input and output artifact; no skill references the next stage or suggests downstream tools. `brainstorm` must not mention specs or plans; `write-spec` must not mention plans; `write-plan` knows nothing upstream of a `ready` spec. Stages are coupled *exclusively* through the artifact contracts (the templates). Do not add cross-skill references when editing a SKILL.md.

**Templates are frozen output contracts.** `skills/*/templates/*.md` define the exact shape each skill produces; SKILL.md files instruct filling them "exactly". Their HTML comments carry the normative rules (lifecycle, sign-off semantics) and are stripped by the validator — they are guidance for the producing skill, not output content.

**The validators are coupled to the templates.** `validate_plan.py` parses the plan/spec by regex against the template structure: section names (`Tasks`, `Design Decisions`, `Definition of Done`, `Traceability`, `Open Questions`), `### T-n:` / `### PD-n:` / `### FR-n:` / `### AD-n:` headings, bullet labels (`**Implements:**`, `**Type:**`, `**Files:**`, `**Constrained by:**`), `{{...}}` placeholders, and the `| **Status** |` header-table row. `validate_spec.py` parses the spec the same way: all spec-template section names, `### FR-n:` / `### AD-n:` headings (including `~~struck~~` variants), bullet labels (`**Rationale:**`, `**Rejected alternatives:**`, the sign-off lines), the evidence-line format (backtick `path:line` + `verified YYYY-MM-DD`), and the header-table rows (`Status`, `Discussion log`). Evidence paths are checked against the filesystem, so it runs from the target repo root. Any change to `plan-template.md` or `spec-template.md` section names or field markers must be mirrored in the validator's parsers (and vice versa).

**Behavioral rules the skills enforce** (keep intact when editing):
- No stage trusts its input: each skill gate-checks the previous artifact and refuses with a precise gap list instead of filling holes (`write-spec` step 2 gap gate; `write-plan` step 1 entry gate).
- The spec is the source of truth; plans are disposable and regenerated wholesale, never hand-patched. FRs are never renumbered; removed FRs are struck through, specs are superseded, never deleted.
- `write-plan` holds bounded design authority: it decides behavior-neutral implementation shape (naming, signatures, task decomposition) and records each such choice as a `PD-n` entry in the plan's `Design Decisions` section, anchored by `**Constrained by:**`. Anything that alters observable behavior, structure, dependencies, or the data model is a spec defect, never a plan decision. The discriminating test lives in `skills/write-plan/SKILL.md`.
- Only the user promotes a spec `draft → ready`; skills never self-promote. The user signs scope, the skill asserts feasibility — never both by the skill.
- Every codebase claim is verified (`path:line` + date), challenged, or logged as an explicit assumption; `path:line` references are re-verified at each stage, never carried forward on trust.
- All artifact content is written in English regardless of conversation language.

## Layout

```
.claude-plugin/plugin.json      # plugin manifest
skills/<name>/SKILL.md          # skill protocol (frontmatter description = trigger conditions)
skills/<name>/templates/        # frozen output contract for that skill
skills/brainstorm/references/   # facilitation lenses (architecture.md, data-modeling.md), loaded per decision type
skills/write-spec/scripts/      # validate_spec.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md)
skills/write-plan/scripts/      # validate_plan.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md)
```
