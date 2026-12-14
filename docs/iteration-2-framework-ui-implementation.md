# Iteration 2 shared web workspace implementation

Active implementation · 14 December 2026

Implement the shared React and TypeScript workspace from the [approved design](iteration-2-framework-ui-design.md). The local Python launcher serves the application and the same-origin API. Users start ingestion from **Ingest**, watch engine-reported phases in **Runs**, and open the verified revision in **Graphs**. Use the [designer’s prototype](../demo-output/iteration2-framework-ui-design/prototype.html) and [run signals](../demo-output/iteration2-framework-ui-design/run-graph-architecture-input.md) as the behavior baseline.

## First runnable slice

- Add the same-origin framework shell to the existing launcher. Preserve the qualified browser and CLI behavior while the new workspace is being qualified. Reuse existing source admission, review validation, graph build and citation rules.
- From the browser, review one public GitHub repository or launcher-configured checkout, with existing context and document capabilities exposed when available. The first integrated run uses the retained clean, pinned PiggyMetrics checkout. Existing graph input and document attachment behavior retain the current source, model and verification boundaries.
- Persist a run reservation before returning a run ID. Duplicate exact submission is idempotent. Poll actual phases and terminal results. A browser reload observes the run. After a server restart, retain history and expose an interrupted run when its execution cannot resume. Start computes the plan after validating the exact review. The animation reflects the current reported phase and respects reduced motion. Unknown totals use indeterminate progress.
- Link a completed run to its validated graph through a revision-addressed application route. The initial graph adapter reads existing Java output; add the retained portable, Go and governed readers for the integrated gate. Keep canonical IDs, edge direction, evidence and scope. The catalog covers every authorized record, including disconnected nodes. The map offers overview, zoom and focused relationships. The inspector exposes exact evidence and approved bindings. Preserve the explicit offline export.

## Work sequence and ownership

| Owner | Deliverable |
| --- | --- |
| Architect | Bind API and artifact authorities, resolve compatibility issues and own technical disposition. |
| Developer | Integrate the local launcher, durable run lifecycle, source review and bounded read API. Wire the framework build assets and record exact reproduction. |
| Product Designer | Implement the React and TypeScript workspace using the approved visual design and shared API. Own the Ingest, Runs and Graphs interaction, including accessible animation and evidence inspection. Coordinate integration with Developer. |
| Independent QE | Run one integrated gate after the exact candidate is frozen and record failures and coverage. |
| Product | Own scope, review experience and final acceptance. |

## Integration contract

The versioned API is relative to the launcher’s capability-scoped prefix. `POST api/v1/reviews` returns the existing reviewed-input fields. `POST api/v1/runs` accepts the exact review/build selection and `submissionKey`, returning `202` and a stable `runId`. `GET api/v1/runs/{runId}` returns `runId`, `reviewId`, monotonic `sequence`, `state`, `phase`, and available result, error and graph reference. `GET api/v1/runs` lists admitted runs. An immutable `graphRef` identifies `graphId`, `revision`, and graph kind. The graph read API serves `GET api/v1/graphs/{graphId}/revisions/{revision}` and subordinate graph records with their native IDs. Treat the first implementation as local ingestion with read-only governed comparison. Preserve existing role approval and publication authority.

The framework pages keep navigation inside the capability-scoped origin. Reuse the existing source review and confirmation checks, request bounds and same-origin controls. Persist the request fingerprint before acknowledging a run, including the selected review and submitted document bytes. Restore observed state when reopening the workspace, with an explicit interruption state for work the engine cannot resume. Expose the browser graph reference after validating the output revision. Keep the existing HTML route available for explicit offline export.

A bounded Java projection can qualify the first local run before loading the comparison formats. The integrated gate still requires the retained portable, Go and governed paths. Verify the Go companion revision and host-enrolled exact bytes without reopening source. Serve Harbor through an existing reader authority or an exact host-enrolled authorized projection that includes the full visible catalog. The original rooted Harbor viewer exposes 24 views and cannot establish the 28-node catalog result by itself.

## One independent gate

