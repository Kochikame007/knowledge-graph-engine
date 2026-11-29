# Implementation guide and developer runbook

> **Planning references superseded · 28 November 2026.** Keep the applicable execution and role contracts below. Use [shared agent instructions](../../AGENTS.md) and the [active roadmap](../../KGE-ARCHITECTURE-AND-ROADMAP.md) to select work.

## Before T01
Extract this pack outside authoritative knowledge. Create development branch; inspect actual KGE files, runtime, tests, registry schema and graph authority. Record existing capabilities and migrations in task handoff. Reuse existing implementation (Python baseline, no mandated rewrite). Choose dependencies only with portability and security review. Establish local test runner and Windows smoke tests. Do not grant source or model egress access by default. Do not change current folder layout.

## Build order
T01 registry + mock onboarding → T02 ontology → T03 source safety → T04 deterministic discovery/extraction → T05 agent role contracts → T06 reconciliation → T07 compiler/projections → T08 protected publication/queue → T09 traversal → T10 refresh/rollback → T11 bounded context → T12 independent benchmarks → T13 native matrix → T14 basic explorer. Each task depends on previous acceptance. T01 may define contracts used later; no premature implementation of all stages. Use stubs marked NOT IMPLEMENTED for future interfaces. Demonstrate a thin end-to-end vertical slice at T08 before expanding queries.

## Suggested module boundaries (logical, not folder migration)
registry, onboarding, inventory providers, snapshot reader, extractor registry, agents, candidate validation, identity reconciliation, compiler/projections, proposal/approval/publisher, queue, stewardship, query/context, explorer. Use typed errors and structured output; no source-specific branches in core. Source access and writer must run under enforced different permissions if agents are untrusted. A single Windows user with full write access is not a security boundary.

## First coding prompt
Implement T01 from v5 against the existing KGE repository. Read README, architecture, requirements, contracts, decisions, discovery and onboarding documents, agent instructions and progress. Inspect current files and propose a small plan, including authority map, migration and open decisions. Reuse existing code. Do not alter repository folder layout. Use fake inventory for tests; do not access live enterprise sources until approved. Implement T01 only, run its acceptance tests and record actual results, update progress and stop for review.

## Local fixture setup (Windows or Unix)
Run `python examples/prepare-fixtures.py --destination <new-scratch-directory>` from pack root with Python and Git installed. Script copies synthetic extraction inputs, initializes separate Git repos with local synthetic author configuration, commits and prints actual revisions. It does not install dependencies or access network. Use generated bindings for local onboarding; enterprise fixture pages are mock metadata, not live GitHub repos. Never treat fixture snippets as buildable production code. Use your actual engine commands once implemented. Illustrative CLI below is a contract example, not runnable today.

```text
kge setup --interactive
kge discover-repositories --scope <approved-scope-id>
kge approve-source-scope <proposal-id> --digest <reviewed-digest>
kge plan-ingestion --scope <approved-scope-id>
kge run-next --plan <plan-id>
kge review <knowledge-proposal-id>
kge approve <knowledge-proposal-id> --digest <reviewed-digest>
kge publish <knowledge-proposal-id>
kge ingestion-status --plan <plan-id>
kge expand --id discovery:fund-switch
kge trace --id api:provider:eligibility --direction incoming
```

## Review handoff template
- Task / commit / reviewed prerequisite:
- Requirements and acceptance IDs:
- Files changed and why:
- Existing code reused; migration and rollback:
- Test command / environment / actual result (pass/fail/skipped):
- Source, adapters, graph and coverage gaps:
- Security boundaries tested / untested:
- Open decisions and next task dependency:
- Status READY FOR REVIEW, PARTIAL or BLOCKED; reviewer alone accepts.

## CI and costs
Copy examples/cross-platform.yml into the implementation repo only after adapting install/test/digest commands. Manual trigger controls private repo compute usage. Check current runner availability, billing and budget in GitHub. No credentials or corporate source on personal runners. Run deterministic fixture graph compiler on all four native environments; real LLM quality is a separate evaluation, not byte-equivalence gate. WSL is optional Linux smoke testing, not a macOS test.
