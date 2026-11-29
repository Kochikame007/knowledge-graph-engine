# Phase 1 gap register and proposed remediation

> **Superseded planning · 28 November 2026.** Historical reference only. Use the [active roadmap and current task](../../../../KGE-ARCHITECTURE-AND-ROADMAP.md#current-task) for work sequencing.


The changes below are proposed for approval. Findings A1–H1 refer to the [compliance report](ARCHITECTURE-COMPLIANCE.md). The work extends existing V5 tasks, contracts and authority.

## First priority · Protect and adapt the onboarding boundary

**A3, A1 · Critical path for new intake.** The context adapter accepts only structured input and forwards values without context-specific sensitive-data screening. Extend F01 and F04 under R01/R03/R12/R17/R21/R24. Reuse `registry.setup`, `agents.propose_context`, `RoleBudget`, host grants and the source redactor. Update `agents.py`, `registry.py`, `cli_host.py`, CLI dispatch and the onboarding/context contracts.

Define a versioned intake envelope for Markdown or JSON, an objective, known scope, typed missing fields and a proposed delta. Keep referenced credentials and local bindings in host state. Screen raw input and structured output before egress or persistence. Reject recognized credential values with safe diagnostics before proposing changes. Treat document text and references as untrusted, apply limits and validate the returned schema against deterministic policy. Keep existing valid JSON registry manifests working. New CLI names and fields should follow contract review.

**Acceptance.** An equivalent Markdown brief and JSON manifest yield the same reviewed delta. Missing application information at repository scope stays optional. Ambiguous input becomes an explicit request. Credential and injection canaries result in no sensitive value in the adapter payload, registry, error, log or export. Denied hosts, forbidden file references and fabricated privilege fields remain blocked. Finish before wiring any new model-backed input to the CLI.

## Second priority · Separate repository identity from organization

**B1, B2, D2 · Standalone and progressive association gate.** App code currently acts as both identity admission and application ownership join. Extend F01/F06/F07 under R01/R02/R07/R08/R17/R19/R21/R23/R24. Reuse registry IDs, approved mappings, `LocalBinding`, file-based verification receipts, `stage_contribution`, existing projections and publication history. Update `registry.py`, `source.py`, `onboarding.py`, `runtime.py`, `queue.py`, `reconcile.py`, `publication.py` and versioned contracts.

Keep the workspace identifier as an operational namespace. Make organizational links optional and independent of the technical repository/application/module registration. Define canonical remote identity from approved provider instance and stable provider ID, and a durable registered identity for local-only repos. Require review of aliases or equivalence when identity is ambiguous. Preserve existing technical IDs and old receipts in the same workspace. Keep repository-only or module-only projections when no actual application can be justified. Support explicit add/remove/reassign association operations and projection-only publication against an approved delta. Design cross-workspace import separately. Existing receipt and snapshot namespaces cannot simply be rewritten.

**Acceptance.** Index a clean standalone Git repository without artificial entities, add a related repository in both orders, add an app code, then Discovery and Journey and a second shared view, then remove an association. At each stage compare repo/app/API/symbol/evidence IDs, verify exact approved mappings and query every historical revision. Organization-only changes must create no source or model calls for unchanged technical contributions. Reject unapproved reassignment, overlapping ownership ambiguity, alternate registration of the same remote without review, and untrusted receipt import. Complete the standalone and identity gates before full public onboarding.

## Third priority · Build the adaptive plan from existing components

**C1, B2 · Reduce redundant analysis and identify missing authority.** The existing planner schedules already-approved inputs. Extend F01/F03/F04 under R05/R06/R11/R17/R18/R22/R23/R24. Reuse `plan_ingestion`, `IngestionQueue`, `FreshnessOverlay`, `refresh_proposal`, inventory, coverage and role budgets. Update `ingestion_plan.py`, `queue.py`, `runtime.py`, `execution.py` and plan/approval contracts.

Make the deterministic plan classify authorized sources as initial, reuse, refresh, projection-only or blocked. Include approved scope, technical identity, pinned revision, prior evidence/coverage, adapter capabilities, selected mode, cost limits, pending approvals and intended view. Optional agent advice must be schema-bound. Keep old plans readable, and invalidate reuse when relevant source, parser, policy or verifier inputs change. No acquisition, writes or source analysis from a proposed strategy alone.

**Acceptance.** Assert zero redundant extraction/model calls for same authorized source and compatible settings. For changed sources, verify the selected Git delta, bounded reads and retained unaffected contributions. New providers reconcile existing unresolved references. Conflicting identities, missing grants and a stale plan stop with the right diagnostic. A missing inventory entry never retires valid knowledge. Depends on independently scoped registration.

## Fourth priority · Objective-based context inside KGE

**E1, E2 · Turn supported search and traversal into a bounded retrieval workflow.** Extend F06/F07 under R06/R08/R10/R11/R12/R17. Reuse `GraphQuery`, hierarchy/engineering projections, `HarnessContext`, the freshness overlay and current authorization. Update `context.py`, `query.py`, `freshness.py` and CLI/Context Resolver contracts. Keep ID-based callers compatible.

Accept a scoped objective and first use deterministic concepts, kinds and engineering facets. Offer a reviewable candidate plan for ambiguous objectives. Apply policy before counting or following relationships. Return evidence, authorized freshness and unresolved reasons. Continuation must bind scope, filters, visibility and pinned revision. Distinguish missing data from confirmed absence. Keep the external Context Orchestrator and complete Agentic Harness outside this task.

**Acceptance.** Resolve API impact, handlers, associated tests, configuration and delivery objectives from ordinary wording, including a repository with no Discovery. Test ambiguous and denied scopes, unavailable evidence, stale cursors, reverse traversal, duplicates, work and byte budgets, and explicit truncation. Missing coverage must not become an absence claim. Depends on optional technical scope and a decided visibility model.

## Fifth priority · Validate the supported product and document limitations

**F1, G1, H1 · F03/F05/F07–F10, R04/R06/R14/R18–R25.** Use the existing scoped adapters, publication gate, benchmark, explorer and native CI. Run the approved public sequence and controlled test inventory in isolated workspaces. Add only adapters proven necessary by independent source inspection. No new dependencies or supported technology claims occur solely to make a test pass. Acknowledge the difference between public and workplace evidence. Update existing acceptance artifacts with exact pins, actual assertions, measured outputs and reviewer status.

**Acceptance.** Full standalone PetClinic REST, then compatible Angular in both orders, then the remaining repositories in sequence. Confirm the seven-stage migration and objective retrieval. Validate an intentionally denied inventory entry and manipulated evidence. Compare native outputs against the same exact candidate. Keep F09 and Helios blocked until approved workplace access/sample is available. Formal acceptance is a distinct product-owner decision. [Validation sequence](VALIDATION.md)

## Product-owner decisions before Phase 2

1. Approve optional organizational links and a non-business workspace namespace. Choose the authority for local-only repository and application identity.
2. Confirm direct repository participation in a Discovery, permitted reassignment/removal semantics, and which role approves organization-only publication.
3. Confirm whether same-workspace enrichment is the initial migration gate and whether importing between independently trusted workspaces is required at MVP.
4. Approve the Markdown scope, profile-reference handling and fail-closed secret/canary policy. Confirm whether an optional context model is permitted and which scopes may leave the host.
5. Approve the initial objective retrieval scenarios and default visibility rules for repository, app-code, Discovery and Journey scopes.
6. Approve PetClinic REST as the first public validation and hold the later repositories until the earlier evidence gates pass. Supply a controlled fixture inventory or explicitly approve a test organization if live organization testing is needed.
