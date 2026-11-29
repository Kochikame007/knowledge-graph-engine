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
