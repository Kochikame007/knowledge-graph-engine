# Architecture — single guided lifecycle, multiple specialized roles
## Architect recommendation (proposed)
Extend the existing runtime, registry, onboarding, queue, role adapter and publication components rather than rewrite them. Add a deterministic session coordinator as the missing user-facing composition boundary if no equivalent is found in the ongoing investigation. Agents may be separate calls using one provider; independence is separate context/run and evidence validation, not six mandatory processes. Keep the compiler and query engine LLM-free. Context and planning are separate responsibilities, not necessarily separate deployed agents. Use existing host ACLs and trusted identities; do not treat user-supplied IDs or LLM outputs as authentication.

```mermaid
flowchart TD
 U[User / document / manifest / API] --> O[Guided lifecycle coordinator]
 O --> C[Context and onboarding role]
 C --> V[Deterministic validation / registry proposal]
 V --> H1[Human registry approval]
 H1 --> I[Authorized metadata inventory]
 I --> H2[Exact source scope approval]
 H2 --> S[Pinned source and module inventory]
 S --> P[Planning role and deterministic readiness]
 P --> Q[Durable ingestion queue]
 Q --> E[Extractors and generation role]
 E --> R[Independent verification and evidence checks]
 R --> K[Reconciliation and candidate compilation]
 K --> H3[Human publication approval]
 H3 --> A[Immutable accepted revision]
 A --> X[Projections / traversal / context resolver]
 A --> M[Steward / scoped refresh proposals]
 M --> O
 X --> F[Future context orchestrator consumer]
```
If technical module registration needs a reviewed registry delta, return to H1; revalidate exact source approvals against new registry revision according to current contracts. Plan preview before generation; plan approval can be an explicit execution confirmation, not a substitute for any existing gate. Avoid additional approval ceremony when scope and binding unchanged and existing approval policy permits reuse.

## Boundaries and ownership
| Layer | Owns | Must not do |
|---|---|---|
| CLI/session facade | Dialogue, session ID, readiness status, resume, dry run | bypass registry or publisher |
| Context role | Proposed normalized facts, questions, conflicts, source locators | authorize access or invent mappings |
| Inventory/planning | Approved metadata, repo/snapshot/module discovery, adapter selection, plan | run repository scripts or acquire unknown sources |
| Runtime/queue | Sequential jobs, retries, phase checkpoints and cancellation | label partial batch complete |
| Generation/verification | Candidate assertions and independently bound verification receipts | direct writes to accepted knowledge |
| Reconciler/compiler | Canonical identity, evidence-backed resolution, typed projections | merge on names alone |
| Publication/steward | Diff, approvals, revision switch, rollback and refresh proposals | mutate old revision |
| Context resolver | Authorized objective-oriented retrieval and sufficiency signals | assemble harness execution state or grant write access |

## Canonical structure
Operational workspace boundary remains mandatory for ACLs and revision store. Current `enterpriseId` is also used as a partition/authorization key; do not simply remove or reinterpret it without a migration. Prefer retaining its internal compatibility meaning as a workspace/tenant identifier where necessary, with explicit semantic distinction from actual enterprise metadata and no synthetic business node. Decide schema version/name migration after source impact review. App code association optional. Application/module ownership must be explicit and validated even without app code. Repository identity from registered stable source identity (provider host + immutable repo ID if available, otherwise verified origin/assigned persistent ID); local checkout path is a binding, not identity. Unrelated standalone repos must not share applications merely because both have absent app code. Modules bind repository and application explicitly; cross-repository application ownership must be approved. Keep existing technical IDs where valid, use versioned aliases only where justified. App-code membership is a separate approved association; detach/reattach uses explicit delta operations, not implicit nulls or omission. Journey↔Discovery and Discovery↔AppCode remain participation links. Do not add direct Discovery↔repo ownership by inference; a requested Discovery with no app codes needs explicit approved participation contract or a typed gap, not fabricated app codes. Preserve current enterprise mapping semantics; proposed broader direct participation requires product review.

## Storage and migration
Keep config/scope.json (or existing authoritative registry equivalent), existing manifest/index/log and category folders, knowledge/sources and generated graph projections. Put session records, plan checkpoints and proposal staging in protected existing operational state directory, not in a new authoritative tree. Reuse existing atomic writer, lock and revision pointer. Migration: inventory all reads/writes of appCodeId, enterpriseId, discovery_id and identity salts; snapshot backup; validate old schema; stage transformed registry and affected contributions; compare old/new technical IDs and evidence; recompile candidate; human approve; atomically publish; retain old revision and rollback route. Preserve old readers where possible via version adapter; fail closed on incompatible schema. Never edit published history in place. Migration must not cause all unassigned repos to merge or broaden access grants.

## Workflow state and failure model
Session is durable; phase transitions are deterministic and idempotent. Separate session/plan/job/proposal states from publication state. Readiness is computed from typed checks and bound to registry revision, approved scopes, snapshot commits, policy version, adapter/schema versions and mode. Discovery may require separate authorization before complete readiness; do not create a circular prerequisite. No generation until final readiness and explicit plan confirmation under policy. Recheck on resume and before each job; stale context/scope/commit requires revalidation/approval when applicable. Retry only bounded transient failures; permanent failures require input or changed scope. Preserve completed verified contributions as staged, with explicit evidence validity; publish only reviewed complete intended revision, or separately approved narrowed revision. Cancellation must leave accepted pointer untouched and not imply model cancellation if adapter cannot stop. Record in-flight state and quarantine late results. No hidden background daemon requirement.

## Context retrieval
Generalize current Discovery-bound context interface to typed scope (workspace/repository/application/app-code/Discovery/journey, with authorization for each). Backward-compatible adapter for existing Discovery request. Seed selection from objective via authorized text/ID lookup and typed traversal; optional model planning only over permitted redacted metadata, bounded and validated. Explicit seeds remain supported. Filter before ranking/counts/path expansion, prevent leakage through missing/denied distinctions, pin published revision, apply node/edge/depth/bytes/work/time limits. No mandatory embeddings. Return actual evidence references, gaps, unresolved refs, freshness, reasons and continuation bound to scope/revision/actor. No automatic knowledge mutation. Context Orchestrator and AI-DLC harness are future external consumers, not this orchestrator.
