# Architecture
## 1. Boundaries and storage
KGE is a local-first engine, not the AI-DLC harness. Source repositories are read-only inputs at pinned Git revisions; the knowledge repository stores accepted concepts, assertions, evidence, registration and governance metadata. Feature requirements and harness run state are separate. Repository contributions are logical scopes, not independent copies of the graph. A journey references Discoveries; a Discovery references participating app codes. Neither participation relationship is ownership. Direct legacy journey-to-app-code links follow the migration policy in ENTERPRISE-CONTEXT.md. App code can own or register applications; application can span repositories and a repository can contain multiple modules. Explicit registration establishes these mappings; do not infer enterprise ownership from filenames. Nested app codes are permitted only if the enterprise registry defines them and no containment cycle exists.

```mermaid
flowchart TD
  U0[User / approved enterprise context] --> ER[Context agent and registry approval]
  ER --> RD[Authorized GitHub metadata discovery / local adapter]
  RD --> Q0[Approved repository ingestion queue]
  S[Registered sources] --> Q0
  Q0 --> I[Inventory and pinned snapshots]
  I --> D[Deterministic extractors]
  I --> A[Generation agent]
  D --> C[Candidate contribution]
  A --> C
  C --> V[Structural and evidence validation]
  V --> Q[Independent semantic verifier]
  Q --> R[Identity reconciliation and diff]
  R --> P[Candidate compile and regression]
  P --> G[Approval bound to candidate digest]
  G --> U[Controlled publication]
  U --> K[Accepted knowledge revision]
  K --> X[Canonical compiled graph]
  X --> T[Projection and traversal]
  T --> H[Authorized harness]
  T --> E[Read-only explorer]
  H -->|Request change| C
```

## 2. Existing layout compatibility
The inspected synthetic archive contains manifest.yaml, config/scope.json, index.md, log.md, architecture/, domain/, interfaces/, decisions/, operations/, compliance/, knowledge/{graph,sources,architecture,business-rules,api-contracts}, diagrams/, reports/, schema/. Retain these paths; do not create competing parallel hierarchies. During T01 assign authority per record class: approved conceptual Markdown in existing category locations; compact source records in a designated existing category or knowledge location; evidence in knowledge/sources; graph JSON, API catalog (if derived), diagrams and reports are generated. Where existing files are authoritative today, migrate once with an ID mapping and round-trip checks before making them generated. Do not discard existing facts blindly. Registry has one source of truth (config/scope.json or current equivalent); manifest summary is derived. Proposal staging and immutable publication storage are engine operational state outside the published knowledge tree, location configurable. No directory relocation is assumed.

## 3. Canonical model and projection
Entities: Journey, Discovery, AppCode, Application, Repository, Module, Controller/EntryPointGroup, APIOperation, CodeSymbol, BusinessRule, Invocation (when context matters), DependencyPackage, BuildDefinition, ConfigurationKey, Pipeline, PipelineJob, Artifact, Environment, Test, Policy, ExternalReference. Extend only when independently navigable value exists. Attributes such as HTTP method, path, version and simple predicates are properties. Provenance is an assertion reference, not a default visual node. One identity per entity, provider owns API definition, consumer owns call assertion. Shared business policy is owned independently of repository. Scope is not necessarily ownership.

```mermaid
flowchart LR
  J[Journey] -->|PARTICIPATION| D[Discovery]
  D -->|PARTICIPATION| M[Mutual Fund app code]
  D -->|PARTICIPATION| S[Switch app code]
  subgraph MF[Mutual Fund application]
    MC[Account controller] -->|EXPOSES| MA[Account list API]
    MA -->|HANDLED_BY| MI[Handler]
  end
  subgraph SD[Switch application]
    SC[Eligibility controller] -->|EXPOSES| SA[Eligibility API]
  end
  M --> MF
  S --> SD
  MI -->|INVOKES| SA
```
The example is synthetic. An unknown provider remains an external reference; do not invent its controller or implementation. A reference binding is a versioned resolution record, not a second API. Preserve the original consumer evidence. Reconciliation uses approved provider mapping + method/path/version and gateway mappings where applicable; names alone never merge. Ambiguous candidates remain unresolved. Aliases resolve to canonical IDs without silently reusing deleted identities.

