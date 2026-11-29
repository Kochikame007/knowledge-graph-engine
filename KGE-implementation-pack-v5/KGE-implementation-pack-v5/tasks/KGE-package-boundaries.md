# KGE subsystem packages

**Owner requested this structure on 29 November 2026.** Developer owns the code changes. QE verifies exact behavior and the Architect records the disposition. Start from the accepted checkout proof at `174f7a3903472360a47d57b036c5eec563fc1262` plus the documentation cleanup. The change is about code placement and dependency direction.

## Target layout

Keep `kge_v5` as the existing public namespace and `python -m kge_v5` as the CLI. Use the packages below as ownership boundaries. Place each implementation in one canonical location. Keep small compatibility modules at existing import paths for callers that still use them.

| Package | Owns |
|---|---|
| `kge_v5.orchestration` | Guided lifecycle, queue, plan admission and execution orchestration |
| `kge_v5.acquisition` | Planning, adaptive execution, investigation, extraction, mechanism catalog, and declarative capabilities |
| `kge_v5.proof` | Execution-independent semantic and evidence verification and trusted source witnesses |
| `kge_v5.providers` | Model adapter interfaces, provider integrations, and role exchange and usage controls |
| `kge_v5.graph` | Ontology, semantic projection, reconciliation, compilation, publication, queries and explorer |
| `kge_v5.sources` | Registry, source and snapshot authority, inventory and onboarding |
| `kge_v5.benchmarks` | The local benchmark CLI and fixture execution helpers only |

Determine a small dependency-safe sequence from the actual imports. Start by separating the local benchmark command, orchestration and acquisition. Introduce proof, provider, graph and source packages in later reviewed steps as needed to avoid cycles. The CLI may construct these components. Benchmark tooling may use them. Engine packages must never depend on benchmark tools, archived reports or test fixtures. Acquisition consumes trusted source and proof services. Provider adapters cannot own verification or publish. Preserve current ownership where a module straddles boundaries until its move can be reviewed independently.

## Compatibility and acceptance

- Before moving modules, record the current import graph, entry points, package resources and module paths used by the CLI, external callers, tests and replay scripts. Include explorer HTML resolution, provider injection and benchmark command wiring.
- Preserve the CLI commands and options, legacy distribution and Python import paths, class and exception identity, and monkeypatch behavior where current tests and fixtures rely on module identity. Keep any compatibility alias thin and avoid loading the same implementation twice. Preserve graph, receipt, scope, queue, checkpoint and worktree data compatibility. Place new imports at their canonical package paths.
- Keep the existing benchmark reports and fixtures outside runtime. Move code rather than copying implementation. Do not add a harness, dependency, packaging or service change, source policy or schema change. No graph behavior change, live inference, deployment proof or workflow dispatch in this task.
- Deliver reviewable commits with a move map, exact commands and Developer results. Run the V5 offline suite and applicable benchmark regressions. Verify `python -m kge_v5 --help`, benchmark and explorer entry points, fresh and resumed workflows, old and new imports, and byte-identical canonical output on the accepted Online Boutique checkout replay. Require QE to independently verify the old and new paths on the frozen candidate and report any excluded platform checks.

After package compatibility is accepted, the next engine feature is the bounded Online Boutique deployment-impact proof for GATE-01. AR05-V2-CDE and GitHub smoke remain held.

## Architect acceptance · first package group

**Accepted at `f36d46c8378f37b7481bab8ed6c65cd7ef63ff2c`.** The benchmark, orchestration and acquisition moves preserved 23 old and new module identities, CLI and explorer behavior, and a guided checkpoint created by the baseline. Both governed Online Boutique graph revisions were byte-identical, with their existing evidence and graph-only paths. All 20 comparator tests passed. Windows discovery passed 266 of 267 in the managed sandbox. The remaining unchanged junction test passed independently on both pins using the permitted Windows host context. The 50-repository case passed. Native Linux and macOS, interactive explorer and external metadata access were outside this qualification. [Independent QE](../reports/adaptive-onboarding/PACKAGE-BOUNDARIES-FIRST-GROUP-QE.md)

