# INT-02 nested schema reference contract

**Developer candidate for independent offline QE.** Base `1391028c4b49255540cf51458251f173c43eee85`. The corrected live run published four expected declarations and left both operations and all four schema links absent. All four submitted operation records across the roles carried a three-field reference that failed attribute validation. [Approved handoff](../../../tasks/INT-02-codex-cli-provider.md#corrected-live-disposition-and-nested-reference-contract-handoff) · [Independent live evidence](CODEX-SOL-CORRECTED-LIVE-QE.md)

The adaptive packet now includes `semanticKinds.operation.references` when the role can submit an operation. Each slot lists the exact keys of its supported reference forms, derived from the same constants as the semantic validator. The local option is exactly `name` and `version`, with namespace inherited from the operation. Acquisition sees a qualified option for a slot only after its own tool feedback yields a static registration witness that declares the slot in qualified form. The option requires the exact reference for the operation in the cited registration. Native verification advertises the local form even if it sees a registration. Unsupported signatures remain gaps. This is capability guidance for new packets. Three-field references still fail validation, and retained checkpoints return their original pending packet unchanged. A later packet in the same run receives the revised guidance. [Validator shapes](../../../../../kge_v5/semantic.py) · [Proof-aware role contract](../../../../../kge_v5/adaptive_verification.py)

## Offline verification

- **Captured live replay.** The exact `1391028` engine archive matched production digest `d04fa54b03df1f29225ba48297ecdefa0d578c0986e6a0d3fe6bbb746aa64879` and regenerated all four captured request bodies exactly. The replay rebound the original plans, including their original observation IDs and nested objects, to a fresh local session. Two acquisition candidates and two verification witnesses still returned `INVALID_SEMANTIC_ATTRIBUTES`. Four source witnesses passed, and governed graph-only scoring reproduced 4 of 10 with zero extra facts and no source reads. The candidate replay produced the same outcome and changed only `semanticKinds` and `instructions` in the packet bodies. Its production Python digest was `1222e64300df40323251c2962516e97938791a0553feab40bad3a556dabde606`. Both replays recorded four unknown measurements and 96,000 unreconciled reserved tokens.
- **Corrected packet-only control.** Both roles used their own packets for paths, feedback and both nested reference shapes. The scripted publication needed the normal separate review and produced 10 of 10 expected facts with no extra facts and zero query-time source reads. The reference set stayed outside the role inputs.
- **Compatibility and proof.** The automated control observed a qualified request in its own static registration read, then proved the qualified operation with the same existing verifier. The response slot remained local. The native role contract exposed neither qualified option. Negative controls rejected a partial, missing-key, wrong-type or extra-key reference in each slot. The historical waiting-packet control recovered the same stored packet and reservation and received the new reference guidance on the next issue.

The scripted controls establish offline behavior. This handoff leaves live qualification on hold. No live retry, public benchmark, source egress, API purchase or workflow dispatch was part of the correction.

**Developer results.** All 50 focused tests passed in 140.145 seconds. The focused run covered the new packet contract, both schema reference slots, registered and native proof, waiting-packet recovery, existing adaptive plans, governed publication and the Codex provider. The full V5 suite was outside this incremental run.

## Reproduction

Run on Windows with Python 3.14. Use a clean archive of `1391028c4b49255540cf51458251f173c43eee85` for the original replay. The existing QE archive, if present, is at `demo-output/semqa/p`. The replay reads the preserved captures, creates temporary guided state and uses the ordinary publication lifecycle. The capture, original session and QE report are preserved.

```powershell
$env:GIT_CONFIG_COUNT = '0'
$env:PYTHONPATH = '.;tests/v5'
$capture = (Resolve-Path 'demo-output/live-sol-corrected-qe').Path
$probe = (Resolve-Path 'KGE-implementation-pack-v5/KGE-implementation-pack-v5/reports/adaptive-onboarding/int-02/semantic_role_replay.py').Path
$original = (Resolve-Path 'demo-output/semqa/p').Path
Push-Location -LiteralPath $original
try { python -B $probe $capture --nested-reference --original } finally { Pop-Location }
python -B $probe $capture --nested-reference
$env:PYTHONPATH = 'tests/v5'
python -B -m unittest test_adaptive_role_contract test_adaptive_verification -v
python -B -m unittest test_adaptive_role_contract test_adaptive_planning test_adaptive_verification test_adaptive_source_witness test_adaptive_v1r test_semantic_foundation test_supervised_exchange test_model_codex -q
```
