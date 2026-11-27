# KG-07 — Graph traversal and discovery

**Status:** Implemented; bounded CLI discovery and path tests pass on Windows  
**Depends on:** KG-06 (review its results first)

## Objective
Expose predictable search, traversal and impact analysis to the harness.

## Implementation tasks
Implement getConcept, findConcepts, getNeighbors, traverse and findPaths using local identifiers/text and adjacency indexes. Support incoming/outgoing/both, edge filters, depth/node limits, cycle detection, stable ordering, explicit truncation and unresolved status. Return actual paths, not only node lists.

## Deliverables
CLI or callable library with documented request/response contracts; no vector search or graph database.

## Acceptance criteria and tests
Test cycles, reverse impact, multiple paths, missing IDs, empty results and budget limits; reverse traversal must preserve original edge semantics.

## Portable CLI contract
Expose the same arguments, JSON result schema and exit semantics on Windows, macOS and Linux. No reliance on Bash, PowerShell, grep or sed inside core traversal. Test native invocation from a directory containing spaces; equivalent traversal requests against equivalent graphs must produce equivalent ordered results.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
