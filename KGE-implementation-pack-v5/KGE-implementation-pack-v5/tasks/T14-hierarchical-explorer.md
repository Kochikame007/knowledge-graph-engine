# T14 — Required basic hierarchical explorer
Status: READY FOR REVIEW | Depends on: T13 | Requirements: R15 R08 R21 R25
Previous backlog: Explorer; advanced live observability deferred

## Implementation
Build read-only explorer consuming engine APIs or filtered export; journey/app/controller/API expansion, engineering groups, summary replacement, evidence/coverage inspector and inspect recorded trace events (replay optional). No separate traversal logic.

## Deliverables
Offline/local prototype or production UI, accessibility and test report.

## Acceptance criteria
Canonical API shown once per view; cross-service edge goes to owned target; collapsed summary proof inspectable; any replay labeled actual vs synthetic; no restricted export.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.

## v5 implementation delta
Required basic read-only nested explorer using same engine projection; journey/Discovery/app/repo/entry point and engineering groups, provenance and coverage; inspect recorded traversal. Live animation/replay optional, no separate graph semantics.

## v5 acceptance
Expand shared app and owned API once per view, precise crosslinks replace summaries, authorization-filtered export, AT21–23 and final release checklist.
Record executable test names and observed results in the handoff.
