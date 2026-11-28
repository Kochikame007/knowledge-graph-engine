# T05 — Generation and independent verification agents
Status: READY FOR REVIEW | Depends on: T04 | Requirements: R05 R03 R06 R18 R21 R23
Previous backlog: KG-05 KG-08 extension

## Implementation
Implement provider-neutral generation and verification interfaces, scoped candidate schema and fake adapters; separate context and permissions. Model API handlers, conditions, fallback, test assertions; verification independently checks original evidence, reject or mark uncertain.

## Deliverables
Agent instructions, adapter contract, candidate/verification outputs.

## Acceptance criteria
Inject invented provider controller, unsupported test claim and wrong fallback; verifier flags; fake generator cannot publish; deterministic operations work without model.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Provide capability gaps to agents; never infer unsupported internals; verify against original evidence. Record executable acceptance test evidence before review.

## v5 implementation delta
Add context agent adapter using T01 onboarding; fake role tests; integrate per-job source generation and independent verification with bounded role permissions.

## v5 acceptance
Agent cannot approve registry/source/publication; unknown membership asks user; resume without repeating accepted context.
Record executable test names and observed results in the handoff.
