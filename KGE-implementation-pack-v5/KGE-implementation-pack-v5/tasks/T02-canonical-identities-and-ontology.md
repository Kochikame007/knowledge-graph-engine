# T02 — Canonical identities and ontology
Status: READY FOR REVIEW | Depends on: T01 | Requirements: R02 R07 R18 R19 R21 R24
Previous backlog: KG-02 KG-03

## Implementation
Define IDs, aliases, owner and contribution scope separately; type matrix, reference binding records, call-site identity and compact attributes. Design migration from legacy nodes/edges without loss.

## Deliverables
Versioned schema and ontology, ID resolver, migration map.

## Acceptance criteria
Same endpoint in different providers distinct; same API in two journeys one identity; two call sites preserved; no inverse duplicates; rename retains approved ID.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Define optional EntryPointGroup and neutral EntryPoint types; preserve language-specific metadata without mandatory controllers. Test library, event and UI entry points. Record executable acceptance test evidence before review.

## v5 implementation delta
Add Discovery and explicit participation edge types; host-scoped repo identity, reviewed alias/rename, separate relevance from ownership.

## v5 acceptance
Shared app code once, same name distinct provider IDs, optional many-to-many membership, no fake Discovery or duplicate API.
Record executable test names and observed results in the handoff.
