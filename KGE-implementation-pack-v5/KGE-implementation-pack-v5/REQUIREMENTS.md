# Requirements

All requirements are P0 for MVP; R15 requires basic read-only explorer only, advanced live replay deferred. SHALL requirements are proposed acceptance baseline.

| ID | Area | Requirement |
|---|---|---|
| R01 | Registry and scope | Explicit journey/Discovery/app/application/repository/module registration; reject unknown roots and ownership cycles. |
| R02 | Identity and authority | Stable canonical IDs, provider definitions versus consumer assertions, alias/tombstone handling; one authority per fact. |
| R03 | Evidence and trust | Snapshot, locator, digest, source kind and assertion support; independent verification, approval, freshness and lifecycle. |
| R04 | Structured extraction | Parse POM, package/project JSON, config, GitHub workflows; distinguish declared/effective/observed; unsupported Helios explicit. |
| R05 | Semantic generation | Scoped agent produces candidate business, API, code, invocation, fallback and test assertions; no fabricated internals. |
| R06 | Validation and coverage | Structural, evidence, semantic and regression checks; honest denominators; conflicts and unsupported verification block as policy dictates. |
| R07 | Reconciliation | Add repo independently; resolve exact provider references only with evidence; ambiguous references remain unresolved; ingestion order independence. |
| R08 | Compilation and projections | Deterministic graph indexes, hierarchical views, derived summaries with proof, no redundant displayed edges. |
| R09 | Governance and publication | Reviewable diff, independent human approval bound to digest/base, atomic active revision switch, immutable history and rollback. |
| R10 | Traversal | Typed directions, pagination, cycles, stable ordering, bounded paths and impact; explicit unknowns/truncation. |
| R11 | Freshness and concurrency | Scoped Git diff refresh, stale state, deletion/rename, no lost updates; stale proposal revalidation and approval. |
| R12 | Harness and access | Trusted caller identity; access filtering before retrieval, bounded context, update request only; no secret leakage or instruction execution. |
| R13 | Portability | Native Windows/Linux/macOS x64/ARM; canonical output digest equality, path and filesystem safety. |
| R14 | Quality benchmark | Independent ground truth, precision/recall/evidence accuracy, mutation and adversarial tests; actual results recorded. |
| R15 | Explorer | Read-only nested ownership/participation view, meaningful crosslinks, evidence, coverage and recorded traversal inspection; live animation/replay optional. |
| R16 | Compatibility | Preserve current physical layout; migrate authority deliberately; no vector/graph DB, embeddings, mandatory hosted runtime or deployment. |

## Nonfunctional acceptance
- Deterministic graph operations require no LLM; unchanged compile digest identical.
- No unsupported claim labeled verified; no duplicate canonical API; no unauthorized publication or access leaks in controlled tests.
- Query limits include depth, nodes, edges, response bytes and time/work budget; explicit partial result, never silently truncate.
- Initial benchmark target: all hand-authored critical facts and negative assertions pass; report precision/recall by class on larger repos rather than claim completeness.
- Record performance baseline with fixture size, hardware, elapsed time and output bytes; set production SLO only after measurement.


## Discovery and technology extensions
| ID | Area | Requirement |
|---|---|---|
| R17 | Discovery and onboarding | Interactive setup and headless manifest; approved enterprise registry and authorized source bindings; no guessed ownership, fallback, automatic cloning or out-of-scope scan; pinned snapshots and typed missing-input errors. |
| R18 | Technology extensibility | Trusted extractor registry, module-scoped polyglot detection, common candidate schema, explicit capability and conflict handling; add adapter without changing core. |
| R19 | Codebase independence | Support single/multi-module/monorepo, library, frontend, backend, infra and delivery-only layouts; optional entry-point groups and no mandatory controllers. Unsupported knowledge explicitly reported. |
| R20 | Portable verification | Java, TypeScript, Python and mixed/unsupported fixture tests; equivalent canonical outputs across initial four native runners; record untested OS/CPU combinations. |

## v5 enterprise and delivery requirements
| ID | Area | SHALL requirement |
|---|---|---|
| R21 | Enterprise context | Support incremental multi-journey/multi-Discovery registration, shared app codes, explicit participation provenance, context agent and deterministic form/import fallback; no inferred enterprise ownership. |
| R22 | GitHub discovery | Enumerate approved host/org metadata with bounded pagination, exact configured app-code prefix, stable provider identity, exclusions and incomplete visibility diagnostics; no source access before explicit scope approval. |
| R23 | Ingestion queue | Deduplicate repo jobs, pin revisions, process sequentially, checkpoint/resume/retry safely, reuse accepted matching contributions, preserve prior revisions on failure and require fresh approval on stale base. |
| R24 | Scope and governance | Separate registry, source and semantic approvals; review changed mappings/new/renamed/archived candidates; no automatic removal on missing inventory; application relevance distinct from app-code membership. |
| R25 | MVP release | All AT01–25 mandatory against defined fixtures/native matrix; record public benchmark and authorized GitHub smoke results or blockers. Basic nested explorer required, advanced replay deferred. No claims of unsupported technologies or production isolation. |
