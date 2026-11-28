# T03 — Evidence, trust and source safety
Status: READY FOR REVIEW | Depends on: T02 | Requirements: R03 R12 R17 R18 R22 R24
Previous backlog: KG-04

## Implementation
Implement pinned Git snapshot inventory, evidence lookup and digest checks; redact secrets before any agent sees source; define trust dimensions and safe parsers; prevent path escape and untrusted execution.

## Deliverables
Evidence registry, safe read interface, threat model and trust schema.

## Acceptance criteria
Missing or changed locator rejected; malicious source instructions ignored; secret sentinel absent in logs/prompts/exports; symlink and junction escapes denied.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Enforce pinned read-only snapshot, authorized roots, safe locators, redaction and no source execution for every adapter. Record executable acceptance test evidence before review.

## v5 implementation delta
Add metadata/source/model-egress permissions, context provenance, safe credential handling, and approved acquisition contract.

## v5 acceptance
Mock unauthorized org denied before enumeration; source denied until approved; no token in prompt/log/graph; partial visibility not complete.
Record executable test names and observed results in the handoff.
