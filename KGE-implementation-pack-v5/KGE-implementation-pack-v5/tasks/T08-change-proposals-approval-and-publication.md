# T08 — Change proposals, approval and publication
Status: READY FOR REVIEW | Depends on: T07 | Requirements: R09 R07 R23 R24
Previous backlog: KG-10 extension

## Implementation
Create KCP with source/base/digest, review diff and reports; trusted human approval and protected publisher; implement lock, CAS, immutable snapshot and active pointer, Git audit/recovery.

## Deliverables
Proposal/review/approve/publish interfaces, permission and recovery tests.

## Acceptance criteria
Publish A then B, bind external reference; unapproved/tampered proposal denied; simulated crash leaves previous graph readable; readers pin consistent revision.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.

## v5 implementation delta
Wire queue to all three gates and atomic publication, durable checkpoints, reuse, retry/defer/cancel and recovery after publication-before-status crash.

## v5 acceptance
Approve exact repo before read; reject semantic change leaves revision intact; resume cannot duplicate publication; stale base requires renewed approval.
Record executable test names and observed results in the handoff.
