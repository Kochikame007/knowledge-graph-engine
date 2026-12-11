# Orrbit cited topology reader developer handoff

The local `go-graph read-topology` command opens the accepted `kge-application-topology/2` artifact and two companion JSON files. It checks the independently supplied topology revision, all three canonical digests, their snapshot and tree bindings, record closure, relation direction, citation IDs and authority-gap membership. The command reads graph artifacts only. It does not reopen the source checkout or independently rehash Git blobs. The Producer and independent topology gate already verified the pinned source evidence.

The reader exports a deterministic JSON answer and a standalone HTML page. Both traversal directions show the same ordered canonical node and edge IDs. The incoming query starts with the service and retains the canonical Page → Endpoint → Service rendering. The service name and the WSGI entry point are separate fields. Missing nodes, unsupported scope, incomplete paths and complete in-graph no-match have distinct statuses. The scope is static declared topology, with effective routing, authentication and runtime explicitly unknown.

## Reproduce

From the repository root on the exact implementation pin, use Python 3.14 and the existing pinned local dependencies.

```powershell
$env:PYTHONPATH='.;tests/v5;demo-output/clock-tree-sitter-trial/deps'
$env:GIT_CONFIG_COUNT='0'
$artifact='demo-output/iteration1-application-topology-qe/orrbit-915d2f7'
$revision='topology:ab404a8cf17f0d6bd79f01c1b70d106f940bed55c733426c2e250fb035985475'
$page='topology-node:0af2aa5c93f2ddb79354f2a1bc79127b24060d7582fc57de89ef5d72dfa675af'
$service='topology-node:29e2674676aec580762d388539128ddeb0bcbbaa239f49df3d2f0776f937ce11'
$out='demo-output/orrbit-reader-qe-replay'
New-Item -ItemType Directory -Path $out
python3.14 -B -m kge_v5 go-graph read-topology $artifact --revision $revision --output "$out/forward" --prepare-explanation path $page --target $service
python3.14 -B -m kge_v5 go-graph read-topology $artifact --revision $revision --output "$out/reverse" --prepare-explanation path $service --direction incoming --target $page
python3.14 -B -m kge_v5 go-graph read-topology $artifact --revision $revision --output "$out/post" --prepare-explanation request $page POST /api/favorites
python3.14 -B -m kge_v5 go-graph read-topology $artifact --revision $revision --output "$out/runtime" --prepare-explanation runtime --seed $page
python3.14 -B -m unittest test_local_topology_reader test_local_application_topology test_local_go_declarations test_local_go_coverage test_local_go_graph test_local_go_answer test_local_go_reader test_source test_evidence test_query test_compiler test_explorer test_extraction test_declarative_acquisition
python3.14 -B docs/iteration-0-schema/validate_minimal_repository.py
```

The forward and reverse views reproduced `/` → `GET /api/favorites` → `orrbit`, with entry `run_prod:app`. The POST query reported no page link in the specified graph scope. It showed the GET path separately and recovered the unique real same-route POST declaration hosted by the same service. Its existing hosting edge and `api_favorites_toggle` handler citation remain distinct from the page path. Ambiguous or differently scoped declarations cannot supply this result. The runtime view rendered the explicit unknowns with the pinned static context.

## Compact citations and optional replay

The reader uses the frozen Producer evidence order and canonical membership. It takes the owned script tag and first request span from the request-specific suffix, the handler definition from the endpoint's ordered proof, the second Compose manifest span for the exact named service, the final WSGI assignment from the declared launch gap, and one existing authority-gap span. It withholds a compact role when it cannot establish its boundary. The legacy graph does not separately tag the route decorator or the Docker command among its source spans. Those citations remain inspectable in the full edge evidence. There is no external citation-role input or inferred filename role.

The positive output showed the owned script tag at `templates/browse.html:99`, literal request at `static/js/root.js:97`, handler at `orrbit/routes/api_routes.py:25`, service key at `compose.yaml:5`, entry binding at `run_prod.py:5` and opaque initializer at `orrbit/__init__.py:58`. The unlinked POST handler has its own locator at `orrbit/routes/api_routes.py:33`. QE should independently rehash the exact roles and their full edge evidence against pinned Git.

`--prepare-explanation` writes a public-label candidate packet for separate review. It includes the scoped graph facts, short role references and up to two checked sentence choices per claim. It omits raw source, independent answers, scoring rules, and long graph edge and citation IDs. Developer packets ranged from 1,073 to 1,625 bytes. The `context` and `locators` fields can be used independently of the optional explanation choices. QE supplies the unchanged question bytes and decides how to form, bound and score its four requests under the approved transport. The prepared packet alone does not authorize sending it.

For an already captured reply that follows the exact optional contract, rerun the same query in a fresh output with `--reply $capture` before `path`, `request` or `runtime`. The reply object uses exact `resultId` and `requestId` from the packet, `status: "explain"`, and one or two `sentences` objects with `claimId`, one offered `sentence`, and exactly that claim's ordered `supports`. Abstention uses `status: "abstain"` and an empty `sentences` array. KGE validates the wording and supplies the citations. A stale binding, free-text or malformed reply, unsupported claim, wrong support or unavailable capture leaves the same canonical view readable. The command has no provider transport and treats capture origin as external. Keep original model bytes and raw rubric scores separate. If a benchmark reply cannot be verified as-is, record a withheld or omitted explanation and keep its original raw grade.

## Validation

All 128 offline regressions and 22 schema checks passed. Neutral controls cover both directions, forged or misbound graph evidence, missing and limited scope, unique same-service POST declaration with no page link, competing POST declarations, stale replay, incorrect support, unsupported wording and unavailable reply files. This includes verifying the exact service key and entry assignment from fabricated source bytes. Offline Edge opened all four Orrbit views and passed 22 content and resource-markup checks. No live model calls occurred. All five accepted artifact digests matched the prior retained output, including topology SHA-256 `e858345cf8c8379e07c077bcd204fbaa53e434a8c70c3a52f67b3fa06ac021f5`.

[Machine evidence](../demo-output/orrbit-cited-reader-final/verification.json) · [Forward reader](../demo-output/orrbit-cited-reader-final/forward/reader.html) · [Reverse reader](../demo-output/orrbit-cited-reader-final/reverse/reader.html) · [POST reader](../demo-output/orrbit-cited-reader-final/post/reader.html) · [Runtime reader](../demo-output/orrbit-cited-reader-final/runtime/reader.html)
