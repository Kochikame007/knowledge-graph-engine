# T01 — Baseline and registry
Status: READY FOR REVIEW | Depends on: None | Requirements: R01 R16 R13 R17 R19 R21 R22 R24
Previous backlog: KG-01

## Implementation
Inspect actual repo and v2 gaps; pin profile/spec or record unverified compatibility. Record current tree and authority map; implement registration and scope resolution, approved journey links and optional nested app codes. Set up native CI smoke tests.

## Deliverables
Registry/schema, ADR decisions, migration plan, CI smoke workflow.

## Acceptance criteria
Two repos, one journey, shared app in second journey; reject unknown roots, containment cycles, case collisions and unauthorized scope.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Implement interactive/headless onboarding, approved registry and separate machine bindings, source identity/revision verification, bounded inventory and module candidate discovery. Test all bootstrap negative cases in DISCOVERY.md. Record executable acceptance test evidence before review.

## v5 implementation delta
Implement approved enterprise registry, interactive/headless context onboarding, proposed registry delta and stable ID reuse. Define provider inventory contract and mock (actual GitHub adapter T04); establish registry approval and source scope records. Review exact prefix and unknown hierarchy; no graph publication.

## v5 acceptance
Two journeys, two Discoveries sharing app code, missing data no writes, repeated onboarding reuses IDs, unauthorized scope denied. Legacy direct journey links preserved pending migration.
Record executable test names and observed results in the handoff.
