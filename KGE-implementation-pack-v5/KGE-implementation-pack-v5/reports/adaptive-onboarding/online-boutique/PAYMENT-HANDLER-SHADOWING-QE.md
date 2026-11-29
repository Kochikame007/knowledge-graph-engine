# GATE-01 payment handler shadowing correction independent QE

**Hold `714862f` for CommonJS import provenance.** The correction rejects all eleven preserved negative cases and preserves the four positives. It still accepts a binding after source replaces `module.require` and thereby substitutes either the startup class or the descriptor loader. [Approved task](../../../tasks/GATE-01-payment-handler-binding.md#architect-hold-and-correction-acceptance) · [Developer replay](PAYMENT-HANDLER-BINDING.md) · [Independent results](payment-handler-shadowing-qe-results.json)

## Pinned replay

QE used an isolated archive of `714862fa8cddfa36e6d4f26ef533c81c2144fe99`, directly on `4577edb0962c21a49a7960d584cce4c678e2291b`. The normalized Python digest was `d125fe7196a57dd24f4005b817502a2640316247cc1a829b56452cd2eb9713c2`. Only the Node proof, focused tests and Developer report changed. The approved registry and frozen reference file hashes matched the Developer report.

- The retained replay on source `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712` reproduced governed graph revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`. Early publication returned `APPROVAL_REQUIRED`, then separate reviewer approval and publisher activation succeeded.
- The graph reader performed an untruncated one-hop incoming `IMPLEMENTS_OPERATION` traversal from root-owned `PaymentService.Charge` to the approved payment module's `HipsterShopServer.ChargeServiceHandler`. The directed request edge still points to `ChargeRequest` and the response edge to `ChargeResponse`. With both snapshot reader entry points blocked, the query made zero source reads. QE independently rehashed the exact five edge citations. Stale and unauthorized evidence failed before blob access. The frozen payment comparison remained 6 of 6.
- Five dedicated tests passed. The 22-test focused regression slice and all 20 comparator tests also passed. The full suite was outside this incremental check.

## Preserved probes and new defect

QE ran `demo-output/payqe/independent-negative.py` and `demo-output/payfixqe/independent-increment.py` unchanged against the new pin. All eleven negatives projected zero edges, including the earlier constructor shadows, bare `require` reassignment and both reachable Protobuf definition conflicts. The original fixture, ordinary constructor field initialization and agreeing recursive descriptors passed.

`_static_requires` checks bare `require` tokens. Its token iterator excludes a member preceded by a dot. A literal call can therefore retain the expected text after its delegate has been replaced. QE inspected the local Node 24.15.0 CommonJS wrapper source and confirmed that a literal `require(path)` calls `mod.require(path)`. [Token references and literal-call check](../../../../../kge_v5/node_grpc_proof.py#L35)

In a new synthetic control, QE prepended a `module.require` assignment that delegates unrelated imports and substitutes a different server class for the relative startup import. A separate mutation substitutes a different descriptor loader via the same method in the server file. Both retained the original bare literal calls. The native checker reported supported, the trusted join returned a binding, and projection produced one `IMPLEMENTS_OPERATION` edge in each case. The original synthetic fixture passed as a control. The two counterexamples execute no JavaScript and publish no negative graph. A supported import proof must establish that its CommonJS loader delegate remains intact.

## Reproduction

From the pinned archive use `GIT_CONFIG_COUNT=0` and `PYTHONPATH=tests/v5;.` for the two preserved probes and `demo-output/payshadowqe/module-require-control.py`. Use the Developer report's pinned source, approved registry and reference paths for the governed replay. The retained independent replay and raw results are in `demo-output/payshadowqe`.

No live inference, source relay, application execution, QE production edit, workflow dispatch, push, billing or scope expansion occurred. Consumer and deployment proof remain outside this handoff.
