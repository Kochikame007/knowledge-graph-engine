# Knowledge Graph Engine (KGE) — council remediation pack v2

Work through tasks in numerical order, one task per agent session or implementation branch. These are proposed remediation tasks from the simulated council review of the two screenshots and prior POC discussion; they are not claims that the unseen remainder of the architecture lacks these features. Reconcile each task against the actual architecture before implementation.

**Goal:** a file-based knowledge base that a harness can traverse deterministically to independently discover application context, plan impact and select implementation/testing work. Autonomy remains bounded by evidence, authorization and approval policy.

**Out of scope:** vector databases, embeddings/vector retrieval, graph databases, enterprise federation, external runtime services and autonomous deployment. Revisit later only after the foundation is proven.

This is the active task pack for the Knowledge Graph Engine (KGE). See [PROGRESS.md](PROGRESS.md) for implementation status and [TEST-EVIDENCE.md](TEST-EVIDENCE.md) for per-task Windows and WSL results.

## Sequence
- KG-01: Architecture boundaries and OKF profile
- KG-02: Stable concept identity and granularity
- KG-03: Typed relationship ontology
- KG-04: Evidence and knowledge trust
- KG-05: Behavior and implementation traceability
- KG-06: Deterministic graph compiler
- KG-07: Graph traversal and discovery
- KG-08: Validation and coverage
- KG-09: Harness context resolver and autonomy
- KG-10: Git freshness and knowledge stewardship
- KG-11: Independent benchmark and harness demonstration

## Invocation template
Read the selected task file and the current architecture. Check what already exists, implement only the selected task, execute relevant trusted tests and produce its review handoff. Do not proceed to the next task without review.

## Completion policy
A task is complete only after its acceptance criteria are checked, limitations are recorded, and the user reviews the handoff. The order is a proposed dependency sequence; adjust if the complete architecture reveals existing capabilities.

## Cross-platform development
Develop on Windows; use native CI jobs for Windows, macOS and Linux. See [CROSS-PLATFORM-TESTING.md](CROSS-PLATFORM-TESTING.md). The example CI workflow is a template, not an installed workflow. Start portability tests during KG-01 and complete the release gate in KG-11. All existing tasks and review gates remain in place.
