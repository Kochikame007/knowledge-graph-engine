# INT-03 Petclinic response contract · Developer implementation

The Petclinic-only response contract offers short disjoint role handles for the four separately checked observations. Handle generation binds the approved run, role, scoped request and ordered observations. The reserved packet binds its exact wire digest and the handle-map digest. The Ollama schema advertises only this packet's exact handle and anchor choices and the Angular recognizer's seven canonical methods. Method, route and caller still come from the role reply.

The host validates the submitted handle set and maps it to full observation IDs before unchanged native witness admission. Unsupported outcomes remain possible. Unknown, duplicate, omitted, old-format, wrong-role and stale handles and lowercase methods fail closed. A current handle selecting the wrong extent is still rejected by native proof, as are a wrong method or route. The existing immutable terminal ledger retains the raw measured role plan, exact map, reservation identity and canonical result digest. Restore recomputes the exact packet and translation and withholds mismatching state before proof or another send.

## Offline reproduction

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
$env:KGE_PETCLINIC_PINS = 'C:/AI/demo-graph/knowledge-graph-engine/demo-output/petclinicqe'
python -m unittest test_petclinic_guided test_local_http_qualification test_model_provider test_conditional_http test_query test_ollama_role_budget
$env:KGE_PETCLINIC_RESPONSE_CAPTURES = Join-Path $env:KGE_PETCLINIC_PINS 'actualc11-approved'
python -m unittest -v test_petclinic_guided.PinnedPetclinicTests
```

The second command first rejects the unchanged captured replies at the new response boundary. It then constructs explicit compliant scripted replies from their separately retained route and caller fields, replacing only the response shape. This exercise does not demonstrate how the model would answer a live request.

From an isolated archive of `1c6bb982cd13a3a769481811824dc1ccfdc7a0d0`, 74 tests passed with both retained replies supplied, including `test_adaptive_v1r` and `test_supervised_exchange` in addition to the listed tests. The candidate reproduced controlled revision `rev:e5c550cb25abac85866f6c54fa8483c5c2cdba033eb23820c475e7edcdfcf557` with four graph-only paths, ten decisive citations and three mapping denials. The in-process pinned template gave conservative bounds of 2,998 and 3,010 tokens. The exact serialized request sizes were 4,389 and 4,399 bytes. Both roles retained 1,613 excerpt bytes. The limits remain 6,656 input tokens plus 1,536 reserved completion tokens and 16,384 bytes per request or response. Actual model token usage on this contract awaits the authorized QE repeat.

The unchanged early-stop and missing-prefix negatives are reproducible from the frozen `20e7164` and `c11a9d8` archives using [the early-stop replay](petclinic_no_read_replay.py) and [the response attribution](petclinic_response_shape_attribution.py). The existing independent `first-read-controls-qe.py` probe can be run from the new archive with the absolute `demo-output/petclinicqe` path. It continues to cover valid partial-read restart, denial of mutated saved claims, and eight packet denials.

The approved source, resource ceilings, terminal usage accounting and native publication rules are unchanged. The one fresh repeat remains with QE after independent qualification and the authorized same-launch preflight.
