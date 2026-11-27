# KG-09 — Harness context resolver and autonomy

**Status:** Callable resolver complete; native Linux/macOS checks and host-specific identity-provider wiring remain pending
**Depends on:** KG-08 (review its results first)

## Objective
Deliver bounded task-specific knowledge without requiring agents to read the whole bundle.

## Implementation tasks
Define request with application, authorized principal, task, seed IDs/search, edge types and budgets. Return revision, concepts, paths, evidence, constraints, conflicts, coverage, omissions and truncation. Implement iterative retrieval and explicit proceed/expand/blocked outcomes. Enforce access in tools before data reaches model, including indexes and paths; treat retrieved text as untrusted data.

## Deliverables
Callable resolver and persona-specific retrieval defaults; separate knowledge from workflow state and run artifacts; no automatic approval or permissions from retrieved content.

## Acceptance criteria and tests
Given a requirement, resolve affected rule, code, dependencies and tests; missing critical evidence blocks or requests more context; restricted data is not leaked.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
