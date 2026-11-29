# Independent GATE-01 checkout consumer qualification

## Disposition

Recommend holding checkout consumer acceptance at `2a23787e6ca2152c3e658f55c9e9ddd38d8f3fd5`, directly above the accepted payment-handler engine `46e15af268c6b67d4a9e59dea079e3ee5b1f32dd`. The pinned Online Boutique positive passed. The reusable verifier also accepted a generated stub available only in a Go test file as proof of an ordinary module import.

QE ran in an isolated Git archive with Python 3.12.14 on Windows. The normalized production Python digest was `698d0a582e5245eec9084016af0c42eb207b0bd9febb9f680902bf2d0b04cf58`.

## Published graph

The clean Online Boutique source was `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The input registry SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`. The frozen reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

- The prior handler revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b` was preserved. Early checkout activation returned `APPROVAL_REQUIRED`. Separate reviewer and publisher roles activated `rev:0e313dd312638bf9c8874d0bd9762aef3a84943d2ffeee221d2f62456495a598`.
- Without the disposable mapping, the verified reference remained unresolved. An unapproved mapping activation returned `ACCESS_DENIED`. The approved registry revision and proposal digest were `25e284a2e06f611b95b4164525dc5562aad64d395c4fde1ceb09b2f6fd7c2f15`, with the same digest prefixed by `approval:` in the binding receipt.
- With both snapshot readers blocked, the incoming path from repository-owned `PaymentService.Charge` followed `INVOKES` through the approved reference binding to the invocation, then `HAS_INVOCATION` to checkout-owned `(*checkoutService).chargeCard`. The outgoing path from the invocation resolved to the same canonical operation. Both query reader counters were zero.
- The actual call is in `src/checkoutservice/main.go` at lines 370–372. The retained handler and both schema edges matched the previously accepted assertions. All six frozen payment facts matched.
- The six checkout locators were independently rehashed against pinned Git objects. They cover the caller file and lines 370–372, checkout's `go.mod`, generated stub lines 1–28 and 773–800, and shared `protos/demo.proto`. The structured record contains every digest and graph identity.
- Separate retained-workspace tests returned `EVIDENCE_CHANGED` for a stale snapshot, `EVIDENCE_MISSING` for an absent pinned path and `ACCESS_DENIED` when source read authority was revoked. All three returned before Git access.

## Offline controls and defect

All 44 focused regressions and 20 BENCH-02R comparator tests passed. A differently named `shell.sync` to `Mirror.Refresh` fixture resolved through one approved provider. All 14 negative source/join controls withheld typed invocations, including wrong or ambiguous imports, shadowing, a generated stub without a caller, wrong service or method, inactive and altered generated regions, a reassigned Invoke receiver, missing evidence and ambiguous target declarations. The no-mapping, conflicting witnessed target and ambiguous provider controls did not resolve.

The adjacent test-only file control changes only the generated citation path from `console/wire/service_grpc.pb.go` to `console/wire/service_grpc.pb_test.go`. The cited header and complete method text are still present in the pinned-reader stand-in. Go excludes `_test.go` from an ordinary package build. The regular `console/main.go` caller therefore has no imported factory or stub from this file. The verifier nevertheless returns native support for both candidates, creates both trusted joins, projects one typed `INVOKES` and resolves it to the canonical operation under the approved mapping. Moving just the caller into `main_test.go` also produces an ordinary checkout-owned invocation. The plain-file positive still resolves. The narrow correction is to withhold ordinary checkout proof from test-only caller or generated files and replay both placements.

## Reproduction

Follow the [Developer replay](CHECKOUT-CONSUMER-BINDING.md#reproduction) from the exact archive. The independent retained replay, graph audit, evidence audit and text-only probes are in workspace `demo-output/payconsumerqe`. Run `go-file-scope.py` from the archive root with `PYTHONPATH=tests/v5;.` to reproduce the three file-scope controls. [Structured results](checkout-consumer-qe-results.json) include the full control output and the approved graph path.

The replay used scripted verification roles. No Go compilation, application execution, dependency fetching, live inference or GitHub workflow dispatch occurred. The smoke workflow remains disabled.
