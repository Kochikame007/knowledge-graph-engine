# T13 — Native portability and public-repo release gate
Status: READY FOR REVIEW | Depends on: T12 | Requirements: R13 R14 R20 R25
Previous backlog: KG-11

## Implementation
Run same trusted fixture on Windows, Linux, macOS ARM and Intel; verify runtime architecture and graph digest across jobs. Evaluate pinned public PiggyMetrics and PetClinic (authorized checkout); document actual gaps.

## Deliverables
CI matrix, digest comparison, benchmark and release report.

## Acceptance criteria
Four jobs report actual OS/architecture and equivalent canonical outputs; unsupported runner explicitly blocked, not claimed passed; public source evaluation independently sampled.

## Execution and review
Read AGENT-INSTRUCTIONS.md and architecture/contracts. Inspect current implementation and dependency handoff. Write a small implementation plan, identify reused code and exact files. Implement only this task; create automated tests for each criterion and record commands/results. If a dependency, source or approval is missing, mark BLOCKED or PARTIAL; never fabricate success. Update PROGRESS.md and stop for review.


## Inherited mandatory additions (part of this task)
Run all deterministic fixtures on four native runners with actual architecture assertion; report other ARM/Unix combinations as unverified. Compare canonical digest over fixture suite; no LLM nondeterminism in digest gate. Record executable acceptance test evidence before review.

## v5 implementation delta
Run all deterministic fixtures in four native jobs; authorized GitHub metadata smoke (no corporate code on personal CI), public benchmarks and release report.

## v5 acceptance
Actual architecture/digest equality; real agent semantic benchmark reported separately; no claims for untested Helios or runners.
Record executable test names and observed results in the handoff.
