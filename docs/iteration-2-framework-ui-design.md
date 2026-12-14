# Shared KGE web workspace

Design proposal · 14 December 2026

**Decision for the first build.** Serve a React and TypeScript application and a versioned JSON API from the existing local Python KGE server. Open **Ingest** at the URL printed by the launcher. Reuse the existing KGE lifecycle and extraction code. Make **Open graph** navigate to a pinned graph revision in the same app. Offer standalone HTML as an explicit offline export.

[Clickable design preview](../demo-output/iteration2-framework-ui-design/prototype.html) · [Architect’s proposal and API](../demo-output/iteration2-framework-ui-design/architecture-input.md) · [Designer’s wireframes and states](../demo-output/iteration2-framework-ui-design/design-input.md)

## What users see

| Page | Tabs or steps | Design |
| --- | --- | --- |
| **Ingest** | **Sources → Review → Run** | Choose an available repository input and optionally provide Markdown for onboarding context or graph evidence. Review pins the source and shows the goal, evidence and any question. **Start ingestion** submits that exact review. |
| **Runs** | Run list and run detail | Show the active stage, source outcomes, and a next action for clarification, failure or completion. A completed run links to its graph; the run and its status survive a refresh. |
| **Graphs** | Graph catalog and revision picker | Open a previously built revision from the catalog. Keep the exact revision visible while navigating its graph tabs. |

| Graph tab | Main area | Selection and actions |
| --- | --- | --- |
| **Map** | Whole-revision overview with zoomable display clusters; switch to a neighborhood or cited path on selection. | Open an exact node or relationship in **Details / Evidence**. Show direction, scope and kind. Approved bindings have a distinct visual treatment. |
| **Nodes** | Searchable catalog with name, kind, scope and connectivity. | Search by label, path or exact ID. **Show on map** works for a disconnected node. Include matched and total counts. |
| **Coverage** | Pinned sources, inventory counts and extraction dispositions. | Show represented and skipped totals, with reasons where available. Show measurement gaps explicitly. |
| **Unresolved** | References with missing or conflicting evidence. | **Show reference** opens the exact record. Document items awaiting action keep their own status and available review action. |

Desktop gives the graph the largest pane with a readable evidence inspector on the right. Narrow widths use a scrollable tab row and graph viewport, with the inspector below. The catalog and graph controls remain keyboard accessible. Node type, direction and resolution state have text labels in addition to visual cues.

## How it connects

```mermaid
flowchart LR
  A[Start KGE server] --> B[Open Ingest]
  B --> C[Review inputs and pin sources]
  C --> D[Start ingestion with exact review ID]
  D --> E[Python KGE confirms, plans and executes]
  E --> F[Run status and validated graph revision]
  F --> G[Revision-scoped graph API]
  G --> H[React map, node catalog and evidence inspector]
```

- **Write path.** `POST /api/v1/reviews` returns the pinned review and any question. `POST /api/v1/runs` submits it with a stable submission key. KGE records the run before queuing it, computes the plan on Start, and returns a run ID. The app polls `GET /api/v1/runs/{runId}`. The run links to a graph after validation. Existing browser intake currently performs review and build synchronously and opens a generated HTML artifact on success. [Current server](../kge_v5/local_intake/onboarding_browser.py#L199)
- **Read path.** A graph is opened by graph ID and immutable revision. Server adapters read the retained portable package, Go graph artifacts or an authorized governed publication. Every node retains its native ID, kind, owner and evidence IDs. The API supplies a whole-revision catalog, incoming and outgoing relationships, and revision-bound citations. The graph canvas and its layout worker consume the read model. Display groups and coordinates stay in the UI. [Portable format](kge-graph-package-layout.md) · [Governed query](../kge_v5/graph/query.py#L39)
- **Authority and scale.** KGE keeps input admission, claims, citation checks and publication authority. Serve the app from the same local origin and reuse server-side visibility checks. Page large results, fetch neighborhoods on demand, and show full counts alongside visible counts. A graph can be reviewed again by loading its revision through the same application. [Architect’s route and lifecycle detail](../demo-output/iteration2-framework-ui-design/architecture-input.md)

## First implementation and independent gate

1. Connect the web shell to the already-qualified browser intake for one public GitHub repo or one configured local checkout. Expose optional Markdown, prior-graph context and document actions when the server reports the corresponding capabilities. Add persistent run status with exact review binding and duplicate-submit protection.
2. Add the shared revision reader, full node catalog, existing canvas layout, relationship inspector and evidence retrieval. Bring in the archived Go and governed graph adapters for read-only parity. The first ingest flow stays on the local workflow; governed ingestion and publication keep their existing role workflow.
3. Run one integrated QE gate. Start the server, review and ingest the known PiggyMetrics fixture from the browser, reload the run, and open the resulting revision. Check pinned graph counts, both cited directions, typed failure and stale review, duplicate submission, and the offline export. In the same app, open the retained go-git graph to check **4,648 nodes and 5,310 links**, and Harbor to check **all 28 nodes**, including those outside the main connected component, plus its unresolved reference. Check desktop and narrow keyboard use. [PiggyMetrics qualification](iteration-2-browser-onboarding.md#independent-end-to-end-verification) · [Go-git graph evidence](../demo-output/cobra-mixed-e2e/refactored/browser-verification.json) · [Harbor audit](../demo-output/iteration2-journey-graph-audit/report.md)

## Run and map refinement

The design preview replays PiggyMetrics and opens its saved graph from the completed run. The progress strip identifies the active phase, checks off completed phases, and respects reduced motion. Replay timing is illustrative. The live app will animate the last stage reported by KGE and show **Open graph** when the run reports a validated revision. [Run screenshot](../demo-output/iteration2-framework-ui-design/run-in-progress.png) · [Authoritative run and graph signals](../demo-output/iteration2-framework-ui-design/run-graph-architecture-input.md)

The overview uses zoomable visual groups and shape-coded nodes with selective labels. Focus arranges incoming and outgoing relationships around the selected record. Relationship controls open the exact evidence, and Harbor’s approved declaration binding has a dashed line. All authorized nodes remain searchable through **Nodes**. The interaction references were scene-based exploration in [Neo4j Bloom](https://neo4j.com/docs/bloom-user-guide/current/bloom-visual-tour/bloom-overview/), grouping and neighbor selection in [Linkurious](https://linkurious.com/blog/linkurious-enterprise-4-1/), and the camera and cluster-label examples from [Sigma.js](https://www.sigmajs.org/examples/).

The preview uses retained Harbor and PiggyMetrics data and sends no ingestion requests. Production framework integration, durable run handling and large-graph performance remain implementation and QE work. [Overview screenshot](../demo-output/iteration2-framework-ui-design/graph-overview.png) · [Focused evidence screenshot](../demo-output/iteration2-framework-ui-design/graph-focus.png) · [Harbor binding screenshot](../demo-output/iteration2-framework-ui-design/graph-harbor-binding.png) · [Browser verification](../demo-output/iteration2-framework-ui-design/redesign-verification.json)
