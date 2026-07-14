# feature-planner

A Claude Code plugin for Spec-Driven Development (SDD): turn a fuzzy feature idea into a
tracked spec contract, then extract an implementation plan precise enough that an
implementer cannot commit errors.

## Pipeline

```
/brainstorm ──▶ discussion log ──▶ /write-spec ──▶ SPEC (contract) ──▶ /write-plan ──▶ PLAN
                (working notes,                     (durable, tracked,                (derived,
                 disposable)                         signed off)                       disposable)
```

Each skill only knows its input and output artifact. No skill knows the next one exists;
stages are coupled exclusively through the artifact contracts (templates).

## Skills

| Skill | Invoke when | Input | Output |
|---|---|---|---|
| `/bootstrap` | First time using this plugin in a repository. One-time, idempotent setup — not part of the pipeline. | Nothing | Marked pipeline section written/updated in the target repo's `CLAUDE.md` |
| `/brainstorm` | You have a feature idea or big change to explore. Long Q&A: every user point is validated against the codebase, challenged, or recorded as an explicit assumption. | Conversation + codebase (+ existing log to resume) | Discussion log in `specs/discussions/` |
| `/write-spec` | The discussion has converged and you want a durable contract. Refuses if the log has unresolved blocking questions. | Discussion log | Spec in `specs/` |
| `/write-plan` | A spec is `ready` and you want an executable plan. Refuses if the spec is not `ready` or has blocking open questions. | Spec | Plan in `plans/` |

## Artifact locations (in the target repository)

```
specs/                          # git-tracked, permanent
├── 0001-user-auth.md           # numbered specs; never deleted, superseded instead
└── discussions/
    └── user-auth.md            # discussion logs (slug-named, created before the spec
                                #   number exists); kept for decision archaeology
plans/
└── 0001-user-auth-plan.md      # derived artifacts; disposable after implementation
```

## Spec status lifecycle

```
draft ──▶ ready ──▶ in-progress ──▶ implemented
                └──────────────────▶ superseded
```

Only the **user** promotes `draft → ready` (sign-off). The skills propose, never self-promote.

## Core rules

1. **No stage trusts its input.** Every skill gate-checks the previous stage's exit
   criteria and refuses with a precise list of gaps instead of filling holes itself.
2. **The spec is the source of truth.** If reality diverges during implementation, amend
   the spec and re-extract the plan — never patch the plan directly.
3. **Plans are disposable derived artifacts.** A spec may yield several plans (partial
   extraction by FR subset); traceability is kept via FR ids.
4. **Only the user signs.** The user signs scope; the skill asserts feasibility with
   codebase evidence. Neither substitutes for the other.

## Development

The plugin's only executable code is its Python scripts (the validators and `bootstrap.py`).
A git pre-commit hook lives in `.githooks/pre-commit`: it reformats staged `.py` files with
ruff and type-checks them with pyright (via `uvx`, so no `pyproject.toml` is needed),
aborting the commit on any type error.

Because `core.hooksPath` is local git config, it is **not** carried by a clone — enable the
hook once after cloning:

```
git config core.hooksPath .githooks
```

Bypass it for a single commit with `git commit --no-verify`.
