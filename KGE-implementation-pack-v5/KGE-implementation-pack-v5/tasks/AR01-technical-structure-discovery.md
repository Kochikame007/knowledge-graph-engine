# KGE-AR01 — Evidence-backed technical structure

Use registered repositories and exact approved source snapshots to propose technical records. Review through the existing registry. Reapprove the source scope after a registry change and publish through the ordinary verified contribution and graph review path. Preserve the prior public benchmark and keep explorer redesign outside this task.

## Baseline and design

Baseline branch feature/kge-v5-t14 at 2b8ee3a with the existing Guided Lifecycle working changes. Online Boutique preflight discovered seven paths and published zero modules or applications. Source authorization, registry self-approval denial, revision binding, verification ledger and canonical filesystem layout remain the baseline. Existing Module records require an Application owner. Unassigned module candidates remain visible for review instead of assuming deployment or inventing ownership.

The root cause was the handoff from manifest discovery to registry approval. Guided registration created a repository record, while the structural fields used by the existing compiler came only from supplied registry context. The scanner and registry remain the source of inventory and approved ownership respectively. [Baseline workflow and independent comparison](../reports/adaptive-onboarding/online-boutique/REPORT.md) · [Explorer investigation](../reports/adaptive-onboarding/online-boutique/EXPLORER-INVESTIGATION.md)

## Implementation

- `kge_v5/structure.py` reads only approved, bounded Git snapshot evidence, groups observations by path and resolves evidence-supported candidates against the current registry. The initial deployable rule joins Skaffold build contexts, tracked Dockerfiles and Kubernetes Deployment declarations by exact image. `kge_v5/yaml_subset.py` reads indentless YAML sequences followed by sibling mapping keys, a form used in those files.
- `kge_v5/__main__.py` exposes assessment and proposal commands and regenerates the report under an independent reviewer with source access. `kge_v5/registry.py` binds decisions, report digest, source approval and checkout binding to the existing proposal. Approval checks the current registry revision and stores the review in the existing audit history.
- `kge_v5/lifecycle.py` separates execution from structural readiness and includes structural provenance in the affected repository's ingestion configuration. `kge_v5/runtime.py` rechecks source evidence in a sealed contribution, and `kge_v5/reconcile.py` projects approved records and ownership links with current citations from that contribution. Changed and missing evidence prompts review and preserves the approved identity.

## Candidate contract

A report carries the approved `snapshotId`, adapter `mechanism` ID and version, `status`, `completeTopology`, coverage gaps and evidence records keyed by ID. Each candidate carries `id`, `repositoryId`, normalized `path`, display `name`, `classification`, `resolution`, diagnostics, proposed or matched `ownership`, and `evidenceIds`. A `fingerprint` allows comparison of observed content across pins. `evidenceStatus` reports `UNREVIEWED`, `CURRENT`, `CHANGED` or `MISSING`. The last condition has no current fingerprint or citations. Evidence records reference the snapshot and source locator without storing source text.

- A manifest under `service/` can yield `POTENTIAL_MODULE` and `INSUFFICIENT_EVIDENCE`, with its manifest citation and repository scope. This remains review information because the existing Module contract requires an approved Application owner.
- An unambiguous build/deployment join yields `POTENTIAL_APPLICATION` and `NEW_PROPOSED`, with separate `app:` and `module:` ownership IDs and source citations. After registry approval and source reapproval, the same `structure-candidate:` ID resolves as `EXISTING_APPROVED` and `EXISTING_MATCH`. An ambiguous image or incompatible owner is surfaced instead of assigned automatically.

## Requirement traceability

- **R01–R03** exercise bounded observations, combined evidence, classification, and hostile source declarations in `tests/v5/test_structure.py`. The public observed report records the actual coverage boundary.
- **R04** exercises duplicate observations, distinct stable IDs, competing ownership, nested scopes, tentative renames and existing identity matches.
- **R05–R06** use the framework's registry and source scope tests plus the AR01 CLI regression for revoked grants, changed checkouts, commits and stale registry state. The public replay exercises acceptance, rejection and deferral in one review.
- **R07** exercises repository-only and partial options in the focused tests and uses the CLI regression and public preflight to confirm the separate readiness fields.
- **R08** exercises graph publication and authorized projection through the AR01 CLI regression and public replay. The public scorer compares published citation digests with the pinned source and checks that excluded decisions never create graph entities.
- **R09** exercises stable IDs across evidence, commit and organization changes, new scopes, rename suspicion, missing evidence diagnostics, and unchanged guided reuse.
- **R10** exercises safe default names in the focused tests and guided CLI. The public repeat reads the generated display name from the approved registry.

## Scope and product decisions

The supported static rule is deliberately narrow. Unsupported build or deployment formats, conditional or generated configuration, unowned module candidates, and unresolved relationships remain visible as partial coverage. The public benchmark confirms a declared component and its scope. Runtime service health, complete RPC/interface extraction, inter-service calls, and full service topology remain outside this task. Reviewers must decide identity continuity for renames and supply legitimate ownership for standalone module candidates through the existing registry. The optional organization model stays separate from technical identity. Explorer redesign and release-gate acceptance remain separate.

## Validation evidence

- **Implemented.** Guided assessment, evidence-backed registry proposals, independent review, stable resolution and governed canonical projection are available in the normal CLI.
- **Regression baseline.** Before the change, `python -B -m unittest discover -s tests/v5 -q` passed 120 tests in 229.739 seconds on Windows x64 with Python 3.14.3.
- **First post-change suite.** The same command ran 125 tests in 314.408 seconds with one failure in the new CLI test. Its assertion expected the repository projection to contain only the two approved structural records, but the fixture also produced a valid `EntryPointGroup`. The assertion now checks the exact set of Application and Module records and their evidence while preserving other projected entities. No engine change followed the public replay.
- **Unchanged-source fixture.** A repeat with a bare local path received a fresh repository ID and preflight correctly rejected the prior approval as outside the requested scope. The fixture now reuses the original registered identity in a new intake manifest. The public URL replay independently returned a ready `REUSE` job in a fresh session.
- **Focused regression verified.** With `tests/v5` on `PYTHONPATH`, `python -B -m unittest test_cli.CliTests.test_structural_registry_review_requires_exact_source_and_publishes_evidence test_structure -v` passed all five tests in 37.528 seconds.
- **Full regression verified.** The final `python -B -m unittest discover -s tests/v5 -q` run passed all 125 tests on Windows x64 with Python 3.14.3 in 378.899 seconds, with zero failures and zero skips.
- **Explorer regression verified.** `python -B tests/v5/explorer_demo.py <fixture.html>` and `node tests/v5/explorer_browser_smoke.cjs <chrome.exe> <fixture.html>` passed on Windows in headless Chrome. The sandbox browser stalled on debugger responses, and the same smoke test completed on the host. It used the existing synthetic control.
- **Independently validated.** From the pinned public source and a fresh workspace, KGE discovered 12 reviewable scopes. Independent approval and subsequent semantic publication put one Application and one Module for the approved scope into the graph. Authorized expansion returned both. All four unique citations matched pinned source content. [Public benchmark and before-and-after evidence](../reports/adaptive-onboarding/ar01/REPORT.md)
- **Deferred.** Additional structure adapters, automated rename resolution, complete gRPC and runtime topology, and explorer redesign require separate work. Other native platforms remain unverified for this working tree.
- **Blocked.** No blocker interrupted the final public scenario.
- **Not applicable.** The standalone scenario required no enterprise hierarchy or model adapter.
