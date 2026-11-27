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
