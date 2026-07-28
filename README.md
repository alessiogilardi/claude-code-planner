# claude-planner

A Claude Code plugin for Spec-Driven Development (SDD): turn a fuzzy feature idea into a
tracked spec contract, extract an implementation plan precise enough that an implementer
cannot commit errors, and close the loop by verifying the Definition of Done against the
spec.

## Pipeline

```
/brainstorm ──▶ discussion log ──▶ /write-spec ──▶ SPEC (contract) ──▶ /write-plan ──▶ PLAN ──▶ (implementation) ──▶ /close-plan
                (working notes,                     (durable, tracked,                (derived,                                    (verifies the DoD,
                 disposable)                         signed off)                       disposable)                                  proposes `implemented`)
```

Each skill only knows its input and output artifact. No skill knows the next one exists;
stages are coupled exclusively through the artifact contracts (templates). A skill may name
the next step as a courtesy hint, but it never starts that work itself.

## Skills

| Skill | Invoke when | Input | Output |
|---|---|---|---|
| `/bootstrap` | First time using this plugin in a repository. One-time, idempotent setup — not part of the pipeline. | Nothing | Marked pipeline section written/updated in the target repo's `CLAUDE.md` |
| `/brainstorm` | You have a feature idea or big change to explore. Long Q&A: every user point is validated against the codebase, challenged, or recorded as an explicit assumption. | Conversation + codebase (+ existing log to resume) | Discussion log in `specs/discussions/` |
| `/write-spec` | The discussion has converged, or the conversation already holds the substance; formalize it into a durable contract. Refuses if there are unresolved blocking questions. | Discussion log, or the conversation itself | Spec in `specs/` |
| `/write-plan` | A spec is `ready` and you want an executable plan. Refuses if the spec is not `ready`/`in-progress` or has blocking open questions. | Spec | Plan in `plans/` |
| `/close-plan` | Implementation is done; verify the Definition of Done and close the loop. Proposes `status: implemented` and the cleanup of ephemeral artifacts. | Plan + spec + repo state | Changelog entry on the spec; proposes `status: implemented` |

## Installation

This plugin is distributed as a Claude Code marketplace. Inside Claude Code:

1. **Add the marketplace** (points Claude Code at this GitHub repository):

   ```
   /plugin marketplace add alessiogilardi/claude-code-planner
   ```

2. **Install the plugin** (`plugin-name@marketplace-name`):

   ```
   /plugin install claude-planner@claude-code-planner
   ```

3. **Verify** it is enabled: open the plugin manager with `/plugin` and confirm
   `claude-planner` is listed and enabled. Its skills then appear as slash commands —
   `/bootstrap`, `/brainstorm`, `/write-spec`, `/write-plan`, `/close-plan` (namespaced as
   `/claude-planner:<skill>` if another plugin defines the same name).

The plugin's `PostToolUse` auto-validation hook (see *Auto-validation* below) is activated
automatically on install — no separate enabling step.

