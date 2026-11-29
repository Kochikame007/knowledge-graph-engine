# GATE-01 CommonJS authority correction independent QE

**Hold `7c43d36` for CommonJS identifier handling.** The preserved loader and mutation controls now fail closed, and the pinned Online Boutique graph reproduced. Valid JavaScript spellings of CommonJS authority identifiers using Unicode escapes still conceal an explicit loader rewrite from the proof. [Approved task](../../../tasks/GATE-01-payment-handler-binding.md#architect-hold-and-correction-acceptance) · [Developer replay](PAYMENT-HANDLER-BINDING.md) · [Results](payment-handler-authority-qe-results.json)

## Exact pin and replay

QE used an isolated archive of `7c43d36cf8a85219e76713cee0eb2575afc8f467` on `109df2ffe2e85a86268941ffd2a3178c1dfd5544`, with normalized production digest `a81e30c6f3b913c39c03e2a1972bb4b0f2e23cf1478a5ffde7dca04b249c7f88`. Only the Node proof, focused tests and Developer report changed since `714862f`. The comparator and workflow matched that earlier pin. The approved registry and frozen reference hashes matched the Developer report.

The retained replay on clean source `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` reproduced governed revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`. Publication before approval returned `APPROVAL_REQUIRED`. A separate reviewer approved the exact proposal, then the publisher activated it. One incoming hop from root-owned `PaymentService.Charge` returned the approved payment-module symbol `HipsterShopServer.ChargeServiceHandler`. The handler-to-operation edge, `REQUEST_SCHEMA` to `ChargeRequest`, and `RESPONSE_SCHEMA` to `ChargeResponse` matched the prior positive. QE rehashed all five pinned citations and blocked both snapshot reader entry points for graph queries. The frozen comparator score remained 6 of 6. Stale and revoked proof returned `EVIDENCE_CHANGED` and `ACCESS_DENIED` before blob access.

All 22 focused tests and 20 comparator tests passed. No full V5 rerun was made.

## Authority checks

- **Preserved controls.** The three unmodified scripts yielded exactly thirteen zero-edge negatives and five one-edge positives. Both direct `module.require` substitutions from the previous hold were denied.
- **New restrictions.** Independent controls rejected bare `module` and prefixed `node:module` imports, the `process.getBuiltinModule` route, `process.mainModule.require`, an ambient global reference and direct evaluation. Ordinary `process.env` read and the stated external-package assumption still passed.
- **Remaining lexical gap.** In the synthetic fixture, replacing one letter in an identifier with its equivalent JavaScript Unicode escape preserves access to the same binding. QE used this form for `module` in the startup and server delegates and for bare `require` in the startup assignment. In each case the explicit rewrite preceded the recognized imports. The startup variants substitute the relative server class while delegating unrelated imports, and the server variant substitutes the descriptor loader. All three passed Node's syntax-only parser and still returned native support, a trusted join and one projected `IMPLEMENTS_OPERATION` edge. The recognizer separates the raw backslash and following identifier text into tokens and its authority checks see neither the original binding name nor a disallowed identifier form. [Tokenizer and authority guard](../../../../../kge_v5/node_grpc_proof.py#L12)

These are mutations inside the files the verifier inspects. The stated assumption about uninspected packages or preload hooks does not account for them. The static subset needs to reject or recognize escaped identifiers before it checks authority. The synthetic probes were read as text, with `node --check` used only for syntax. No fixture code ran and no negative graph was published.

## Reproduction

From the exact archive use `GIT_CONFIG_COUNT=0` and `PYTHONPATH=tests/v5;.`. Run the preserved `demo-output/payqe/independent-negative.py`, `demo-output/payfixqe/independent-increment.py`, and `demo-output/payshadowqe/module-require-control.py`. Run the new `demo-output/payauthqe/authority-control.py` for ordinary controls and escaped identifiers. The Developer replay and retained independent audit use the same approved source, registry and frozen reference with absolute paths. Raw logs and the retained graph are in `demo-output/payauthqe`.

No live inference, source relay, application execution, production edit by QE, GitHub workflow dispatch, or push occurred. Consumer and deployment proof remain outside this disposition.