## 4. Engineering knowledge
Structured extraction first: Maven POM/parent/BOM/plugins/profiles; Gradle; npm package/lock; Nx project targets; Spring config/profile and consumption; GitHub Actions workflow/jobs/needs/reusable references; Helios adapter only from authorized actual definitions; Docker/manifest artifacts, deployment and test evidence. Separate declared from resolved dependencies, configured defaults from effective runtime values, workflow definitions from observed runs, test presence from behavior coverage and passing execution. Never execute repository scripts during ingestion. Maven effective POM or dependency tree is optional separately authorized execution; otherwise unresolved inheritance is explicit. Secret values never enter model prompts, records, logs or exported evidence; redact before agent access. Unsupported formats return coverage gaps.

## 5. Agent architecture
Generation agent receives bounded source access, registry scope, schema and extraction plan; outputs candidate assertions only. Verification agent runs separately with original pinned evidence, candidate facts and independent instructions; reports accept/reject/uncertain with evidence, never self-approves. Steward role detects stale knowledge and creates proposals; can be deterministic orchestration plus optional agent. Use a provider-neutral adapter injected at runtime; test with fake agents; do not require local or hosted model for compiler/query/approval. Agent code executes outside publisher privilege; all outputs untrusted, schema validated. Agent independence means separate run/context, not guaranteed independent accuracy. Human approves semantic changes in POC.

## 6. Publication and concurrency
Candidate bound to base accepted revision, source snapshots, ontology version and canonical content digest. Stage full candidate graph and regression checks; reviewer sees exact diff, evidence, unresolved refs, coverage, conflicts. Approval records authenticated reviewer identity and digest; generator cannot approve own proposal. Single writer plus compare-and-swap base revision under a cross-platform lock; if base or candidate changes, invalidate approval and revalidate. Write immutable revision directory, verify manifest/hash, then atomically switch a small active pointer on same filesystem. Readers pin one revision, never read staging. Crash before pointer switch leaves old graph usable; orphan staging cleaned separately. Git records accepted revisions and audit; pointer and Git recovery protocol must be documented and tested, not assumed atomic together. Rollback publishes a new auditable revision referencing old content, checks authorization and current freshness. Local filesystem enforcement only within trusted OS accounts; if agents share unrestricted user filesystem rights, CLI checks alone are not security. Use separate process identity/ACL or sandbox for writer and protect raw exports. No claim of enterprise multi-tenant isolation in POC.

## 7. Retrieval
Search by exact ID/alias/text, expand one level with pagination, traverse typed forward/reverse edges, find paths and impact. Ownership edges acyclic; dependency cycles allowed. Derived collapsed dependencies carry underlying assertion IDs and are not additional authoritative facts. Expand replaces corresponding summaries with exact links; remaining hidden links retain summary with count. Journey and Discovery participation is a navigation link, not ownership. API details show contract, behavior, implementation, dependencies, consumers, config, tests, evidence. Build/config/delivery groups are virtual views. Start at any concept, not necessarily journey. Context resolver pins revision and trusted authorization, budgets nodes/edges/depth/bytes, returns actual paths, conflicts, unknowns, coverage and truncation, with proceed/expand/blocked based on task-specific sufficiency; never authorizes writes or deployments. Filter before counts, paths, summaries or evidence reach agent.

