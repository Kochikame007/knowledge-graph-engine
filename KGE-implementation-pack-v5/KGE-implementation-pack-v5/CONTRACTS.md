# Proposed contracts (adapt existing schemas rather than duplicate)
All IDs opaque to clients, stable under checkout path and display name changes. Registry IDs supplied by authorized registration; symbol/API IDs scoped by provider and stable signature or explicit identity mapping. Breaking route change may be a new API operation; rename/continuity requires evidence and decision. Assertion IDs distinguish meaningful call sites. Use normalized semantic keys and explicit aliases; hashes not based on line numbers or absolute paths. Schema/ontology version required on bundles.

## Example records (illustrative JSON)
```json
{
  "id":"repo:consumer", "applicationId":"app:consumer", "appCodeId":"appcode:fund", "sourceRevision":"<git-sha>"
}
```
```json
{
  "id":"api:provider:eligibility", "type":"APIOperation", "ownerId":"controller:provider:eligibility", "properties":{"method":"POST","path":"/eligibility"}
}
```
```json
{
  "id":"assert:consumer:eligibility-call", "from":"symbol:consumer:accounts", "type":"INVOKES", "to":"ref:consumer:eligibility", "contributionId":"repo:consumer", "evidenceIds":["ev:consumer:call"], "verification":"EVIDENCE_CHECKED", "approval":"PENDING"
}
```
```json
{
  "id":"ev:consumer:call", "snapshotId":"snap:consumer:1", "path":"src/main/java/demo/AccountsController.java", "symbol":"accounts", "contentDigest":"<sha256>", "kind":"SOURCE_CODE"
}
```
Snapshot maps to repository ID and Git commit, not repeated in each evidence locator. Optional range is diagnostic, not identity. Verification distinguishes locator checked, deterministic fact verified, semantic reviewed, disputed; approval and freshness separate. Reference stores observed service key/method/path and provider mapping evidence; binding maps ref ID to canonical provider API or unresolved/ambiguous. Raw ref is not counted as a second API. Queries expose canonical ID when bound, reference ID and original assertion provenance when requested.

The V5 local snapshot reader treats Git blobs and author-authored text as untrusted data. It reads content only from the approved commit and from paths present in the bounded inventory. Text is decoded as UTF-8, normalized to LF and redacted before slicing a line range. The checked digest covers the redacted evidence. Prefer host-provided sensitive literals in addition to built-in credential signatures. Metadata authorization, authorized local reads and explicit model-destination egress are distinct policy operations. Source payloads for a model are marked `UNTRUSTED_SOURCE`; the host must keep them in the data channel. KGE does not execute checkout code, and the host must isolate the approved local storage and keep approval records and credentials under trusted control.

## Verification receipts

The host runs distinct generation and verification adapters. The verifier receives authorized source blocks without candidate payloads or generator responses. It returns independently derived facts, bounded reasons and exact evidence IDs with inclusive line ranges and quotes. The engine checks the quoted text against the authorized source, compares the observed fact with the candidate and runs deterministic corroboration where available. An insufficient result stays in the review audit and cannot supply graph facts. Source test declarations supply only declared status.

Receipt schema version 1 binds the canonical candidate and exact evidence records to the enterprise, repository, commit, snapshot and registry revision. It records a host-issued execution ID, actor, generator and verifier identities and versions, policy version, and per-candidate outcomes, reasons and witness digests. Deterministic extraction has its own receipt and records adapter versions. A receipt is usable only when its exact payload matches an engine-written record in the host-controlled ledger. Reasons are filtered before persistence, and the witness audit stores quote digests and locators.

The V5 ingestion runtime uses the revision store's ledger through staging, reconciliation, approval and publication. Partial refresh keeps the earlier audit and invalidates affected source verification. Rollback restores the selected publication's contribution audit and rechecks its receipts. Control of the engine process, adapters and ledger directory belongs to the trusted host. Local administrator access and in-process adapter isolation are outside the receipt contract. The low-level graph-only publication API remains a trusted host entry point for structural models. Previously stored unsealed ingestion contributions require staging from pinned source before use with the receipt-backed runtime.

## Extraction coverage

