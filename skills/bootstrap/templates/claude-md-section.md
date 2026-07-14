<!-- feature-planner:bootstrap:start (managed by the feature-planner plugin: do not hand-edit this block, edit skills/bootstrap/templates/claude-md-section.md in the plugin and re-run /bootstrap to refresh) -->
## Spec-Driven Development (feature-planner plugin)

This repository uses the `feature-planner` Claude Code plugin for Spec-Driven
Development. Prefer this pipeline over ad hoc planning for any non-trivial
feature or change.

```
/brainstorm ──▶ discussion log ──▶ /write-spec ──▶ spec (contract) ──▶ /write-plan ──▶ plan ──▶ (implementation) ──▶ /close-plan
```

| Skill | Invoke when | Reads | Writes |
|---|---|---|---|
| `/brainstorm` | Exploring a fuzzy feature idea or architecture change before committing to it, or resuming a prior discussion. | Conversation + codebase (+ existing log to resume) | `specs/discussions/<topic-slug>.md` |
| `/write-spec` | The discussion has converged; formalize it into a durable, tracked contract. | Discussion log | `specs/NNNN-<slug>.md` |
| `/write-plan` | A spec's status is `ready`; extract an executable implementation plan. | Spec | `plans/NNNN-<slug>-plan.md` |
| `/close-plan` | Implementation is done; mechanically verify the Definition of Done and close the loop. | Plan + spec + repo state | Changelog entry appended to the spec; proposes `status: implemented` |

Rules to respect when touching these artifacts:
- The spec is the source of truth; plans are disposable derived artifacts,
  regenerated wholesale from the spec, never hand-patched.
- Only the user promotes a spec's status
  (`draft → ready → in-progress → implemented`, with a side exit to
  `superseded`); skills only ever propose the transition.
- Specs are never deleted. A spec that replaces another sets `status:
  superseded` on the old one and points to the successor. Removed
  requirements are struck through (`~~FR-n: ...~~`), never renumbered or
  deleted.
- Every codebase claim in a spec or plan is backed by a `path:line`
  reference verified against this repository, not assumed.
<!-- feature-planner:bootstrap:end -->