## 8. Freshness and observability
Map evidence to source snapshot; Git diff plus extractor dependencies identifies affected contributions. Mark stale in separately versioned freshness metadata without silently changing accepted assertions; refresh proposes replacements scoped to repo and assertion owner. Deletions retire assertions, preserve references/tombstones as needed. Missing source checkout means unknown freshness. Source revision drift is rechecked at publication; if newest is required, stale candidate blocked. Graph query reports snapshot and freshness. Audit proposal, validation, approval, publication, rollback and denied attempts without secrets. Explorer reads same engine projection and replay events; no independent traversal semantics. Offline static export optional, access-filtered.

## 9. Portability
Windows, Linux, macOS ARM64 and x64 targets. Python 3.10+ is existing baseline, not mandatory rewrite; verify dependencies and runner labels. Native filesystem APIs, relative POSIX persisted paths, explicit UTF-8, stable sort and canonical JSON, reject reserved/case/Unicode-colliding paths, symlink/junction escape checks, no shell-dependent command construction. Same inputs/versions => same canonical graph digest; machine metadata separate. WSL optional; macOS CI native runner. Git/LLM network only when authorized; no runtime database or mandatory service.


## 10. Discovery and portability extension
DISCOVERY.md and EXTRACTOR-CONTRACT.md are normative extensions. Separate enterprise identity onboarding, authorized source discovery, and published knowledge search. Local bindings are not portable identities. Registration and module ownership are approved, technology detection is evidence-backed candidate metadata. Core must be language/framework/build/layout independent; trusted pluggable adapters produce common candidate records. EntryPointGroup is optional and Controller is a subtype; EntryPoint supports HTTP, event, UI, CLI, library and scheduled functions. Never force a Java hierarchy on other codebases. No arbitrary repo discovery, clone or execution. Native OS test gate compares identical inputs and adapter versions, not independently generated LLM outputs.

## 11. v5 enterprise onboarding and ingestion
ENTERPRISE-CONTEXT.md, ONBOARDING-PROTOCOL.md, REPOSITORY-DISCOVERY.md and INGESTION-LIFECYCLE.md are normative. The four roles are enterprise context, generation, verification and stewardship. One canonical model with separate repository contributions; journey/Discovery projections are derived. The context agent emits proposed registry changes only. Approved GitHub metadata inventory feeds scoped sequential jobs; source approval is separate from publication. Shared apps are not duplicated or reindexed solely for new membership. The MVP requires a read-only nested explorer; advanced live observability is deferred. See ACCEPTANCE-MATRIX.md for release scope.

## 12. Evidence-backed technical structure

The guided lifecycle can assess a registered repository's approved Git snapshot before extraction. The deterministic structure adapter groups manifest observations by normalized source path. Its first deployable-component rule requires an unambiguous join between a declared Skaffold image and build context, a tracked Dockerfile with a stage declaration, and an `apps/v1` Kubernetes Deployment using the same image. These are declared source facts. Discovery uses the authorized inventory and spends at most 180 file reads on distinct paths. The repository need not have a deployment or an application to proceed with repository-scoped ingestion.

Candidates use a separate identifier namespace. Proposed technical IDs derive from repository ID and normalized scope. Organization, commit and display names are outside the identity calculation. The existing registry owns application and module semantics, including the required application owner for a module. New components, conflicting ownership, suspected renames and missing evidence follow explicit review. Approved structural provenance enters the published graph through the sealed repository contribution and existing semantic review. A refresh reports changed or missing proofs and retains the last approved identity for review. See the [AR01 task record](tasks/AR01-technical-structure-discovery.md).

## 13. Registered knowledge mechanisms

`kge_v5/mechanism_catalog.py` explicitly registers trusted Python declarations and ordered repository correlations. Declarations report path recognition, static categories, availability and limitations. Correlators declare prospective input recognition and consume intermediate observations from the same authorized extraction. Correlations return candidate facts with existing evidence citations and optional gaps for inspected units. The host registry rejects invalid registrations and duplicate identities. Repository content supplies data and cannot register executable mechanisms.

