# GATE-01 loader return correction independent QE

**Hold `bd8127e` for CommonJS startup and export reachability.** The loader's split-return correction passed. Three adjacent controls still proved a handler binding when an unconditional CommonJS module return made required startup or export statements unreachable. [Approved scope](../../../tasks/GATE-01-payment-handler-binding.md#architect-hold-and-correction-acceptance) · [Developer replay](PAYMENT-HANDLER-BINDING.md) · [Results](payment-handler-return-qe-results.json)

## Pinned replay and regression

QE used an isolated archive of `bd8127ebdfad7f6a0f4bff7537ae8b0278424c28` on `82bce4a88dd87e37488f11dca154b7547625c8a4`, with normalized Python digest `1ab1c4c4dcb6604cf2e1536ac9b7b4857a3ab39ba5e4776cc1ba667780c80bf1`. Only Node proof, focused tests and the Developer report changed. The comparator and workflow matched the parent. The approved registry and frozen six-fact reference matched their documented hashes.

The retained Online Boutique replay on source `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` reproduced `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`, including the canonical payment operation, the approved payment-module handler, and correct schema direction. Early publication returned `APPROVAL_REQUIRED`, followed by separate review and activation. A source-disabled graph query followed one incoming `IMPLEMENTS_OPERATION` edge from `PaymentService.Charge` to `HipsterShopServer.ChargeServiceHandler`. All five edge citations rehashed against the pin. Stale and revoked source evidence returned `EVIDENCE_CHANGED` and `ACCESS_DENIED` before blob reads. The pinned comparator scored 6 of 6 with zero graph-query source reads.

All five unmodified probe scripts reproduced 30 negatives with zero projected edges and 13 positives with one edge. All 26 focused tests passed, including nine Node proof tests. All 20 comparator tests passed. The full V5 suite was outside this incremental run.

## Independent return controls

- **Loader return.** QE exercised LF, CRLF, CR, U+2028 and U+2029 in bare, line-comment and block-comment positions between the loader's `return` and operand. All 15 synthetic inputs passed Node syntax checking and produced zero trusted bindings or edges. A same-line block comment and line breaks after the operand started still produced one edge. A load declaration without the required explicit semicolon remained outside the supported shape.
- **Unreachable startup and export.** QE prepended an unconditional `return;` to the synthetic startup file. Separately, QE used `return` followed by a newline and the original startup statement, and inserted `return;` immediately before the server's only `module.exports` assignment. Node syntax-checked all three as CommonJS. The module wrapper exits before the required startup or export in each variant. All three still received native support, a trusted join and one projected `IMPLEMENTS_OPERATION` edge. Returning after the export remained a positive control. The startup and export checks scan for recognizable token patterns without rejecting an earlier unconditional module return. Explicit semicolons preserve statement boundaries but cannot establish that execution reaches a later statement. [Startup and export recognizer](../../../../../kge_v5/node_grpc_proof.py)

The new controls exercised the proof, trusted join and semantic projection on synthetic text. They used `node --check` only for syntax. No fixture code ran and no negative graph was published. The proof needs to fail closed when a centralized startup or export statement is unreachable in the inspected source.

## Reproduction

From the pinned archive use `GIT_CONFIG_COUNT=0` and `PYTHONPATH=tests/v5;.` for the five preserved scripts and `demo-output/payreturnqe/return-controls.py`. Run the retained audit against the pinned replay script with the approved absolute source, registry and reference paths. Raw logs, the independent script and retained graph are in `demo-output/payreturnqe`.

No live inference, source relay, application execution, QE production edit, GitHub workflow dispatch, push or scope expansion occurred.
