# KGE structural cleanup

Local CLI import phase-out complete · 14 December 2026

Keep one Python application with a bundled React and TypeScript workspace. Organize the code around entry points, local work, and governed work. The browser and CLI call Python services for the same operation. Each layer owns a contract that can be checked independently.

## Layout and ownership

| Location | Responsibility |
| --- | --- |
| `frontend/workspace/` | React pages for **Ingest**, **Runs**, and **Graphs**, plus the typed API client, graph layout worker, and frontend build. Group feature code by page as shared components emerge. |
| `kge_v5/workspace_ui/assets/` | Compiled frontend runtime assets served by the Python launcher. The frontend build owns this directory. |
| `kge_v5/entrypoints/` | CLI dispatch and the local workspace HTTP transport, including routes, request guards and asset serving. |
| `kge_v5/local/`, `local_intake/`, `local_java/`, `local_go/` | Shared local artifact helpers, source review and planning, deterministic builds, and language-owned proof and artifact contracts. Local run persistence and the graph API projection stay with the local workflows until their interfaces are stable. |
| `kge_v5/sources/`, `acquisition/`, `proof/`, `providers/` | Source authority, candidates, independent proofs and model transport. |
| `kge_v5/orchestration/` and `graph/` | Governed lifecycle, approvals, reconciliation, publication and authorized reads. |
| Run output directories | Per-run graph, coverage, journal, citations and offline HTML. The React workspace opens an exact saved revision through the API. Offline HTML remains an explicit export. |

