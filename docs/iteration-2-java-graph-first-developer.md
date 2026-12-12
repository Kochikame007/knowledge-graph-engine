# Graph-first Java explorer Developer handoff

The new offline HTML opens with the complete accepted PiggyMetrics topology, 30 unique nodes and 29 canonical directed edges. Project, module, endpoint and handler lanes share one surface. Search qualifies the two `GET /current` operations by owning module. Selecting a node highlights that portion of the graph and its upstream path. The inspector keeps edge direction, IDs and pinned citations available through the graph and the keyboard relationship list.

The standalone `repo-graph view` command shares the Java build template. It loads the canonical, exact-revision graph and only the adjacent `summary.json`. It checks schema, snapshot, revision and runtime identity across both files. It checks tracked totals against the recorded path inventory and represented paths against graph citations before embedding the coverage counters. Rendering opens the output exclusively so an existing file is preserved. No source checkout is needed to render the accepted artifacts. [Active scope](iteration-2-java-graph-first-viewer.md) · [Frontend integration and working replay](iteration-2-standalone-java-connected-frontend.md)

## Reproduce

Engine baseline `bb43f6b88968fbdb5f845bea4ff494512fb806dc`. The accepted input records source commit `6bb2cf9ddbca980b664d3edbb6ff775d75369278` and tree `2326353f9eecdd136ba8a6a21ec13ceef61313b5`. Use the ordinary artifact-only command from the workspace root with a fresh output filename.

```powershell
$inputPath = 'demo-output/iteration2-standalone-java-qe-bb43f6b/exact-bb43f6b'
$revision = 'rev:53acc892fbaee096174d845fa7915eb970b83f38a2bb616dde79318d8c61c393'
$outputPath = 'demo-output/iteration2-java-graph-first-replay.html'
python3.14 -B -m kge_v5 repo-graph view $inputPath --revision $revision --output $outputPath --json
Get-FileHash -LiteralPath $outputPath -Algorithm SHA256
```

| File | SHA-256 |
| --- | --- |
| Accepted `graph.json` | `262349024801d569b2323acb1d5e181a2407b0bade61aff25f3a726ddf59bbab` |
| Accepted `summary.json` | `4879aaf6fd7081b907d7692d1fd2b66650c660c23653e777733c82886be224c7` |
| Accepted predecessor `viewer.html` | `5e3ed974b555bf01283314b7f1fc1b4b0403db103f9f8322ed64c3e166b45456` |
| Frontend handoff template, working file | `e64de7dd4d7b71bf114802e1639c9d6f341cd497f16aa1cf275b9f80a3ec6037` |
| Frozen Git template blob, LF | `ab4726681a6af1b2cf86255c5aa6f61d907bba85070f6796c638feb14b2e962e` |
| [Graph-first HTML, Windows export](../demo-output/iteration2-java-graph-first-dev/viewer.html) | `3e17e287a6dae4e6fcabf9392c352252e68367af7b1a30cbec03eb415c695cd1` |

The direct CLI, audited command and Frontend HTML emitted the same Windows HTML bytes. The Git blob differs from the Frontend working template by line-ending normalization, which the renderer also applies when reading the template. The audited render observed two artifact reads and one fresh write with zero source reads, subprocesses or network calls. All three accepted input hashes matched before and after. The CLI regression also denied a mismatched revision in the adjacent summary, inconsistent represented counts and attempts to overwrite the output. [I/O audit](../demo-output/iteration2-java-graph-first-dev/viewer-audit.json)

## Browser and regression evidence

Edge `158.0.4370.61` at 1440 and 390 px showed all 30 nodes on the opening graph. All 29 arrows matched exact canonical source, target and edge IDs. The two owner-qualified searches opened their respective handlers by pointer and keyboard. Incoming navigation preserved the same arrow direction and four citations per route. Both widths exposed the exact citation path, line extent or whole-file scope, digest and ID. The keyboard list, visible focus and Back restoration passed. The header exposes the exact revision and source pins in the scope disclosure, alongside the 204 tracked paths and representation of four Java paths and ten POMs. The probes recorded zero page HTTP(S) requests.

[Frontend replay on the exact integrated HTML](../demo-output/iteration2-java-graph-first-dev/browser-review.json) · [Developer browser comparisons](../demo-output/iteration2-java-graph-first-dev/browser-verification.json) · [Desktop opening](../demo-output/iteration2-java-graph-first-dev/overview-1440.png) · [Narrow opening](../demo-output/iteration2-java-graph-first-dev/overview-390.png) · [Selected cited path](../demo-output/iteration2-java-graph-first-dev/citations-1440.png) · [Narrow Full size](../demo-output/iteration2-java-graph-first-dev/full-size-390.png)

The narrow fitted graphic uses small labels to show the whole topology. Full size keeps scrolling inside the graph, and the alternate list uses readable labels. Larger artifacts have a drawn-view limit of 180 nodes and 360 edges, with shown and total counts and artifact-wide search. This measured graph fits below those limits. The graph describes static Maven and Spring declarations. Runtime routing and deployment remain unknown.

The offline suite passed 57 tests on CPython 3.14.3, including the artifact-only render test and existing Java, Go and governed controls. Developer and Frontend exercised the pinned real artifact through rendering only. QE owns one independent exact-HTML browser gate.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_java_graph test_local_go_graph test_local_go_coverage test_local_go_declarations test_reconcile test_ontology test_context test_source
```

The replay scripts save evidence beside themselves. Copy them into a fresh sibling directory under `demo-output` for independent replay.

[Render audit script](../demo-output/iteration2-java-graph-first-dev/audit-render.py) · [Frontend Edge script](../demo-output/iteration2-java-graph-first-dev/frontend-smoke.cjs) · [Developer Edge script](../demo-output/iteration2-java-graph-first-dev/verify-edge.cjs)
