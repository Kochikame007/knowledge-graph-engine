# V5 architecture compliance and product validation

## Decision

**Phase 1 completed on November 27, 2026. Phase 2 requires product-owner approval.**

V5 already has a governed, composable repository contribution pipeline. Its supported CLI can index and reconcile a repository after explicit registry registration, a local binding, and exact source approval. The current registry couples repositories and applications to app codes. The current planner receives approved source scopes, and the Context Resolver receives graph IDs. Those interfaces prevent the adaptive workflow described in the brief. A repository that arrives with only a URL or local path cannot complete the requested standalone onboarding today.

The inspected branch was `feature/kge-v5-t14` at `2b8ee3adc250e9196bd4d9b857e901e4139f2a60`, aligned with its remote. The tracked tree was clean. The only pre-existing untracked item was `KGE-V5-Release-Candidate-Gap-and-Remediation.md`. The evidence follow-up changes documentation and opt-in benchmark artifacts relative to candidate `97e79628dd0e92a0debdf0def45cc297271dbc45`. The production implementation under `kge_v5/` is identical between them. This investigation leaves the production implementation and existing acceptance statuses intact.

Evidence includes the original architecture, requirements, contracts, enterprise context, onboarding, discovery and agent instructions, the implementation, existing tests, CLI and host configuration, and the F01–F10 handoffs. The new tests reviewed user inputs, isolated fixtures and public repository metadata. [Contracts](../../CONTRACTS.md) · [Acceptance matrix](../../ACCEPTANCE-MATRIX.md) · [Prior handoffs](../../PROGRESS.md)

## Executed evidence

