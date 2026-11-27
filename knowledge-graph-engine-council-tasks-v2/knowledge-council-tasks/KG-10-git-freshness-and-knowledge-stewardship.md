# KG-10 — Git freshness and knowledge stewardship

**Status:** Not started  
**Depends on:** KG-09 (review its results first)

## Objective
Keep knowledge accurate across autonomous harness runs without rewriting approved intent.

## Implementation tasks
Pin source and knowledge revisions; detect diffs, map changed evidence to impacted concepts, mark stale, re-extract candidates and reconcile deletions/renames. Stage changes for validation and policy-based approval; preserve approved rules and report conflicts. Use atomic publication and rollback; handle concurrent changes.

## Deliverables
Refresh workflow and reviewable diff; knowledge steward proposes updates; human or authorized policy approves normative changes.

## Acceptance criteria and tests
Change endpoint, rule implementation and source filename in fixtures; verify stale detection, correct refresh, no-op idempotency and preservation of approved intent.

## Portable refresh and publication
Test clean/dirty snapshots, Git rename/delete handling, CRLF checkout differences, case-only renames, concurrent writers and interrupted publication on native operating systems. Use a portable locking/publication strategy or explicitly limit to one writer and enforce that limit. Preserve the previous valid revision on failure. Never require Unix-only permission or locking semantics.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
