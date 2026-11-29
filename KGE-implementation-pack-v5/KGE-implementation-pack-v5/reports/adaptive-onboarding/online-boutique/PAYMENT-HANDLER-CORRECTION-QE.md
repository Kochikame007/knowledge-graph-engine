# GATE-01 payment handler correction independent QE

**Hold `4577edb` for remaining JavaScript proof defects.** All six original negative cases now produce zero handler edges, and the corrected recursive Protobuf proof rejects a missing or conflicting reachable type. The real Online Boutique positive replay remains valid. Three additional static source counterexamples still produce a trusted binding when the cited registration or loader cannot be established. [Developer replay](PAYMENT-HANDLER-BINDING.md) · [Original QE hold](PAYMENT-HANDLER-QE.md) · [Results](payment-handler-correction-qe-results.json)

## Pinned positive and regressions

QE used the isolated Git archive of `4577edb0962c21a49a7960d584cce4c678e2291b`, directly on `a7fb90804f04a60519081b2bfa78e75f76fa110b`. The normalized Python digest was `bd9b45c50b14b661639efb0362f89459dfa7dcb77d9972cc9fce2a670a4a1415`. The incremental diff changed the Node proof, source witness, tests and Developer report. The comparator and GitHub workflow matched the parent. QE verified the original registry and frozen reference SHA-256 values.

With the approved source at `c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712`, the retained replay reproduced governed revision `rev:f5ebad9f5cde52d94b17a771bba44b3193b72c5840d49647b9251aef0f3cb34b`. Early publication returned `APPROVAL_REQUIRED`, followed by separate fixture reviewer approval and publisher activation. An untruncated one-hop incoming `IMPLEMENTS_OPERATION` traversal from root-owned `PaymentService.Charge` returned `HipsterShopServer.ChargeServiceHandler` in the approved payment module. `REQUEST_SCHEMA` still points to `ChargeRequest` and `RESPONSE_SCHEMA` to `ChargeResponse`. QE blocked both snapshot reader entry points during graph queries and independently rehashed all five edge citations outside the query. The comparator matched 6 of 6. Stale evidence and revoked source authority still returned `EVIDENCE_CHANGED` and `ACCESS_DENIED` before a blob read.

All 22 focused regressions passed, and all 20 comparator tests passed. The full suite was outside this incremental check.

## Independent proof controls

- **Original reproductions.** QE ran the unmodified `demo-output/payqe/independent-negative.py` against the new archive. The original positive projected one edge. The direct handler replacement, aliased replacement, property API replacement, descriptor loader reassignment, startup registration-method replacement and conflicting nested message cases each projected zero.
- **Reachable Protobuf declarations.** A same-file recursive message agreed in both descriptors and still projected one edge. Removing a reachable type from the shared descriptor or changing a reachable field type in the local descriptor resulted in `GRPC_TARGET_UNPROVED` and zero edges.
- **Constructor shadows the resolved method.** Insert `this.register = this.listen;` into the synthetic server constructor before the recognized package setup. The instance now selects its `listen` method at the purported registration call. The `register` method containing the cited `addService` statement remains present but is bypassed. The verifier returned supported proof and one projected edge. Independently inserting `this.load = this.listen;` likewise bypassed the cited descriptor loader and still yielded one edge. The optional constructor assignment accepts member names that can replace a method used by the proof. An ordinary `this.port = root;` field assignment still passed as a positive control. [Constructor matcher](../../../../../kge_v5/node_grpc_proof.py#L136)
- **Startup loader can be rebound.** QE prepended a CommonJS `require` reassignment in the synthetic startup file. It delegates package imports to the original `require` and substitutes a different class for the relative server import. The original constructor and `listen` token sequence remains present. The verifier still attributed startup to the analyzed server class and projected one edge. The startup recognizer counts the recognized dependency names and aliases without establishing the identity of `require` itself. [Startup import matcher](../../../../../kge_v5/node_grpc_proof.py#L67)

The additional negative probes pass synthetic text through `SourceProof.check`, the trusted binding join and semantic projection. They execute no JavaScript and publish no negative graph. The remaining dependency is fail-closed handling for assignments that invalidate a method or import used in a static proof.

## Reproduction

Use the Developer replay commands from the pinned archive with `GIT_CONFIG_COUNT=0` and absolute source, registry and frozen reference paths. QE additionally ran `demo-output/payqe/independent-negative.py` and `demo-output/payfixqe/independent-increment.py` with `PYTHONPATH=tests/v5;.`. The fresh retained graph and audit are in `demo-output/payfixqe`, where `retain-and-audit.py` uses the pinned normal replay and verifies graph direction, ownership and the five locators.

No live inference, source relay, application execution, production edit by QE, workflow dispatch, or push occurred. Consumer, deployment and broader GATE-01 qualification remain outside this disposition.
