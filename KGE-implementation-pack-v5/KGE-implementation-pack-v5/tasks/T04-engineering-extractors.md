# T04 — Engineering extractors
Status: READY FOR REVIEW | Depends on: T03 | Requirements: R04 R06 R18 R19 R22 R23
Previous backlog: KG-05 KG-08 extension

## Implementation
Parse Maven direct declarations, parent/BOM/plugin/profile metadata, package/project JSON, Spring config and binding references, GitHub Actions jobs/needs/reusable refs. Define adapter interface for Helios and unsupported formats; optional Gradle/Docker/lockfile adapters only if supported.

## Deliverables
Deterministic candidate records and coverage reports per format.

## Acceptance criteria
Fixture POM dependency and config usage and workflow needs match expected facts; inherited version stays unresolved; no scripts run; missing Helios definition marked unsupported/not indexed.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Implement trusted adapter registry and capability discovery; Java, TypeScript, Python extraction fixtures, multi-module detection and overlap handling. Test adding a fake adapter without modifying core. Record executable acceptance test evidence before review.

## v5 implementation delta
Implement GitHub/local inventory adapters, bounded pagination, exact prefix and exclusions, candidate preview, classification after source access. Define queue records/checkpoint interfaces; T08 owns publication integration.

## v5 acceptance
Offline inventory fixture matches expected; partial/error results explicit, no clone before approval, rename stable ID and no deletion on absence.
Record executable test names and observed results in the handoff.
