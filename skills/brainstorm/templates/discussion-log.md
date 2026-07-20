<!--
DISCUSSION LOG — an informal, deliberately unpolished working document.
This is the memory of an ongoing brainstorm, not the spec. It exists so the discussion
can span sessions and so a spec can be compiled from it later. Append, don't rewrite:
prior sessions' entries are historical record.
Ephemeral: unlike the spec it feeds, this log is not a permanent artifact — it is
safe to delete once the resulting spec reaches status implemented.
-->

# Discussion: {{topic}}

| | |
|---|---|
| **Started** | {{YYYY-MM-DD}} |
| **Status** | {{open / closed}} <!-- closed = ready to be compiled into a spec --> |

## Decisions Taken

<!-- One entry per closed decision. A decision without rationale and rejected
     alternatives is not closed — it's an assumption in disguise. -->

### D-1: {{decision statement}}
- **Rationale:** {{why this option won}}
- **Rejected alternatives:** {{option — why rejected; option — why rejected}}

## Validated Facts

<!-- Claims about the codebase that were actually verified, with evidence.
     A path:line reference and a dated, git-anchored verification are recommended,
     not a bar for entry — they make later re-verification cheap (diff from the
     anchor instead of re-reading the file), but a fact can be logged here without
     one and tightened up later. If it's genuinely unverified, log it under Open
     Assumptions instead. -->

- {{fact}} — evidence: `{{path/to/file.py:123}}` (verified {{YYYY-MM-DD}} @ {{short-hash}})

## Open Assumptions

<!-- Things the discussion currently relies on but nobody has verified.
     Every entry here is a liability: no requirement that depends on an unverified
     assumption can be compiled into a spec. -->

- {{assumption}} — needed by: {{which decision/requirement depends on it}}

## Unresolved Questions

<!-- Questions raised but not yet answered. Mark who owns the answer. -->

- {{question}} — owner: {{user | investigation}}

## Session Log

<!-- Append-only. One entry per working session; newest last. When resuming, read this
     section first to reconstruct where the discussion left off. -->

### {{YYYY-MM-DD}} — session {{n}}
{{2-5 lines: what was discussed, what moved (decisions closed, facts validated,
new questions opened), where to pick up next time}}
