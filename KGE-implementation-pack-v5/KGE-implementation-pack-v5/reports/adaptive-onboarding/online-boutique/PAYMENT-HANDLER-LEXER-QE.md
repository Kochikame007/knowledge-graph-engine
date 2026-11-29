# GATE-01 lexer correction independent QE

**Hold `82bce4a` for a JavaScript line-boundary defect.** The escaped-identifier and template corrections passed their targeted controls. The verifier still treats an expression after a JavaScript line terminator as the returned gRPC descriptor, even when the loader actually returns before that expression. [Approved task](../../../tasks/GATE-01-payment-handler-binding.md#architect-hold-and-correction-acceptance) · [Developer replay](PAYMENT-HANDLER-BINDING.md) · [Results](payment-handler-lexer-qe-results.json)

## Pinned positive and regressions

QE used an isolated archive of `82bce4a88dd87e37488f11dca154b7547625c8a4` on `7c43d36cf8a85219e76713cee0eb2575afc8f467`, normalized Python digest `cc143ec70a0471e262621fb6f29477c43dfd6fdd886e55a45769da2bc704aa9f`. Only the Node proof, focused tests and Developer report changed. The comparator, approved registry, frozen reference and workflow were preserved.

The fresh retained replay on `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` produced governed revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`. Early publication returned `APPROVAL_REQUIRED`. Separate reviewer and publisher steps activated the graph. The graph-only reader followed one incoming `IMPLEMENTS_OPERATION` edge from the canonical root-owned `PaymentService.Charge` to `HipsterShopServer.ChargeServiceHandler` in the approved payment module. The directed request and response schema links were unchanged. QE blocked both snapshot reader entry points during queries, independently rehashed all five pinned edge citations, and reproduced 6 of 6 frozen payment facts. Stale and revoked source evidence returned `EVIDENCE_CHANGED` and `ACCESS_DENIED` before blob reads.

All 24 focused regressions passed, including seven Node proof tests. All 20 comparator tests passed. QE ran all four preserved scripts without changes and reproduced 22 zero-edge negatives and eight one-edge positives. No full V5 rerun was made.

## Independent lexical controls

- **Template and inert text boundaries.** A single escaped interpolation marker stayed inert. A pair of backslashes before the marker made the interpolation active and its assignment was rejected. A simple variable interpolation preserved the positive binding. Protected identifiers in simple and `JSON.stringify` values were visible to authority checks. Nested and assignment interpolations were rejected. Similar spellings in quoted strings and comments stayed inert.
- **Line terminators after `return` are ignored by the loader proof.** QE varied the synthetic loader's recognized `return grpc.loadPackageDefinition(definition);` by inserting a bare newline, a line comment followed by a newline, or a block comment containing a newline between `return` and the expression. In those valid JavaScript forms, automatic semicolon insertion ends the return statement and the loader returns without producing the cited package. Each variant still received native support, a trusted join and one projected `IMPLEMENTS_OPERATION` edge. A same-line block comment remained a valid positive control. Node accepted all variants in syntax-only mode. The lexer records line numbers, but the loader proof matches flattened tokens and does not check the line terminator restriction. [Lexer and loader proof](../../../../../kge_v5/node_grpc_proof.py)

A restricted return production needs to preserve whether a line terminator separates `return` from its operand, including terminators inside comments. These probes exercise the trusted proof, join and projection functions on synthetic source text. No fixture code ran and no negative graph was published.

## Reproduction

From the pinned archive use `GIT_CONFIG_COUNT=0` and `PYTHONPATH=tests/v5;.` for the four earlier probes and `demo-output/paylexqe/lexical-boundaries.py`. The latter uses `node --check` for syntax and covers the paired template controls and three line terminator cases. The retained graph replay uses the same absolute source, registry and reference paths as the Developer report. Scripts, raw outputs and the retained governed graph are in `demo-output/paylexqe`.

No live inference, source relay, application execution, QE production edit, workflow dispatch, push or scope expansion occurred.
