# Independent GATE-01 payment-handler qualification

## Disposition

Recommend scoped offline acceptance of the Online Boutique payment-handler proof at KGE `46e15af268c6b67d4a9e59dea079e3ee5b1f32dd`, parent `ab7a2e32a5fba86a54f4c1e53e5bdb61924b5967`. The normalized production Python digest was `2d6e37dbd0ec3d26777e6cf2efd18039c555b4f403f440a63b474a62f93a647e`. The candidate diff is confined to the Node proof, its focused tests and the Developer evidence. Independent QE used an isolated Git archive and Python 3.12.14 on Windows.

## Proof and regression

All 34 targeted regression tests and all 20 BENCH-02R comparator tests passed. The seven preserved probes reproduced 59 zero-edge negatives and 21 one-edge positives. Separate syntax-only fixtures placed an invoked local constructor and an invoked local static method before startup and before server export. All four returned `AMBIGUOUS_DECLARATION`, no trusted binding and zero projected implementation edges. Declarations of the same classes without invocation preserved the positive edge in both placements. Review covered aliases, argument references, conditions, and the exact export and scalar constructor-default exceptions. Node was used for syntax checks only.

## Publication and semantic impact

The clean public checkout was `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, tree `a74a104f4f41aad8d50bbb479c1313f4b08dfbbc`. The registry file SHA-256 was `94b0805ba0556a9ef3c2664e662ec53187f68c7e1ecc8eaadad385d804fa3510`. The frozen reference SHA-256 was `70874b3dc2cd3f7426d09ee49bd37cf62daab7c555ef5689db039c995e00c3fd`.

Early activation returned `APPROVAL_REQUIRED`. Separate reviewer and publisher roles produced `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`, byte-identical to the prior retained positive graph. One incoming `IMPLEMENTS_OPERATION` hop from repository-owned `PaymentService.Charge` resolved to the payment module's `HipsterShopServer.ChargeServiceHandler`. Both snapshot read entry points recorded zero calls during graph discovery and traversal. Request and response links resolved to `ChargeRequest` and `ChargeResponse`. The comparator matched 6 of 6 frozen payment facts. Independent rehashing against the pinned Git objects verified all five cited extents. Stale evidence and revoked authority returned `EVIDENCE_CHANGED` and `ACCESS_DENIED` before a blob read.

The replay used scripted role exchanges and a separate frozen reference. This acceptance covers the bounded static payment-handler binding and graph traversal. Consumer, deployment and real-model qualification are outside this result. The GitHub smoke workflow remains disabled.

## Reproduction

Follow the [Developer commands](PAYMENT-HANDLER-BINDING.md#replay) from an archive of the exact engine pin. The independent probe entry points are in the workspace under `demo-output/payqe`, `payfixqe`, `payshadowqe`, `payauthqe`, `paylexqe`, `payreturnqe`, `payreachqe`, `payclassqe` and `paylocalqe`. Use `PYTHONPATH=tests/v5;.` for the probes and focused regression. Use `PYTHONPATH=.` for the comparator and retained replay. Run `demo-output/paylocalqe/retain-and-audit.py` with the archived `payment_handler_replay.py` and absolute source, registry and reference paths. The audit blocks both snapshot readers during its independent query and rehashes citations separately. [Structured results](payment-handler-constructor-static-qe-results.json) contain the complete probe records and graph identities. The full retained graph and logs are in `demo-output/paylocalqe`.
