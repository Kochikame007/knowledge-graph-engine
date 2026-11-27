# Sequential ingestion, resume and governance
## Plan and job contract
One approved plan records registry revision, approved repo IDs, source ref policy, actor, exclusions, extractor/ontology/policy versions, source acquisition bounds and stable job order (canonical repo ID sort by default). One job per unique repo ID, not per journey. Each job pins immutable Git commit before extraction; record source identity, plan ID, attempts, candidate/proposal ID and diagnostics. Operational queue is not an authoritative semantic graph. Reuse only if accepted contribution snapshot, extractor/schema/policy inputs and authorization still match; stale knowledge requires refresh proposal. Re-check authorization on resume and before publication.

```mermaid
stateDiagram-v2
  [*] --> QUEUED
  QUEUED --> ACQUIRING
  ACQUIRING --> DISCOVERING
  DISCOVERING --> NEEDS_INPUT
  NEEDS_INPUT --> DISCOVERING
  DISCOVERING --> EXTRACTING
  EXTRACTING --> VERIFYING
  VERIFYING --> RECONCILING
  RECONCILING --> AWAITING_APPROVAL
  AWAITING_APPROVAL --> PUBLISHED
  AWAITING_APPROVAL --> REJECTED
  RECONCILING --> STALE_BASE
  STALE_BASE --> RECONCILING
  ACQUIRING --> FAILED
  EXTRACTING --> FAILED
  VERIFYING --> FAILED
  FAILED --> QUEUED: authorized retry
  QUEUED --> REUSED
  QUEUED --> CANCELLED
```
States represent checkpoints; any active stage may fail safely or cancel before publication; cancellation never undoes accepted revisions. Only one active extraction/publication job per MVP queue, but pending review does not block already accepted data. Default queue pauses at review/failure; operator may explicitly defer a job and continue independent ones. External refs may remain unresolved until later provider ingestion. No global rollback on single job failure. Restart from last durable validated checkpoint if digests match; otherwise regenerate affected candidate. Idempotency key binds plan, repo, commit, extraction/profile versions; rebase against current graph and invalidate approval when base changes. Duplicate run cannot publish duplicate facts. Crash after publish before queue update: reconcile job with accepted revision/audit before retry. Report progress including partial completion and unresolved dependencies.

## Three gates
1. Registry/context approval: authorized human approves enterprise identity/participation. 2. Source scope approval: exact repository and ref policy; permits read-only acquisition and technical discovery. 3. Semantic change approval: review exact proposed delta, evidence, conflict/coverage/validation and base revision. No role can treat one gate as another. Candidate never visible to ordinary harness queries. Publish through protected writer with lock/CAS, immutable revision and atomic active pointer; Git audit/recovery as in ARCHITECTURE. Rollback is a new auditable publication and does not imply source freshness.

## Maintenance
Steward accepts change requests from harness/developer or manual Git/discovery refresh. Compare source revisions, mark affected facts stale, re-extract owner contribution only, reconcile dependent reference bindings and summaries, preserve normative intent. Rejected/failed candidate leaves prior accepted graph intact. Reviewer sees explicit additions, modifications, retirements, aliases, external bindings, coverage deltas, source hashes and risk. No automatic semantic publication in v5; deterministic index regeneration allowed. No uncontrolled background jobs.
