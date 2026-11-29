# GATE-01 Developer evidence for checkout consumer binding

This task starts from the accepted payment-handler engine at `46e15af268c6b67d4a9e59dea079e3ee5b1f32dd`. The pinned public source is Online Boutique `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. [Approved task](../../../tasks/GATE-01-checkout-consumer-binding.md)

## Proof and authorization

The native verifier identifies the exact first-statement call in the pointer-receiver method `(*checkoutService).chargeCard`. KGE stores its symbol as `checkoutService.chargeCard` using the existing symbol format. The proof verifies the imported Go package path against the module manifest and generated package directory, the connection field's gRPC type, and the generated interface, constructor, concrete receiver and complete unary method. The generated method must invoke the same `ClientConnInterface` field with the cited full-method constant, request input and response allocation. Independent shared Protobuf proof must establish the same package, service, unary method, and request and response type names.

The host rereads the full pinned generated stub within the existing local verification limits to confirm the compact cited regions are at the expected file scope, outside comments, and use the file's complete import set. The role packet and published citations carry the small stub header and method-chain regions. The typed graph keeps the checkout-owned symbol, caller occurrence, reference and provider binding distinct. The invocation retains its `callSite` and points outward through `INVOKES`. Reverse traversal uses the existing authorized reference resolution.

The historic fixture registry has no provider mapping for this reference. The authorized replay creates one mapping in a disposable registry, using different proposer and reviewer roles. It uses `hipstershop.PaymentService` with protocol `rpc`, namespace `hipstershop` and provider repository `repo:c33e24cac738621ccd978c9ae1382d1c4995a903919a6e4e87cc49fb27998580`. The normal resolution code requires the exact operation and version and also checks the operation against the independently witnessed target. The replay exercises the same reference with no mapping and attempts an unauthorized activation.

QE's review at `2a23787e6ca2152c3e658f55c9e9ddd38d8f3fd5` found that a caller or generated stub in a `_test.go` file could establish a false ordinary invocation. A shared check now admits ordinary `.go` filenames and excludes test files, leading-dot and leading-underscore names, and files containing recognized build-constraint directives. It applies to the full caller, stub header and trusted stub reread before the proof can establish either a reference or an invocation. [Independent QE](CHECKOUT-CONSUMER-QE.md)

QE's review at `32bd10a208738f809dbadef05a26847e6c56a092` found that the shared check missed the compact legacy marker `//+build`. The guard now accepts optional same-line whitespace before `+build` and requires whitespace or line end after a marker. It withholds both compact and spaced directives in a caller, stub header or the full trusted stub blob. A marker-like prose comment such as `//+build-notes` remains ordinary text. [Independent eligibility QE](CHECKOUT-CONSUMER-ELIGIBILITY-QE.md)

## Reproduction

Use the KGE checkout root and Python 3.14. Supply the already available public checkout, approved fixture registry, and frozen reference. The script creates a fresh temporary workspace and preserves its baseline revision when it publishes the checkout revision. The frozen reference is used only in scoring.

```powershell
$pack = 'KGE-implementation-pack-v5/KGE-implementation-pack-v5'
$reports = "$pack/reports/adaptive-onboarding"
$source = 'demo-output/qa-2026-11-28/online-boutique'
$registry = 'demo-output/online-boutique-supervised-qe/deterministic/knowledge/config/scope.json'
$reference = "$reports/bench-02r/online-boutique-payment-reference.json"
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.'
python -B "$reports/online-boutique/checkout_consumer_replay.py" $source $registry $reference
$env:PYTHONPATH = 'tests/v5;.'
python -B -m unittest test_go_grpc_proof test_node_grpc_proof test_adaptive_verification test_adaptive_source_witness test_semantic_foundation test_shared_ownership test_evidence test_reconcile
python -B -m unittest discover -s "$reports/bench-02r" -p test_compare.py
python -B demo-output/payconsumerqe/go-file-scope.py
python -B demo-output/payconsumerqe/independent-negatives.py
python -B demo-output/payeligqe/legacy-build-marker.py
python -B demo-output/payeligqe/eligibility-controls.py
```

