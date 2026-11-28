# Simulated architecture council and decision records
This is a simulated review from architectural perspectives, not consultation with external architects. Decisions are proposed for owner approval and G00 validation against current code.

| Perspective | Recommendation | Risk/control |
|---|---|---|
| Product owner | Guided conversation with one/multiple source scope; existing graph operations separate | Avoid asking for technical facts discoverable from source |
| Enterprise architect | Organizational context optional; participation distinct from ownership | No fake app codes or guessed Discovery relevance |
| Knowledge graph architect | Stable technical IDs and explicit association deltas | Null-owner collisions; approved migration and identity diff |
| Software architect | Deterministic session state machine over existing runtime/queue | Duplicate orchestration; one authoritative execution state |
| Agentic architect | Specialized roles and provider-neutral adapters; planning optional AI | Six separate services not required; no unrestricted role privileges |
| Security architect | Context/metadata/content/egress distinct; three approval gates | Document injection, credentials, stale approvals; fail closed |
| Quality architect | Full public repo workflow, independent facts, negative tests and measured unknowns | Avoid fixture overfitting and claimed universal extraction |
| DevOps architect | Final exact SHA native CI; resumable operational state | Earlier reports not final validation; no automatic remote writes |
| Information architect | Dynamic hierarchy and task context with evidence | No duplicate graphs or entire graph dump; filter before ranking |

## Proposed ADRs
- G-ADR01: Two source cardinalities, optional business taxonomy. Alternatives separate per-scope pipelines or synthetic default app codes rejected for duplication and false semantics.
- G-ADR02: Deterministic lifecycle coordinator, AI-assisted context/planning. Alternative all-powerful LLM orchestrator rejected for enforceability/recovery; reuse existing queue not new competing queue.
- G-ADR03: Mandatory preflight before generation, staged metadata/content permissions. Alternative require all business/technical knowledge upfront rejected as circular; alternative best-effort silent partial ingestion rejected.
- G-ADR04: Stable registry IDs independent of organizational associations; workspace authorization boundary separate from semantic hierarchy. Existing enterpriseId compatibility mechanism to be selected after impact audit. No change to old IDs without reviewed migration.
- G-ADR05: Document/form/manifest/headless converge on same validated contracts. Raw text is untrusted, profile refs only, approval binds normalized delta. No raw credentials or instructions as policy.
- G-ADR06: Existing roles extended; independent generation/verifier retained. Optional retrieval agent and planning role can be deterministic + model assistance. Avoid mandatory model for compiler/queries.
- G-ADR07: Canonical graph remains single source; projections transient/derived. Context Resolver owned by KGE; full Context Orchestrator owned by future harness, not V5.
- G-ADR08: Split standalone product and actual enterprise readiness evidence. F09 blocked until approved real integration; cannot close via synthetic org. Formal acceptance decision remains user-owned.

## Decisions still requiring owner review
Approval of optional hierarchy schema/migration (especially operational enterpriseId); whether direct repo participation in Discovery without app code is desired (default preserve existing semantics and report missing mapping); explicit batch narrowing policy; exact CLI UX and mode default (recommend ask once, deterministic possible); public repo scope and authorized model egress; final acceptance split. No additional enterprise credentials assumed. These decisions are not blockers to initial investigation.
