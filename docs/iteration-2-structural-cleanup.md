# KGE structural cleanup

Active checkpoint · 14 December 2026

Keep one Python application with a bundled React and TypeScript workspace. Organize the code around entry points, local work, and governed work. The browser and CLI call Python services for the same operation. Each layer owns a contract that can be checked independently.

## Layout and ownership

| Location | Responsibility |
| --- | --- |
| `frontend/workspace/` | React pages for **Ingest**, **Runs**, and **Graphs**, plus the typed API client, graph layout worker, and frontend build. Group feature code by page as shared components emerge. |
| `kge_v5/workspace_ui/assets/` | Compiled frontend runtime assets served by the Python launcher. The frontend build owns this directory. |
| `kge_v5/entrypoints/` | CLI argument parsing and dispatch. The browser transport can move here after the browser-service split is verified. |
| `kge_v5/local/`, `local_intake/`, `local_java/`, `local_go/` | Shared local artifact helpers, source review and planning, deterministic builds, and language-owned proof and artifact contracts. Local run persistence and the graph API projection stay with the local workflows until their interfaces are stable. |
| `kge_v5/sources/`, `acquisition/`, `proof/`, `providers/` | Source authority, candidates, independent proofs and model transport. |
| `kge_v5/orchestration/` and `graph/` | Governed lifecycle, approvals, reconciliation, publication and authorized reads. |
| Run output directories | Per-run graph, coverage, journal, citations and offline HTML. The React workspace opens an exact saved revision through the API. Offline HTML remains an explicit export. |

