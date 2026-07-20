---
name: bootstrap
description: >
  Use when setting up the claude-planner plugin in a repository for the
  first time, when the user wants to make Claude aware of the SDD pipeline
  skills in this project's CLAUDE.md, or asks to bootstrap / initialize /
  document the plugin here. Writes or updates a marked section in the
  target repository's CLAUDE.md describing the /brainstorm, /write-spec,
  /write-plan, /close-plan pipeline: when to invoke each skill, what it
  reads and writes, and the core rules governing the artifacts. Idempotent
  — safe to re-run; touches only its own marked section, never the rest of
  the file. Does not itself produce specs or plans, and is not part of the
  pipeline sequence.
---

# Bootstrap

One-time (but idempotent) setup step: make this repository's `CLAUDE.md`
document the claude-planner pipeline, so both human contributors and future
Claude sessions know the skills exist and when to reach for them.

This skill does not hand-edit `CLAUDE.md` itself — the outcome must not
depend on the model copying the template faithfully. It runs a deterministic
script that owns the write.

## Protocol

1. **Run the script** from the target repository root (the directory
   Claude Code is running in — not this plugin's own root), so it operates
   on that repo's `CLAUDE.md`:

   ```
   uv run --no-project python "${CLAUDE_PLUGIN_ROOT}/skills/bootstrap/scripts/bootstrap.py"
   ```

   Optional flags `--specs-dir <path>` and `--plans-dir <path>` (each defaulting
   to `specs` / `plans`, or to whatever was previously configured for this
   repository) let a project that already keeps specs elsewhere point the
   pipeline at its own layout, e.g. `--specs-dir docs/specs`.

   It is self-contained: it reads the frozen block from
   `templates/claude-md-section.md`, and:
   - creates `CLAUDE.md` containing just that block if the file doesn't
     exist yet (general project documentation is the built-in `init`
     skill's job, not this one's);
   - replaces the content between the
     `<!-- claude-planner:bootstrap:start -->` /
     `<!-- claude-planner:bootstrap:end -->` markers in place if both are
     present, touching nothing else in the file;
   - appends the block (separated by a blank line) if neither marker is
     present;
   - exits non-zero without writing anything if only one marker is
     present — the block was hand-edited, and guessing which half to trust
     would risk losing content.

2. **Report** the script's own output verbatim to the user (`[CREATE]` /
   `[APPEND]` / `[REPLACE]` / `[ERROR]`) — do not paraphrase or soften an
   `[ERROR]` line. On error, stop; do not attempt a manual fallback edit.

## Hard rules

- Never edit the target `CLAUDE.md` directly — always go through the
  script, so the write stays deterministic and idempotent.
- Never touch anything outside the marked block; that is the script's
  guarantee, not a judgment call.
- This is a standalone setup step outside the pipeline sequence — it does
  not chain into another skill and gives no downstream hint.