The extraction orchestrator issues evidence through existing approved locators. A declaration can request local ranges through the registered contract. Correlations cite evidence already produced for that snapshot. Observation conflict detection precedes canonical identity assignment. The verification ledger, independent review, publication and graph storage contracts continue to govern all resulting knowledge. See the [AR03-B task record](tasks/AR03-B-modular-knowledge-mechanisms.md).

Each correlator runs at most once per extraction. The registry checks dependencies before use and orders ready mechanisms by priority and ID. A dependent correlator sees the original declarations and only the outputs of its declared prerequisites. Each result identifies which eligible inputs it processed. A declared consume rule identifies an intermediate observation kind, and unprocessed intermediates appear as unresolved counts in the sealed extraction and queue checkpoint. F03 file coverage still records gaps against the inspected source units.

The repository correlation budget limits runs and observation units. Preflight shows configured availability and unverified prerequisites. Only execution can confirm that a required observation exists. The mechanism fingerprint binds the version, availability, dependency and observation declarations and budget to guided planning and contribution reuse. The existing verification ledger and publication workflow retain authority over final facts. See the [AR03-BR task record](tasks/AR03-BR-mechanism-lifecycle-hardening.md).

## 14. Guided acquisition assessment batches

The objective review binds all requested repositories. The guided session partitions their stable IDs into bounded assessment units and saves one unit per preflight call in the existing guided queue record. Each call rechecks approval, policy, checkout identity and model-egress authority across the requested scope. A compatible checkpoint supplies prior assessment results for the same pinned inputs. Readiness produces a generation digest only after the entire scope passes preflight.

The queue retains one completion for each repository. Deferred or failed jobs leave the objective open. The final review candidate reconciles the sealed repository contributions with the active publication base, using the approved provider mappings across the whole graph. The batch size and job order affect operational records only. The existing independent approval and publication path applies to the unified candidate. See the [AR03-S task record](tasks/AR03-S-bounded-acquisition.md).

## 15. Language-neutral source observations

Extraction and model review can attach a bounded observation record to their existing receipts. A neutral observation identifies a source occurrence at an approved snapshot using its kind, subject and locator. The mechanism registry supplies producer provenance. Compatible observations can be shared across producers, conflicting content is withheld, and unresolved records retain addressable evidence and correlation gaps.

Legacy adapter payloads continue through their established projection. Neutral observations stay with the authorized operational contribution and verification audit. Interpreted candidates can refer to them, while evidence validation, the existing witness checks and independent approval retain their authority. See the [AR03-C1 contract](tasks/AR03-C1-unified-observations.md).

## 16. Named semantic interfaces and asynchronous interactions

Neutral observation processing has a working-set limit separate from operational retention. Deferred input is accounted for before a correlator can claim completion. Authorized source replay uses the existing acquisition path.

The typed interpretation contract binds candidate attributes and source occurrence to an independently decoded scoped witness. The existing ledger and repository contribution own the result. Ontology 1.1 adds named interface operations, schema roles and distinct asynchronous interactions. Global bindings require a currently approved provider and exact protocol, namespace and semantic coordinates. Legacy HTTP graphs retain ontology 1.0 and their existing identities. See the [C2-0 processing contract](tasks/AR03-C2-0-observation-processing.md) and [C2-1 semantic contract](tasks/AR03-C2-1-semantic-foundation.md).

## 17. Independent and shared technical ownership

The registry can approve a repository-owned technical module. Its scope is an immutable source path. Optional manifest-backed discovery uses the same structural review and leaves application ownership to independently established deployment evidence.

Ontology 1.2 supports typed module ownership and shared interface, schema and channel bindings. Canonical ownership determines the target identity. Repository contributions retain their own snapshots, evidence and independently verified relationships. Queries traverse exact approved bindings and enforce authorization over the local relationship and both sides of the binding. An explicit same-snapshot symbol-equivalence witness can preserve a legacy identifier across acquisition strategies. See the [AR03-C3 ownership contract](tasks/AR03-C3-shared-ownership.md).
