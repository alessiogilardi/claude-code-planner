# Spec 0001: Broken Fixture

| | |
|---|---|
| **Id** | 0001 |
| **Status** | draft |
| **Date** | 2026-01-10 |
| **Discussion log** | none — compiled directly from conversation |
| **Supersedes / superseded by** | — |

## Problem & Motivation

This fixture is intentionally invalid: it is missing every section beyond
this one, so the validator reports ERROR-level issues. Used only to exercise
the hook dispatcher's "context emitted on ERROR" path — never validated for
its own content.