Start KGE with the known local Git fixture. From the framework UI, review the exact pin, start once, observe an indeterminate running phase, and reload to the same run. Verify duplicate submission, changed review, interruption or typed failure, and a graph link available only after validated completion. Open PiggyMetrics in the shared explorer and verify both qualified endpoint-to-handler paths, exact citations, and the offline export. Open the retained go-git revision (4,648 nodes, 5,310 links) and Harbor revision (28 nodes, 23 assertions, one binding and one unresolved reference) to verify bounded map navigation, whole-catalog discovery, and preservation of direction and evidence. Check desktop and phone keyboard use and reduced motion. Use retained data with no new model, source, or governed write operation. [Design gate](iteration-2-framework-ui-design.md#first-implementation-and-independent-gate)

## First implementation candidate

Developer verified the ordinary local Python launcher, durable run and restart, PiggyMetrics graph queries, and enrolled go-git read API. Product Designer built the React workspace with strict TypeScript checking and frozen local assets. The worktree candidate covers 228 files at base commit `c7780b9f43d116252552270a71ea0c8359cf1b8a`, with exact source and asset hashes. Independent QE owns the browser result. [Candidate manifest](../demo-output/iteration2-framework-ui-integration/candidate.json) · [Developer launcher smoke](../demo-output/iteration2-framework-python-dev/react-landing-smoke.json)

The framework accepts optional Markdown onboarding context. Graph-evidence upload and unresolved document-item review are available in the legacy browser during this checkpoint. The new explorer can read validated portable graph packages through the server adapter. The current local launcher has no authorized Harbor reader binding, so that comparison remains open.

## Open the workspace

From the repository in PowerShell, start the launcher with a fresh output path. Open its printed loopback URL to review a repository, start ingestion, and follow the run in the shared workspace.

```powershell
python3.14 -B -m kge_v5 repo-graph onboard serve --output demo-output/framework-workspace-local
```

To start with the retained verified checkout, add `--checkout demo-output/iteration2-automatic-intake-dev/piggymetrics-pin`. To reopen the saved workspace after shutdown, use the same output path with `--resume`. Use `--legacy-ui` for the original interface and its document-attachment workflow. The application assets are built with `npm run build` from `frontend/workspace` after installing the locked dependencies.

The replacement candidate preserves the React assets and changes only the narrow shutdown and optional Go topology behavior. Its runtime resources include the existing pinned repository Schema required for offline Go validation. Shutdown drains accepted HTTP requests and finishes the active build before releasing the writer lease. A Go application-topology output uses the legacy viewer while the shared explorer reports `WORKSPACE_GO_TOPOLOGY_UNSUPPORTED`. [Replacement manifest](../demo-output/iteration2-framework-ui-integration/replacement-candidate.json)

## Independent first-slice result

On the 229-file replacement, Edge completed one real PiggyMetrics ingestion from the React workspace, opened the 30-node graph, verified both owner-specific `GET /current` handler citations, and reopened the same run after reload and launcher restart. The result reproduced the current ordinary CLI graph bytes. Compared with the older standalone Java baseline, two unrelated evidence spans gained their `@RestController` line while all node and edge IDs and both target-path citations stayed the same. The same explorer opened read-only go-git with 4,648 nodes and 5,310 links. Its initial map displayed a bounded subset and the full catalog remained searchable. The narrow keyboard and reduced-motion checks passed. [Independent QE report](../demo-output/iteration2-framework-ui-qe/report.md) · [Live run](../demo-output/iteration2-framework-ui-qe/replacement-browser/02-running-1440.png) · [PiggyMetrics graph](../demo-output/iteration2-framework-ui-qe/replacement-browser/04-graphs-1440.png) · [go-git graph](../demo-output/iteration2-framework-ui-qe/replacement-browser/09-go-git-overview-1440.png)

The architect cleared the writer-lease hold after the replacement and independent QE verified denial of a competing launcher while an accepted HTTP handler drained and while its reserved worker was active. The same workspace reopened after drain. The existing frontend assets stayed byte-identical. The full comparison gate remains open for a portable-package catalog enrollment and an authorized Harbor reader. [Independent writer check](../demo-output/iteration2-framework-ui-qe/replacement-writer-lock-evidence.json)
