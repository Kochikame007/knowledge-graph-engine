# KG-08 — Validation and coverage

**Status:** Complete for the local Windows baseline; native Linux/macOS checks remain pending
**Depends on:** KG-07 (review its results first)

## Objective
Prevent structurally valid but misleading graphs from reaching agents.

## Implementation tasks
Add structural, semantic, navigational and evidence checks; distinguish errors from warnings and deterministic checks from source-review findings. Track coverage per category and extraction scope, including partial, not indexed, stale, restricted and complete-for-scope. Enforce repository boundary with no automatic fallback.

## Deliverables
Machine-readable report with severity, IDs, evidence and remediation; explicit unknowns; gate publication on blocking failures.

## Acceptance criteria and tests
Fixtures detect duplicate services, dangling links, misleading unresolved edges, false test claims and invalid repository paths; empty knowledge is not confirmed absence.

## Platform safety validation
Run negative tests for parent traversal, outside-root links, Windows junctions/reparse points where supported, absolute and drive-relative paths, case collisions, invalid filenames, malformed encodings and inaccessible files. Fail closed on uncertain containment. Report unsupported or skipped OS-specific checks with reasons; do not count them as passes.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
