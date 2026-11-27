# KG-04 — Evidence and knowledge trust

**Status:** Implemented; source trust and conflict-group checks pass on Windows  
**Depends on:** KG-03 (review its results first)

## Objective
Separate observed implementation, approved business intent and unresolved claims.

## Implementation tasks
Define source registry with immutable repository snapshots, relative paths and symbol or line locators; attach evidence to individual assertions/edges. Separate verification, approval, lifecycle and freshness; distinguish source code, config, tests, policy and user-provided facts. Define owner and sensitivity handling.

## Deliverables
Evidence schema, verification rules and conflict representation; avoid duplicate path fields and repeated commit data; test existence is not test coverage or passing execution.

## Acceptance criteria and tests
A rule conflicting with source remains visible as a conflict; generated metadata is not source code; unsupported verified claims are rejected.

## Portable evidence
Store Git-relative POSIX paths and pinned snapshot IDs; resolve them against an authorized local root using native APIs. Validate traversal, symlink/junction escapes, absolute paths, drive-relative paths and UNC inputs. Do not treat unversioned or dirty working trees as clean commit evidence; define a snapshot policy. Test CRLF/LF evidence locators without silently altering source bytes.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