## Completed Developer handoff · proof and providers

Use documentation checkpoint `c2f6e22` or a reviewed descendant, with the accepted first-group engine. Start a bounded `proof` and `providers` move. Keep the existing verifier, role and publication authority unchanged. Record the concrete relocation map and the present import relationships before moving modules. Treat `execution.py` and any other mixed-responsibility file as one existing unit until its place can be established without a behavior change. Do not split runtime authority or introduce new dependency cycles to achieve directory placement.

Preserve same-object module compatibility in both import orders, class identity, legacy patch paths, lazy-loading behavior, provider budgets and guards, proof/digest behavior and pre-existing pending exchanges. Check that the engine remains independent of benchmarks and tests. Reproduce the accepted handler and checkout graph hashes and rerun the relevant suite with both checkout pins. Send a pinned implementation and separate reproducible evidence to QE. Graph and source package moves follow independent disposition. Keep deployment qualification and live inference out of this checkpoint.

## Architect acceptance · proof and providers

**Accepted at `a7403696cc23f9f90566d48e95e732e5e980902c`.** The Developer evidence commit `bc68760` has the same implementation and tests. Independent QE verified all 32 compatibility pairs, both pending exchange roles, the retained CLI and explorer output, and byte-identical governed handler and checkout graphs. Both pins passed 88 focused tests and 20 comparator tests. Windows sandbox discovery passed 268 of 269 cases. The remaining unchanged junction setup test passed independently on both pins in the permitted Windows host context. Native Linux and macOS, interactive browser verification, and external metadata were outside this qualification. [Independent QE](../reports/adaptive-onboarding/PACKAGE-BOUNDARIES-PROOF-PROVIDERS-QE.md)

## Completed Developer handoff · graph and sources

Use the accepted proof/provider engine plus its evidence and disposition commits. Group the remaining graph and source modules in dependency-safe, reviewable moves. Inspect resource placement for the explorer and preserve generated HTML bytes and existing imports and patch paths. Account for pinned source and registry authority, canonical publication and reader authorization, and lazy imports between publication and verification. Preserve `execution.py`, `agents.py` and other mixed modules as intact units where placement would otherwise require a behavioral split. Record any deliberate root-level facade in the move map. The existing unrelated shared-worktree change to `kge_v5/benchmark.py` belongs outside this handoff and qualification pins.

Verify old and new imports in both cold orders, prior published graph readability and graph identity, prior registry, source approval, checkpoint and pending role compatibility, and graph-only handler and checkout replays. Verify explorer resource loading, public CLI entry points, and the offline regression suite with relevant host limitations recorded. Hand exact commit and reproduction to independent QE. No semantic, provider or deployment feature change, live inference or workflow dispatch.

## Architect acceptance · graph and sources

**Accepted at `7836d9d21754038ba68b4ad357d431f1e0013fd7`.** The Developer evidence commit `604d232` has the same engine and tests. Independent Windows QE passed eight compatibility tests across 49 old and new module pairs. Pending exchanges and saved publication and source state worked across both pins. Of 272 candidate cases, 271 passed in sandbox and the remaining unchanged junction fixture passed separately on both pins in the permitted Windows host context. Both governed Online Boutique revisions and all 5,627 query output bytes matched the retained results. QE rehashed six citations and verified six frozen facts with zero query-time source reads. Native Linux and macOS, interactive browser, external metadata, live providers and deployment behavior were outside this qualification. [QE report](../reports/adaptive-onboarding/PACKAGE-BOUNDARIES-GRAPH-SOURCES-QE.md) · [Structured evidence](../reports/adaptive-onboarding/package-boundaries-graph-sources-qe-results.json)

Package work is complete for the scoped compatibility milestone. Continue with [GATE-01 declared deployment impact](GATE-01-deployment-impact.md).