The relevant local request path is **React → same-origin HTTP → source review and durable run → local build service → adapter → validated revision → graph read API → React**. The CLI enters the same build service through the standalone command router. Keep CLI flags, legacy import paths, request and response fields, native IDs, citations, run state and output byte rules stable as code moves. [React migration contract](iteration-2-framework-ui-implementation.md#integration-contract) · [Previously qualified browser path](../demo-output/iteration2-framework-ui-qe/report.md)

```mermaid
flowchart LR
  React[React workspace] --> HTTP[Python browser transport]
  HTTP --> Run[Local review and durable runs]
  CLI[repo-graph CLI] --> Build[Local build service]
  Run --> Build
  Build --> Adapters[Java, Go, or Markdown adapter]
  Adapters --> Output[Validated revision and coverage]
  Output --> Read[Revision-scoped graph API]
  Read --> React
  Output --> Offline[Standalone HTML export]
  Governed[Governed ingestion] --> Publication[Approved revisions and history]
```

## Implementation sequence

1. **Record a parity baseline and separate local entry points from build code.** Move generic `repo-graph` routing out of Java. Give Go, Java and automatic intake a build-service entry point. Route the browser worker and mixed builds through those services, and place shared local output checks and JSON writing in one helper. Retain compatibility exports for existing callers. Keep the offline viewer templates with their current adapter assets. Verify CLI help, plans, graph and coverage JSON, citations and HTML against pinned Java and Go checkouts.
2. **Separate the browser transport from local session work.** Move `BrowserSession` review, validation and graph handoff behind a local service. Keep HTTP, same-origin checks, routes and asset serving at the entry point. Preserve the durable run journal, writer lock, reload/restart behavior and revision-scoped graph reads. Verify the React ingest-to-graph flow and legacy route together.
3. **Group the local features.** Move coherent topology and mixed-repository code together, then group Markdown, attachments, portable packages and task replay. Move renderer assets only alongside their resource loaders. Add compatibility aliases where callers need them and compare artifacts at each move.
4. **Consolidate genuinely shared source, evidence and provider primitives.** Preserve exact identity inputs, citation spans and wire bytes. Keep standalone source review and governed onboarding distinct.
5. **Split governed lifecycle and reconciliation last.** Keep current transition and publication ownership. Require regression evidence for persisted plans, job resumption, approvals, publication, rollback and graph history before moving these internals.

Portable-package catalog enrollment and the authorized Harbor reader remain part of the workspace feature gate. The cleanup uses the qualified local workspace as its compatibility baseline. Each structural checkpoint records what it verified, including the runtime schema and packaged assets that an isolated launch requires.

## First checkpoint result

The `repo-graph` parser and command dispatch now live in [the standalone command entry point](../kge_v5/entrypoints/cli/repo_graph.py). The [automatic local build service](../kge_v5/local_intake/build_service.py) delegates to the [Java build service](../kge_v5/local_java/build_service.py) and [Go build service](../kge_v5/local_go/build_service.py). The launcher uses the same automatic build service through its existing React API, and mixed builds use the adapter services directly. Package and workspace readers use the canonical renderer imports. The first split retains the former CLI paths for compatibility.

The before and after runs used the clean retained PiggyMetrics checkout at `6bb2cf9ddbca980b664d3edbb6ff775d75369278` and go-cmp at `05d15de9dc71dc33a8250df890730d35dc77b2ff`. All 26 captured files were byte-identical, including command help, plans, graph records, coverage and offline HTML. All 20 React source and compiled asset files matched the prior framework candidate. A live Edge regression through the same-origin React app passed ingestion, both owner-specific PiggyMetrics citations, restart, and the retained 4,648-node go-git view, with zero external requests. [Artifact parity](../demo-output/iteration2-structural-cleanup/artifact-parity.json) · [Browser regression](../demo-output/iteration2-framework-ui-qe/structural-cleanup-browser/framework-browser-evidence.json)

Thirty-five focused Java, intake, workspace, legacy browser, document-batch and mixed-agent tests passed. The new standalone import-boundary check passed. The wider package-boundary suite still finds the benchmark module-identity mismatch in both import orders, reproduced against the pre-cleanup frozen framework runtime. The benchmark consolidation remains a separate checkpoint.

## Legacy CLI import phase-out

Inventory taken after the first cleanup checkpoint. The shell commands `python -m kge_v5 repo-graph` and `python -m kge_v5 go-graph` remain supported throughout this plan. The browser uses the local build service and its existing HTTP API. The retirement candidates are Python import paths and their compatibility exports.

| Module | Callers found | Recommended disposition |
| --- | --- | --- |
| [`kge_v5.local_intake.cli`](../kge_v5/local_intake/cli.py) | No production imports in the current source tree. The package-boundary test verifies the alias, and onboarding documentation still links to it. | First removal candidate. Point live documentation and normal examples to `kge_v5.local_intake.build_service`. Keep the alias test while the compatibility path remains supported. |
| [`kge_v5.local_java.cli`](../kge_v5/local_java/cli.py) | No production imports in the current source tree. Java tests exercise its `load_parser` and `run` exports. The retained ThingsBoard `render-map.py` imports its `_viewer_coverage` helper. | Second removal candidate. Test ordinary commands through `kge_v5.entrypoints.cli.repo_graph` and Java work through `kge_v5.local_java.build_service`. Provide a fresh replay of the ThingsBoard renderer using the canonical helpers. |
| [`kge_v5.local_go.cli`](../kge_v5/local_go/cli.py) | The `go-graph` command still routes here from `__main__.py`. The module owns parsing and artifact queries. The retained ThingsBoard renderer imports `_render_viewer` here. | Keep the live module for now. Move the renderer caller to `kge_v5.local_go.build_service.render_viewer`. A later checkpoint can move Go command handling to `entrypoints/cli/` and leave a temporary compatibility facade. |

The inventory covers current repository source, tests, documentation, and identifiable retained replay scripts. It cannot establish which imports are used by scripts outside this workspace. Keep historical snapshots, previously shipped packages and pinned handoffs as reproduction evidence. [Compatibility checks](../tests/v5/test_package_boundaries.py) · [Java command tests](../tests/v5/test_local_java_graph.py) · [ThingsBoard replay consumer](../demo-output/thingsboard-java-angular/render-map.py)

1. **Migrate known callers.** Switch regular Java tests and live documentation to the canonical entry points. Keep a dedicated compatibility test for each old path. Provide a canonical ThingsBoard replay in fresh output, with the same graph, coverage and HTML validation. Confirm no current production consumer imports the two shims.
2. **Give callers a transition checkpoint.** Document old and new imports and ask owners of any standalone scripts or packaging jobs to verify their usage. Qualify a normal build with the shims still available. Leave retained evidence on its pinned engine.
3. **Retire the intake shim first.** After the transition review, remove only `local_intake/cli.py` and its dedicated compatibility assertion. Check `repo-graph` help, pinned Java and Go output parity, and React ingest, reload, restart and graph access. Compare against the prior checkpoint so the shim can be restored independently if a caller surfaces.
4. **Retire the Java shim in the next checkpoint.** Verify the canonical ThingsBoard replay and governed or standalone packaging references that actually ship the module. Remove only `local_java/cli.py` and its dedicated assertion. Retest Java build, traversal, offline viewer and the React Java graph path through their supported entry points.
5. **Consider the Go import last.** Separate its live parser and artifact commands first. Requalify `go-graph` help, build, queries, readers and topology commands locally, with a temporary facade on the old path. Decide whether to remove that facade after checking callers and replay needs again.

Keep each removal small enough to revert as one change.

### Caller migration checkpoint

Ordinary Java command tests now use [the canonical router](../kge_v5/entrypoints/cli/repo_graph.py). Each legacy import has a dedicated compatibility test, separate from the check that production build services avoid command handlers. The [current architecture guide](architecture.md#standalone-command-and-workspace-entry-points) points to the build services for Python callers. Historical evidence keeps its original paths and pins. All three legacy modules are still available during the transition.

Replay the retained Maven-only ThingsBoard graph from the repository root with the [canonical replay tool](../tools/render_thingsboard_map.py):

```powershell
python3.14 -B -m tools.render_thingsboard_map demo-output/thingsboard-java-angular/run --revision rev:f8a7cc190b328a492e0b97b1a0e1364282f1d7aaf6838a5ddf166347d9edd664 --preview-image demo-output/thingsboard-java-angular/map-preview.png --output demo-output/thingsboard-map-transition.html
```

Choose a fresh output filename for each replay. On the current engine, the canonical and legacy scripts produced byte-identical HTML for 55 nodes and 54 relationships. The historical viewer and its input artifacts kept their original bytes. [Replay evidence](../demo-output/iteration2-cli-phaseout/thingsboard-replay.json)

The caller scan found zero production imports of the Java or intake shims. The replay rejected a wrong revision and preserved an existing output on attempted reuse. Nine Java command tests and four import-boundary checks passed. The real React flow passed source review, ingestion, Java citations, restart and retained go-git graph navigation. The portable-package and governed Harbor catalog comparisons retain their prior hold. [Transition checks](../demo-output/iteration2-cli-phaseout/transition-checks.json) · [React regression](../demo-output/iteration2-framework-ui-qe/cli-phaseout-transition/framework-browser-evidence.json)
