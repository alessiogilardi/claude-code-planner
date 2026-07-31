# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

`claude-planner` — a Claude Code **plugin** (see `.claude-plugin/plugin.json`) implementing a Spec-Driven Development pipeline. There is no application code or build system; the deliverables are the skill definitions, their templates, and their Python scripts. `pyproject.toml` exists only to give `pytest`/`pyright` a resolvable dev environment for the test suite — it declares no runtime dependencies.

Pipeline: `/brainstorm` → discussion log → `/write-spec` → spec → `/write-plan` → plan → (implementation, per the target project's own instructions) → `/close-plan` → verified DoD + spec `implemented`. The artifacts (`specs/`, `specs/discussions/`, `plans/`) are created in the **target repository** where the plugin runs, not in this repo.

`/bootstrap` is a standalone, idempotent setup skill outside that pipeline: it writes a marked pipeline-summary section into the target repository's own `CLAUDE.md` (via a deterministic script, not a hand-edit) so the SDD workflow is documented where humans and future Claude sessions will see it. It has no input artifact and gives no downstream hint.

## Commands

Run the validators and the bootstrap script, from the target repository root so evidence/file paths resolve:

```
uv run --no-project python skills/write-spec/scripts/validate_spec.py <spec.md>
uv run --no-project python skills/write-plan/scripts/validate_plan.py <plan.md> <spec.md>
uv run --no-project python skills/bootstrap/scripts/bootstrap.py [target_claude_md] [--specs-dir <path>] [--plans-dir <path>]
```

Exit code 0 unless an ERROR-level issue is found; WARNING/INFO never fail it.

Bump the plugin version (SemVer; `breaking` aliases `major`), from the repo root:

```
uv run --no-project python scripts/bump_version.py major|minor|patch|breaking "<changelog summary>"
uv run --no-project python scripts/bump_version.py auto     # derive minor/patch from gitmoji commits since the last v-tag
uv run --no-project python scripts/bump_version.py tag      # after committing the bump via the commit-moji skill
uv run --no-project python scripts/bump_version.py check    # assert the version files agree
uv run --no-project python scripts/bump_version.py verify-release  # pre-push gate brain (used by .githooks/pre-push)
```

Run the test suite from the repo root:

```
uv run pytest tests/ -q
```

It covers the validators, the hook dispatcher, and `bootstrap.py` (see `tests/` in Layout below). `.githooks/pre-commit` runs it unconditionally on every commit — even one touching only a template — after its ruff/pyright gate; a template-only edit can break a validator's regex parsing without changing a single `.py` file, which is exactly the coupling this suite exists to catch. Both the pytest gate and the pyright gate run via `uv run` (not bare `uvx`) so pyright resolves `pytest` against the `pyproject.toml` dev group instead of failing with `reportMissingImports`.

Commits use gitmoji prefixes (e.g. `✨`, `🎉`) — follow the existing history. Use only the `commit-moji` skill to create commits; never run `git commit` directly and never use any other commit-related skill.

## Architecture and invariants

**Skills are coupled only through artifact contracts, with honest downstream hints.** Stages exchange nothing but the artifacts — the templates are the contracts. At session end a skill MAY name the next pipeline step as a courtesy hint (`brainstorm` → `/write-spec` once the log is `closed`; `write-spec` → `/write-plan` once the user promotes the spec to `ready`; `write-plan` → the target project's implementation instructions; `close-plan` is the last stage and hints nothing), but it never starts that work itself. Upstream independence is absolute: no skill trusts its input artifact — each gate-checks it on its own merits. References to implementation tooling stay generic: never name a specific implementer tool, agent, or pipeline — the target repository's own instructions decide the method.

**Templates are frozen output contracts.** `skills/*/templates/*.md` define the exact shape each skill produces; SKILL.md files instruct filling them "exactly". Their HTML comments carry the normative rules (lifecycle, sign-off semantics) and are stripped by the validator — they are guidance for the producing skill, not output content.

**The validators are coupled to the templates.** `validate_plan.py` parses the plan/spec by regex against the template structure: section names (`Tasks`, `Design Decisions`, `Definition of Done`, `Traceability`, `Open Questions`), `### T-n:` / `### PD-n:` / `### FR-n:` / `### AD-n:` headings, bullet labels (`**Implements:**`, `**Type:**`, `**Files:**`, `**Constrained by:**`), `{{...}}` placeholders, and the `| **Status** |` header-table row. `validate_spec.py` parses the spec the same way: all spec-template section names, `### FR-n:` / `### AD-n:` headings (including `~~struck~~` variants), bullet labels (`**Rationale:**`, `**Rejected alternatives:**`, the sign-off lines), the evidence-line format (backtick `path:line` + `verified YYYY-MM-DD @ <short-hash>`), and the header-table rows (`Status`, `Discussion log`). Evidence paths are checked against the filesystem and anchors are diffed via git for staleness, so it runs from the target repo root. Any change to `plan-template.md` or `spec-template.md` section names or field markers must be mirrored in the validator's parsers (and vice versa).

**`validate_plan.py` also cross-checks against the spec directly.** Beyond parsing its own template, it holds two spec-coupled checks: every active FR id extracted from the spec (`extract_ids` already excludes `~~struck~~` headings, since the heading regex requires `FR-` immediately after the leading `#`s) must appear in some task's `Implements` or as a Traceability row, or it's an ERROR ("appears nowhere in the plan"); and the plan's `| **Spec status/date at extraction** |` field is compared against the spec's last commit date and working-tree status via `git log`/`git status`, WARNing if the spec moved or has uncommitted changes since extraction. Both degrade to a single fail-soft WARNING on any git failure or unparseable field — never a crash, never an ERROR — mirroring `validate_spec.py`'s own anchor-staleness check.

**The auto-validation hook is a third validator consumer.** `hooks/hooks.json` registers a `PostToolUse` hook (matcher `Write|Edit|MultiEdit`) that runs `hooks/validate_artifact.py` after every edit. Claude Code auto-loads `hooks/hooks.json` from this standard plugin path — `plugin.json` must NOT also declare a `"hooks"` key pointing at it, or the file loads twice and Claude Code refuses to start the plugin with a "Duplicate hooks file" error. The dispatcher is a thin router: on a spec (default `specs/NNNN-*.md`, excluding its `discussions/` subtree) it runs `validate_spec.py`; on a plan (default `plans/*-plan.md`) it reads the plan's `| **Source spec** |` header, resolves the spec, and runs `validate_plan.py` — both with the target repo root as cwd — surfacing any ERROR report back to Claude via `hookSpecificOutput.additionalContext`. It closes the gap where amendment-mode or manual/out-of-band edits bypass the skills' step-6 gate. Two invariants are load-bearing: it is **fail-open** (any internal error exits 0 with no output, so a dispatcher bug never blocks an edit in any repo) and **non-blocking** (PostToolUse cannot undo the write; it only injects context, never a block decision). The dispatcher is coupled to the validators' file locations, their argv contract (`<spec>` / `<plan> <spec>`), their exit-code semantics (0 = no ERROR, 1 = ERROR), and the plan template's `Source spec` field name — any change to those must be mirrored in `validate_artifact.py`.

**Artifact directories are configurable, via one shared config line.** `bootstrap.py` accepts `--specs-dir`/`--plans-dir` (default `specs`/`plans`; the discussions dir is always `<specs-dir>/discussions`) and writes them into the managed `CLAUDE.md` block as `<!-- claude-planner:config specs-dir=... plans-dir=... -->`, right after the start marker — always emitted, defaults included. `templates/claude-md-section.md` is correspondingly tokenized (`{{specs_dir}}`/`{{plans_dir}}`), substituted by plain `str.replace` in `bootstrap.py` — determinism is unchanged, just parameterized. Re-running `bootstrap.py` without the flags preserves a previously configured value read back from that config line; an explicitly passed flag always wins. `hooks/validate_artifact.py`'s `resolve_artifact_dirs`/`classify` read the same config line (falling back to `specs`/`plans` on any absence or parse problem) to decide which files count as artifacts. **The config-line format is shared three ways** — `bootstrap.py`, `templates/claude-md-section.md`, and `hooks/validate_artifact.py` — any change to its shape or default fallback must be mirrored in all three.

**The plugin version is pinned in three files, kept in lockstep by one script.** The same SemVer string lives in `.claude-plugin/plugin.json` (the source of truth), `.claude-plugin/marketplace.json` (`plugins[name].version`), and `pyproject.toml` (`[project] version`). `scripts/bump_version.py` is the only sanctioned way to move it: `major|minor|patch` (with `breaking` as a `major` alias) rewrites all three and prepends a dated `CHANGELOG.md` entry under `## [Unreleased]`; it refuses to bump from a drifted state. **Tagging is a deliberate second phase** — the script never commits (commits go only through the `commit` skill) and never pushes; you run `bump_version.py tag` *after* committing the bump, and it guards that the version files are committed and the `vX.Y.Z` tag does not already exist before creating an annotated tag on HEAD. `tests/test_version_sync.py` asserts the three files agree and that `CHANGELOG.md` documents the current version, so the unconditional pre-commit pytest gate catches any hand-edit that drifts them.

**The bump level can be auto-derived from gitmoji, but never a major.** `bump_version.py auto` reads the commit subjects since the last `v*` tag (or all of history if none exists), maps each gitmoji prefix to a level via `GITMOJI_LEVEL` (✨/🏗️/🏷️ → minor; 🐛/♻️/🔥/… → patch; 📝/✅/🔧/… → none; anything unmapped → patch), and applies the highest — capped at `minor`. A breaking change is never auto-selected: it stays the deliberate, human-confirmed `bump_version.py major` path, because gitmoji carries no reliable breaking marker and the user alone signs a major. Versioning is a *release* concern, not a per-commit one — `auto` aggregates everything since the last tag into one bump, so establishing that baseline is why each release must be tagged (`bump_version.py tag`). **`GITMOJI_LEVEL` is coupled to the `commit` skill's emoji vocabulary** — if that skill's gitmoji table changes, mirror it here. The gitmoji subjects (and the em-dash in messages) force `_git` to decode as UTF-8 and the CLI entry point to reconfigure stdout/stderr to UTF-8, so the tool works under Windows' cp1252 default; keep both.

**Auto-bump is enforced at push time by a local pre-push hook.** `.githooks/pre-push` (a maintainer hook enabled via the same `core.hooksPath=.githooks` as `pre-commit`, not part of the plugin's distributed `hooks/`) fires only when `main` is among the pushed refs, and delegates entirely to `bump_version.py verify-release`. That command compares the applied bump (last `v*` tag → current version, classified by `actual_bump_level`) against the level `aggregate_level` requires for the commits since that tag: it **blocks the push** when a release is due but the version was not bumped enough, and passes when the bump is sufficient or over-sufficient (a manual `major` satisfies a `minor` requirement). Two invariants mirror `pre-commit`: it is **fail-open on a missing toolchain** (no `uv` on PATH → warn and allow, never block a push on an unequipped machine) and **skips cleanly when no `v*` tag exists yet** (the baseline is not established — it never blocks the first release). The hook is coupled to `verify-release`'s exit-code contract (0 = ok, 1 = release due) and to the `main` branch name.

**Behavioral rules the skills enforce** (keep intact when editing):
- No stage trusts its input: each skill gate-checks the previous artifact and refuses with a precise gap list instead of filling holes (`write-spec` step 2 gap gate; `write-plan` step 1 entry gate).
- The spec is the source of truth; plans are disposable and regenerated wholesale, never hand-patched. On regeneration after partial implementation, FRs whose acceptance tests already exist and pass are marked `already satisfied` in Traceability instead of re-planned. FRs are never renumbered; removed FRs are struck through, specs are superseded, never deleted.
- `write-plan` holds bounded design authority: it decides behavior-neutral implementation shape (naming, signatures, task decomposition) and records each such choice as a `PD-n` entry in the plan's `Design Decisions` section, anchored by `**Constrained by:**`. Anything that alters observable behavior, structure, dependencies, or the data model is a spec defect, never a plan decision. The discriminating test lives in `skills/write-plan/SKILL.md`.
- Every spec status beyond `draft` is decided by the user alone; skills only propose the transition (`draft → ready` at sign-off, `ready → in-progress` at first plan extraction, `in-progress → implemented` at verified DoD) and may write the new value only on the user's explicit confirmation. The user signs scope, the skill asserts feasibility — never both by the skill.
- Every codebase claim is verified (`path:line` + `verified YYYY-MM-DD @ <short-hash>` git anchor), challenged, or logged as an explicit assumption. Re-verification at each stage diffs from the anchor (`git diff <anchor>..HEAD -- <path>`): unchanged files carry forward, changed files are re-verified for real — never carried forward on trust.
- Drift triage: **mechanical** drift (moved file, renamed symbol, shifted line — no acceptance criterion, AD rationale, or constraint affected) is refreshed in place via a Changelog entry with no status demotion; **semantic** drift re-enters the gap gate / amendment loop.
- **Only specs are permanent.** Discussion logs and plans are ephemeral — deletable once the spec they fed reaches `implemented`. `close-plan` step 4 *proposes* deleting the executed plan and its source log on the user's explicit confirmation (never automatic); the cleanup is noted in conversation, not in the spec's Changelog. `validate_spec.py`'s `check_discussion_log` only WARNs about a missing log file while the spec is `draft`/`ready` — later statuses legitimately outlive it.
- **Direct spec mode**: `write-spec` may compile a spec straight from the conversation, skipping `/brainstorm` entirely, when no log exists but the conversation already holds the substance (decisions, alternatives, constraints). The gap gate and verification steps run the same way, just against the conversation instead of a log file; the header's `Discussion log` field is set to `none — compiled directly from conversation` (a non-`.md` value every check already tolerates).
- **File discipline is three buckets, not pass/fail**: `close-plan` step 2 sorts files touched outside a plan's per-task lists into an auto-accepted ancillary allowlist (package `__init__.py` re-exports, lockfiles, `conftest.py`, the project's own formatting-tool churn — reported INFO), or into a bucket requiring the user's explicit confirmation (recorded as a changelog deviation if accepted); only an outright rejection is red.
- All artifact content is written in English regardless of conversation language.

## Layout

```
.claude-plugin/plugin.json      # plugin manifest (no "hooks" key — hooks/hooks.json is auto-loaded)
hooks/hooks.json                # PostToolUse hook registration (Write|Edit|MultiEdit)
hooks/validate_artifact.py      # dispatcher: auto-runs the spec/plan validator on written artifacts
skills/<name>/SKILL.md          # skill protocol (frontmatter description = trigger conditions)
skills/<name>/templates/        # frozen output contract for that skill
skills/brainstorm/references/   # facilitation lenses (architecture.md, data-modeling.md), loaded per decision type
skills/write-spec/scripts/      # validate_spec.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md)
skills/write-plan/scripts/      # validate_plan.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md)
skills/bootstrap/scripts/       # bootstrap.py (invoked via ${CLAUDE_PLUGIN_ROOT} in SKILL.md), --specs-dir/--plans-dir flags
skills/bootstrap/templates/     # claude-md-section.md — the exact block bootstrap.py writes, markers included
scripts/bump_version.py         # maintainer dev-tool: bump the version (manual or `auto`), tag, and the pre-push `verify-release` gate (not a plugin deliverable)
.githooks/pre-push              # maintainer hook (core.hooksPath): blocks pushing main when a release is due — delegates to `bump_version.py verify-release`
CHANGELOG.md                    # Keep-a-Changelog history; release entries written by bump_version.py
tests/                          # conftest.py (loads scripts as modules), test_*.py, fixtures/ — run via `uv run pytest tests/ -q`
```
