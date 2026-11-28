# Baseline evidence and known gaps
Source inspected: `/mnt/data/knowledge-graph-engine(2).zip`, inner `knowledge-graph-engine/`. Specifications under `KGE-implementation-pack-v5/KGE-implementation-pack-v5/`; also previous `KGE-V5-Release-Candidate-Gap-and-Remediation.md`. Current agent's new changes not available. Findings are static inspection; tests not executed for this addendum.

| Existing source | Observed | Action |
|---|---|---|
| ONBOARDING-PROTOCOL.md steps 1–7 | Already specifies ask only missing, approved docs, deterministic fallback, three approvals, metadata then exact scopes, pin, resume/headless | Extend existing protocol, not replace |
| ARCHITECTURE.md sections 1–8 | Local-first contributions, shared canonical graph, explicit mappings, independent roles, atomic publication, bounded retrieval | Preserve |
| AGENT-INSTRUCTIONS.md | One task at time, no unauthorized writes/access, typed proposals, reviewer gate | Retain |
| registry.py `FIELDS`, `OWNERS`, `_validate_records`, `_collect_input`, `_merge` | application/repository appCodeId required; module ownership compares app codes; empty setup asks appCodes; appCodeId immutable under merge guard | Confirmed conflict for standalone and approved membership transitions; investigate migration |
| runtime.py `_ownership`, `IngestionRuntime.run_next` | direct appCodeId indexing and selection of apps by matching code | Prevent null owner grouping; explicit ownership and fingerprints |
| reconcile.py around lines 281–282 | constructs repository/application owner maps from required appCodeId | Audit downstream checks and graph IDs |
| agents.py `propose_context` | optional adapter over structured form; filters allowed fields; requires enterpriseId and context egress; no raw Markdown contract shown | Reuse role, add bounded document normalization and diagnostics, don't bypass setup |
| onboarding.py `SourceOnboarding.bind/approve/resume` | existing source binding/approval/resume API | Reuse |
| ingestion_plan.py `plan_ingestion` | approved SourceScope, registry revision, deduplicated pinned repo jobs, plan digest | Extend adaptive plan/readiness, retain queue |
| __main__.py parser / CLI `_prompt` | setup manifest/noninteractive, discover requires app-code, explicit context seeds | Guided facade and explicit URL path; retain legacy commands |
| context.py `ContextRequest`, `HarnessContext.resolve`, `request_update` | mandatory discovery_id and valid Discovery node, seed-based traversal; authorization keyed by Discovery | Generalize scoped retrieval; backward compatibility and leakage tests |
| PROGRESS.md F02/F03/F04/F01/F05/F06 | receipt integrity, coverage, combined mode, CLI, engineering, grouping reported | Do not reimplement without defect evidence |
| PROGRESS.md F07 | warehouse 10/10 facts, 4/4 negative, 7/7 digest, order equivalence; live one trial per mode; public selected controller/POM samples | Full repo validation remains new acceptance evidence |
| PROGRESS.md F08 | 108 tests on four native runners at 97e7962, matching digests, run 45949038942 | Historical reported evidence; final candidate rerun |
| PROGRESS.md F09/F10 | enterprise blocked; no enterprise source accessed; no tag/release | Keep blocked; owner review |

No claim that every proposed feature is absent. Audit current agent's findings and actual latest tree in G00 before choosing changes. Earlier F01–F10 gap report was inspected for scope and traceability; its original known defects may already be fixed in current code. No source modification, model execution or external CI verification performed here.