Coverage schema version 1 records the pinned snapshot, adapter versions, bounded inventory status and selection mode, then summarizes inspection at repository, module and capability-category levels. The extraction result also carries per-file parser outcomes. A parsed file can yield zero findings or partial facts. File-budget omissions, paths outside the selection, unsupported input and conflicting adapter interpretations have separate diagnostics. Conflicting interpretations for the same supported identity are withheld. `eligibleUnits` counts files assignable to the supported adapter subset when that total is known. It is null when inventory or classification is incomplete. Counts of observed constructs and recognized gaps describe lower bounds on the constructs encountered.

Current built-in subsets are deliberately finite.

- Maven v2 reads project coordinates, declared packaging and modules, parent, properties, direct and managed dependency declarations, and direct build plugins. Omitted base packaging uses Maven's `jar` default. Inherited coordinates, effective POMs and resolved dependencies remain outside static extraction.
- Node v2 reads package identity, scripts, engines, dependency ranges and declared Nx targets and configurations from JSON. Python project v1 reads direct TOML requirement strings. Dependency resolution and script execution are separate operations.
- Spring properties v2 reads single-line declarations and filename profiles. Spring YAML v1 reads nested scalar mappings and single static profile selectors. Unsupported declarations yield partial coverage. Java Spring v3 reads static route and reference signatures, qualified controller identity and supported placeholder bindings.
- GitHub Actions v2 reads a fixed YAML subset for triggers, job IDs, `needs`, runner labels, literal reusable workflows, declared steps and supported artifact uploads. Execution state requires separate evidence. Helios requires a separately registered adapter.
- TypeScript Express v3 recognizes static `Router()` bindings and direct supported HTTP methods with quoted paths or simple local literal `const` paths. Computed paths, chained routes, mounts and unsupported handlers produce diagnostics when detected. Paths are router declarations and have no inferred runtime mount.
- Python source v3 recognizes supported FastAPI decorators with literal paths and same-file, direct `include_router` calls using literal prefixes. Both constructor and include prefixes contribute to the path. Dynamic, nested or cross-file mounts and other decorator forms remain unresolved when detected.

The published coverage report is separate from assertion verification, human approval and freshness. Query and explorer expose only authorized coverage summaries. Harness context uses coverage warnings for scoped retrieval and requests expansion for open-ended questions against a bounded static subset. A positive request can proceed with sufficient evidence and a coverage warning. Required claims with missing evidence remain blocked.

Scoped engineering pages expose declaration records and evidence by repository, application or module. Dependency packages use ecosystem and declared package name as canonical identity. Version declarations belong to the evidenced consumer relationship. Entry-point groups use repository, source scope and a static qualified symbol. The application and method/path/version continue to define API identity. Ownership, participation and implementation are distinct expansion views. Offline explorer exports are bounded by views and serialized bytes and use the same visibility filters as graph queries.

## Edge vocabulary
Reuse equivalent existing ontology terms. PARTICIPATES / equivalent approved typed relation (Journey→Discovery, Discovery→AppCode); legacy USES (Journey→AppCode) retained only under migration policy; CONTAINS (approved ownership); EXPOSES (provider→API, not automatically synonymous with ownership); HANDLED_BY (API→symbol); CALLS (symbol→symbol); INVOKES (symbol/invocation→API/reference); GOVERNED_BY (entity→rule/policy); IMPLEMENTS (symbol→rule); COVERED_BY_TEST (behavior→test with inspection evidence); CONFIGURED_BY (consumer→key); DEPENDS_ON_LIBRARY (application/module→package, scope/version attributes); BUILD_DEFINED_BY; DELIVERED_BY; PRODUCES; NEEDS (pipeline job→prerequisite); READS_FROM/WRITES_TO; HAS_FALLBACK. Define endpoint matrix and canonical direction. Do not store inverse duplicates. Derived dependency is a projection with proof, never an inferred direct invocation.

Ontology version 1.0 is implemented in `kge_v5/ontology.py`. A concept uses `id`, `kind`, optional `ownerId`, optional `contributionId`, and `properties`. HTTP operation identity includes its provider and exact method, path and version. An assertion uses `id`, `from`, `type`, and `to`; call assertions also require repository `contributionId` and a stable `callSite`. A rename alias records `alias`, `conceptId` and `approvalId`. A reference binding records `id`, `referenceId`, `apiId` and `approvalId`. Approved IDs are checked structurally here. Proof of approval belongs to governance.