- The full V5 regression suite passed **108 tests** on Windows x64 with Python 3.14.3. The command was `python -B -m unittest discover -s tests/v5 -q`. The run took 104.968 seconds.
- The Phase 1 probes exercised real registry and approval functions and a complete synthetic two-repository workflow. The approved graph had 36 concepts and 37 assertions. The explicit-seed context returned `proceed` in 7,151 JSON bytes. The runner generated a 28-view explorer and verified that the graph round-tripped through the existing knowledge layout. The synthetic workflow took 5,604.48 milliseconds in this run.
- Headless Chrome passed on the retained synthetic explorer. The smoke verified collapsed and exact dependency links, focus retention, inbound links, source evidence, coverage, controller search and the synthetic trace label.
- The independent warehouse fixture again matched all 10 sampled facts, all seven evidence digests and all four negative checks. Consumer-first and provider-first publication produced the same canonical graph. The scripted retrieval used two source reads without a locator hint and one with a graph-derived hint.
- The existing four-platform CI evidence is historical evidence for `97e7962`. It matched graph and context digests on Windows x64, Linux x64, macOS ARM64 and macOS Intel. The fresh investigation run was Windows only. [Native CI](https://github.com/Kochikame007/knowledge-graph-engine/actions/runs/45949038942)
- The new run used in-process fixture adapters. It made zero live model requests. There are no new real-model token counts, public ingestion times or repository-wide recall measurements. The earlier sampled public and local-model evidence remains available separately. [Fresh probe output](phase-1-results.json) · [Archived public and live evidence](../../fixtures/remediation/)

## Compliance findings

Statuses describe observed capability and verification. Formal acceptance remains with the product owner.

### A1 · Initial document and structured setup · PARTIALLY IMPLEMENTED · High

**Evidence.** `kge_v5/__main__.py:Commands.run` accepts a JSON manifest through `setup --manifest`. `registry.py:_collect_input` asks only for missing fields within approved schema collections, and `registry.py:setup` proposes a delta against the existing registry. `agents.py:propose_context` accepts a structured form with an `enterpriseId`, filters its top-level keys and calls the configured role behind a distinct egress check. It has no Markdown intake, objective input, source list interpretation or CLI wiring. Supplying a Markdown string returned `NEEDS_INPUT` for `enterpriseId`. Existing `test_onboarding.py` and `test_agents.py` verified headless setup, field prompting and candidate-only role output.

**Correction and acceptance.** Extend the current context role and host setup under F01/F04 and R01/R17/R21. Markdown and JSON expressing the same confirmed facts should produce equivalent reviewable deltas. Ambiguous or unavailable facts should produce typed, scope-specific requests. Acquisition hints must not grant access or produce semantic evidence.

### A2 · Source, model and publication authority · IMPLEMENTED AND VERIFIED · High impact if regressed

**Evidence.** `source.py:propose_source_scope`, `approve_source_scope`, and `discover_local_source` bind authorized reads to an exact commit. `onboarding.py:SourceOnboarding.resume` checks the active registry and local binding. `evidence.py:SnapshotReader.for_model` and `execution.py:review_extraction` enforce separate source-model egress. `verification.py:VerificationLedger.check_review` checks trusted receipts and bound inputs. `publication.py:RevisionStore.approve` and `publish` recheck approval, base and integrity. The rerun covered missing source grants, wrong origin, symlink/junction safeguards, egress denial, independent approval, fabricated review data, removed receipts, stale proposals and unchanged active state on rejected work in `test_source.py`, `test_evidence.py`, `test_agents.py`, `test_end_to_end.py`, `test_reconcile.py` and `test_publication.py`.

**Boundary and acceptance.** Preserve F02/F04 and R03/R09/R12/R24. Host filesystem protection is part of the trust boundary. Git acquisition remains a separately authorized operation outside KGE. A URL, repository document or profile label confers no permission. Verify these controls on every new ingress, planner and retrieval route.

### A3 · Sensitive data in context intake · PARTIALLY IMPLEMENTED · High

**Evidence.** `cli_host.py:LocalHost.inventory` and `adapter_factory` use host-owned credential references and transport. `SnapshotReader` applies bounded redaction to source. The separate `agents.py:propose_context` route forwards allowlisted structured field values after egress authorization, without screening their contents. A synthetic marker in a permitted field reached a fake in-process adapter. No real credential or external transfer was involved. The candidate-only and source-redaction tests do not cover this path.

**Correction and acceptance.** Add fail-closed secret screening before any intake proposal, artifact or adapter egress. Discard the sensitive value from errors and logs, and preserve only a safe field reference. Resolve profiles entirely at the approved host. Run canary tests for JSON, Markdown, embedded instructions and error diagnostics. This is a targeted F01/F04 input boundary gap under R03/R12/R24.

### B1 · Optional business hierarchy and technical discovery · PARTIALLY IMPLEMENTED · Critical

**Evidence.** `registry.py:OWNERS`, `_collect_input` and `_validate_records` require `appCodeId` for applications and repositories. `runtime.py:IngestionRuntime.run_next` derives eligible applications through the same app code and needs explicit module mapping when ownership is ambiguous. `reconcile.py:reconcile` enforces matching application and repository app codes and emits an enterprise root for grouped contributions. A registry request containing only a named repository failed with `NEEDS_INPUT` for `repositories[0].appCodeId`, before any registry write. `test_source.py:test_repo_only_polyglot_candidates_from_pinned_checkout` demonstrates technology discovery once the existing fixture registry is in place. `test_cli.py:test_cli_handles_unrelated_repository_and_invalid_binding` likewise uses an app code.

The original enterprise context contract already names an optional enterprise graph root, permits local repo-only scope and requires reviewed association deltas. The current restrictions are implementation gaps against those existing directions as well as the new standalone clarification. [Enterprise context](../../ENTERPRISE-CONTEXT.md) · [Onboarding protocol](../../ONBOARDING-PROTOCOL.md)

**Correction and acceptance.** Separate the local workspace namespace from business hierarchy. Preserve explicit evidence and approval for actual applications and modules. If a library or infrastructure repository exposes no independently established application, allow a repository/module projection. An approved clean Git checkout should produce a navigable graph with no fabricated app code, Discovery, Journey, business enterprise node or application.

### B2 · App-code, Discovery, Journey and enterprise views · PARTIALLY IMPLEMENTED · High

**Evidence.** `inventory.py:discover_repositories` classifies approved GitHub metadata with bounded pagination, literal prefixes and exclusions. `compiler.py:project` and `explorer.py:explorer_payload` derive views over the same graph. Existing tests verify shared app codes, approved membership, excluded candidates, prefix collisions and pagination. `registry.py:LINKS` supports app-code participation on a Discovery, with no direct Discovery-to-repository association. The CLI discovery command returns metadata, while ingestion planning expects source approval IDs. Selecting a Discovery or Journey does not generate the missing repository job plan.

**Correction and acceptance.** Reuse inventory classification and graph projections to prepare one typed plan for each input scope. Keep business participation explicit. Review the direct repository-to-Discovery relationship contract before enabling it. Confirm that shared sources yield one contribution regardless of the number of containing views.

### C1 · Adaptive planning and awareness of accepted knowledge · PARTIALLY IMPLEMENTED · High

**Evidence.** `ingestion_plan.py:plan_ingestion` validates authorized repository/commit pairs and deduplicates jobs. `queue.py:IngestionQueue.run_next` persists checkpoints, guards stale registry state and supports recovery. Its fast reuse branch applies when the queue plan has no explicit settings. `runtime.py:IngestionRuntime.run_next` supports explicit deterministic or combined mode, selective refresh against a caller-supplied base and a deterministic reuse path after a compatible registry update. `execution.py:review_extraction` ranks available source evidence under configured limits after the run starts. No component jointly plans scope, freshness, capability needs, mode and approvals from an objective. Explicit combined plans can repeat analysis for an unchanged snapshot.

**Correction and acceptance.** Add a deterministic decision layer to the existing planner with an optional advisory context role. Prove reuse for an unchanged authorized commit and compatible policy without extra source/model analysis. A changed commit should yield reviewed incremental work. Missing authorization should block instead of triggering acquisition or analysis.

### D1 · Canonical composition and provider binding · IMPLEMENTED AND VERIFIED · High impact if regressed

**Evidence.** `reconcile.py:prepare_contribution`, `stage_contribution` and `_binding_candidates` preserve repository evidence and provider-scoped API identities. Binding uses reviewed service-to-application mapping plus the exact API signature. Missing or multiple eligible providers remain unresolved or ambiguous. Both fresh fixture runs preserved canonical graph equality across ingestion orders. `test_unfamiliar_benchmark.py` exercised actual publication both ways, including two providers with the same path. `test_reconcile.py` covers ambiguity and original evidence preservation.

**Boundary and acceptance.** Preserve this pipeline under F02/F06/F07 and R02/R03/R07–R09. The verified case is an approved mapping within one workspace. It does not establish general inferred identity, Angular consumption extraction or safe cross-workspace import.

### D2 · Canonical repository identity and progressive migration · PARTIALLY IMPLEMENTED · Critical

**Evidence.** `inventory.py:discover_repositories` emits a provider ID from GitHub metadata. Registry fields in `registry.py:FIELDS` lack a durable provider identity for repository registration. `_merge` deduplicates primary IDs but accepted two different repository IDs with the same display name. This is valid for different repositories and does not demonstrate alias detection for the same repository. API IDs use registered application plus method/path/version, while symbol IDs also depend on repository and relative source path in `prepare_contribution`. Organizational links can be added without changing these IDs when technical registrations stay fixed. The probe confirmed that an empty participation list produces no removal delta and changing a repository app code raises `OWNERSHIP_CONFLICT`. Existing reuse and rollback tests cover additive membership and revision history.

**Correction and acceptance.** Define technical identity independent of organization. Persist reviewed host/provider identity for remote sources and an explicit, durable local identity for local-only sources. Keep ambiguous matches separate. Add reviewable association removals and reassignment with projection-only publication. Prove all seven stages from standalone through removal, recording exact repo/app/API/symbol/evidence identity sets and history access at each stage. Cross-workspace import needs its own trust decision because receipt scopes and snapshot IDs include the workspace enterprise namespace. Do not rewrite old evidence or bypass receipt validation.

### E1 · Objective-driven Context Resolver · NOT IMPLEMENTED · High

**Evidence.** `context.py:ContextRequest` and `HarnessContext.resolve` require a Discovery ID and seed concept IDs. CLI `context resolve` takes those positional arguments. `query.py:GraphQuery.discover` supports bounded name/ID/path search, and the CLI offers separate engineering views and directed traversal. The probe confirmed no objective or optional-scope request field. No path connects objective text through relevance discovery to a bounded context response.

**Correction and acceptance.** Reuse existing authorization, deterministic search, retrieval and sufficiency decisions under R10/R12/R17. Accept an objective and optional approved scope, produce a reviewable search/traversal plan when ambiguous, and preserve the existing seed-based API. Demonstrate retrieval for a repository with no Discovery and resolve the sample engineering objectives with evidence, explicit unknowns and byte/work limits. Keep the future Context Orchestrator outside KGE.

### E2 · Bounded context, freshness and unresolved knowledge · PARTIALLY IMPLEMENTED · High

**Evidence.** `HarnessContext.resolve`, `_cap` and `_sufficient` filter through trusted policies and report evidence, coverage, truncation and blocked/expand/proceed results. `query.py:GraphQuery.details` supports authorized reference state and optional freshness. `freshness.py:FreshnessOverlay` exists. The Context Resolver constructs its own GraphQuery without a freshness callback and does not include the standalone query’s reference state in the response. The response has an expand outcome, with no context continuation token. `test_context.py`, `test_query.py` and `test_freshness.py` cover present functionality separately. A supplied Discovery ID scopes authorization calls. Its presence does not replace the host’s membership-aware visibility policy.

**Correction and acceptance.** Add authorized per-result freshness, unresolved references and continuation bound to the pinned revision and scope. Budget after filtering, and test that unknown, unavailable and unauthorized information do not reveal hidden facts or counts.

### F1 · Complete PetClinic and technology validation · IMPLEMENTED BUT NOT VERIFIED · High

**Evidence.** The engine can perform full approved-checkout inventory and bounded extraction, but this repository sequence has not run. Historical PetClinic evidence concerns selected files from a different Spring PetClinic project. Current `extraction.py:BUILTINS` supports a finite set of adapters. The Spring parser can miss API definitions inherited from generated interfaces or declared through OpenAPI. The TypeScript adapter is Express-oriented. Angular service calls, cross-file framework routing, gRPC and Kubernetes need measured coverage, with extra adapters proposed only for validated gaps.

**Correction and acceptance.** Start with the REST repository in Phase 3, after the standalone gate. Review source evidence before evaluating output. Inventory the approved repository within measured bounds and report unsupported constructs. Check both stages of the REST/Angular order using pinned compatible revisions and authorized mapping evidence. [Public sequence and acceptance gate](VALIDATION.md)

### G1 · Controlled inventory and actual workplace smoke · BLOCKED · High for enterprise sign-off

**Evidence.** `inventory.py:FixtureInventory`, `discover_repositories`, and the existing onboarding tests cover deterministic approved public-style metadata, including scope, prefix, pagination and exclusions. Previous public metadata evidence is distinct from workplace authorization. No actual workplace host, credentials or repository approvals were supplied.

**Correction and acceptance.** Extend the controlled fixture through discovery and incremental plans across multiple Journeys without remote administration. Workplace F09 remains blocked until the organization, approved repository set, prefix rule, association model and read-only credential profile are provided. Helios remains unverified without approved sample and documentation. [Controlled inventory setup](VALIDATION.md)

### H1 · Independent production acceptance · BLOCKED · High

**Evidence.** Local and native fixtures, targeted public samples and the earlier paired live synthetic model trial provide scoped tests. They cannot establish complete PetClinic ingestion, standalone-to-enterprise migration or workplace support. Held-out ground truth and neutral handling of unknown denominators are already reusable, as shown by the warehouse benchmark.

**Correction and acceptance.** Execute the Phase 3 plan against a pinned candidate and record scenario-specific evidence. Keep formal acceptance pending owner review. The engine can be demonstrated on supported fixtures today. Standalone product readiness and enterprise operational readiness are separate gates. [Remediation and decisions](REMEDIATION.md)
