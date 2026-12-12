# Standalone Java repository graph Developer handoff

The ordinary local build produced `kge-local-java/1` at revision `rev:53acc892fbaee096174d845fa7915eb970b83f38a2bb616dde79318d8c61c393`. It contains one root Maven project, nine Maven modules, ten static HTTP endpoints, ten Java handler occurrences and 29 directed relationships. The two `GET /current` operations are separately owned by `account-service` and `statistics-service`. They link to `getCurrentAccount` and `getCurrentAccountStatistics` respectively. Both directions return the same canonical endpoint-to-handler edge and exact citations. Runtime routing and deployment are unknown.

## Reproduce from the frozen engine

Engine baseline `3c2179850d5610c2f5fc094dbc163c99c8f0a4bb`. Source is the retained clean local checkout at `demo-output/piggymetrics-current-43fcbec/source`, commit `6bb2cf9ddbca980b664d3edbb6ff775d75369278` and tree `2326353f9eecdd136ba8a6a21ec13ceef61313b5`. Developer used CPython 3.14.3 and Git 2.45.1.windows.1. Java intake uses existing KGE Maven and Spring recognizers, the standard library and local Git. The existing Go regression suite uses its previously pinned Tree-sitter dependencies. The viewer uses embedded JSON and browser-native HTML, CSS and JavaScript.

```powershell
$checkout = 'demo-output/piggymetrics-current-43fcbec/source'
$out = 'demo-output/iteration2-java-qe-build'
$pin = '6bb2cf9ddbca980b664d3edbb6ff775d75369278'
$revision = 'rev:53acc892fbaee096174d845fa7915eb970b83f38a2bb616dde79318d8c61c393'
python3.14 -B -m kge_v5 repo-graph build --language java --checkout $checkout --commit $pin --output $out --json
$result = Get-Content "$out/graph.json" -Raw | ConvertFrom-Json -AsHashtable
foreach ($seed in $result.nodes.Values.Where({$_.kind -eq 'APIEndpoint' -and $_.label -eq 'GET /current'})) {
    $outgoing = python3.14 -B -m kge_v5 repo-graph traverse $out $seed.id --revision $revision --direction outgoing --relation HANDLED_BY --json
    $outgoing
    $handler = ($outgoing | ConvertFrom-Json -AsHashtable).edges[0].target
    python3.14 -B -m kge_v5 repo-graph traverse $out $handler --revision $revision --direction incoming --relation HANDLED_BY --json
}
```

Open the resulting `viewer.html` as a local file. Search `GET /current`, select each owner, use the cited relationship to open its handler, then return with Back. The canonical arrow remains endpoint to handler on both screens. The final Edge 158.0.4370.61 replay covered both routes at 1440 px and 390 px, including Tab and Enter, expanded source paths and line extents, exact evidence digests, Back focus, no page overflow and zero HTTP(S) page requests. The final relationship grid applies only to relationship rows so citation text uses the full available list width.

| Artifact | SHA-256 |
| --- | --- |
| [Machine graph](../demo-output/iteration2-java-developer/handoff/graph.json) | `262349024801d569b2323acb1d5e181a2407b0bade61aff25f3a726ddf59bbab` |
| [Coverage and all 204 path dispositions](../demo-output/iteration2-java-developer/handoff/summary.json) | `4879aaf6fd7081b907d7692d1fd2b66650c660c23653e777733c82886be224c7` |
| [Offline viewer](../demo-output/iteration2-java-developer/handoff/viewer.html) | `5e3ed974b555bf01283314b7f1fc1b4b0403db103f9f8322ed64c3e166b45456` |

[Machine audit and exact IDs](../demo-output/iteration2-java-developer/machine-verification.json) · [Account outgoing](../demo-output/iteration2-java-developer/account-service-outgoing.json) · [Account incoming](../demo-output/iteration2-java-developer/account-service-incoming.json) · [Statistics outgoing](../demo-output/iteration2-java-developer/statistics-service-outgoing.json) · [Statistics incoming](../demo-output/iteration2-java-developer/statistics-service-incoming.json)