The relevant local request path is **React → same-origin HTTP → source review and durable run → local build service → adapter → validated revision → graph read API → React**. The CLI enters the same build service through the standalone command router. Keep shell flags, request and response fields, native IDs, citations, run state and output byte rules stable as code moves. The local Python import retirements are listed below. [React migration contract](iteration-2-framework-ui-implementation.md#integration-contract) · [Previously qualified browser path](../demo-output/iteration2-framework-ui-qe/report.md)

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

Both shell commands (`python -m kge_v5 repo-graph` and `python -m kge_v5 go-graph`) remain supported. The browser calls the local build service through its existing HTTP API.

| Retired Python import | Current location | Checkpoint |
| --- | --- | --- |
| `kge_v5.local_intake.cli` | [Local build service](../kge_v5/local_intake/build_service.py) | `d825374` |
| `kge_v5.local_java.cli` | [Repository command handler](../kge_v5/entrypoints/cli/repo_graph.py) and [Java build service](../kge_v5/local_java/build_service.py) | `adf9047` |
| `kge_v5.local_go.cli` | [Go command handler](../kge_v5/entrypoints/cli/go_graph.py) and [Go build service](../kge_v5/local_go/build_service.py) | Go command relocation |

Package-boundary tests verify that all three paths are absent and that the browser and build services import neither command handler. Historical snapshots and replay scripts retain their original engine pins. Use the canonical ThingsBoard replay below with the current engine. The caller scan covers this repository. External Python scripts using a retired import need the corresponding migration above. [Boundary checks](../tests/v5/test_package_boundaries.py)

### Caller migration checkpoint

At `646eb2d`, ordinary Java command tests switched to [the canonical router](../kge_v5/entrypoints/cli/repo_graph.py). All three legacy imports were still available at that checkpoint. The [current architecture guide](architecture.md#standalone-command-and-workspace-entry-points) points Python callers to the build services.

Replay the retained Maven-only ThingsBoard graph from the repository root with the [canonical replay tool](../tools/render_thingsboard_map.py):

```powershell
python3.14 -B -m tools.render_thingsboard_map demo-output/thingsboard-java-angular/run --revision rev:f8a7cc190b328a492e0b97b1a0e1364282f1d7aaf6838a5ddf166347d9edd664 --preview-image demo-output/thingsboard-java-angular/map-preview.png --output demo-output/thingsboard-map-transition.html
```

Choose a fresh output filename for each replay. On the current engine, the canonical and legacy scripts produced byte-identical HTML for 55 nodes and 54 relationships. The historical viewer and its input artifacts kept their original bytes. [Replay evidence](../demo-output/iteration2-cli-phaseout/thingsboard-replay.json)

The caller scan found zero production imports of the Java or intake shims. The replay rejected a wrong revision and preserved an existing output on attempted reuse. Nine Java command tests and four import-boundary checks passed. The real React flow passed source review, ingestion, Java citations, restart and retained go-git graph navigation. The portable-package and governed Harbor catalog comparisons retain their prior hold. [Transition checks](../demo-output/iteration2-cli-phaseout/transition-checks.json) · [React regression](../demo-output/iteration2-framework-ui-qe/cli-phaseout-transition/framework-browser-evidence.json)

### Final retirement verification

Repeated normal automatic builds on the same PiggyMetrics and go-cmp pins. All 25 compared files matched byte for byte, including command help, emitted graphs and citations, coverage, plans and offline viewers. Direct `go-graph build` also succeeded. The shell commands returned the same cited `CALLS` edge from both directions and exported the offline Go reader, coverage union and Orrbit topology runtime read. The saved graph-tool replay reproduced its three turns, two tool calls and exact final with zero inference. The canonical ThingsBoard replay matched its previous HTML digest. [Parity and traversal record](../demo-output/iteration2-cli-phaseout/final-verification/verification.json) · [ThingsBoard HTML](../demo-output/iteration2-cli-phaseout/ThingsBoard-After-Retirement.html)

Five package-boundary, nine Java and four workspace tests passed. All ten Go tests passed across two Python processes. The combined Go invocation encountered a Windows Git environment failure in fixture setup after an earlier environment-mocking test dropped an empty `GIT_CONFIG_VALUE_0`. The ordinary CLI fixture passed on its own with workspace-local temporary storage. Edge passed the React ingest, reload, restart, both Java citations and the retained go-git graph. [Browser verification](../demo-output/iteration2-framework-ui-qe/cli-phaseout-final/framework-browser-evidence.json)

## Root module cleanup

The working-tree copy of `kge_v5.benchmark` matched the [canonical scorer](../kge_v5/benchmarks/benchmark.py) byte for byte. Restoring the committed shim made both import paths resolve to the same module during that checkpoint. Source observations now live in [acquisition](../kge_v5/acquisition/observations.py), and governed freshness lives in [orchestration](../kge_v5/orchestration/freshness.py).

The [governed explorer template](../kge_v5/graph/templates/explorer.html) now lives with its graph renderer. The [demo packager](../tools/build_local_demo.py) includes the template at the path stored in the exact archived commit. Rebuilding the historical `4c1bf3e` freshness package reproduced the original ZIP bytes. A fixed synthetic graph produced byte-identical explorer JSON and HTML, observation IDs and evidence links, and freshness status on either side of the moves. [Parity fixture](../demo-output/root-module-cleanup/capture.py)

## Local browser transport and session

The [HTTP entry point](../kge_v5/entrypoints/http/local_workspace.py) owns the private loopback URL, same-origin and request checks, routes, and React and legacy assets. The [local session service](../kge_v5/local_intake/browser_session.py) owns source and graph pin validation, reviews, build and attachment coordination, and artifact reads. The [run store](../kge_v5/local_intake/workspace_runs.py) still owns the durable journal and writer lease. The transport drains accepted requests before the run store finishes any remaining worker and releases its lease.

Use `python -m kge_v5 repo-graph onboard serve` as before. The former Python browser module aliases the HTTP entry point. Code that constructs a session directly can import `BrowserSession` from `local_intake.browser_session`. Service imports leave the CLI and HTTP server unloaded. [Boundary tests](../tests/v5/test_package_boundaries.py) · [Workspace tests](../tests/v5/test_local_workspace.py) · [Legacy HTTP tests](../tests/v5/test_local_onboarding_browser.py)

## Ordinary callers use canonical imports

Ordinary tracked Python tests and demo fixtures under `tests/v5` use the implementation packages for imports and mock targets. The `eb46977` migration kept the 50 aliases available during the transition.

## Root compatibility aliases retired

The 50 flat compatibility modules under `kge_v5/` were removed in one checkpoint. Use their implementation subpackages for current Python imports. The package-boundary suite checks that all 50 former paths are absent and their canonical modules are importable. [Boundary tests](../tests/v5/test_package_boundaries.py)

Replay scripts under the implementation pack retain their original imports and evidence. Run them with the exact engine commit named in their corresponding historical report. Legacy Python serialized class references require the engine version that supplied those paths.
