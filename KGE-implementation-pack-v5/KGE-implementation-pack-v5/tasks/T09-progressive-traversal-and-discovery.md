# T09 — Progressive traversal and discovery
Status: READY FOR REVIEW | Depends on: T08 | Requirements: R10 R08 R17 R19 R21
Previous backlog: KG-07

## Implementation
Implement discover/get/expand/connections/traverse/paths/impact. Distinguish ownership, participation and dependencies; API hub; stable cursor and bounded traversal.

## Deliverables
Callable interfaces and query documentation.

## Acceptance criteria
Direct API entry and journey route return same ID; reverse dependency correct; cycles terminate; no duplicate nodes; limits return truncation; no invented internals.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Separate source discovery from published graph discovery; support direct entry at API/event/UI/library symbols; no unauthorized ingestion from query. Record executable acceptance test evidence before review.

## v5 implementation delta
Add enterprise/journey/Discovery navigation, direct entry and coverage status; distinguish membership from ownership and relevance.

## v5 acceptance
Expand both journeys to same app ID; relevant vs unknown applications distinct, direct API same ID, bounded traversal no duplicates.
Record executable test names and observed results in the handoff.
