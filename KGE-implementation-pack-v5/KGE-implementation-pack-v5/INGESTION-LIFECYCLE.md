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

## Guided technical structure

Start with the repository location and objective. Register and approve the repository, bind a clean checkout, and obtain source scope approval for the exact commit. The operator can then inspect structural readiness and propose decisions using the same approved source scope.

```text
guide structure SESSION SOURCE_APPROVAL
guide structure-propose SESSION SOURCE_APPROVAL --accept CANDIDATE --reject OTHER --defer THIRD
registry review PROPOSAL
registry approve PROPOSAL REVIEWED_DIGEST
```

Pass these commands to `python -m kge_v5` with the usual workspace, host configuration and principal. Review regenerates the report against the bound snapshot and checks both principals' source grants. Approval also checks the registry base under its writer lock. The reviewed decisions use the existing registry audit and accepted ownership records. Rejection and deferral leave candidates outside canonical knowledge.

After registry approval, obtain new scope approval for the intended pins and run `guide preflight` again. Its execution readiness is independent of structural coverage. `guide structure` provides candidate-by-candidate readiness and proof, while the preflight job summarizes approved partial structure or points to that assessment. Run the new plan digest, then use the existing knowledge review, approval and publication commands. A changed or missing proof is visible on the renewed structural assessment and in repository contribution diagnostics.

For a new session over a previously registered local source, use an intake manifest with its existing `repositoryId` and approved local binding. A bare local path in a fresh intake allocates a repository ID under the existing onboarding contract. The public URL flow resolved the same registered repository in a fresh session and reused the unchanged contribution.

## Guided acquisition requirements

To assess a knowledge objective before generation, include an `objective` and an optional `knowledgeRequirements` array in the guided manifest. Labeled Markdown can supply the same array as JSON in `Knowledge requirements`. Each requirement selects a repository already in the intake, an optional technical scope, a category, and optionally a lowercase file suffix.

```json
{
  "objective": "Identify what evidence is needed to explain the application's interfaces",
  "mode": "deterministic",
  "sources": [{"repositoryId": "repo:example", "location": "https://example.invalid/sample.git"}],
  "knowledgeRequirements": [{"repositoryId": "repo:example", "category": "api", "format": ".proto"}]
}
```

Categories are `api`, `call`, `resolution`, `verification`, `runtime`, `structure`, `build`, `configuration`, and `delivery`. Use an existing Application, Module, repository, or AR01 candidate ID as `scopeId`. The repository default assesses separately reported source boundaries. Files belong to their most specific known boundary and shared files remain at the repository. The plan marks omissions at its scope limit.

After source approval, `guide preflight` includes the objective and acquisition findings in its existing digest. Supported matches invite inspection. Unsupported or unmatched requirements point to `context request-scope REQUEST_SCOPE_ID coverage` under the existing request permission. Scope review uses the existing guided registry commands. AR02 is advisory and uses the existing job, verification and publication gates. A request to retrieve context keeps its existing G06 meaning.

For an objective-only intake, use `--objective "Describe repository architecture"`. The returned `objectiveInterpretation` proposes a versioned profile for the selected repositories. Review it with `guide resume SESSION --objective-review REVIEW_DIGEST` and run preflight after normal source approval. Unrecognized objectives report `UNRESOLVED` and can be clarified with explicit requirements. An explicit row is required by default. Set `required: false` for optional work, or `deferred: true` to leave the requirement open.

The host may set `assessmentBatchSize` in its configuration. The default is 16. Pass the full reviewed source approval set to the first `guide preflight SESSION APPROVAL...` call. Repeat `guide preflight SESSION` to advance the next assessment unit after a restart. Each call rechecks current authority using the saved approval identifiers. Supply a new full approval set if those identifiers change. `guide status SESSION` reports the assessed, pending and blocked repository counts. Generation becomes available when every requested repository passes preflight and the engine returns a plan digest.

`guide run SESSION PLAN_DIGEST` advances one repository job. An operator can select an eligible pending job with `--repository REPOSITORY_ID`. Repeat a failed run to retry within the existing attempt limit. With the existing ingestion-control grant, `guide defer SESSION REPOSITORY_ID` pauses that job, and `guide retry SESSION REPOSITORY_ID` returns it to the pending pool. The remaining eligible jobs can advance while a job is deferred. Guided publication waits for the deferred job to finish.

`guide assess SESSION` separates planned work from inspected coverage and evidence-backed positives in the session’s active publication. The assessed publication, plan digest and source snapshots are explicit. Assessment for an older AR02 plan, a superseded publication, or changed source authorization requires renewed planning. The same explicit requirement inputs can be used again, and eligible accepted contributions can be reused. A confirmed positive establishes that scoped knowledge exists. Completeness remains partial or unknown unless the available evidence can establish it.
