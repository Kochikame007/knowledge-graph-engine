# KG-03 — Typed relationship ontology

**Status:** Implemented; typed endpoint and traversal tests recorded  
**Depends on:** KG-02 (review its results first)

## Objective
Make links meaningful to a machine rather than generic related-document references.

## Implementation tasks
Define canonical edge direction, allowed source and target types, cardinality where justified, evidence requirements and stable edge identity including call-site context. Start with HANDLED_BY, CALLS, IMPLEMENTED_BY, APPLIES_TO, DEPENDS_ON, USES_CLIENT, HAS_FALLBACK, COVERED_BY_TEST, ROUTES_TO and infrastructure relationships as needed. Keep ordinary Markdown links for human navigation; do not independently maintain inverse edges.

## Deliverables
Versioned ontology and profile examples; distinguish internal vs external operations and unresolved references; avoid generic edges as substitutes for known semantics.

## Acceptance criteria and tests
Reject invalid endpoint types; reverse traversal can be derived; an unknown endpoint never connects to a merely similar known endpoint.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
