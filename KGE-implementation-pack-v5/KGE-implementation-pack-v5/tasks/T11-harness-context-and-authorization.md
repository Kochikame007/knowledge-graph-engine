# T11 — Harness context and authorization
Status: READY FOR REVIEW | Depends on: T10 | Requirements: R12 R10 R17 R21 R24
Previous backlog: KG-09

## Implementation
Inject authenticated caller context; filter before graph summaries and traversal; enforce bytes/depth/nodes/edges/work budgets; context sufficiency and update request mechanism. Test raw export boundary and restricted refs.

## Deliverables
Context API, policy enforcement, safe update requests.

## Acceptance criteria
Requirement retrieves actual paths/constraints/evidence; missing critical knowledge blocked; no restricted node/edge/count leakage; agent cannot publish or deploy.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Harness may request onboarding but cannot grant source access; missing knowledge returns bounded gap diagnostics. Record executable acceptance test evidence before review.

## v5 implementation delta
Discovery-aware context and safe onboarding/update request, policy filter before counts and projections.

## v5 acceptance
Harness cannot grant membership/source access or publish; restricted cross-journey references do not leak; missing critical facts block.
Record executable test names and observed results in the handoff.