The approved registry file SHA-256 is `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`. The frozen reference file SHA-256 is `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

## Developer verification

- The historic graph remained `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`. The checkout candidate returned `APPROVAL_REQUIRED` before separate reviewer approval and publisher activation. The activated graph is `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598`.
- The fixture-only registry revision and proposal digest are `25e284a2e06f611b95b4164525dc5562aad64d395c4fde1ceb09b2f6fd7c2f15`. The approval receipt is `approval:25e284a2e06f611b95b4164525dc5562aad64d395c4fde1ceb09b2f6fd7c2f15`. The unapproved activation returned `ACCESS_DENIED`. Without the mapping the same verified reference was unresolved.
- An incoming traversal from the accepted root-owned `Charge` found invocation `semantic-site:06039e180b1113cbb33c1ebe6879ba4315cb6b42441ca9479c89661339106071` and the checkout-owned caller `semantic-symbol:43fa257352162e0b2e4d01fa385b49542597f3bb30b427705f72eefc39fbea87`. The stored invocation points to the declared reference. Its authorized binding targets `semantic-operation:2071d5165d3ce164da881753babe83025a71dbb2c450f8b701dd04ef6b6bc3c1`. The outgoing traversal from the invocation returned the same edge and resolved target.
- Both snapshot-reader entry points were blocked during querying and recorded zero calls. The payment handler remained discoverable, `REQUEST_SCHEMA` still pointed to `ChargeRequest`, `RESPONSE_SCHEMA` still pointed to `ChargeResponse`, and all six frozen payment facts matched. Stale and revoked caller evidence returned `EVIDENCE_CHANGED` and `ACCESS_DENIED` before blob reads.
- The 48-test targeted regression run and 20 comparator tests passed. The synthetic tests exercise a different Go service and caller, wrong or ambiguous imports, a shadowed or different client, missing call, wrong method or message signature, a modified or inert stub fragment, conflicting targets and missing or unauthorized resolution.
- QE's unchanged file-scope probe preserved one typed invocation and one resolved operation for the ordinary pair. Both test-file placements yielded zero trusted bindings, typed invocation edges and resolved ordinary consumer paths. The earlier QE negatives still passed. Dedicated tests cover both filename placements and classic and modern build directives on either side.
- QE's unchanged legacy-marker probe withheld all four caller and stub placements of the compact and spaced spellings. Its nine eligibility and extent controls passed. The focused suite also covers tab and nonbreaking-space forms, an omitted compact marker on the full stub reread, and a positive marker-like prose comment.

The replay independently rehashes the six checkout invocation citations against the pinned Git blobs. The normalized SHA-256 results were:

- `src/checkoutservice/main.go`, whole file, `332ba3030a15489d6acb6aa4b7b74d37a2f90a6ed313d5b7738b245e56f38645`
- `src/checkoutservice/main.go`, lines 370–372, `f0116cac9112fd1ef95eb98fb41c4c365e262df0a792e6bf17e3ac83d4b9705e`
- `src/checkoutservice/go.mod`, whole file, `2491e02978e9d70a0bea3306e64ddc03a9dba30e7ab65898ff64a74cf1e1911b`
- `src/checkoutservice/genproto/demo_grpc.pb.go`, lines 1–28, `3cc7716aafbabf34da71a382ca2001d22a3ba2dc440f88f1ca2f3c67d8b3fb7e`
- `src/checkoutservice/genproto/demo_grpc.pb.go`, lines 773–800, `932677c164e47eda5257c58ae3c4a2ac7dbd8b44aa4e1d0afc72dd694b4704f7`
- `protos/demo.proto`, whole file, `b1f2fa42c0a9305211bf51fba7d8b5832cd3defd7b8855c327ebd5b1f0f86884`

## Limits

The proof supports a direct first-statement call through an explicitly bound Go package and the conservative generated unary method shape exercised here. The supported module resolution excludes replacement directives, enclosing workspaces, and a nested module under the imported package. The eligibility check covers the listed name and directive exclusions. Platform-specific filename suffixes and full Go build selection remain outside the proof. Generated variants outside the supported shape, indirect control flow, deployment routes and actual traffic are also outside the proof. The Go request and response references are checked at the signature and declared package level. The proof does not execute Go, fetch modules, or test codecs.
