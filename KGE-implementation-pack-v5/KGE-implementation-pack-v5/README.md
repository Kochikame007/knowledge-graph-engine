# Knowledge Graph Engine (KGE) — v5 MVP implementation baseline

> **Historical implementation sequence · 28 November 2026.** The original T01–T14 plan below documents the V5 baseline. Follow [shared agent instructions](../../AGENTS.md) and the [active roadmap](../../KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) for current work. The applicable contracts and acceptance criteria in this pack remain available.

Status: specification frozen for implementation review; no engine implementation or acceptance test results are implied. Supersedes v4; 14 task IDs retained. Existing physical knowledge repository layout remains unchanged. This pack is a development aid, not a replacement knowledge repository.

## Start here
1. Read COUNCIL-REVIEW.md, ARCHITECTURE.md, REQUIREMENTS.md, DECISIONS.md, ENTERPRISE-CONTEXT.md and AGENT-INSTRUCTIONS.md.
2. Reconcile the actual local implementation, existing schema and layout. Read T01 and its linked specifications. Record decisions and gaps, implement only T01, test, stop for review. Use IMPLEMENTATION-GUIDE.md for sequencing and runbook.
3. Work through T02–T14. Start each task with the prior handoff and end with actual test evidence.
4. Execute TEST-PLAN.md, ACCEPTANCE-MATRIX.md and RELEASE-CHECKLIST.md. Native CI template is manual; use synthetic/public code, not unauthorized corporate data.

## Frozen product
Enterprise → multiple Journeys → Discoveries → participating App Codes → registered repositories → applications/modules → entry points → semantic connections. Membership is not ownership. Shared entities exist once. Enterprise Context Agent collects missing business context; authorized GitHub inventory matches app-code prefixes; approved repositories enter a sequential resumable queue. Generation/verification/steward roles propose, deterministic engine validates and publishes only approved changes. One authoritative file-based model with generated repository, app-code, Discovery and journey views. Engineering facts include configuration, dependencies, build and CI/CD. Read-only nested explorer is required at MVP release; advanced live observability deferred. No database, embeddings, distributed federation, automatic deployment or mandatory cloud service.

## Documents
- ARCHITECTURE, REQUIREMENTS, CONTRACTS, DECISIONS, TRACEABILITY: baseline design and acceptance trace.
- ENTERPRISE-CONTEXT, ONBOARDING-PROTOCOL, REPOSITORY-DISCOVERY, INGESTION-LIFECYCLE: new v5 workflows.
- DISCOVERY, EXTRACTOR-CONTRACT: technical and source discovery.
- AGENT-INSTRUCTIONS, IMPLEMENTATION-GUIDE, PROGRESS: execution and review.
- TEST-PLAN, ACCEPTANCE-MATRIX, RELEASE-CHECKLIST: validation and release gates.
- fixtures/enterprise: offline GitHub inventory and independent expected outcomes; existing consumer/provider and portability fixtures retained.

## Release gates
M1 T04: registry, scoped GitHub inventory, pinned inputs and structured facts. M2 T08: two repos independently proposed, validated, approved, reconciled and published. M3 T11: query/context, refresh and authorization. M4 T13: offline fixtures, public evaluation, native OS verification. M5 T14: read-only hierarchical explorer and final 25 acceptance scenarios. If a required gate fails, label MVP incomplete; do not redefine requirements to pass.

Open dependencies: actual enterprise meaning/cardinality of Discovery and Journey, exact naming delimiter/host/auth policy, Helios definitions, source access permissions, current KGE implementation and exact OKF specification. Confirm in T01 or track explicit coverage blockers. Fixtures are extraction-only, not runnable production apps. The selected initial OS matrix is Windows x64, Linux x64, macOS ARM64 and Intel. Other OS/CPU targets unverified. Language-extensible does not mean every language is supported.