**Scope**: install at *user* scope to use the plugin across all your projects, or at
*project* scope (committed to a repo's `.claude/settings.json`) to share it with a team.

> Local development / testing without a marketplace: launch Claude Code with
> `claude --plugin-dir /path/to/claude-code-planner` to load the plugin straight from a
> working copy.

## Usage

Once installed, use the plugin **inside the target repository** where you want the SDD
artifacts to live (not in this plugin's own repo).

1. **Bootstrap the repo (once).** Documents the pipeline in the target repo's `CLAUDE.md`
   so humans and future Claude sessions discover it:

   ```
   /bootstrap
   ```

   Idempotent — safe to re-run. To keep artifacts somewhere other than `specs/`/`plans/`,
   pass custom directories (see *Configurable directories* below).

2. **Brainstorm** the idea. Produces a discussion log under `specs/discussions/`:

   ```
   /brainstorm
   ```

   Skip this step when the conversation already holds the substance — `/write-spec` can
   compile a spec directly.

3. **Write the spec.** Compiles the log (or the conversation) into a tracked contract in
   `specs/`. When you are satisfied, *you* promote it `draft → ready`:

   ```
   /write-spec
   ```

4. **Write the plan.** Extracts an executable plan into `plans/` from a `ready` spec:

   ```
   /write-plan
   ```

5. **Implement** — following the target project's own instructions. The plugin does not
   prescribe an implementer.

6. **Close the plan.** Verifies the Definition of Done against the spec, proposes
   `status: implemented`, and proposes deleting the now-ephemeral plan and discussion log:

   ```
   /close-plan
   ```

## Artifact locations (in the target repository)

```
specs/                          # git-tracked, permanent
├── 0001-user-auth.md           # numbered specs; never deleted, superseded instead
└── discussions/
    └── user-auth.md            # discussion logs (slug-named, created before the spec
                                #   number exists); ephemeral, deletable once implemented
plans/
└── 0001-user-auth-plan.md      # derived artifacts; disposable after implementation
```

### Configurable directories

`specs/` and `plans/` are the defaults. To relocate them, pass the directories to
`/bootstrap` — it records them in a machine-readable config line inside the managed
`CLAUDE.md` block, and the auto-validation hook reads the same line:

```
/bootstrap --specs-dir docs/specs --plans-dir docs/plans
```

Re-running `/bootstrap` without the flags preserves a previously configured value; an
explicit flag always wins. (The discussions directory is always `<specs-dir>/discussions`.)

## Spec status lifecycle

```
draft ──▶ ready ──▶ in-progress ──▶ implemented
                └──────────────────▶ superseded
```

Only the **user** promotes a spec's status. The skills propose transitions, never
self-promote.

## Auto-validation

A `PostToolUse` hook (`hooks/validate_artifact.py`) runs after every `Write`/`Edit`/
`MultiEdit`. When the edited file is a spec or a plan, it runs the matching validator and
surfaces any ERROR-level contract violation back to Claude. This catches out-of-band or
amendment-mode edits that bypass a skill's own validation gate. The hook is **fail-open**
(any internal error is a silent no-op — it never blocks an edit) and **non-blocking** (it
only injects context, it cannot undo a write).

## Core rules

1. **No stage trusts its input.** Every skill gate-checks the previous stage's exit
   criteria and refuses with a precise list of gaps instead of filling holes itself.
2. **The spec is the source of truth.** If reality diverges during implementation, amend
   the spec and re-extract the plan — never patch the plan directly.
3. **Plans are disposable derived artifacts.** A spec may yield several plans (partial
   extraction by FR subset); traceability is kept via FR ids.
4. **Only the user signs.** The user signs scope; the skill asserts feasibility with
   codebase evidence. Neither substitutes for the other.
5. **Only specs are permanent.** Discussion logs and plans are ephemeral — deletable once
   the spec they fed reaches `implemented`.

## Development

The plugin's only executable code is its Python scripts (the two validators,
`bootstrap.py`, and the hook dispatcher) plus a `pytest` suite under `tests/`. `pyproject.toml`
declares no runtime dependencies — it exists only to give `pytest`/`pyright` a resolvable
dev environment.

Run the test suite from the repo root:

```
uv run pytest tests/ -q
```

A git pre-commit hook lives in `.githooks/pre-commit`. On every commit it:

1. reformats and autofixes staged `.py` files with `ruff` (via `uvx`), then re-stages them;
2. type-checks them with `pyright` (via `uv run`, so it resolves `import pytest` against the
   `pyproject.toml` dev group), aborting on any type error;
3. runs the `pytest` suite **unconditionally** (via `uv run`) — even for a template-only
   edit, because a change to a template can break a validator's regex parsing without
   touching a single `.py` file, which is exactly the coupling this suite exists to catch.

The hook fails open if `uv`/`uvx` are not on `PATH` (it warns and skips rather than blocking
the commit). Because `core.hooksPath` is local git config, it is **not** carried by a clone —
enable the hook once after cloning:

```
git config core.hooksPath .githooks
```

Bypass it for a single commit with `git commit --no-verify`.
