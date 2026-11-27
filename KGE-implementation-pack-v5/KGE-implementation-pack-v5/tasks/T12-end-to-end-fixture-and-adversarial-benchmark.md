# T12 — End-to-end fixture and adversarial benchmark
Status: READY FOR REVIEW | Depends on: T11 | Requirements: R14 R06 R17 R18 R19 R20 R21 R22 R23 R24 R25
Previous backlog: KG-11

## Implementation
Turn fixture ground truth into executable tests; evaluate consumer-first/provider-first, mutations, unsupported formats, conflicts, duplicate calls and malicious input. Compare independent source-only answer and graph-only answer.

## Deliverables
Repeatable evaluation and metrics, failure examples.

## Acceptance criteria
All critical expected assertions and negative cases pass; record precision/recall by class, evidence accuracy, context bytes and latency; no invented coverage.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Run portability fixtures and discovery negative cases; compare equivalent semantic shape, not identities across distinct providers. Test extension adapter and unsupported coverage. Record executable acceptance test evidence before review.

## v5 implementation delta
Execute enterprise offline fixture and AT01–23,25 including multi-journey incremental onboarding, ambiguous prefix, page failure, queue crash and approval rejection. Compare independent source-only vs KGE-assisted harness with same authorized source access; optionally graph-only factual Q&A separately.

## v5 acceptance
All applicable critical fixture assertions and negative tests pass; record precision/recall, context, task success, observed model limitations.
Record executable test names and observed results in the handoff.
