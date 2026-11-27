# T10 — Freshness, incremental maintenance and rollback
Status: READY FOR REVIEW | Depends on: T09 | Requirements: R11 R09 R22 R23 R24
Previous backlog: KG-10

## Implementation
Map Git diff to evidence and extraction dependencies; stale overlay; scoped re-extraction, deletion/rename reconciliation; steward creates proposal; CAS and approval invalidation; auditable rollback.

## Deliverables
Refresh/status/rollback operations and audit trail.

## Acceptance criteria
Modify POM/config/controller/workflow; only impacted assertions refreshed; normative conflict retained; concurrent proposals reject stale base; rollback restores content but not false freshness.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.

## v5 implementation delta
Manual re-enumeration and scoped refresh; new/renamed/archived/absent candidate proposals; queue resume and reuse after source changes.

## v5 acceptance
One new repo added; missing repo not deleted; stale source forces refresh; unchanged shared repo not reindexed; rollback audited.
Record executable test names and observed results in the handoff.
