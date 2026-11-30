# INT-03 Petclinic early stop · Developer diagnosis

The original live observation is engine `20e7164cd7767478c8ad9c8cbfddb8d84ee05735`, publication `rev:3ab756fd6f0f5f7b330b8f739a72b47b835a647f1db7375c28d0d84522b521db`. The retained acquisition request and response are `demo-output/petclinicqe/actual20-approved/chat-1-request.json` and `chat-1-result.json`. The retained publication and prototype exports remain the record of the actual run.

The Developer replay used the frozen QE archive in `demo-output/petclinicqe/c20`. It reconstructed the request with the ordinary compact renderer, ran it through the existing attempt accounting, decoded the original stored reply, and replayed guided investigation with source tools set to fail if called. The generated envelope equaled the retained envelope. Its wire representation was 2,459 bytes with SHA-256 `1f67f18ff3f531678355037dad9d41ed76a8b8f757db9c39edee23659bb26702`. The renderer retained the Unicode ellipsis in the illustrative action example. The outer request and inner plan decoded normally. The ellipses and single-quoted example fields were literal schematic text inside a JSON string. They may have reduced prompt clarity. The evidence shows no serialization or decoding error.

The capture carried offered path and line coordinates and zero excerpts. It used the stakeholder question about the Spring handler as the role objective, while the compact response contract asked solely for an independently cited Angular GET and the enclosing class method. It also offered `UNSUPPORTED` or `DEFER` with insufficient evidence on the same turn. The valid source-free reply was `UNSUPPORTED` with empty actions and claims. Guided execution returned `UNSUPPORTED_INTERPRETATION / PLANNER_STOP` with one applied attempt, 353 prompt tokens plus 96 completion tokens, zero source reads and no verification invocation. The original publication contains the independently established REST handler and mapped Angular reference. Their presence does not establish a caller edge and the independent trace score remained 0/1.

## Architect-approved correction

Use a Petclinic-only first-evidence phase. Before each role can make a terminal model choice, issue its four existing approved read actions through ordinary investigation tools under that role's authorization and source budgets. Bind the change to a new profile and checkpoint contract. Fail closed for incomplete or interrupted evidence or changed authorization before dispatch. Keep the four excerpts and their exact digests, original source and transport limits, and native witness gates. The REST job stays deterministic and uses zero model calls.

Show each model only its role-local deliverable and its own checked feedback. Omit the Spring outcome, expected route and class method, other role's reply, and the oracle from both packets. Use literal valid response examples or compact field instructions. The models still decide whether to submit an independently sourced claim or report insufficient evidence after the mandatory reads. Keep the original no-read result as a negative replay. Test first-packet evidence and separate reads for both roles, unavailable or incomplete evidence, changed role or destination authorization, durable interruption, capture replay, and graph-only publication and denial controls. The first-role dispatch budget remains bounded by the existing profile.

The corrected profile independently schedules and records four ordinary reads for each role before dispatch. The protected-value, scope, expiry and role authorization gates still apply. Complete feedback is required at the attempt boundary and the read checkpoint binds completed actions and results to the role investigation. Resuming a pending claim also requires a measured applied attempt and current role authorization. Reads alone do not authorize a saved claim. The prompt uses role-local field guidance and the structured output permits zero tool actions. This preserves terminal unsupported decisions after inspection and preserves the existing read, model-call, byte and token ceilings.

## Offline reproduction

Use an unchanged archive of `20e7164` as the working directory for the original negative. Run the [retained-reply control](petclinic_no_read_replay.py) with the absolute path to `demo-output/petclinicqe/actual20-approved` as its sole argument and set `PYTHONPATH=.` to import that frozen engine. This control does not launch Ollama.

From the corrected candidate on Windows:

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
$env:KGE_PETCLINIC_PINS = 'C:/AI/demo-graph/knowledge-graph-engine/demo-output/petclinicqe'
python -m unittest -v test_petclinic_guided
python -m unittest test_local_http_qualification test_model_provider test_query test_compiler test_conditional_http test_ollama_role_budget test_adaptive_v1r test_supervised_exchange
```

The controlled run made one scripted call per role, each with all four independently read extents and 1,613 excerpt bytes. Conservative prompt bounds were 3,190 and 3,202 tokens. REST executed with zero calls. Separate review and publication produced the unchanged controlled graph `rev:e5c550cb25abac85866f6c54fa8483c5c2cdba033eb23820c475e7edcdfcf557`, with ten decisive citations, both directions, and the three mapping denials. The original live capture and partial publication remain intact.

The broader archive regression passed 76 tests at `65363b8219d4c9e2184e5bf5ef3de43104e0d617`. The exact final candidate `420229dddafb95e551c43b3c55f9b1d3b505c60f` passed all 33 tests across `test_petclinic_guided`, `test_local_http_qualification`, and `test_model_provider` from an isolated archive, including the new no-attempt restart control and the pinned graph replay.

## Restored claim integrity correction

QE held `420229d` after showing both roles could restore an injected submission after a measured `UNSUPPORTED` reply. An applied-attempt count alone could not authenticate the disposition or claims. The correction records a content-addressed terminal receipt in the existing trusted verification ledger. It binds the reserved request and actual measured reply digest, role, usage, run and checkpoint identities, and validated terminal status, reason and claims. Restoring a terminal result rechecks the immutable receipt and current role authorization. A checkpoint cannot reopen an already applied result as a new send.

The unchanged QE probe at `demo-output/petclinicqe/first-read-controls-qe.py` rejected the altered terminal checkpoint as `LOCAL_HTTP_CHECKPOINT_STALE` for both roles. Its valid two-plus-two read restarts and eight packet-denial controls remained intact. An additional control restored each unchanged terminal state with zero additional reads or sends. The focused receipt regression also covers changed submitted claims, disposition and scope. No real provider dispatch occurred.

The previous one-run authority was consumed. The Sponsor authorized one fresh repeat after independent candidate and same-launch host qualification. This Developer work used controlled transport only.
