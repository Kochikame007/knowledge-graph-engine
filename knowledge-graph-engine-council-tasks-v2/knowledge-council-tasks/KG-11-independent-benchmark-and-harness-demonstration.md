# KG-11 — Independent benchmark and harness demonstration

**Status:** Not started  
**Depends on:** KG-10 (review its results first)

## Objective
Prove autonomous navigation and retrieval quality rather than count generated files.

## Implementation tasks
Create hand-authored expected facts and queries for synthetic fixture, then regression-test PiggyMetrics and Spring PetClinic. Pin repository revisions and explicitly authorize paths. Compare graph-only answers with independent source-only analysis; measure precision, recall, evidence accuracy, retrieval coverage and token consumption. Test source mutations and adversarial knowledge content.

## Deliverables
Repeatable evaluation report and end-to-end harness scenario from requirement to impact plan and test selection; report blockers and unknowns.

## Acceptance criteria and tests
Demonstrate correct paths and evidence, no unsupported claims, bounded retrieval and safe behavior on missing or conflicting knowledge; record actual metrics, not invented thresholds.

## Cross-platform release gate
Run the same trusted fixture suite and pinned benchmark inputs on native Windows, Linux and macOS CI runners. Verify runtime and architecture explicitly; add Apple Silicon and Intel jobs before claiming both are supported (runner availability may require separate infrastructure). Compare canonical graph digests and normalized traversal results in an aggregation job; do not compare volatile run metadata or Mermaid renderer pixels. Exercise initialization, inventory, compilation, validation, forward/reverse traversal, evidence resolution, diagram generation, refresh and bounded context. Record OS, architecture, runtime, Git version, source/knowledge revisions, tests, skips, failures and digests. Local WSL or Docker Linux tests are useful but cannot replace native macOS or Windows tests. A platform not exercised remains unverified. See CROSS-PLATFORM-TESTING.md for setup and CI example.

## Execution instructions
- Inspect the current implementation and remaining architecture sections available locally before changing anything. Identify already implemented capabilities and avoid duplicate work.
- Propose a small plan and affected files; implement only this task. Preserve backward compatibility where practical or document migration.
- Use file-based Git/Markdown/YAML/JSON storage and deterministic local tools. No vector database, embeddings pipeline, graph database or external service.
- Do not inspect unapproved repositories, execute untrusted project scripts, or weaken access/approval controls.
- Preserve the Knowledge Graph Engine cross-platform contract (KG-01). Consult CROSS-PLATFORM-TESTING.md.
- Run relevant trusted tests and record actual results. Do not mark untested behavior as verified.

## Review handoff
Record changed files, design decisions, tests and results, remaining gaps, compatibility issues and any deviations. Stop at this task boundary for review before proceeding.
