# INT-01 materialize local RPC declarations from native proof

This candidate implements the [approved native dependency slice](../../../tasks/INT-01-governed-model-provider-integration.md#developer-slice--rpc-dependencies-from-native-proof) at `4b7274cbdfc08fda4570174399cf4bd0e2dcbeb5`. The latest live capture matched `Inventory.Lookup` and `Health.Check` independently. Their source proof had already identified the enclosing interface and both local message declarations. Projection withheld the operations because separate interface and message witnesses were absent. The captured missing-type operation remained unsupported. [Independent live evidence](OLLAMA-RPC-OPERATION-GUIDANCE-QE.md)

The native verifier now supplies the complete declaration ranges for the interface and request and response messages of an exactly matched, supported, unversioned Protobuf operation. It derives exact line citations from the already re-read approved blobs. Each citation remains tied to its original whole-file witness and current contribution snapshot. Qualified references, ambiguous declarations, missing or unsupported local types, absent imports, conflicting signatures and different registered or technical owners establish no derived declaration. The verified operation still requires both independently matching roles and the existing native checks.

The verification ledger seals citation and operation provenance. Projection materializes missing interface and message nodes and the ordinary typed relationships, with decisive evidence for the derived facts and links. Denying a required citation withholds the affected derived graph facts. Existing explicit, independently supported declarations keep their existing proof. Historical reviews without the new provenance, pending role packets, graph ontology versions, and provider transports retain their contracts. The derivation respects the existing 64-evidence-record limit.

## Offline results

- Replayed the four exact `ollamarpcqe` adapter plans against fabricated pin `87de748bcc1ed1e2183c6f31fa783c85ffd4c38b` through ordinary guided verification, separate review and publication. Each replay packet's source feedback matched its capture. Zero HTTP requests were made.
- Published two interfaces, two schemas, two RPC operations and four schema links. `Inventory.Missing` was withheld with independent `MISSING_TYPE_DEFINITION`. The graph revision was `rev:1de93fa29ff490f921dff359412815a9d470c072d108f0400999233f07f449f3`.
- Rehashed four distinct declaration citations on the pinned source outside query. Authorized schema queries found all four links with both snapshot readers blocked. Individual citation-denial controls withheld their affected links. Both readers recorded zero calls.
- The older malformed capture still produced its original four facts and identical revision `rev:cf1bc305bef06adfd8b109bc76d836fa7fb627778d11ad26d84db2aa33fe2eba`. No operation or schema link was published.
- All 49 focused tests passed across native dependency controls, adaptive proof and compatibility, role budgets, shared ownership, gRPC and deployment. The focused controls cover a missing import or message, mismatched parameters, duplicate declarations, stale evidence, cross-owner claims and the evidence-record budget.

## Reproduce

From the exact candidate checkout on Windows, run with the existing Python. Supply absolute paths to the preserved fabricated checkout and capture directories when running separately.

```powershell
$env:PYTHONPATH = '.;tests/v5'
$env:GIT_CONFIG_COUNT = '0'
python -m unittest test_native_rpc_dependencies test_adaptive_verification test_adaptive_v1r test_ollama_role_budget test_shared_ownership test_semantic_foundation test_node_grpc_proof test_deployment_impact
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/ollama_rpc_claim_replay.py demo-output/ise/proposed-source demo-output/ollamarpcqe --expect-derived
python KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-01/ollama_rpc_claim_replay.py demo-output/ise/proposed-source demo-output/ollamathinkqe
```

Independent QE should replay both exact captures and the scope controls. This is offline evidence. A fresh inference run requires a separate authorized handoff. Real Sock Shop adaptive admission and host isolation remain separate.
