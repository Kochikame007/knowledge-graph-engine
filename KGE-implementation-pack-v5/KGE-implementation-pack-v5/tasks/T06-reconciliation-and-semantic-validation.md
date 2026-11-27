# T06 — Reconciliation and semantic validation
Status: READY FOR REVIEW | Depends on: T05 | Requirements: R02 R06 R07 R18 R21 R23 R24
Previous backlog: KG-02 KG-03 KG-08

## Implementation
Implement staged contribution merge, external reference matching using approved mapping and route identity, conflict/duplicate detection, coverage and ownership checks. Preserve distinct owner assertions; reindex consumer only as necessary.

## Deliverables
Candidate diff and validation report, binding resolver.

## Acceptance criteria
Consumer first vs provider first produce same semantic projection; ambiguous provider remains unresolved; identical method/path on other provider not merged; refresh cannot delete other repo facts.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Reconcile normalized cross-language interfaces with scoped provider identities; detect conflicting adapter assertions. Record executable acceptance test evidence before review.

## v5 implementation delta
Reconcile shared registry IDs and repo contributions across journeys; check stable provider identity, partial inventory never retires facts, preserve relevance unknown.

## v5 acceptance
Second journey reuses same app/API; same repo new name same ID with review; provider-first and consumer-first semantic equivalence.
Record executable test names and observed results in the handoff.