## Operations (proposed CLI or library, not implemented)
register(registration), inventory(repo,snapshot), generate(repo,snapshot), verify(candidate), reconcile(candidate,base), propose(candidate), review(proposal), approve(proposal,digest), publish(proposal), status(), refresh(repo), rollback(revision), compile(revision), discover(query), get(id), expand(id,view,cursor), traverse(request), impact(request), context(request), requestUpdate(request). Use authenticated caller context from trusted runtime, not a caller-supplied principal string. Return typed errors: INVALID_SCOPE, INVALID_SCHEMA, EVIDENCE_MISSING, AMBIGUOUS_REFERENCE, APPROVAL_REQUIRED, STALE_BASE, ACCESS_DENIED, BUDGET_EXCEEDED, UNSUPPORTED_FORMAT. No secret content in errors.

## Proposal and traversal example
```json
{"proposalId":"kcp:42","baseRevision":"rev:12","candidateDigest":"<sha256>","snapshots":["snap:consumer:1"],"ontologyVersion":"1","diff":{"added":[],"updated":[],"retired":[],"bindings":[]},"validationReportId":"report:42","approvalState":"PENDING"}
```
Approval must include verified actor, timestamp, candidate digest and base revision. Candidate digest covers all accepted changes and binding decisions. No agent can self-approve. Audit includes source revision and policy version.
```json
{"revision":"rev:12","seedIds":["api:provider:eligibility"],"direction":"incoming","edgeTypes":["INVOKES"],"maxDepth":3,"maxNodes":20,"maxEdges":40,"maxBytes":20000}
```
Response: pinned revision, canonical nodes once, assertion edges once, paths with original orientation and traversal direction, evidence refs, coverage, freshness, conflicts, unresolved targets, truncated flag and continuation cursor if applicable. Cursor bound to revision, filter and authorization; fail if stale. Context additionally returns sufficiency and next suggested retrieval. No unrestricted raw file access.


## inherited discovery and adapter contracts
See DISCOVERY.md and EXTRACTOR-CONTRACT.md. `setup(input, trustedContext)`, `discoverSources(repoId, snapshot, budget)`, `planIngestion(repoId, snapshot, approvedScope)`, `listCapabilities()` are proposed additions. `NEEDS_INPUT`, `SOURCE_NOT_FOUND`, `SOURCE_IDENTITY_MISMATCH`, `DIRTY_CHECKOUT`, `REVISION_UNAVAILABLE`, `UNSUPPORTED_TECHNOLOGY` are typed diagnostics. Registration approval is distinct from knowledge publication approval. Local bindings (repoId -> checkout path) are operational data, not canonical graph facts. Manifest examples are onboarding inputs, not a second authoritative registry. Adapter contract and normalized result in EXTRACTOR-CONTRACT.md.

## v5 interfaces (proposed, not implemented)
`proposeEnterpriseContext(input, actor)`, `approveRegistry(proposalId, digest)`, `listRepositoryCandidates(scope, cursor)`, `approveSourceScope(candidateIds, refPolicy, digest)`, `createIngestionPlan(approvedScope)`, `runNext(planId)`, `resume(planId)`, `retry(jobId)`, `defer(jobId)`, `cancel(jobId)`, `ingestionStatus(planId)`, `refreshInventory(scope)` and `expand(discoveryId, view, cursor)`. Actor supplied by trusted runtime. No operation silently grants other permissions. See new v5 specifications for semantics and state machines.

Example plan job (operational, not canonical graph):
```json
{"planId":"plan:1","registryRevision":"reg:2","repoId":"repo:1001-services","providerId":"github:example:101","commit":"<actual-sha>","state":"AWAITING_APPROVAL","attempt":1,"proposalId":"kcp:42"}
```
Additional errors: AMBIGUOUS_PREFIX, INVENTORY_INCOMPLETE, REGISTRY_STALE_BASE, SOURCE_SCOPE_REQUIRED, JOB_CONFLICT, RATE_LIMITED. Result includes scope and safe diagnostics, never credentials. Stable identity uses host-scoped provider ID; name/prefix changes are proposals. All approval digests bind exact reviewed scope/diff and base revision.