[Edge replay](../demo-output/iteration2-java-developer/browser-verification.json) · [Desktop screenshot](../demo-output/iteration2-java-developer/account-service-1440.png) · [Narrow screenshot](../demo-output/iteration2-java-developer/statistics-service-390.png) · [Browser probe](../demo-output/iteration2-java-developer/verify-edge.cjs)

## Evidence and read scope

The retained before run classified all 204 entries and represented zero Java or Maven facts. The Developer audit confirmed its artifact digests and used its frozen counts. The new build inventoried 97 Java paths, ten POMs and 97 other paths. It analyzed 72 Java blobs under `src/main/java` and all ten POMs, totaling 98,671 pinned bytes. Four Java paths and all ten POMs are represented and linked. The 25 Java paths outside that layout and 97 other entries have explicit outside-scope dispositions. One inspected Java path has an unsupported route declaration, the pathless POST in `UserController.java`. Its separately proved literal GET is present. There are zero unproved Maven child paths. [Retained before](../demo-output/piggymetrics-current-43fcbec/lightweight/summary.json)

The audit ran the same build entry with a local command allowlist and Python networking blocked. It observed 82 `cat-file blob` calls for exactly those paths, one inventory, two Git status checks and only local config and revision lookups. Git's clean checks may compare checkout files. Analysis consumes verified blobs from the pinned tree. The audited run reproduced all three artifact bytes, rehashed all 24 graph citations from Git independently and kept the checkout clean. Maven citations use whole files. Spring citations use exact pinned line extents for the controller scope and route-to-method declaration. Traversal opened only the machine artifact, used zero Git subprocesses and denied a stale revision and changed citation hash. [Developer audit script](../demo-output/iteration2-java-developer/verify-machine.py)

The local vocabulary fixes `DECLARES_MODULE` from Maven project to module, `DECLARES_SUBMODULE` from Maven module to module, `OWNS_ENDPOINT` from module to endpoint, and `HANDLED_BY` from endpoint to Java handler. Node IDs include repository identity and semantic keys. Endpoint identities include the exact module scope, verb and path. The Java handler key carries the owning route occurrence, Java path, declaring class and method. GitHub origin syntax supplies a stable local identity label. Other checkouts use their resolved path as an identity input. Revision and citation identities also bind the commit and tree. Traversal limits a single directed neighborhood to 100 edges and reports no match, ambiguous scope or truncation explicitly.

The lane covers literal root-to-child Maven declarations and supported direct Spring controller methods. Alternate Maven source sets, dynamic mappings, effective Spring routing, generated code, Feign and arbitrary Java call resolution are outside this projection. The focused fixtures cover competing annotation on the same line, dynamic mapping, local annotation shadowing, missing and duplicate module declarations, unreadable eligible source, dirty or wrong checkout, citation changes and artifact-only forward/reverse reads.

## Regression and independent gate

The combined offline suite passed 55 tests on Windows, including six standalone Java controls, ordinary Go CLI and artifact regressions, governed reconciliation, ontology, reader context and source tests.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
python3.14 -B -m unittest test_local_java_graph test_local_go_graph test_local_go_coverage test_local_go_declarations test_reconcile test_ontology test_context test_source
node demo-output/iteration2-java-developer/verify-edge.cjs handoff
```

The Java build uses no governed state. Governed compatibility coverage here comes from the focused suites. The prior governed PiggyMetrics artifacts remain frozen. Independent QE owns the exact source witness freeze, one measured ordinary build, isolated negative controls, Windows Edge and the combined disposition. Use a fresh output directory so the Developer artifacts and frozen baseline remain available. [Active acceptance](iteration-2-standalone-java-graph.md#single-independent-gate)
