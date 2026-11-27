# KG-06 — Deterministic graph compiler

**Status:** Implemented; deterministic CLI compilation and atomic publication tested on Windows  
**Depends on:** KG-05 (review its results first)

## Objective
Compile authoritative concept and symbol records into disposable graph indexes.

## Implementation tasks
Parse frontmatter and structured records safely; resolve typed targets and IDs; build forward and reverse adjacency lists and source indexes. Generate graph JSON and optional Mermaid projections from one source of truth. Pin schema/ontology versions and knowledge revision. Reject broken or unauthorized references; publish atomically only after validation.

## Deliverables
CLI compile command, deterministic output, reproducible revision metadata, no independent editing of graph JSON or catalog.

## Acceptance criteria and tests
Two unchanged compiles produce equivalent canonical graph content; a renamed concept retains identity; invalid input does not replace last valid index.

## Cross-platform compiler requirements
Use runtime-native filesystem APIs (Python pathlib or equivalent), explicit UTF-8, stable ordinal sorting and canonical serialization. Normalize only fields whose contract permits it; preserve semantic text and Git case. Use subprocess argument arrays without shell interpolation; discover Git and report missing dependencies. Use temporary files on the destination filesystem and a tested atomic publication strategy; handle Windows open-file/rename failures without corrupting the last valid index. Separate timestamps, local roots and machine diagnostics from canonical graph artifacts. For identical pinned source and authoritative knowledge inputs, compare canonical node/edge/evidence IDs and content digests across native OS runners. Test spaces, Unicode, CRLF/LF, shuffled input order, different checkout roots, case collisions, reserved filenames, symlink/junction escape attempts and publication failures. Keep optional rendering dependencies out of core traversal tests.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
