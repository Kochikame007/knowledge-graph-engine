# KG-02 — Stable concept identity and granularity

**Status:** Implemented; native macOS validation pending  
**Depends on:** KG-01 (review its results first)

## Objective
Make concepts identifiable independently of file moves without creating a Markdown file for every method.

## Implementation tasks
Define namespaced stable logical IDs, path mapping, alias and rename policy. Use concept files for domain and architecture; compact structured records for symbols and call sites. Define collision handling and external/unresolved identities.

## Deliverables
Identity rules and examples for rules, components, APIs, symbols and tests; generated ID-to-path index; no duplicate internal/external entities.

## Acceptance criteria and tests
Move a concept file and retain its logical ID; duplicate IDs fail; two APIs with identical paths but different owners do not merge.

## Cross-platform identity tests
Logical IDs must not depend on checkout location, drive letter, separator, OS, locale or enumeration order. Preserve Git path case; do not blindly lowercase paths. Reject or explicitly report case-folding and Unicode-normalization collisions and Windows-incompatible filenames before publication. Test moves and paths containing spaces and non-ASCII characters.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
