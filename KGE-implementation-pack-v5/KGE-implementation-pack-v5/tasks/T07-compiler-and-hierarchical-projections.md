# T07 — Compiler and hierarchical projections
Status: READY FOR REVIEW | Depends on: T06 | Requirements: R08 R13 R18 R19 R21
Previous backlog: KG-06

## Implementation
Compile canonical nodes, typed forward/reverse and evidence indexes; stable serialization; generate journey/app/repo and engineering projections with lazy groups and derived proof. Build candidate output only until publication.

## Deliverables
Compiler CLI/library, deterministic graph JSON, optional Mermaid.

## Acceptance criteria
Canonical digest stable on repeated compile and checkout path changes; one API in multiple projections; collapsed summary replaced by visible exact link; invalid candidate not accepted.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Compile common records without framework branches; omit absent hierarchy levels. Record executable acceptance test evidence before review.

## v5 implementation delta
Compile Discovery projection alongside journey/app/repo views; direct legacy link handling, group app-code inventory separately from confirmed relevant applications.

## v5 acceptance
Shared code visible by references, dedup counts; no redundant summary, no restricted counts, unknown participation not displayed as fact.
Record executable test names and observed results in the handoff.
