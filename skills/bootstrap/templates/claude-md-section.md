<!-- feature-planner:bootstrap:start (managed by the feature-planner plugin: do not hand-edit this block, edit skills/bootstrap/templates/claude-md-section.md in the plugin and re-run /bootstrap to refresh) -->
## Spec-Driven Development (feature-planner plugin)

This repository uses the `feature-planner` plugin for Spec-Driven Development.
Prefer this pipeline over ad hoc planning for any non-trivial feature or change.

```
/brainstorm ──▶ discussion log ──▶ /write-spec ──▶ spec (contract) ──▶ /write-plan ──▶ plan ──▶ (implementation) ──▶ /close-plan
```

| Skill | Invoke when | Reads | Writes |
|---|---|---|---|
| `/brainstorm` | Exploring or resuming a fuzzy feature/architecture idea before committing. | Conversation + codebase (+ existing log to resume) | `specs/discussions/<topic-slug>.md` |
| `/write-spec` | The discussion has converged; formalize it into a tracked contract. | Discussion log | `specs/NNNN-<slug>.md` |
| `/write-plan` | A spec is `ready`; extract an executable plan. | Spec | `plans/NNNN-<slug>-plan.md` |
| `/close-plan` | Implementation is done; verify the Definition of Done and close the loop. | Plan + spec + repo state | Changelog entry on the spec; proposes `status: implemented` |

Rules when touching these artifacts:
- The spec is the source of truth; plans are disposable, regenerated wholesale
  from the spec, never hand-patched.
- Only the user promotes a spec's status
  (`draft → ready → in-progress → implemented`, side exit `superseded`);
  skills only propose transitions.
- Specs are never deleted or renumbered. A replacing spec sets `status:
  superseded` on the old one and points to its successor; removed requirements
  are struck through (`~~FR-n: ...~~`).
- Every codebase claim in a spec or plan is backed by a verified `path:line`
  reference, not assumed.
<!-- feature-planner:bootstrap:end -->
